"""Closed-loop correction: move the grade points of each size until every POM measures the spec
and every seam walks, whatever the state of the pattern it starts from. Pure standard library.

Why: grading adds the spec increments to the base size. If the base size itself is off (a common
case with a customer pattern), every graded size carries the same error, and a fault that the
increments do not cover (a side seam 6 mm longer on the back) is never corrected. Here each size is
measured with the POM map, and the points allowed to move are solved (damped least squares,
Levenberg-Marquardt) so that:
  * each POM with a spec value equals the spec (converted to the pattern, with shrinkage),
  * each seam of the map walks (length A - length B = ease),
  * the points move as little as possible.
The geometry is a linear function of the point moves (curves follow proportionally between turn
points), so a few iterations reach the target to a fraction of a millimetre, or prove that the
target cannot be reached with the points allowed to move (reported, never hidden).

Which points move:
  * with grade rules: each ruled point, only along the axes its rule grades (a point whose rule is
    dx = 0 keeps its x: centre front on the fold stays on the fold),
  * else the map's "fit" block: {"move": {"FRONT": {"UA": "xy", "HEM_SIDE": "x"}}, "lock": {...}},
  * else every named point of the map that is an outline vertex, except along a fold (mirror) line.
"""
import json
import math
import re
import time

import geom
import measure
from grade import move_vertices, cumulative_deltas
from model import to_mm, from_mm, norm_unit


class Var:
    __slots__ = ("alias", "point", "piece", "axis", "k")

    def __init__(self, alias, point, piece, axis, k):
        self.alias, self.point, self.piece, self.axis, self.k = alias, point, piece, axis, k

    def label(self):
        return "%s.%s.%s" % (self.alias, self.point, self.axis)


# ---------------------------------------------------------------- which points may move
def movable_from_rules(grules, spec, sizes, base):
    """{(alias, point): axes} from grade rules: the axes that grade."""
    unit = norm_unit(grules.get("unit", "cm"))
    gvars = grules.get("vars", {})
    out = {}
    for alias, d in grules.get("pieces", {}).items():
        for pname, rule in d.get("rules", {}).items():
            try:
                cum, _ = cumulative_deltas(rule, spec, sizes, base, unit, gvars)
            except (ValueError, ZeroDivisionError):
                continue
            ax = ""
            if any(abs(v[0]) > 1e-9 for v in cum.values()):
                ax += "x"
            if any(abs(v[1]) > 1e-9 for v in cum.values()):
                ax += "y"
            if ax:
                out[(alias, pname)] = ax
    return out


def movable_from_map(pmap, R):
    fit = pmap.get("fit", {}) or {}
    out = {}
    if fit.get("move"):
        for alias, pts in fit["move"].items():
            for pname, ax in pts.items():
                out[(alias, pname)] = ax
    else:
        for alias, defs in pmap.get("points", {}).items():
            for pname in defs:
                out[(alias, pname)] = "xy"
    for alias, pts in (fit.get("lock") or {}).items():
        for pname, ax in pts.items():
            if (alias, pname) in out:
                out[(alias, pname)] = "".join(c for c in out[(alias, pname)] if c not in ax)
    return {k: v for k, v in out.items() if v}


def build_vars(R, movable, size, notes):
    """Resolve movable points to vertices of the given size; drop axes across a fold line."""
    vs = []
    seen = set()
    for (alias, pname), axes in sorted(movable.items()):
        try:
            pt = R.point(alias, pname, size)
            f = R.framed(alias, size)
        except (measure.MapError, KeyError, ValueError, IndexError):
            continue
        k = pt.get("vertex")
        if k is None:
            notes.append("%s.%s is not an outline vertex: it cannot be moved by the solver" % (alias, pname))
            continue
        p = f["piece"]
        if p.mirror:
            a, b = p.to_frame(p.mirror[0], f["frame"]), p.to_frame(p.mirror[1], f["frame"])
            q = f["pts"][k]
            L = geom.dist(a, b) or 1.0
            dline = abs((b[0] - a[0]) * (a[1] - q[1]) - (a[0] - q[0]) * (b[1] - a[1])) / L
            if dline < 0.5:
                # on the fold: may only slide along it
                vert = abs(b[0] - a[0]) < abs(b[1] - a[1])
                axes = axes.replace("x", "") if vert else axes.replace("y", "")
        for ax in axes:
            key = (p.name, k, ax)
            if key in seen:
                continue
            seen.add(key)
            vs.append(Var(alias, pname, p.name, ax, k))
    return vs


