"""Repair a pattern before grading it (sửa rập trước khi nhảy size). Pure standard library.

A pattern from a customer or another CAD system often carries small faults that do not show on
screen but break grading and make the CAD draw strange shapes in the graded sizes:

- doubled points (two points less than 0.05 mm apart) on the cut line, the sew line or an internal
  line: the CAD sees a zero-length segment, the curve through it turns back on itself;
- hooks: the line goes on and comes back by a fraction of a millimetre (a 0.03 mm zigzag at the top
  of a pleat). Graded, the hook grows into a visible loop, a "small piece" sticking out of the outline;
- tiny loops where the outline crosses itself;
- notches put on the sew line instead of the cut line: they show inside the piece and are cut there;
- a notch twice on the same spot.

repair_piece() removes these without changing the shape (no point moves more than the fault itself,
a removed corner hands its corner type to the point that replaces it), and lists what cannot be
fixed without the pattern maker (a real spike, a big loop, no grain line). Vertex numbers change
when points are removed: remap_map() renumbers the POM map so named points stay on the same corner.
"""
import copy
import math

import geom

DUP_TOL = 0.05        # mm: points closer than this are the same point
HOOK_LEG = 0.6        # mm: a turn-back shorter than this is a drawing fault (a hook), not a shape
HOOK_ANGLE = 12.0     # degrees: the line turns back on itself (angle between the two legs)
SPIKE_ANGLE = 8.0     # degrees: sharper than this with two long legs = a real spike, the pattern maker fixes it
LOOP_SIZE = 2.0       # mm: a self-crossing loop that fits in a box this size is cut off; a bigger one is a shape
ON_LINE = 0.3         # mm: a notch this close to a line is on it
NOTCH_SNAP = 5.0      # mm: a notch this close to the cut line is moved onto it


def _angle(a, b, c):
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    l1, l2 = math.hypot(*v1), math.hypot(*v2)
    if l1 < 1e-9 or l2 < 1e-9:
        return 180.0, l1, l2
    cosv = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
    return math.degrees(math.acos(cosv)), l1, l2


def clean_line(pts, closed=True, turn=()):
    """Remove doubled points and hooks from a line.

    Returns (new points, index map {old: new}, new turn set, log [(kind, old index, point)]).
    A removed point maps to the point it was merged into; a removed turn point hands its turn to it.
    """
    n = len(pts)
    alive = list(range(n))
    into = {}                       # removed old index -> old index it merged into
    turn = set(turn)
    log = []
    minimum = 3 if closed else 2
    changed = True
    while changed and len(alive) > minimum:
        changed = False
        m = len(alive)
        rng = range(m) if closed else range(m - 1)
        for t in rng:                                   # doubled points
            i, j = alive[t], alive[(t + 1) % m]
            if geom.dist(pts[i], pts[j]) <= DUP_TOL:
                # keep a turn point, and the first/last point of an open line
                if (not closed and t + 1 == m - 1) or (j in turn and i not in turn):
                    drop, keep = i, j
                else:
                    drop, keep = j, i
                if not closed and alive.index(drop) == 0:
                    drop, keep = keep, drop
                alive.remove(drop)
                into[drop] = keep
                if drop in turn:
                    turn.discard(drop)
                    turn.add(keep)
                log.append(("dup", drop, pts[drop]))
                changed = True
                break
        if changed:
            continue
        rng = range(m) if closed else range(1, m - 1)
        for t in rng:                                   # hooks
            a, b, c = alive[t - 1], alive[t], alive[(t + 1) % m]
            ang, l1, l2 = _angle(pts[a], pts[b], pts[c])
            if ang < HOOK_ANGLE and min(l1, l2) <= HOOK_LEG:
                near = a if l1 <= l2 else c
                alive.remove(b)
                into[b] = near
                if b in turn:
                    turn.discard(b)
                    turn.add(near)
                log.append(("hook", b, pts[b]))
                changed = True
                break
    pos = {o: k for k, o in enumerate(alive)}

    def final(o):
        seen = 0
        while o not in pos and seen < n:
            o = into[o]
            seen += 1
        return pos.get(o, 0)

    idx = {o: final(o) for o in range(n)}
    return [pts[o] for o in alive], idx, {pos[t] for t in turn if t in pos}, log


