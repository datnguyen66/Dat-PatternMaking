"""Grading: apply grade rules to a base size, derive rules from the customer spec increments,
extract rules from a graded nest, check a graded nest. Pure standard library.

Grade rule file (JSON), see references/grade-rules-format.md:
{
 "unit": "cm", "base": "M", "sizes": ["S","M","L"], "frame": "grain",
 "pieces": {"FRONT": {"rules": {"SNP": {"dx": "NW/2", "dy": "L"}, "CF_NECK": {"dx": 0, "dy": "L-FND"}}}}
}
Rule values are per size break (between two neighbouring sizes) and are accumulated from the base.
A value is a number, an expression of spec POM codes (each standing for that POM's increment on
the break being computed), or a list with one value per break.
"""
import ast
import copy
import json
import math
import operator

import geom
from model import Piece, PatternSet, to_mm, from_mm, norm_unit
import measure

SAFE_FUNCS = {"min": min, "max": max, "abs": abs, "round": round, "sqrt": math.sqrt}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_eval(expr, names):
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Name):
            if n.id in names:
                v = names[n.id]
                if v is None:
                    raise ValueError("'%s' has no value on this size break" % n.id)
                return float(v)
            raise ValueError("unknown name '%s' in '%s'" % (n.id, expr))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in SAFE_FUNCS:
            return float(SAFE_FUNCS[n.func.id](*[ev(a) for a in n.args]))
        raise ValueError("not allowed in a rule: %s" % expr)
    return ev(ast.parse(str(expr), mode="eval"))


def ident(code):
    import re
    s = re.sub(r"[^A-Za-z0-9_]", "_", str(code))
    if s and s[0].isdigit():
        s = "P_" + s
    return s


def break_names(spec, sizes, unit, k, gvars):
    """Names available in rule expressions for break k (sizes[k] -> sizes[k+1]), in the rule unit."""
    names = {"BREAK": float(k)}
    if spec:
        su = norm_unit(spec["unit"])
        a, b = sizes[k], sizes[k + 1]
        for p in spec["poms"]:
            va, vb = p["values"].get(a), p["values"].get(b)
            inc = None if va is None or vb is None else from_mm(to_mm(vb - va, su), unit)
            names[ident(p["code"])] = inc
            names[p["code"]] = inc
    for nm, ex in (gvars or {}).items():
        names[nm] = value_for_break(ex, names, k)
    return names


def value_for_break(v, names, k):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, list):
        return float(v[k]) if k < len(v) and v[k] is not None else 0.0
    if isinstance(v, dict):  # {"default": expr, "S-M": expr}
        return value_for_break(v.get("default", 0), names, k)
    return safe_eval(v, names)


def cumulative_deltas(rule, spec, sizes, base, unit, gvars):
    """{size: (dx, dy)} in rule unit, accumulated from the base size."""
    b = sizes.index(base)
    per = []
    for k in range(len(sizes) - 1):
        names = break_names(spec, sizes, unit, k, gvars)
        key = "%s-%s" % (sizes[k], sizes[k + 1])
        dx = rule.get("dx", 0)
        dy = rule.get("dy", 0)
        if isinstance(dx, dict):
            dx = dx.get(key, dx.get("default", 0))
        if isinstance(dy, dict):
            dy = dy.get(key, dy.get("default", 0))
        per.append((value_for_break(dx, names, k), value_for_break(dy, names, k)))
    out = {}
    for j, s in enumerate(sizes):
        x = y = 0.0
        if j > b:
            for k in range(b, j):
                x += per[k][0]
                y += per[k][1]
        elif j < b:
            for k in range(j, b):
                x -= per[k][0]
                y -= per[k][1]
        out[s] = (x, y)
    return out, per


