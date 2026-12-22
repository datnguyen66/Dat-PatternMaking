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


def interp_open(pts, anchors):
    """Deltas along an open line: linear by length between anchored vertices, constant past the ends."""
    n = len(pts)
    if not anchors:
        return [(0.0, 0.0)] * n
    cum = [0.0]
    for a, b in zip(pts[:-1], pts[1:]):
        cum.append(cum[-1] + geom.dist(a, b))
    keys = sorted(anchors)
    out = []
    for i in range(n):
        if i in anchors:
            out.append(anchors[i])
            continue
        prev = max([k for k in keys if k < i], default=None)
        nxt = min([k for k in keys if k > i], default=None)
        if prev is None or nxt is None:
            out.append(anchors[nxt if prev is None else prev])
            continue
        span = cum[nxt] - cum[prev]
        t = (cum[i] - cum[prev]) / span if span > 1e-9 else 0.0
        a, b = anchors[prev], anchors[nxt]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


SAME_MM = 0.01      # points closer than this are the same point (an internal line ending on the cut line)


def inner_deltas(bp, dl, notch_d, rule):
    """Deltas of the internal lines, drill holes and sew lines of base piece bp for one size.

    dl: delta of every outline vertex; notch_d: delta of every notch; rule(rid) -> delta or None.
    A point with its own rule ('# n' on its layer) moves by that rule, exactly as the CAD system
    moves it. A point without one between two graded points of its line moves in proportion along
    the line; one that stands on a graded point (outline vertex, notch) moves with it; any other
    point follows the outline around it (inverse distance), the CAD's usual default.
    Returns {key: delta} for every key of bp.xpoints()."""
    out = {}
    fixed = [(q, d) for q, d in zip(bp.boundary, dl)] + [(n["pt"], d) for n, d in zip(bp.notches, notch_d)]

    def free(q):
        for p0, d in fixed:
            if geom.dist(p0, q) <= SAME_MM:
                return d
        return idw(bp.boundary, dl, q)
    for L, line in enumerate(bp.internal):
        own = {}
        for V in range(len(line)):
            key = "i:%d:%d" % (L, V)
            d = rule(bp.xgrade[key]) if key in bp.xgrade else None
            if d is not None:
                own[V] = d
        # a point between two graded points of the same line moves in proportion along the line
        # (as a CAD system moves the points of a curve); outside them it follows the outline
        lin = interp_open(line, own) if len(own) >= 2 else None
        lo, hi = (min(own), max(own)) if own else (0, -1)
        for V, q in enumerate(line):
            key = "i:%d:%d" % (L, V)
            out[key] = own[V] if V in own else (lin[V] if lin and lo < V < hi else free(q))
    for I, q in enumerate(bp.drills):
        key = "d:%d" % I
        d = rule(bp.xgrade.get(key)) if key in bp.xgrade else None
        out[key] = d if d is not None else free(q)
    anchors = {k: dl[k] for k in range(len(bp.boundary))}
    for L, (line, cl) in enumerate(zip(bp.sew, bp.sew_closed or [True] * len(bp.sew))):
        own = {}
        for V in range(len(line)):
            key = "s:%d:%d" % (L, V)
            if key in bp.xgrade:
                d = rule(bp.xgrade[key])
                if d is not None:
                    own[V] = d
        if own:
            sd = interpolate_deltas(line, own) if cl and len(line) >= 3 else interp_open(line, own)
        elif cl and len(line) >= 3:
            sd = sew_line_deltas(bp.boundary, anchors, line)
        else:
            sd = [delta_at_s(bp.boundary, dl, geom.project(bp.boundary, q)[0]) for q in line]
        for V in range(len(line)):
            out["s:%d:%d" % (L, V)] = sd[V]
    return out


def unruled_inner(bp):
    """Keys of internal line vertices and drills with no rule that do not stand on the outline or a notch."""
    pts = list(bp.boundary) + [n["pt"] for n in bp.notches]
    return [k for k, q in bp.xpoints() if k[0] in "id" and k not in bp.xgrade
            and not any(geom.dist(q, p0) <= SAME_MM for p0 in pts)]


