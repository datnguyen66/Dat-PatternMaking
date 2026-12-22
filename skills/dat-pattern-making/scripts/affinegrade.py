"""Grading by one even stretch per piece (affine, in the piece's grain frame, around its zero point).

Every point of a piece -- outline, curve points, notches, internal (pleat) lines, sew lines, drill
holes, grain line -- moves by the SAME field: new = z + A (old - z), A a 2x2 matrix found from the
customer's spec (POM increments, seams). So:
- points at one place always move the same way and share one grade rule (no two different rule
  numbers on one spot: the thing that makes a CAD hang the wrong rule and fan the pleat lines out);
- straight lines stay straight, parallel lines (pleats) stay parallel, the sizes nest evenly;
- 4 numbers per piece and size: solved in seconds, whatever the number of points.

The right engine for skirts, pleated and flared panels, waistbands, cuffs, collars and any piece
whose spec grows it as a whole. Pieces whose corners grow differently (a bodice: shoulder vs chest)
use the corner engine (specgrade). Pure standard library.
"""
import math

import geom
import measure
from model import PatternSet

W_STEP = 0.03       # change of a stretch factor from the regular step: 0.4 % costs a quarter tolerance
W_SHEAR = 0.002     # shear / turn (off-diagonal terms): kept near 0, the piece does not turn
W_FLARE = 0.01      # extra flare of a fan's far edge (share of the angle)
W_HOLD = 0.02       # a piece no POM drives: stays as the base


def _piece_tf(bp, frame, z, m, polar=None):
    """Transform of base piece bp; m = (a, b, c, d).
    Straight piece: z + (I + m) (q - z) in the grain frame.
    Fan / arc piece (polar = (centre, zero point) in file axes): around the fan's centre, the angle
    from the zero point stretches by (1 + a + b * radial share) and the distance from the zero
    point's radius by (1 + d): wider by a, longer by d, the far edge (hem) flaring out by b. A
    waistband grows in length and keeps its height; a circle or pleated skirt keeps its fan shape."""
    a, b, c, d = m
    if polar:
        C, Z, L = polar
        rz = geom.dist(C, Z)
        tz = math.atan2(Z[1] - C[1], Z[0] - C[0])

        def fp(q):
            r = geom.dist(C, q)
            t = math.atan2(q[1] - C[1], q[0] - C[0]) - tz
            t = (t + math.pi) % (2 * math.pi) - math.pi
            u = (r - rz) / L
            r2 = rz + (1 + d) * (r - rz)
            t2 = tz + (1 + a + b * u) * t
            return (C[0] + r2 * math.cos(t2), C[1] + r2 * math.sin(t2))
        return fp

    def f(q):
        x, y = bp.to_frame(q, frame)
        dx, dy = x - z[0], y - z[1]
        return bp.from_frame((x + a * dx + b * dy, y + c * dx + d * dy), frame)
    return f


def deform_affine(bp, frame, z, m, size, polar=None):
    f = _piece_tf(bp, frame, z, m, polar)
    order = [dict(n) for n in bp.notches]
    p = bp.transformed(f)
    p.size = size
    p.grade, p.xgrade = {}, {}
    if bp.grain:
        # the grain line keeps its direction exactly (a hair of shear must not turn the frame)
        mid = geom.lerp(bp.grain[0], bp.grain[1], 0.5)
        d = geom.sub(f(mid), mid)
        p.grain = (geom.add(bp.grain[0], d), geom.add(bp.grain[1], d))
    # notch j of every size is notch j of the base
    want = [f(n["pt"]) for n in order]
    p.notches.sort(key=lambda n: min(range(len(want)), key=lambda j: geom.dist(want[j], n["pt"])))
    return p


def _cross(a, b, c, d):
    """Intersection of the lines ab and cd (None when parallel)."""
    r = (b[0] - a[0], b[1] - a[1])
    q = (d[0] - c[0], d[1] - c[1])
    den = r[0] * q[1] - r[1] * q[0]
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * q[1] - (c[1] - a[1]) * q[0]) / den
    return (a[0] + t * r[0], a[1] + t * r[1])


