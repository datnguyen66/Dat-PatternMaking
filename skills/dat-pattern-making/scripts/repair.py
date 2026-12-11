"""Clean a pattern before grading or correcting it. Pure standard library.

A pattern from a customer or another CAD system often carries small faults that do not show on
screen but break grading: duplicated points, out-and-back spikes, tiny loops where an outline
crosses itself, notches floating beside the cut line, sew lines with doubled points. Grading such a
piece spreads the fault to every size (outlines that cross in the nest, curves that kink).

repair_set() fixes what can be fixed without changing the shape (each fix is logged with its size),
and lists as FAIL what must be fixed in the CAD system by the pattern maker. Vertex numbers change
when points are removed: remap_map() renumbers the POM map so named points stay on the same corner.
"""
import copy
import math

import geom

DUP_TOL = 0.02        # mm: points closer than this are the same point
SPIKE_ANGLE = 2.0     # degrees: the outline goes out and comes straight back
LOOP_AREA = 25.0      # mm2: a self-crossing loop smaller than this is cut off (0.25 cm2)
NOTCH_SNAP = 5.0      # mm: a notch this close to the cut line is moved onto it


def _clean_indices(pts, turn):
    """Indices to keep: drop duplicates and out-and-back spikes. Returns (keep, log)."""
    n = len(pts)
    keep = list(range(n))
    log = []
    changed = True
    while changed and len(keep) > 3:
        changed = False
        # duplicates (keep the turn point if one of the two is a turn point)
        for t in range(len(keep)):
            i, j = keep[t], keep[(t + 1) % len(keep)]
            if geom.dist(pts[i], pts[j]) <= DUP_TOL:
                drop = j if (i in turn or j not in turn) else i
                keep.remove(drop)
                log.append(("dup", drop, pts[drop]))
                changed = True
                break
        if changed:
            continue
        # spikes: interior angle close to 0
        for t in range(len(keep)):
            a, b, c = keep[t - 1], keep[t], keep[(t + 1) % len(keep)]
            v1 = (pts[a][0] - pts[b][0], pts[a][1] - pts[b][1])
            v2 = (pts[c][0] - pts[b][0], pts[c][1] - pts[b][1])
            l1, l2 = (v1[0] ** 2 + v1[1] ** 2) ** 0.5, (v2[0] ** 2 + v2[1] ** 2) ** 0.5
            if l1 < 1e-9 or l2 < 1e-9:
                continue
            cosv = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
            if math.degrees(math.acos(cosv)) < SPIKE_ANGLE:
                keep.remove(b)
                log.append(("spike", b, pts[b]))
                changed = True
                break
    return keep, log


def _cut_small_loops(pts):
    """Cut tiny loops where the outline crosses itself. Returns (new pts, index map old->new or None, log, big)."""
    log = []
    big = []
    for _ in range(20):
        xs = geom.self_intersections(pts, limit=50)
        if not xs:
            break
        i, j, q = xs[0]
        n = len(pts)
        inner = pts[i + 1:j + 1]            # loop i+1..j
        outer = pts[j + 1:] + pts[:i + 1]   # the other side
        loop, keep_inner = (inner, False) if abs(geom.area([q] + inner)) <= abs(geom.area([q] + outer)) else (outer, True)
        if abs(geom.area([q] + loop)) > LOOP_AREA:
            big = xs
            break
        if not keep_inner:
            new = pts[:i + 1] + [q] + pts[j + 1:]
        else:
            new = [q] + pts[i + 1:j + 1]
        log.append(("loop", i, q, len(pts) - len(new)))
        pts = new
    return pts, log, big


