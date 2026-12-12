"""Grade helpers: read a graded nest (rules between sizes), check a graded nest, rebuild sizes
from a base size + RUL table, and the interpolation used for points that carry no rule.
The grading itself (from the customer's spec) is in specgrade.py. Pure standard library.
"""
import math

import geom
from model import PatternSet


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