def _lm(fun, x0, reg, iters=25):
    """Levenberg-Marquardt on residuals fun(x) + reg(x) (both lists). Small problems only."""
    x = list(x0)
    n = len(x)

    def all_res(v):
        return fun(v) + reg(v)
    r = all_res(x)
    c0 = sum(t * t for t in r)
    lam = 1e-3
    h = 1e-5
    c_prev = float("inf")
    for _ in range(iters):
        J = []
        for j in range(n):
            xp = list(x)
            xp[j] += h
            rp = all_res(xp)
            J.append([(a - b) / h for a, b in zip(rp, r)])
        A = [[sum(J[i][k] * J[j][k] for k in range(len(r))) for j in range(n)] for i in range(n)]
        g = [sum(J[i][k] * r[k] for k in range(len(r))) for i in range(n)]
        ok = False
        for _ in range(10):
            M = [row[:] for row in A]
            for i in range(n):
                M[i][i] += lam * (A[i][i] or 1.0)
            dx = _solve(M, [-v for v in g])
            xn = [a + b for a, b in zip(x, dx)]
            rn = all_res(xn)
            c1 = sum(t * t for t in rn)
            if c1 < c0:
                x, r, c_prev, c0 = xn, rn, c0, c1
                lam = max(lam / 5, 1e-9)
                ok = True
                break
            lam *= 5
        if not ok or c_prev - c0 < 1e-10 * max(c0, 1e-12):
            break
    return x


def _solve(A, b):
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-15:
            continue
        M[c], M[p] = M[p], M[c]
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            for k in range(c, n + 1):
                M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        if abs(M[i][i]) > 1e-15:
            x[i] = (M[i][n] - sum(M[i][k] * x[k] for k in range(i + 1, n))) / M[i][i]
    return x