# ---------------------------------------------------------------- residuals
def targets(pmap, spec, size, unit):
    """[(kind, code, expected_mm, weight_mm)] for one size."""
    out = []
    spec_unit = norm_unit(spec["unit"]) if spec else unit
    ptol = to_mm(float(pmap.get("pattern_tolerance", 0.3 if unit == "cm" else (0.125 if unit == "in" else 3))), unit)
    sp = {p["code"].upper(): p for p in spec["poms"]} if spec else {}
    for code, d in pmap.get("poms", {}).items():
        if d.get("fit") is False:
            continue
        p = sp.get(str(d.get("spec", code)).upper())
        if not p or p["values"].get(size) is None:
            continue
        w = to_mm(float(d["ptol"]), unit) if d.get("ptol") is not None else ptol
        out.append(("pom", code, measure.expected_mm(p["values"][size], spec_unit, d, pmap), max(w, 0.05)))
    for sd in pmap.get("seams", []):
        if sd.get("fit") is False:
            continue
        tol = to_mm(float(sd.get("tol", pmap.get("seam_tolerance", 0.1 if unit == "cm" else (0.0625 if unit == "in" else 1)))), unit)
        ev = sd.get("ease", 0)
        if isinstance(ev, dict):
            ev = ev.get(size, ev.get("default", 0))
        out.append(("seam", sd.get("name", "seam"), to_mm(float(ev), unit), max(tol, 0.05)))
    return out


def evaluate(ps, pmap, size, tg, only=None):
    """Residual (measured - expected, mm) of each target; with `only` (indices), the others are None."""
    R = measure.Resolver(ps, pmap)
    vals = []
    seams = {sd.get("name", "seam"): sd for sd in pmap.get("seams", [])}
    only = None if only is None else set(only)
    for i, (kind, code, exp, w) in enumerate(tg):
        if only is not None and i not in only:
            vals.append(None)
            continue
        try:
            if kind == "pom":
                v = R.pom_value(code, size)[0]
            else:
                sd = seams[code]
                v = measure.side_len(R, sd["a"], size)[0] - measure.side_len(R, sd["b"], size)[0]
            vals.append(v - exp)
        except (measure.MapError, KeyError, ValueError, ZeroDivisionError, IndexError):
            vals.append(None)
    return vals


def target_deps(pmap, tg, aliases):
    """Pieces (aliases) each target is measured on, from the words of its map entry; None = unknown
    (then it is evaluated for every variable). Lets the Jacobian skip targets a point cannot change."""
    poms = pmap.get("poms", {})
    seams = {sd.get("name", "seam"): sd for sd in pmap.get("seams", [])}
    up = {str(a).upper(): a for a in aliases}
    out = []
    for kind, code, exp, w in tg:
        d = poms.get(code) if kind == "pom" else seams.get(code)
        words = set(t.upper() for t in re.findall(r"[^\s\"'.,:;()\[\]{}+*/=<>|]+", json.dumps(d, ensure_ascii=False))) if d else set()
        hit = {up[t] for t in words if t in up}
        # a POM built from other POMs depends on their pieces too: stay safe
        if not hit or any(t in {str(c).upper() for c in poms} - {str(code).upper()} for t in words):
            out.append(None)
        else:
            out.append(hit)
    return out


# ---------------------------------------------------------------- linear algebra
def solve_linear(A, b):
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-14:
            continue
        M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r != c and M[r][c] != 0.0:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] if abs(M[i][i]) > 1e-14 else 0.0 for i in range(n)]