def repair_piece(p):
    """Returns (repaired piece, index map {old vertex: new vertex}, fixes[], fails[])."""
    fixes, fails = [], []
    q = p.transformed(lambda x: x)
    pts = list(p.boundary)
    keep, log = _clean_indices(pts, p.turn)
    for kind, k, pt in log:
        fixes.append("%s point %d at (%.1f, %.1f) removed" % ("duplicate" if kind == "dup" else "spike (out-and-back)", k, pt[0], pt[1]))
    idx = {}
    pos = {old: new for new, old in enumerate(keep)}
    for old in range(len(pts)):
        if old in pos:
            idx[old] = pos[old]
        else:  # removed: maps to the nearest kept point
            idx[old] = min(range(len(keep)), key=lambda t: geom.dist(pts[keep[t]], pts[old]))
    newpts = [pts[k] for k in keep]
    turn = {idx[k] for k in p.turn}
    gr = {}
    for k, r in p.grade.items():
        gr.setdefault(idx[k], r)
    # small self-crossing loops
    cut, llog, big = _cut_small_loops(newpts)
    if llog:
        # rebuild the index map by position (loops only remove points)
        m2 = {}
        for t, x in enumerate(newpts):
            m2[t] = min(range(len(cut)), key=lambda u: geom.dist(cut[u], x))
        idx = {o: m2[n] for o, n in idx.items()}
        turn = {m2[t] for t in turn}
        gr = {m2[t]: r for t, r in gr.items()}
        for _, i, xq, nrem in llog:
            fixes.append("small loop where the outline crosses itself near (%.1f, %.1f) cut off (%d point(s))" % (xq[0], xq[1], nrem))
        newpts = cut
    if big:
        fails.append("outline crosses itself near (%.1f, %.1f): the loop is too big to cut automatically, fix it in the CAD system"
                     % (big[0][2][0], big[0][2][1]))
    q.boundary = newpts
    q.turn = turn
    q.grade = gr
    # sew lines: same cleaning (open lines only lose duplicates)
    new_sew = []
    for line, cl in zip(p.sew, p.sew_closed or [True] * len(p.sew)):
        l2 = geom.dedupe(line, DUP_TOL, closed=cl)
        if cl and len(l2) > 3:
            k2, lg = _clean_indices(l2, set())
            l2 = [l2[k] for k in k2]
        if len(l2) != len(line):
            fixes.append("sew line: %d doubled/spike point(s) removed" % (len(line) - len(l2)))
        new_sew.append(l2)
    q.sew = new_sew
    # notches beside the cut line
    nn = []
    for n in p.notches:
        s, on, d, _ = geom.project(newpts, n["pt"])
        if 0.3 < d <= NOTCH_SNAP:
            fixes.append("notch at (%.1f, %.1f) was %.2f mm off the cut line: moved onto it" % (n["pt"][0], n["pt"][1], d))
            nn.append(dict(n, pt=on))
        else:
            if d > NOTCH_SNAP:
                fails.append("notch at (%.1f, %.1f) is %.1f mm off the cut line: wrong layer or wrong piece?" % (n["pt"][0], n["pt"][1], d))
            nn.append(dict(n))
    # notches on the same spot twice
    uniq = []
    for n in nn:
        if any(geom.dist(n["pt"], u["pt"]) < 0.3 for u in uniq):
            fixes.append("notch doubled at (%.1f, %.1f): one removed" % (n["pt"][0], n["pt"][1]))
            continue
        uniq.append(n)
    q.notches = uniq
    q.recompute_notch_params()
    if not p.grain:
        fails.append("no grain line: the measuring axes and the grading directions are unknown")
    if len(newpts) < 3:
        fails.append("outline has fewer than 3 points after cleaning")
    return q, idx, fixes, fails