def interpolate_deltas(pts, anchors):
    """Delta for every vertex: anchors {vertex: (dx,dy)}; others proportional along the boundary."""
    n = len(pts)
    if not anchors:
        return [(0.0, 0.0)] * n
    cum = geom.cumulative(pts, True)
    total = cum[-1]
    keys = sorted(anchors)
    out = []
    for i in range(n):
        if i in anchors:
            out.append(anchors[i])
            continue
        # previous and next anchor around the loop
        prev = max([k for k in keys if k < i], default=keys[-1])
        nxt = min([k for k in keys if k > i], default=keys[0])
        if prev == nxt:
            out.append(anchors[prev])
            continue
        span = (cum[nxt] - cum[prev]) % total or total
        t = ((cum[i] - cum[prev]) % total) / span
        a, b = anchors[prev], anchors[nxt]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def delta_at_s(pts, deltas, s):
    """Delta at arc length s, linear between vertices."""
    cum = geom.cumulative(pts, True)
    total = cum[-1]
    s %= total
    n = len(pts)
    for i in range(n):
        if cum[i + 1] >= s:
            l = cum[i + 1] - cum[i]
            t = 0 if l < 1e-9 else (s - cum[i]) / l
            a, b = deltas[i], deltas[(i + 1) % n]
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    return deltas[0]


def sew_line_deltas(cut, anchors, sew):
    """Deltas for a sew line: each graded cut vertex drives the sew vertex facing it.

    The nearest sew vertex to the projection of a cut corner is its sew corner (convex corners),
    then the other sew vertices move proportionally along the sew line, like the cut line.
    """
    sa = {}
    for k, d in anchors.items():
        q = geom.corresponding_point(cut, sew, k)
        j = min(range(len(sew)), key=lambda i: geom.dist(sew[i], q))
        sa[j] = d
    if not sa:
        return [(0.0, 0.0)] * len(sew)
    return interpolate_deltas(sew, sa)


def idw(pts, deltas, q):
    """Inverse distance weighted delta at a free point (internal lines, drills, grain line)."""
    num = [0.0, 0.0]
    den = 0.0
    for p, d in zip(pts, deltas):
        r = geom.dist(p, q)
        if r < 1e-6:
            return d
        w = 1.0 / (r * r)
        num[0] += w * d[0]
        num[1] += w * d[1]
        den += w
    return (num[0] / den, num[1] / den) if den else (0.0, 0.0)


def load_rules(path):
    with open(path, encoding="utf-8") as f:
        g = json.load(f)
    g.setdefault("unit", "cm")
    g.setdefault("frame", "grain")
    return g