# ---------------------------------------------------------------- the solver
def _moved(ps0, size, vs, x, frames):
    """Pattern set with the size's pieces moved by x (from the original pieces, not cumulative)."""
    per = {}
    for v, d in zip(vs, x):
        if abs(d) < 1e-12:
            continue
        m = per.setdefault(v.piece, {})
        dx, dy = m.get(v.k, (0.0, 0.0))
        m[v.k] = (dx + d, dy) if v.axis == "x" else (dx, dy + d)
    if not per:
        return ps0
    out = ps0.__class__()
    out.__dict__.update(ps0.__dict__)
    out.pieces = []
    for p in ps0.pieces:
        if str(p.size) == str(size) and p.name in per:
            q = p.transformed(lambda t: t)
            move_vertices(q, frames[p.name], per[p.name])
            out.pieces.append(q)
        else:
            out.pieces.append(p)
    return out


def grading_priors(ps, pmap, sizes, trusted):
    """Where each outline vertex 'should' be in each size if the grading were regular, read from the
    sizes that already meet the spec (trusted): linear between the nearest trusted sizes on each
    side, or extrapolated from the two nearest on one side. Used only to choose between corrections
    that meet the spec equally well (for example, whether front or back carries a chest error).
    Returns {(piece, size, vertex): (x, y) in the measuring frame}."""
    out = {}
    for name in ps.piece_names():
        group = [ps.get(name, s) for s in sizes]
        if any(p is None for p in group) or len({len(p.boundary) for p in group}) != 1:
            continue
        fr = [p.framed_boundary(pmap.get("frame", "grain") if p.grain else "dxf") for p in group]
        for i, s in enumerate(sizes):
            ok = [j for j, t in enumerate(sizes) if t in trusted and j != i]
            lo = [j for j in ok if j < i]
            hi = [j for j in ok if j > i]
            if lo and hi:
                j1, j2 = lo[-1], hi[0]
            elif len(lo) >= 2:
                j1, j2 = lo[-2], lo[-1]
            elif len(hi) >= 2:
                j1, j2 = hi[0], hi[1]
            else:
                continue
            t = (i - j1) / float(j2 - j1)
            for k in range(len(fr[i])):
                out[(name, s, k)] = (fr[j1][k][0] + t * (fr[j2][k][0] - fr[j1][k][0]),
                                     fr[j1][k][1] + t * (fr[j2][k][1] - fr[j1][k][1]))
    return out


