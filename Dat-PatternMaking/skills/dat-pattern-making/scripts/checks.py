"""Production integrity checks on pattern pieces. Pure standard library.

Each issue: {"level": FAIL|WARN|INFO, "piece", "size", "msg"}.
FAIL = must be fixed before production; WARN = check with the pattern maker; INFO = for the record.
"""
import math
import re

import geom


def piece_issues(p, opts=None):
    opts = opts or {}
    detail = opts.get("detail", True)
    out = []
    add = lambda lvl, msg: out.append({"level": lvl, "piece": p.name, "size": p.size, "msg": msg})
    b = p.boundary
    if len(b) < 3:
        add("FAIL", "outline has fewer than 3 points")
        return out
    # identification
    if not p.name or re.fullmatch(r"PIECE\d+", p.name):
        add("WARN", "no piece name ('Piece Name:' text)")
    if not p.size or p.size == "BASE":
        add("WARN", "no size text ('Size:')")
    if not str(p.qty).strip():
        add("WARN", "no quantity ('Quantity:'): cutting needs it")
    if not p.material:
        add("INFO", "no material / fabric code")
    # geometry
    xs = geom.self_intersections(b)
    if xs:
        add("FAIL", "outline crosses itself %d time(s), first near (%.1f, %.1f) mm" % (len(xs), xs[0][2][0], xs[0][2][1]))
    short = [i for i in range(len(b)) if geom.dist(b[i], b[(i + 1) % len(b)]) < 0.05]
    if short:
        add("WARN", "%d near-duplicate points (< 0.05 mm apart): clean before cutting" % len(short))
    spikes = [i for i in range(len(b)) if geom.angle_at(b, i) < 8 and geom.dist(b[i - 1], b[i]) > 0.5]
    if spikes:
        add("WARN", "sharp spike at point(s) %s (angle < 8 degrees)" % ", ".join(map(str, spikes[:10])))
    if p.area() < 100:
        add("WARN", "very small piece (%.0f mm2): check the unit" % p.area())
    # grain
    if not p.grain:
        add("FAIL", "no grain line (layer 7)")
    else:
        L = geom.dist(*p.grain)
        if L < 30:
            add("WARN", "grain line is short (%.0f mm)" % L)
        mid = geom.lerp(p.grain[0], p.grain[1], 0.5)
        if not geom.contains(b, mid):
            add("WARN", "grain line centre lies outside the piece")
        ang = math.degrees(math.atan2(p.grain[1][1] - p.grain[0][1], p.grain[1][0] - p.grain[0][0])) % 180
        off = min(ang % 45, 45 - ang % 45)
        if off > 0.5 and off < 44.5 and not opts.get("free_grain"):
            add("INFO", "grain line at %.2f degrees to the file axes (not 0/45/90): fine if intended" % ang)
    # notches
    for n in p.notches:
        if n.get("off", 0) > 0.5:
            add("WARN", "notch at (%.1f, %.1f) is %.2f mm off the cut line" % (n["pt"][0], n["pt"][1], n["off"]))
    per = p.perimeter()
    if not p.notches and per > 400:
        add("INFO", "no notches on this piece")
    # sew lines vs cut line
    for k, (line, cl) in enumerate(zip(p.sew, p.sew_closed or [True] * len(p.sew))):
        outside = [q for q in line if not geom.contains(b, q) and geom.project(b, q)[2] > 0.2]
        if outside:
            add("FAIL", "sew line %d has %d point(s) outside the cut line" % (k + 1, len(outside)))
        if cl and len(line) >= 3:
            sa = seam_allowance_profile(p, line) if detail else None
            if sa:
                vals = sorted(sa.values())
                add("INFO", "seam allowance from sew line: min %.1f, max %.1f mm (%s)" % (
                    vals[0], vals[-1], ", ".join("%.1f" % v for v in sorted(set(round(v * 2) / 2 for v in vals)))))
                if vals[0] < 2.0:
                    add("WARN", "seam allowance below 2 mm somewhere (%.1f mm)" % vals[0])
    # drills
    for d in p.drills:
        if not geom.contains(b, d):
            add("WARN", "drill hole at (%.1f, %.1f) outside the piece" % d)
    # mirror / fold
    if p.mirror:
        a, c = p.mirror
        if geom.project(b, a)[2] > 0.5 or geom.project(b, c)[2] > 0.5:
            add("WARN", "mirror (fold) line ends are not on the outline")
        if not p.qty or "fold" not in " ".join(p.texts).lower():
            add("INFO", "piece has a mirror line: make sure the marker unfolds it (or the text says 'cut on fold')")
    return out


def seam_allowance_profile(p, sew):
    """Distance from each cut-line vertex to the sew line, grouped by edge between turn points."""
    b = p.boundary
    turns = sorted(p.turn) or [0]
    out = {}
    for t0, t1 in zip(turns, turns[1:] + [turns[0] + len(b)]):
        ds = []
        for k in range(t0, t1 + 1):
            q = b[k % len(b)]
            ds.append(geom.project(sew, q)[2])
        if len(ds) > 2:
            inner = ds[1:-1]  # corners are not representative
            out["%d-%d" % (t0, t1 % len(b))] = sorted(inner)[len(inner) // 2]
        elif ds:
            out["%d-%d" % (t0, t1 % len(b))] = min(ds)
    return out


def set_issues(ps):
    """Cross-piece and cross-size checks."""
    out = []
    names = ps.piece_names()
    for nm in names:
        sizes = [p.size for p in ps.by_name(nm)]
        missing = [s for s in ps.sizes if s not in sizes]
        if missing and len(ps.sizes) > 1:
            out.append({"level": "FAIL", "piece": nm, "size": ",".join(missing), "msg": "piece missing in size(s) %s" % ", ".join(missing)})
        pcs = ps.by_name(nm)
        counts = {p.size: len(p.notches) for p in pcs}
        if len(set(counts.values())) > 1:
            out.append({"level": "FAIL", "piece": nm, "size": "", "msg": "notch count differs between sizes: %s" % counts})
        q = {p.size: str(p.qty) for p in pcs}
        if len(set(q.values())) > 1:
            out.append({"level": "WARN", "piece": nm, "size": "", "msg": "quantity differs between sizes: %s" % q})
        g = {p.size: bool(p.grain) for p in pcs}
        if len(set(g.values())) > 1:
            out.append({"level": "WARN", "piece": nm, "size": "", "msg": "grain line missing in some sizes"})
        areas = [(p.size, p.area()) for p in sorted(pcs, key=lambda p: ps.sizes.index(p.size) if p.size in ps.sizes else 0)]
        for (a, x), (b2, y) in zip(areas[:-1], areas[1:]):
            if y < x - 1.0:
                out.append({"level": "WARN", "piece": nm, "size": b2, "msg": "area smaller than size %s: size order or grading reversed?" % a})
    for w in ps.warnings:
        out.append({"level": "WARN", "piece": "-", "size": "", "msg": w})
    return out


def run(ps, opts=None):
    out = []
    ref = ps.sample_size if ps.sample_size in ps.sizes else (ps.sizes[0] if ps.sizes else None)
    for p in ps.pieces:
        o = dict(opts or {})
        o["detail"] = (p.size == ref) or not ref
        out += piece_issues(p, o)
    out += set_issues(ps)
    return out