def repair_set(ps):
    """Repair every piece of every size. In a graded nest a point is removed only if it is degenerate
    in every size, so that sizes keep the same number of points (point-to-point grading).

    Returns (new PatternSet, idx_maps {(name, size): {old: new}}, log rows [{level, piece, size, msg}]).
    """
    out = copy.copy(ps)
    out.pieces = []
    rows = []
    maps = {}
    for name in ps.piece_names():
        group = ps.by_name(name)
        counts = {len(p.boundary) for p in group}
        if len(group) > 1 and len(counts) == 1:
            # graded nest: common decision per vertex index
            n = counts.pop()
            bad = None
            for p in group:
                keep, _ = _clean_indices(p.boundary, p.turn)
                drop = set(range(n)) - set(keep)
                bad = drop if bad is None else bad & drop
            only_some = set()
            for p in group:
                keep, _ = _clean_indices(p.boundary, p.turn)
                only_some |= (set(range(n)) - set(keep)) - bad
            if only_some:
                rows.append({"level": "WARN", "piece": name, "size": "",
                             "msg": "points %s are degenerate in some sizes only: left in place (check the grading of these points)"
                                    % ", ".join(map(str, sorted(only_some)[:15]))})
            keep = [k for k in range(n) if k not in bad]
            pos = {o: t for t, o in enumerate(keep)}
            for p in group:
                fixes, fails = [], []
                q = p.transformed(lambda x: x)
                idx = {o: pos[o] if o in pos else min(range(len(keep)), key=lambda t: geom.dist(p.boundary[keep[t]], p.boundary[o]))
                       for o in range(n)}
                q.boundary = [p.boundary[k] for k in keep]
                q.turn = {idx[k] for k in p.turn}
                q.grade = {}
                for k, r in p.grade.items():
                    q.grade.setdefault(idx[k], r)
                if bad:
                    fixes.append("%d duplicate/spike point(s) removed (same in every size): %s" % (len(bad), ", ".join(map(str, sorted(bad)[:15]))))
                # notches and sew lines as for a single piece
                q2, _, f2, fl2 = repair_piece(q)
                q2.boundary, q2.turn, q2.grade = q.boundary, q.turn, q.grade  # keep the common point list
                q2.recompute_notch_params()
                fixes += [f for f in f2 if not f.startswith(("duplicate", "spike", "small loop"))]
                fails += [f for f in fl2 if not f.startswith("outline crosses")]
                xs = geom.self_intersections(q.boundary)
                if xs:
                    fails.append("outline crosses itself near (%.1f, %.1f): fix it in the CAD system" % xs[0][2])
                for f in fixes:
                    rows.append({"level": "FIXED", "piece": name, "size": p.size, "msg": f})
                for f in sorted(set(fails)):
                    rows.append({"level": "FAIL", "piece": name, "size": p.size, "msg": f})
                maps[(name, p.size)] = idx
                out.pieces.append(q2)
        else:
            if len(group) > 1:
                rows.append({"level": "WARN", "piece": name, "size": "",
                             "msg": "sizes have different point counts %s: each size cleaned on its own" % sorted(counts)})
            for p in group:
                q, idx, fixes, fails = repair_piece(p)
                for f in fixes:
                    rows.append({"level": "FIXED", "piece": name, "size": p.size, "msg": f})
                for f in fails:
                    rows.append({"level": "FAIL", "piece": name, "size": p.size, "msg": f})
                maps[(name, p.size)] = idx
                out.pieces.append(q)
    return out, maps, rows


def remap_map(pmap, maps, ps, base):
    """Renumber 'vertex' point definitions of a POM map after repair (base size numbering)."""
    if not pmap:
        return pmap, []
    m = copy.deepcopy(pmap)
    notes = []
    aliases = m.get("aliases", {})
    names = {n.upper(): n for n in ps.piece_names()}
    for alias, defs in m.get("points", {}).items():
        real = names.get(str(aliases.get(alias, alias)).upper())
        if real is None:
            continue
        idx = maps.get((real, base)) or next((v for (n, s), v in maps.items() if n == real), None)
        if not idx:
            continue
        for pn, d in defs.items():
            k = d if isinstance(d, int) else (d.get("vertex") if isinstance(d, dict) else None)
            if isinstance(k, int) and k in idx and idx[k] != k:
                if isinstance(d, int):
                    defs[pn] = idx[k]
                else:
                    d["vertex"] = idx[k]
                notes.append("%s.%s: vertex %d is now %d after cleaning" % (alias, pn, k, idx[k]))
    return m, notes