def fit_size(ps, pmap, spec, size, movable, opts=None, priors=None):
    """Solve one size. Returns (new ps, info)."""
    opts = opts or {}
    unit = norm_unit(pmap.get("unit", "cm"))
    notes = []
    R = measure.Resolver(ps, pmap)
    vs = build_vars(R, movable, size, notes)
    tg = targets(pmap, spec, size, unit)
    info = {"size": size, "vars": len(vs), "targets": len(tg), "moves": [], "notes": notes, "unreachable": [],
            "before": None, "after": None, "iterations": 0, "status": "OK"}
    if not tg:
        info["status"] = "NO TARGET"
        return ps, info
    frames = {}
    for p in ps.pieces:
        if str(p.size) == str(size):
            frames[p.name] = (pmap.get("frame", "grain") if p.grain else "dxf")
    r0 = evaluate(ps, pmap, size, tg)
    info["before"] = [(t[0], t[1], r) for t, r in zip(tg, r0)]
    rows = [i for i, r in enumerate(r0) if r is not None]
    if not vs or not rows:
        info["status"] = "NO MOVABLE POINT" if not vs else "NOT MEASURABLE"
        info["after"] = info["before"]
        return ps, info
    w = [1.0 / tg[i][3] for i in range(len(tg))]
    goal = float(opts.get("goal", 0.25))           # fraction of each tolerance to reach
    max_move = float(opts.get("max_move_mm", 40.0))
    h = 0.5
    x = [0.0] * len(vs)
    # preferred move of each variable (regular grading), weak weight: decides only between equal fits
    prior = [0.0] * len(vs)
    for j, v in enumerate(vs):
        q = (priors or {}).get((v.piece, size, v.k))
        if q is not None:
            cur = R.framed(v.alias, size)["pts"][v.k]
            pj = (q[0] - cur[0]) if v.axis == "x" else (q[1] - cur[1])
            # small deviations are normal (size breaks): only a clear jump is taken as the fault
            prior[j] = pj if abs(pj) > float(opts.get("prior_min_mm", 2.0)) else 0.0
    mu = 1e-3 * (sum(w[i] ** 2 for i in rows) / len(rows))
    # stiffness of each point (map: "fit": {"weight": {"BACK": {"UA": 10}}}): higher = moves less
    wts = (pmap.get("fit", {}) or {}).get("weight", {}) or {}
    stiff = [float((wts.get(v.alias) or {}).get(v.point, 1.0)) for v in vs]

    def resid(xx, only=None):
        return evaluate(_moved(ps, size, vs, xx, frames), pmap, size, tg, only)

    deps = target_deps(pmap, tg, {v.alias for v in vs})
    col_rows = [[i for i in rows if deps[i] is None or v.alias in deps[i]] for v in vs]
    deadline = opts.get("deadline")

    def cost(r, xx):
        return (sum((r[i] * w[i]) ** 2 for i in rows if r[i] is not None) + sum(1e6 for i in rows if r[i] is None)
                + mu * sum(c * (a - b) ** 2 for a, b, c in zip(xx, prior, stiff)))

    r = r0
    lam = None
    # a size already inside every tolerance is left exactly as it is
    trigger = float(opts.get("trigger", 1.0))
    if all(r[i] is not None and abs(r[i]) <= trigger * tg[i][3] + 1e-9 for i in rows):
        info["after"] = info["before"]
        info["status"] = "OK"
        return ps, info
    for it in range(int(opts.get("max_iter", 12))):
        info["iterations"] = it
        if all(r[i] is not None and abs(r[i]) <= goal * tg[i][3] for i in rows):
            break
        if deadline and time.time() > deadline:
            info["notes"].append("stopped at the time limit after %d iteration(s): the result is partial (raise --time-limit)" % it)
            break
        # Jacobian by finite differences (central), only on the targets the point's piece can change
        J = []
        for j in range(len(vs)):
            if not col_rows[j]:
                J.append([0.0] * len(tg))
                continue
            xp = list(x)
            xm = list(x)
            xp[j] += h
            xm[j] -= h
            rp = resid(xp, col_rows[j])
            rm = resid(xm, col_rows[j])
            J.append([((rp[i] - rm[i]) / (2 * h)) if (rp[i] is not None and rm[i] is not None) else 0.0 for i in range(len(tg))])
        active = [j for j in range(len(vs)) if any(abs(J[j][i]) > 1e-6 for i in rows)]
        if not active:
            break
        A = [[sum(J[a][i] * J[b][i] * w[i] * w[i] for i in rows) + (mu * stiff[a] if a == b else 0.0) for b in active] for a in active]
        g = [sum(J[a][i] * w[i] * w[i] * r[i] for i in rows) + mu * stiff[a] * (x[a] - prior[a]) for a in active]
        if lam is None:
            lam = 1e-4 * (sum(A[t][t] for t in range(len(active))) / len(active) or 1.0)
        c0 = cost(r, x)
        accepted = False
        for _ in range(10):
            M = [list(row) for row in A]
            for t in range(len(active)):
                M[t][t] += lam
            d = solve_linear(M, [-v for v in g])
            # limit a single step to 15 mm per variable
            big = max(abs(v) for v in d) if d else 0.0
            if big > 15.0:
                d = [v * 15.0 / big for v in d]
            xn = list(x)
            for t, j in enumerate(active):
                xn[j] = max(-max_move, min(max_move, xn[j] + d[t]))
            rn = resid(xn)
            if cost(rn, xn) < c0:
                x, r = xn, rn
                lam = max(lam / 4.0, 1e-12)
                accepted = True
                break
            lam *= 5.0
        if not accepted:
            break
    info["after"] = [(t[0], t[1], v) for t, v in zip(tg, r)]
    # targets no movable point reaches
    for i in rows:
        if r[i] is None or abs(r[i]) > goal * tg[i][3] + 1e-9:
            info["unreachable"].append("%s %s: still %s mm from target" % (tg[i][0], tg[i][1], "?" if r[i] is None else "%+.2f" % r[i]))
    for v, d in zip(vs, x):
        if abs(d) >= 0.05:
            info["moves"].append({"piece": v.piece, "point": v.point, "axis": v.axis, "mm": d, "vertex": v.k})
            if abs(d) >= max_move - 1e-6:
                info["notes"].append("%s.%s moved %.0f mm along %s (the limit): the pattern is far from the spec, check the POM map and the base size"
                                     % (v.alias, v.point, d, v.axis))
    has_ref = any((v.piece, size, v.k) in (priors or {}) for v in vs)
    if not has_ref and len({m["piece"] for m in info["moves"]}) > 1:
        info["notes"].append("no regular neighbour size to compare with: a correction the spec cannot place (for example a chest "
                             "error shared by front and back) was split between the pieces. Check the move table; steer it with "
                             "'fit': {'lock': ..., 'weight': ...} in the POM map if needed")
    info["status"] = "OK" if not info["unreachable"] else "PARTIAL"
    return _moved(ps, size, vs, x, frames), info


