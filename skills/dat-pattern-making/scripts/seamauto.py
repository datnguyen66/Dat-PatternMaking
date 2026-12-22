"""Every sewing line of every piece, measured without a POM map, and the seams that sew together.

A piece's sewing line (layer 14, or the cut line when the file has none) is cut at its corners
into edges C1, C2... counted counter-clockwise from the lower-left corner, the piece seen with its
grain line upright. Each edge gets its length in every size, a position word (trên / dưới /
trái / phải) and the notches on it. The same edge is found again in every size, also when the
sizes were drawn apart with different point counts.

Seams are guessed from the base size: two edges of different pieces of about the same length and
shape (1:1), and the sleeve cap against the two armholes. A guess is only a guess: the report marks
it "tự ghép" and the seams written in the POM map ("seams") are the ones to trust.
"""
import math

import geom

CORNER_DEG = 32.0       # direction change that makes a corner
ARM_MM = 4.0            # the direction is taken this far on each side of a point
MIN_EDGE = 20.0         # mm: shorter edges are not paired
PAIR_REL = 0.03         # 3 %
PAIR_ABS = 3.0          # or 3 mm


def _line(p):
    """(points, is_sew) of the piece's sewing line, framed (grain upright), counter-clockwise."""
    best, sew = None, False
    for k, ln in enumerate(p.sew or []):
        closed = (p.sew_closed[k] if k < len(p.sew_closed) else False) or (len(ln) > 2 and geom.dist(ln[0], ln[-1]) < 0.5)
        if closed and len(ln) >= 4 and (best is None or geom.area(ln) > geom.area(best)):
            best = ln
    if best is not None and geom.area(best) > 0.5 * geom.area(p.boundary):
        pts, sew = list(best), True
    else:
        pts = list(p.boundary)
    pts = [p.to_frame(q) for q in pts]
    if len(pts) > 2 and geom.dist(pts[0], pts[-1]) < 1e-6:
        pts = pts[:-1]
    pts = geom.dedupe(pts, 1e-3, True)
    if geom.signed_area(pts) < 0:
        pts = pts[::-1]
    return pts, sew


def _arc_point(pts, cum, total, s):
    return geom.point_at(pts, s % total, True)


def corners(pts):
    n = len(pts)
    if n < 4:
        return list(range(n))
    cum = geom.cumulative(pts, True)
    total = cum[-1]
    turn = []
    for i in range(n):
        a = _arc_point(pts, cum, total, cum[i] - ARM_MM)
        b = _arc_point(pts, cum, total, cum[i] + ARM_MM)
        v1 = geom.sub(pts[i], a)
        v2 = geom.sub(b, pts[i])
        if math.hypot(*v1) < 1e-6 or math.hypot(*v2) < 1e-6:
            turn.append(0.0)
            continue
        d = math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1]))
        turn.append(abs(d))
    cand = [i for i in range(n) if turn[i] >= CORNER_DEG]
    keep = []
    for i in sorted(cand, key=lambda i: -turn[i]):
        if all(min(abs(cum[i] - cum[j]), total - abs(cum[i] - cum[j])) > 1.5 * ARM_MM for j in keep):
            keep.append(i)
    return sorted(keep)


def _pos(mid, c, w, h):
    dx, dy = (mid[0] - c[0]) / max(w, 1e-6), (mid[1] - c[1]) / max(h, 1e-6)
    v = "trên" if dy > 0.2 else ("dưới" if dy < -0.2 else "")
    s = "phải" if dx > 0.2 else ("trái" if dx < -0.2 else "")
    return (v + " " + s).strip() or "giữa"


def edges(p):
    """Edges of one piece in one size: list of dicts (id, len, chord, mid, pos, curved, notches, start)."""
    pts, sew = _line(p)
    if len(pts) < 3:
        return [], sew
    ks = corners(pts)
    n = len(pts)
    x0, y0, x1, y1 = geom.bbox(pts)
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    w, h = x1 - x0, y1 - y0
    if len(ks) < 2:
        ks = [min(range(n), key=lambda i: (pts[i][0] - x0) + (pts[i][1] - y0))]
    # start at the corner nearest the lower-left of the box
    start = min(range(len(ks)), key=lambda j: (pts[ks[j]][0] - x0) / max(w, 1) + (pts[ks[j]][1] - y0) / max(h, 1))
    ks = ks[start:] + ks[:start]
    notch = [p.to_frame(nn["pt"]) for nn in p.notches]
    out = []
    for j, a in enumerate(ks):
        b = ks[(j + 1) % len(ks)]
        idx = [a]
        k = a
        while True:
            k = (k + 1) % n
            idx.append(k)
            if k == b:
                break
            if len(idx) > n + 1:
                break
        seg = [pts[i] for i in idx]
        ln = geom.polyline_length(seg, False)
        cum = geom.cumulative(seg, False)
        mid = geom.point_at(seg, ln / 2, False) if ln > 0 else seg[0]
        chord = geom.dist(seg[0], seg[-1])
        cnt = 0
        for q in notch:
            s, _, d, _ = geom.project(seg, q, False)
            if d < 3.0 and 1.0 < s < ln - 1.0:
                cnt += 1
        out.append({"id": "C%d" % (j + 1), "len": ln, "chord": chord, "mid": mid, "pos": _pos(mid, c, w, h),
                    "curved": ln > 1.02 * chord + 0.5, "notches": cnt,
                    "nmid": ((mid[0] - c[0]) / max(w, 1), (mid[1] - c[1]) / max(h, 1)), "start": seg[0], "pts": seg})
        del cum
    return out, sew