def grade(ps, pm, spec, base, sizes, sg):
    """Grade every piece of ps (base size) by one affine stretch per piece and size.
    sg: the specgrade module (targets, measuring, frames, zero points). Returns (PatternSet, info)."""
    bps = sg.base_set(ps, base)
    R = measure.Resolver(bps, pm)
    names = bps.piece_names()
    alias_of = {}
    for a in set(pm.get("points", {})) | set(pm.get("aliases", {})) | set(names):
        try:
            alias_of.setdefault(R.piece_name(a), []).append(a)
        except measure.MapError:
            pass
    tg = sg.targets(pm, spec, R, sizes, base)
    deps = [sg.target_pieces(pm, k, c, R, names) for k, c, *_ in tg]
    driven = set()
    for d in deps:
        driven |= d if d else set(names)
    info = {"notes": [], "sizes": {}, "anchors": {}, "mode": "affine", "rul_sizes": [], "sizes_out": list(sizes),
            "added_sizes": [], "refs": {}, "targets": len(tg)}
    pcs = {}
    for bp in bps.pieces:
        fr = sg.frame_of(bp, pm)
        fpts = bp.framed_boundary(fr)
        zk = sg.zero_anchor(bp, pm, R, alias_of, [], {})
        if zk is not None:
            z = fpts[zk]
        else:
            bb = geom.bbox(fpts)
            z = ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
            info["notes"].append("%s: no zero point in the map: the piece grows evenly around its centre" % bp.name)
        polar = None
        for alias in alias_of.get(bp.name, []) + [bp.name]:
            ed = (pm.get("polar") or {}).get(alias)
            if not ed:
                continue
            try:
                q = [bp.boundary[int(R.point(alias, nm, base)["vertex"])] for nm in ed]
            except (measure.MapError, KeyError, ValueError, TypeError) as e:
                info["notes"].append("%s: polar edges not found (%s): graded straight" % (bp.name, e))
                break
            C = _cross(q[0], q[1], q[2], q[3])
            Zd = bp.from_frame(z, fr)
            L = max(abs(geom.dist(C, v) - geom.dist(C, Zd)) for v in bp.boundary) if C else 0
            if C and L > 1 and geom.dist(C, Zd) < 50 * max(geom.dist(q[0], q[1]), 1.0):
                polar = (C, Zd, L)
                info["notes"].append("%s: fan / arc piece, graded around its centre (%.0f mm from the zero point)" % (bp.name, geom.dist(C, Zd)))
            else:
                info["notes"].append("%s: its two edges are (almost) parallel: graded straight" % bp.name)
            break
        pcs[bp.name] = (bp, fr, z, polar)
        info["anchors"][bp.name] = sorted(bp.turn)
    order = list(driven)
    nv = 4 * len(order)
    bi = sizes.index(base)
    runs = [sizes[bi + 1:], list(reversed(sizes[:bi]))]
    res = {base: [0.0] * nv}

    def build(x, s):
        e = PatternSet()
        e.sizes, e.sample_size = [base, s], base
        e.pieces = list(bps.pieces)
        for i, n in enumerate(order):
            bp, fr, z, pol = pcs[n]
            e.pieces.append(deform_affine(bp, fr, z, x[4 * i:4 * i + 4], s, pol))
        return e
    for run in runs:
        prev, prev2 = [0.0] * nv, None
        for s in run:
            ti = [i for i, t in enumerate(tg) if s in t[2]]
            pred = [p + (p - q) for p, q in zip(prev, prev2)] if prev2 else list(prev)

            def fun(x, s=s, ti=ti):
                vals = sg.measure_targets(measure.Resolver(build(x, s), pm), pm, tg, s, set(ti))
                return [1e3 if vals[i] is None else (vals[i] - tg[i][2][s]) / tg[i][3] for i in ti]

            def reg(x, pred=pred):
                out = []
                for i in range(len(order)):
                    a, b, c, d = x[4 * i:4 * i + 4]
                    pa, pb, pc, pd = pred[4 * i:4 * i + 4]
                    if pcs[order[i]][3]:      # fan: b is the hem flare, kept near the regular step
                        out += [(a - pa) / W_STEP, (d - pd) / W_STEP, (b - pb) / W_FLARE, c / W_SHEAR]
                    else:
                        out += [(a - pa) / W_STEP, (d - pd) / W_STEP, b / W_SHEAR, c / W_SHEAR]
                return out
            x = _lm(fun, pred, reg)
            r = fun(x)
            unreached = [tg[i][1] for i, v in zip(ti, r) if abs(v) * tg[i][3] > tg[i][4]]
            info["sizes"].setdefault(s, []).append({"pieces": order, "iterations": 0, "worst_target": max((abs(v) for v in r), default=0.0),
                                                     "max_angle_change": 0.0, "unreached": unreached, "kept": False})
            res[s] = x
            prev2, prev = prev, x
    out = PatternSet()
    out.style, out.sample_size, out.sizes = ps.style, base, list(sizes)
    out.encoding = getattr(ps, "encoding", None)
    out.grade_table = getattr(ps, "grade_table", None) or "DATPM"
    out.source_unit, out.units_note = ps.source_unit, ps.units_note
    out.meta = dict(ps.meta)
    for n in names:
        bp, fr, z, pol = pcs[n]
        for s in sizes:
            if s == base or n not in order:
                q = bp.transformed(lambda t: t)
                q.size = s
                q.grade, q.xgrade = {}, {}
                out.pieces.append(q)
                continue
            i = order.index(n)
            out.pieces.append(deform_affine(bp, fr, z, res[s][4 * i:4 * i + 4], s, pol))
    for s in sizes:
        if s == base:
            continue
        parts = []
        for i, n in enumerate(order):
            a, b, c, d = res[s][4 * i:4 * i + 4]
            parts.append(("%s rong %+.2f%% dai %+.2f%% xoe lai %+.2f%%" % (n, 100 * a, 100 * d, 100 * b)) if pcs[n][3] else
                         ("%s ngang %+.2f%% doc %+.2f%%" % (n, 100 * a, 100 * d)))
        info["notes"].append("size %s: %s" % (s, "; ".join(parts)))
    info["undriven"] = [n for n in names if n not in driven]
    info["polar"] = [n for n in names if pcs[n][3]]
    return out, info