def apply(ps, grules, pmap=None, spec=None, sizes=None, base=None):
    """Grade the base size of every piece listed in the rules. Returns (graded PatternSet, report)."""
    unit = norm_unit(grules.get("unit", "cm"))
    sizes = sizes or grules.get("sizes") or (spec["sizes"] if spec else None)
    if not sizes:
        raise ValueError("no size list: give 'sizes' in the rules or a spec")
    base = str(base or grules.get("base") or ps.sample_size or ps.sizes[0])
    if base not in sizes:
        raise ValueError("base size %s is not in the size list %s" % (base, sizes))
    # points: the map's points, overridden by the rules' own
    pm = copy.deepcopy(pmap) if pmap else {"unit": unit, "points": {}, "poms": {}}
    pm["unit"] = unit
    pm["base_size"] = base
    pm["frame"] = grules.get("frame", "grain")
    for pc, pts in grules.get("points", {}).items():
        pm.setdefault("points", {}).setdefault(pc, {}).update(pts)
    for pc, d in grules.get("pieces", {}).items():
        if "points" in d:
            pm.setdefault("points", {}).setdefault(pc, {}).update(d["points"])
    # resolver on the base size only
    base_ps = PatternSet()
    src = [p for p in ps.pieces if str(p.size) == base]
    if not src:
        only = sorted({p.size for p in ps.pieces})
        if len(only) == 1:
            src = list(ps.pieces)  # a single-size file: take it as the base size
        else:
            raise ValueError("no piece in base size %s (sizes in the file: %s)" % (base, ", ".join(only)))
    base_ps.pieces = []
    for p in src:
        q = p.transformed(lambda pt: pt)
        q.size = base
        base_ps.pieces.append(q)
    base_ps.sizes = [base]
    R = measure.Resolver(base_ps, pm)
    out = PatternSet()
    out.style = ps.style
    out.encoding = getattr(ps, "encoding", None)
    out.sample_size = base
    out.sizes = list(sizes)
    out.grade_table = grules.get("name", "DATPM")
    report = {"pieces": {}, "warnings": [], "rules_mm": {}, "per_break": {}}
    gvars = grules.get("vars", {})
    rule_counter = [0]
    for bp in base_ps.pieces:
        alias = None
        for a in grules.get("pieces", {}):
            try:
                if R.piece_name(a) == bp.name:
                    alias = a
                    break
            except measure.MapError:
                continue
        pr = {"ruled": [], "unruled_turns": [], "copied": alias is None}
        report["pieces"][bp.name] = pr
        f = R.framed(bp.name, base) if alias is None else R.framed(alias, base)
        frame = f["frame"]
        fpts = f["pts"]
        anchors = {s: {} for s in sizes}   # size -> {vertex: delta mm in frame}
        notch_anchor = {s: {} for s in sizes}
        if alias is not None:
            for pname, rule in grules["pieces"][alias].get("rules", {}).items():
                pt = R.point(alias, pname, base)
                cum, per = cumulative_deltas(rule, spec, sizes, base, unit, gvars)
                report["per_break"]["%s.%s" % (bp.name, pname)] = per
                k = pt.get("vertex")
                if k is None:
                    # notch or point on the boundary: nearest vertex within 0.5 mm, else a notch
                    kk = min(range(len(fpts)), key=lambda i: geom.dist(fpts[i], pt["pt"]))
                    if geom.dist(fpts[kk], pt["pt"]) <= 0.5:
                        k = kk
                if k is not None:
                    for s in sizes:
                        anchors[s][k] = (to_mm(cum[s][0], unit), to_mm(cum[s][1], unit))
                    pr["ruled"].append(pname)
                else:
                    ni = min(range(len(f["notches"])), key=lambda i: geom.dist(f["notches"][i]["pt"], pt["pt"])) if f["notches"] else None
                    if ni is None or geom.dist(f["notches"][ni]["pt"], pt["pt"]) > 0.5:
                        report["warnings"].append("%s.%s is not a vertex or a notch: rule ignored" % (bp.name, pname))
                        continue
                    for s in sizes:
                        notch_anchor[s][ni] = (to_mm(cum[s][0], unit), to_mm(cum[s][1], unit))
                    pr["ruled"].append(pname)
            ruled_vertices = set(anchors[base].keys())
            pr["unruled_turns"] = [k for k in sorted(bp.turn) if k not in ruled_vertices]
            if pr["unruled_turns"]:
                report["warnings"].append("%s: turn points %s have no rule and were interpolated: give them a rule (or 0,0) to be exact"
                                          % (bp.name, ", ".join(str(k) for k in pr["unruled_turns"][:20])))
        # grade ids for every vertex (exact RUL export)
        rid_of = {}
        for k in range(len(fpts)):
            rule_counter[0] += 1
            rid_of[k] = str(rule_counter[0])
        for s in sizes:
            dl = interpolate_deltas(fpts, anchors[s]) if alias is not None else [(0.0, 0.0)] * len(fpts)
            ang = bp.grain_angle() if frame == "grain" else 0.0
            to_file = lambda d: geom.rotate(d, -ang)
            new = Piece(bp.name, s, [geom.add(bp.boundary[k], to_file(dl[k])) for k in range(len(fpts))])
            new.turn = set(bp.turn)
            new.qty, new.material, new.category, new.rotation = bp.qty, bp.material, bp.category, bp.rotation
            new.texts = list(bp.texts)
            new.annotations = list(bp.annotations)
            new.extra = dict(bp.extra)
            new.grade = dict(rid_of)
            # notches: their own rule, else proportional along the boundary
            for i, n in enumerate(f["notches"]):
                d = notch_anchor[s].get(i) or delta_at_s(fpts, dl, n["s"])
                new.notches.append({"pt": geom.add(bp.from_frame(n["pt"], frame), to_file(d)), "type": "slit",
                                    "rule": n.get("rule")})
            # sew lines: each vertex moves with the boundary point it faces
            for line, cl in zip(bp.sew, bp.sew_closed or [True] * len(bp.sew)):
                fl = [bp.to_frame(q, frame) for q in line]
                if cl and len(fl) >= 3 and anchors[s]:
                    sd = sew_line_deltas(fpts, anchors[s], fl)
                    nl = [geom.add(q, to_file(d)) for q, d in zip(line, sd)]
                else:
                    nl = [geom.add(q, to_file(delta_at_s(fpts, dl, geom.project(fpts, fq)[0]))) for q, fq in zip(line, fl)]
                new.sew.append(nl)
                new.sew_closed.append(cl)
            fr = lambda q: geom.add(q, to_file(idw(fpts, dl, bp.to_frame(q, frame))))
            new.internal = [[fr(q) for q in l] for l in bp.internal]
            new.cutouts = [[fr(q) for q in l] for l in bp.cutouts]
            new.drills = [fr(q) for q in bp.drills]
            if bp.grain:
                mid = geom.lerp(bp.grain[0], bp.grain[1], 0.5)
                d = to_file(idw(fpts, dl, bp.to_frame(mid, frame)))
                new.grain = (geom.add(bp.grain[0], d), geom.add(bp.grain[1], d))
            if bp.mirror:
                new.mirror = (fr(bp.mirror[0]), fr(bp.mirror[1]))
            new.recompute_notch_params()
            out.pieces.append(new)
            for k in range(len(fpts)):
                report["rules_mm"].setdefault(rid_of[k], {})[s] = to_file(dl[k])
    return out, report