def measure_all(ps, base):
    """{name: {"base": [edges], "sew": bool, "sizes": {size: [len or None per base edge]}}}."""
    res = {}
    for nm in ps.piece_names():
        pb = ps.get(nm, base) or ps.by_name(nm)[0]
        be, sew = edges(pb)
        rows = {}
        for s in ps.sizes:
            q = ps.get(nm, s)
            if q is None:
                rows[s] = [None] * len(be)
                continue
            if q is pb:
                rows[s] = [e["len"] for e in be]
                continue
            ee, _ = edges(q)
            if len(ee) == len(be):
                rows[s] = [e["len"] for e in ee]
            else:     # sizes drawn apart: the edge whose middle sits at the same place of the piece
                rows[s] = [min(ee, key=lambda e: (e["nmid"][0] - b["nmid"][0]) ** 2 + (e["nmid"][1] - b["nmid"][1]) ** 2)["len"]
                           if ee else None for b in be]
        res[nm] = {"base": be, "sew": sew, "sizes": rows}
    return res


def _close(a, b):
    return abs(a - b) <= max(PAIR_ABS, PAIR_REL * max(a, b))


def guess_pairs(meas, labels=None):
    """Seams guessed in the base size. Returns list of {name, a: [(piece, i)], b: [(piece, i)], kind}."""
    labels = labels or {}
    lab = lambda nm: labels.get(nm, nm)
    cands = []
    names = list(meas)
    for x, na in enumerate(names):
        for nb in names[x + 1:]:
            for i, ea in enumerate(meas[na]["base"]):
                for j, eb in enumerate(meas[nb]["base"]):
                    if ea["len"] < MIN_EDGE or eb["len"] < MIN_EDGE or ea["curved"] != eb["curved"]:
                        continue
                    if ea["pos"] == eb["pos"] == "dưới":
                        continue      # two hems are not sewn together
                    if _close(ea["len"], eb["len"]):
                        cands.append((abs(ea["len"] - eb["len"]) / max(ea["len"], eb["len"]), na, i, nb, j))
    cands.sort()
    used, pairs = set(), []
    for _, na, i, nb, j in cands:
        if (na, i) in used or (nb, j) in used:
            continue
        used.add((na, i))
        used.add((nb, j))
        pairs.append({"name": "%s %s – %s %s" % (lab(na), meas[na]["base"][i]["id"], lab(nb), meas[nb]["base"][j]["id"]),
                      "a": [(na, i)], "b": [(nb, j)], "kind": "tự ghép"})
    # sleeve cap against the armholes of two body pieces
    for ns in names:
        if not lab(ns).upper().startswith("TAY"):
            continue
        es = meas[ns]["base"]
        curved = [k for k, e in enumerate(es) if e["curved"] and e["len"] >= 100]
        if not curved:
            continue
        cap = max(curved, key=lambda k: es[k]["len"])
        best = None
        bodies = [nm for nm in names if nm != ns and not lab(nm).upper().startswith("TAY")]
        for x, na in enumerate(bodies):
            for nb in bodies[x + 1:]:
                for i, ea in enumerate(meas[na]["base"]):
                    if ea["len"] < 60 or not (ea["curved"] or "trên" in ea["pos"]):
                        continue
                    for j, eb in enumerate(meas[nb]["base"]):
                        if eb["len"] < 60 or not (eb["curved"] or "trên" in eb["pos"]):
                            continue
                        r = es[cap]["len"] / (ea["len"] + eb["len"])
                        if 0.98 <= r <= 1.15 and (best is None or abs(r - 1.04) < best[0]):
                            best = (abs(r - 1.04), na, i, nb, j)
        if best:
            _, na, i, nb, j = best
            pairs.append({"name": "Tay %s %s – vòng nách %s %s + %s %s" % (lab(ns), es[cap]["id"], lab(na), meas[na]["base"][i]["id"],
                                                                           lab(nb), meas[nb]["base"][j]["id"]),
                          "a": [(ns, cap)], "b": [(na, i), (nb, j)], "kind": "tay – nách"})
    return pairs


def pair_lengths(meas, pair, size):
    def tot(side):
        v = 0.0
        for nm, i in side:
            x = meas[nm]["sizes"].get(size, [None])[i] if i < len(meas[nm]["sizes"].get(size, [])) else None
            if x is None:
                return None
            v += x
        return v
    return tot(pair["a"]), tot(pair["b"])