def fit(ps, pmap, spec, sizes=None, movable=None, opts=None, protect=None):
    """Solve every size. Sizes in `protect` (the base size, unless the user asked to change it) are
    never changed: their proposed moves are computed and reported only.
    Returns (new PatternSet, [info per size])."""
    sizes = sizes or ps.sizes
    protect = set(protect or [])
    R = measure.Resolver(ps, pmap)
    movable = movable or movable_from_map(pmap, R)
    infos = []
    cur = ps
    trusted = []
    unit = norm_unit(pmap.get("unit", "cm"))
    for s in sizes:
        tg = targets(pmap, spec, s, unit)
        r = evaluate(ps, pmap, s, tg)
        if tg and all(v is not None and abs(v) <= t[3] + 1e-9 for v, t in zip(r, tg)):
            trusted.append(s)
    priors = grading_priors(ps, pmap, sizes, trusted)
    opts = dict(opts or {})
    if opts.get("time_limit"):
        opts["deadline"] = time.time() + float(opts["time_limit"])
    for s in sizes:
        new, info = fit_size(cur, pmap, spec, s, movable, opts, priors)
        if s in protect:
            info["protected"] = True
            if info["moves"]:
                info["status"] = "PROTECTED"
        else:
            cur = new
        infos.append(info)
    return cur, infos


def fit_rows(infos, unit):
    """Table rows for the report: one row per moved point and size."""
    rows = []
    for inf in infos:
        for m in inf["moves"]:
            rows.append([inf["size"] + (" (base, not applied)" if inf.get("protected") else ""), m["piece"], m["point"],
                         m["vertex"], m["axis"], "%+.2f" % from_mm(m["mm"], unit)])
    return rows


def summary_md(infos, unit):
    u = unit
    lines = ["## Automatic correction (fit to spec)", "",
             "| Size | Status | Targets | Points moved | Worst before (%s) | Worst after (%s) |" % (u, u),
             "|---|---|---|---|---|---|"]
    for inf in infos:
        def worst(lst):
            vals = [abs(v) for _, _, v in (lst or []) if v is not None]
            return ("%.2f" % from_mm(max(vals), u)) if vals else "-"
        if inf.get("protected"):
            lines.append("| %s (base) | %s | %d | %d proposed, NOT applied | %s | %s |" % (
                inf["size"], inf["status"], inf["targets"], len(inf["moves"]), worst(inf["before"]), worst(inf["before"])))
        else:
            lines.append("| %s | %s | %d | %d | %s | %s |" % (inf["size"], inf["status"], inf["targets"], len(inf["moves"]),
                                                              worst(inf["before"]), worst(inf["after"])))
    lines.append("")
    rows = fit_rows(infos, u)
    if rows:
        lines += ["| Size | Piece | Point | Vertex | Axis | Move (%s) |" % u, "|---|---|---|---|---|---|"]
        lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
        lines.append("")
    for inf in infos:
        for t in inf["unreachable"]:
            lines.append("- **%s cannot be reached** on size %s with the points allowed to move: %s" % (t.split(":")[0], inf["size"], t))
        for n in sorted(set(inf["notes"])):
            lines.append("- %s %s" % (inf["size"], n))
    return "\n".join(lines) + "\n"