def _cut_small_loops(pts, turn):
    """Cut tiny loops where the outline crosses itself.
    Returns (new pts, index map {old: new}, new turn set, log, crossings left)."""
    idx = {k: k for k in range(len(pts))}
    log = []
    for _ in range(30):
        xs = geom.self_intersections(pts, limit=50)
        if not xs:
            return pts, idx, turn, log, []
        done = False
        for i, j, q in xs:
            inner = pts[i + 1:j + 1]                        # the loop i+1..j
            outer = pts[j + 1:] + pts[:i + 1]
            xs_, ys_ = [t[0] for t in inner + [q]], [t[1] for t in inner + [q]]
            if abs(geom.area([q] + inner)) <= abs(geom.area([q] + outer)) and len(inner) < len(pts) - 3 \
                    and max(max(xs_) - min(xs_), max(ys_) - min(ys_)) <= LOOP_SIZE:
                new = pts[:i + 1] + [q] + pts[j + 1:]
                step = {}
                for k in range(len(pts)):
                    step[k] = k if k <= i else (i + 1 if k <= j else k - (j - i) + 1)
                was_turn = any(k in turn for k in range(i + 1, j + 1))
                turn = {step[k] for k in turn}
                if was_turn:
                    turn.add(i + 1)
                idx = {o: step[v] for o, v in idx.items()}
                log.append((q, j - i))
                pts = new
                done = True
                break
        if not done:
            return pts, idx, turn, log, xs
    return pts, idx, turn, log, geom.self_intersections(pts, limit=50)


def _remap_keys(d, kind, line_maps):
    """Re-key {"i:L:V": x} / set of "i:L:V" after the vertices of line L were renumbered."""
    if d is None:
        return None
    is_set = isinstance(d, set)
    out = set() if is_set else {}
    for key in d:
        parts = str(key).split(":")
        if len(parts) == 3 and parts[0] == kind and int(parts[1]) in line_maps:
            L, V = int(parts[1]), int(parts[2])
            nk = "%s:%d:%d" % (kind, L, line_maps[L].get(V, V))
        else:
            nk = key
        if is_set:
            out.add(nk)
        else:
            out.setdefault(nk, d[key])
    return out