def apply_inner(bp, new, deltas):
    """Move the internal lines, drills and sew lines of new (a copy of bp) by deltas {key: d}."""
    new.internal = [[geom.add(q, deltas["i:%d:%d" % (L, V)]) for V, q in enumerate(l)] for L, l in enumerate(bp.internal)]
    new.drills = [geom.add(q, deltas["d:%d" % I]) for I, q in enumerate(bp.drills)]
    new.sew = [[geom.add(q, deltas["s:%d:%d" % (L, V)]) for V, q in enumerate(l)] for L, l in enumerate(bp.sew)]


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
        missing = sorted({r for r in list(bp.grade.values()) + list(bp.xgrade.values()) +
                          [n.get("rule") for n in bp.notches if n.get("rule")] if r not in rules_mm})
        if missing:
            warnings.append("%s: rules %s not in the RUL table (treated as 0,0)" % (bp.name, ", ".join(missing[:10])))
        loose = unruled_inner(bp)
        if bp.grade and loose:
            warnings.append("%s: %d internal/drill points have no grade rule of their own: moved with the outline "
                            "around them; the CAD system may move them differently (check them in the CAD)" % (bp.name, len(loose)))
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
            rule = lambda rid, s=s: (rules_mm[rid].get(s, (0.0, 0.0)) if rid in rules_mm else None)
            apply_inner(bp, new, inner_deltas(bp, dl, [geom.sub(n["pt"], o["pt"]) for n, o in zip(new.notches, bp.notches)], rule))
            fr = lambda q: geom.add(q, idw(bp.boundary, dl, q))
            new.cutouts = [[fr(q) for q in l] for l in bp.cutouts]
            if bp.grain:
                d = idw(bp.boundary, dl, geom.lerp(bp.grain[0], bp.grain[1], 0.5))
                new.grain = (geom.add(bp.grain[0], d), geom.add(bp.grain[1], d))
            new.recompute_notch_params()
            out.pieces.append(new)
    out.warnings = warnings
    return out




def verify_roundtrip(want, back, tol=0.1):
    """Compare the pattern we meant to write (want) with the file read back (back) the way a CAD
    system builds the sizes from it: every size of every piece, outline points, notches, internal
    lines, drill holes, sew lines. Returns (worst mm, [problem messages]); no message = the file
    shows exactly what the report and the pictures show."""
    probs, worst = [], 0.0
    if [str(s) for s in back.sizes] != [str(s) for s in want.sizes]:
        probs.append("sizes in the file %s, meant %s" % (", ".join(map(str, back.sizes)), ", ".join(map(str, want.sizes))))
    if want.sample_size and str(back.sample_size or "") != str(want.sample_size):
        probs.append("base size in the file is %s, meant %s" % (back.sample_size or "?", want.sample_size))
    for name in want.piece_names():
        for s in want.sizes:
            a, b = want.get(name, s), back.get(name, s)
            if a is None:
                continue
            if b is None:
                probs.append("%s size %s: missing in the file" % (name, s))
                continue
            parts = [("outline", a.boundary, b.boundary), ("notch", [n["pt"] for n in a.notches], [n["pt"] for n in b.notches]),
                     ("internal line", [q for l in a.internal for q in l], [q for l in b.internal for q in l]),
                     ("drill", a.drills, b.drills), ("sew line", [q for l in a.sew for q in l], [q for l in b.sew for q in l])]
            for what, pa, pb in parts:
                if len(pa) != len(pb):
                    probs.append("%s size %s: %d %s points in the file, meant %d" % (name, s, len(pb), what, len(pa)))
                    continue
                if not pa:
                    continue
                if what == "notch":
                    # a notch has no number in the CAD: match each one with the nearest notch read back
                    left, pairs = list(range(len(pb))), []
                    for i, p in enumerate(pa):
                        j = min(left, key=lambda j: geom.dist(p, pb[j]))
                        left.remove(j)
                        pairs.append((geom.dist(p, pb[j]), i))
                    d, i = max(pairs)
                else:
                    d, i = max((geom.dist(p, q), i) for i, (p, q) in enumerate(zip(pa, pb)))
                worst = max(worst, d)
                if d > tol:
                    probs.append("%s size %s: %s point %d is %.2f mm away from where it should be" % (name, s, what, i, d))
    return worst, probs


def grading_lost(ps, before_sizes):
    """Why writing ps would throw grading away (None when it would not). A graded pattern must never
    come out as one size, or with every size equal to the base: that is not a fix."""
    if before_sizes and len(before_sizes) > 1:
        lost = [s for s in before_sizes if str(s) not in [str(x) for x in ps.sizes]]
        if lost:
            return "sizes %s would be lost (the pattern had %s)" % (", ".join(map(str, lost)), ", ".join(map(str, before_sizes)))
    if len(ps.sizes) > 1:
        base = ps.sample_size or ps.sizes[len(ps.sizes) // 2]
        moved = 0.0
        for name in ps.piece_names():
            b = ps.get(name, base)
            for s in ps.sizes:
                p = ps.get(name, s)
                if b is None or p is None or s == base or len(p.boundary) != len(b.boundary):
                    continue
                moved = max(moved, max(geom.dist(x, y) for x, y in zip(p.boundary, b.boundary)))
        if moved < 0.05:
            return "every size is the same as the base size %s (all grading would be 0)" % base
    return None