def extract_rules(ps, base=None, tol=0.05):
    """Grade rules (deltas from the base, file axes, mm) from a graded nest with equal vertex counts.

    Returns {piece: {"vertex_deltas": {k: {size: (dx,dy)}}, "ok": bool, "msg": str}}.
    """
    base = base or ps.sample_size or ps.sizes[len(ps.sizes) // 2]
    out = {}
    for name in ps.piece_names():
        bp = ps.get(name, base)
        if bp is None:
            out[name] = {"ok": False, "msg": "no base size %s" % base}
            continue
        res = {"vertex_deltas": {}, "ok": True, "msg": ""}
        for s in ps.sizes:
            p = ps.get(name, s)
            if p is None:
                res["ok"] = False
                res["msg"] += "size %s missing; " % s
                continue
            if len(p.boundary) != len(bp.boundary):
                res["ok"] = False
                res["msg"] += "size %s has %d points, base has %d: point-to-point grading not readable; " % (
                    s, len(p.boundary), len(bp.boundary))
                continue
            for k, (a, b) in enumerate(zip(bp.boundary, p.boundary)):
                res["vertex_deltas"].setdefault(k, {})[s] = (b[0] - a[0], b[1] - a[1])
        out[name] = res
    return out


def nest_checks(ps, base=None):
    """Checks on a graded nest: increments regular across sizes, outlines not crossing, counts equal."""
    issues = []
    base = base or ps.sample_size or ps.sizes[len(ps.sizes) // 2]
    ex = extract_rules(ps, base)
    for name, r in ex.items():
        if not r["ok"]:
            issues.append({"level": "WARN", "piece": name, "msg": r["msg"].strip()})
            continue
        sizes = [s for s in ps.sizes if ps.get(name, s) is not None]
        # increment regularity per vertex: compare each break with the median break
        worst = (0.0, None, None)
        for k, ds in r["vertex_deltas"].items():
            seq = [ds[s] for s in sizes if s in ds]
            incs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(seq[:-1], seq[1:])]
            if len(incs) < 2:
                continue
            mx = sorted(i[0] for i in incs)[len(incs) // 2]
            my = sorted(i[1] for i in incs)[len(incs) // 2]
            for j, i in enumerate(incs):
                dev = math.hypot(i[0] - mx, i[1] - my)
                if dev > worst[0]:
                    worst = (dev, k, "%s->%s" % (sizes[j], sizes[j + 1]))
                # direction reversal
                if (i[0] * mx < 0 and abs(i[0]) > 0.3 and abs(mx) > 0.3) or (i[1] * my < 0 and abs(i[1]) > 0.3 and abs(my) > 0.3):
                    issues.append({"level": "WARN", "piece": name,
                                   "msg": "vertex %d moves backwards on %s->%s (%.1f, %.1f mm vs usual %.1f, %.1f)" % (
                                       k, sizes[j], sizes[j + 1], i[0], i[1], mx, my)})
        if worst[0] > 1.0:
            issues.append({"level": "INFO", "piece": name,
                           "msg": "largest irregular step: vertex %d on %s, %.1f mm from its usual step (normal at size breaks)" % (worst[1], worst[2], worst[0])})
        # crossing outlines between neighbouring sizes (nested on the same origin)
        for a, b in zip(sizes[:-1], sizes[1:]):
            pa, pb = ps.get(name, a), ps.get(name, b)
            cross = 0
            for i in range(len(pa.boundary)):
                a1, a2 = pa.boundary[i], pa.boundary[(i + 1) % len(pa.boundary)]
                for j in range(len(pb.boundary)):
                    b1, b2 = pb.boundary[j], pb.boundary[(j + 1) % len(pb.boundary)]
                    q = geom.seg_intersect(a1, a2, b1, b2)
                    if q is not None and min(geom.dist(q, x) for x in (a1, a2, b1, b2)) > 0.05:
                        cross += 1
            if cross:
                issues.append({"level": "INFO", "piece": name,
                               "msg": "outlines of %s and %s cross %d times in the nest (expected only where a measure does not grade)" % (a, b, cross)})
            if len(pa.notches) != len(pb.notches):
                issues.append({"level": "FAIL", "piece": name, "msg": "notch count %s=%d, %s=%d" % (a, len(pa.notches), b, len(pb.notches))})
            if abs(pb.area()) < abs(pa.area()) - 1:
                issues.append({"level": "INFO", "piece": name, "msg": "area of %s is smaller than %s" % (b, a)})
    return issues


def expand_rul(ps, rules_mm, sizes, base=None):
    """Build every size from a base-size DXF whose grade points carry '# rule' texts and a RUL table.

    rules_mm: {rule_id: {size: (dx, dy)}} in mm, file axes, relative to the base (sample) size.
    Points without a rule move proportionally between their graded neighbours along the outline.
    """
    out = PatternSet()
    out.style = ps.style
    out.encoding = getattr(ps, "encoding", None)
    base = base or ps.sample_size or ps.sizes[0]
    out.sample_size = base
    out.sizes = list(sizes)
    warnings = []
    for bp in [p for p in ps.pieces if str(p.size) in (str(base), "BASE", "")] or ps.pieces:
        if not bp.grade:
            warnings.append("%s: no grade point texts ('# n'): piece copied ungraded" % bp.name)
        missing = sorted({r for r in bp.grade.values() if r not in rules_mm})
        if missing:
            warnings.append("%s: rules %s not in the RUL table (treated as 0,0)" % (bp.name, ", ".join(missing[:10])))
        for s in sizes:
            anchors = {k: rules_mm.get(r, {}).get(s, (0.0, 0.0)) for k, r in bp.grade.items()}
            dl = interpolate_deltas(bp.boundary, anchors)
            new = bp.transformed(lambda q: q)
            new.size = s
            new.boundary = [geom.add(q, d) for q, d in zip(bp.boundary, dl)]
            new.notches = []
            for n in bp.notches:
                d = rules_mm.get(n.get("rule"), {}).get(s) if n.get("rule") else None
                if d is None:
                    d = delta_at_s(bp.boundary, dl, n["s"])
                new.notches.append({"pt": geom.add(n["pt"], d), "type": n.get("type", "slit"), "rule": n.get("rule")})
            new.sew = []
            for line, cl in zip(bp.sew, bp.sew_closed or [True] * len(bp.sew)):
                if cl and len(line) >= 3 and anchors:
                    sd = sew_line_deltas(bp.boundary, anchors, line)
                    new.sew.append([geom.add(q, d) for q, d in zip(line, sd)])
                else:
                    new.sew.append([geom.add(q, delta_at_s(bp.boundary, dl, geom.project(bp.boundary, q)[0])) for q in line])
            fr = lambda q: geom.add(q, idw(bp.boundary, dl, q))
            new.internal = [[fr(q) for q in l] for l in bp.internal]
            new.cutouts = [[fr(q) for q in l] for l in bp.cutouts]
            new.drills = [fr(q) for q in bp.drills]
            if bp.grain:
                d = idw(bp.boundary, dl, geom.lerp(bp.grain[0], bp.grain[1], 0.5))
                new.grain = (geom.add(bp.grain[0], d), geom.add(bp.grain[1], d))
            new.recompute_notch_params()
            out.pieces.append(new)
    out.warnings = warnings
    return out


def adjust(ps, adj, pmap):
    """Correct a pattern: move named points of given sizes; curves and sew lines follow.

    adj = {"unit": "cm", "frame": "grain", "keep_turns": true,
           "moves": [{"piece": "FRONT", "sizes": ["L"] | "all", "point": "UA", "dx": 0.5, "dy": 0}]}
    Every other turn point stays where it is (unless keep_turns is false); curve points between
    them move proportionally, as in grading. Returns (new PatternSet, log lines).
    """
    unit = norm_unit(adj.get("unit", pmap.get("unit", "cm")))
    pm = copy.deepcopy(pmap)
    pm["unit"] = unit
    pm["frame"] = adj.get("frame", pmap.get("frame", "grain"))
    out = PatternSet.from_json(ps.to_json())
    out.meta = dict(ps.meta)
    out.encoding = getattr(ps, "encoding", None)
    out.source_unit, out.units_note = ps.source_unit, ps.units_note
    R = measure.Resolver(out, pm)
    log = []
    todo = {}
    for mv in adj.get("moves", []):
        name = R.piece_name(mv["piece"])
        sizes = out.sizes if mv.get("sizes", "all") == "all" else [str(s) for s in mv["sizes"]]
        for s in sizes:
            pt = R.point(mv["piece"], mv["point"], s)
            if pt.get("vertex") is None:
                raise measure.MapError("%s.%s is not a vertex: only outline vertices can be moved" % (mv["piece"], mv["point"]))
            d = (to_mm(float(mv.get("dx", 0)), unit), to_mm(float(mv.get("dy", 0)), unit))
            todo.setdefault((name, s), {})[pt["vertex"]] = d
            log.append("%s %s: %s moved by (%+.2f, %+.2f) %s" % (name, s, mv["point"], from_mm(d[0], unit), from_mm(d[1], unit), unit))
    for (name, s), moves in todo.items():
        p = out.get(name, s)
        frame = pm["frame"] if p.grain else "dxf"
        move_vertices(p, frame, moves, adj.get("keep_turns", True) is not False)
    return out, log


def move_vertices(p, frame, moves, keep_turns=True):
    """Move outline vertices of a piece in place: moves = {vertex: (dx, dy) mm in the measuring frame}.

    Other turn points stay (keep_turns); curve points between them follow proportionally; the sew
    line moves with the cut line corner it faces; notches keep their place along the outline.
    """
    fpts = p.framed_boundary(frame)
    anchors = {} if not keep_turns else {k: (0.0, 0.0) for k in p.turn}
    anchors.update(moves)
    dl = interpolate_deltas(fpts, anchors)
    ang = p.grain_angle() if frame == "grain" else 0.0
    to_file = lambda d: geom.rotate(d, -ang)
    old = list(p.boundary)
    p.boundary = [geom.add(q, to_file(d)) for q, d in zip(old, dl)]
    new_sew = []
    for line, cl in zip(p.sew, p.sew_closed or [True] * len(p.sew)):
        fl = [p.to_frame(q, frame) for q in line]
        if cl and len(fl) >= 3:
            sd = sew_line_deltas(fpts, anchors, fl)
            new_sew.append([geom.add(q, to_file(d)) for q, d in zip(line, sd)])
        else:
            new_sew.append([geom.add(q, to_file(delta_at_s(fpts, dl, geom.project(fpts, fq)[0]))) for q, fq in zip(line, fl)])
    p.sew = new_sew
    for n in p.notches:
        fq = p.to_frame(n["pt"], frame)
        n["pt"] = geom.add(n["pt"], to_file(delta_at_s(fpts, dl, geom.project(fpts, fq)[0])))
    p.recompute_notch_params()
    return p