def repair_piece(p, move_notches=True):
    """Returns (repaired piece, boundary index map {old vertex: new vertex}, fixes[], fails[])."""
    fixes, fails = [], []
    q = p.transformed(lambda x: x)
    # cut line: doubled points and hooks, then tiny loops
    pts, idx, turn, log = clean_line(list(p.boundary), True, p.turn)
    nd = sum(1 for k in log if k[0] == "dup")
    nh = len(log) - nd
    if nd:
        fixes.append("đường cắt: bỏ %d điểm trùng (cách nhau < %.2f mm)" % (nd, DUP_TOL))
    if nh:
        fixes.append("đường cắt: bỏ %d móc nhỏ (đường đi tới rồi quay lại < %.1f mm) tại %s" % (
            nh, HOOK_LEG, ", ".join("(%.1f, %.1f)" % k[2] for k in log if k[0] == "hook")[:200]))
    pts, idx2, turn, llog, left = _cut_small_loops(pts, turn)
    idx = {o: idx2[v] for o, v in idx.items()}
    for xq, nrem in llog:
        fixes.append("đường cắt tự cắt một vòng nhỏ gần (%.1f, %.1f): cắt bỏ vòng (%d điểm)" % (xq[0], xq[1], nrem))
    if left:
        fails.append("đường cắt tự cắt gần (%.1f, %.1f), vòng quá lớn để tự sửa: sửa trong CAD" % (left[0][2][0], left[0][2][1]))
    q.boundary, q.turn = pts, turn
    q.grade = {}
    for k, r in sorted(p.grade.items()):
        q.grade.setdefault(idx[k], r)
    for k in range(len(pts)):
        ang = geom.angle_at(pts, k)
        if ang < SPIKE_ANGLE and min(geom.dist(pts[k - 1], pts[k]), geom.dist(pts[k], pts[(k + 1) % len(pts)])) > HOOK_LEG:
            fails.append("đường cắt có gai nhọn thật ở điểm %d (%.1f, %.1f), góc %.1f độ: sửa trong CAD" % (k, pts[k][0], pts[k][1], ang))
    # sew lines and internal lines: doubled points and hooks; their turn/curve point types follow
    sew_maps, new_sew, xt = {}, [], set(p.xturn) if p.xturn is not None else None
    removed = 0
    for L, (line, cl) in enumerate(zip(p.sew, p.sew_closed or [True] * len(p.sew))):
        tset = {int(k.split(":")[2]) for k in (xt or ()) if k.startswith("s:%d:" % L)}
        l2, m, _, lg = clean_line(list(line), cl, tset)
        sew_maps[L] = m
        removed += len(line) - len(l2)
        new_sew.append(l2)
    if removed:
        fixes.append("đường may: bỏ %d điểm trùng / móc nhỏ" % removed)
    int_maps, new_int = {}, []
    removed = 0
    for L, line in enumerate(p.internal):
        if len(line) < 3:
            new_int.append(list(line))
            continue
        tset = {int(k.split(":")[2]) for k in (xt or ()) if k.startswith("i:%d:" % L)}
        l2, m, _, lg = clean_line(list(line), False, tset)
        int_maps[L] = m
        removed += len(line) - len(l2)
        new_int.append(l2)
    if removed:
        fixes.append("đường nội bộ: bỏ %d điểm trùng / móc nhỏ" % removed)
    q.sew, q.internal = new_sew, new_int
    q.xturn = _remap_keys(_remap_keys(xt, "s", sew_maps), "i", int_maps) if xt is not None else None
    q.xgrade = _remap_keys(_remap_keys(dict(p.xgrade), "s", sew_maps), "i", int_maps)
    # notches. A notch on the sew line whose foot on the cut line already has a notch is a marker of
    # its own (pleat or stitch point): kept. One without a partner is a cut notch drawn on the wrong
    # line: moved onto the cut line.
    on_cut = [n["pt"] for n in p.notches if geom.project(pts, n["pt"])[2] <= ON_LINE]
    nn, moved, inside, paired = [], [], [], 0
    uniq = []
    for n in p.notches:
        if any(geom.dist(n["pt"], u["pt"]) < ON_LINE for u in uniq):
            fixes.append("bỏ dấu bấm trùng tại (%.1f, %.1f)" % (n["pt"][0], n["pt"][1]))
            continue
        uniq.append(n)
    for n in uniq:
        s, on, d, _ = geom.project(pts, n["pt"])
        if d <= ON_LINE:
            nn.append(dict(n))
            continue
        on_sew = any(geom.project(l, n["pt"], cl)[2] <= ON_LINE
                     for l, cl in zip(p.sew, p.sew_closed or [True] * len(p.sew)) if len(l) > 1)
        if on_sew and any(geom.dist(on, c) <= max(3.0, 0.2 * d) for c in on_cut):
            paired += 1
            nn.append(dict(n))
        elif move_notches and (on_sew or d <= NOTCH_SNAP):
            moved.append(d)
            nn.append(dict(n, pt=on))
        else:
            inside.append(n["pt"])
            nn.append(dict(n))
    if moved:
        fixes.append("dời %d dấu bấm %s ra đường cắt (cách %s mm)" % (
            len(moved), "từ đường may" if max(moved) > NOTCH_SNAP else "lệch", ", ".join(sorted({"%.1f" % d for d in moved}))))
    if inside:
        fails.append("%d dấu bấm nằm giữa chi tiết, không trên đường cắt hay đường may (đầu tiên ở (%.1f, %.1f)): "
                     "xem lại layer trong CAD" % (len(inside), inside[0][0], inside[0][1]))
    uniq = nn
    q.notches = uniq
    q.recompute_notch_params()
    if not p.grain:
        fails.append("không có canh sợi (layer 7): không biết hướng đo và hướng nhảy")
    if len(pts) < 3:
        fails.append("đường cắt còn dưới 3 điểm sau khi làm sạch")
    return q, idx, fixes, fails


def repair_base(ps, base, move_notches=True):
    """Repair the base-size pieces of ps (the sizes graded from it are made again).

    Returns (new PatternSet, idx_maps {(name, base): {old: new}}, rows [{level FIXED|FAIL, piece, size, msg}]).
    """
    out = copy.copy(ps)
    out.pieces = []
    rows, maps = [], {}
    for p in ps.pieces:
        if str(p.size) != str(base):
            out.pieces.append(p)
            continue
        q, idx, fixes, fails = repair_piece(p, move_notches)
        maps[(p.name, p.size)] = idx
        rows += [{"level": "FIXED", "piece": p.name, "size": p.size, "msg": f} for f in fixes]
        rows += [{"level": "FAIL", "piece": p.name, "size": p.size, "msg": f} for f in fails]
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
                notes.append("%s.%s: điểm %d thành điểm %d sau khi sửa rập" % (alias, pn, k, idx[k]))
    return m, notes
