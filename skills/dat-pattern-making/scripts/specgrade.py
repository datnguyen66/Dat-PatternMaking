"""Grade a pattern from the customer's spec sheet, keeping the shape of the base size.

No grade rule file is needed: the spec says how much each measurement (POM) grows from size to
size, the POM map says where each POM is measured on the pattern. For every size the engine finds
how far each corner (turn point) of each piece must move so that

  * every POM changes by exactly the spec increment (base size measured value + spec increment),
  * every seam that is sewn together (map "seams") still walks, with the same ease as the base,
  * the shape stays the shape of the base size:
      - curves between two corners are carried by a similarity transform of their chord (the
        curve is rotated and scaled as one piece, never bent point by point),
      - the angle at every corner stays the base angle,
      - the corners of a piece move together as smoothly as possible (close to an affine change),
      - points on a fold line slide along the fold only,
      - each size continues the step of the previous size (regular increments).

Sizes are graded outward from the base (M -> L -> XL, M -> S -> XS), each from the previous one.
The base size itself is never changed. Pure standard library.
"""
import json
import math
import re

import checks
import geom
import measure
import repair
from grade import idw, nest_checks, interpolate_deltas, interp_open, delta_at_s, expand_rul, SAME_MM
from model import PatternSet, to_mm, norm_unit

EPS = 1e-9


# ---------------------------------------------------------------- deformation the CAD way
def deform_outline(pts, anchors, moves):
    """Move the anchor vertices by moves {k: (dx, dy)}; every vertex between two anchors moves in
    proportion to its arc length between them, exactly as a CAD system grades the points of a
    curve that carry no rule. So the written pattern needs a rule ONLY at the anchors (corners and
    the points the map names): no rule on curve points, nothing for the CAD to guess.
    Returns (new points, deltas)."""
    A = sorted(set(k for k in anchors if 0 <= k < len(pts)))
    if not A:
        return list(pts), [(0.0, 0.0)] * len(pts)
    dl = interpolate_deltas(pts, {k: moves.get(k, (0.0, 0.0)) for k in A})
    return [(q[0] + d[0], q[1] + d[1]) for q, d in zip(pts, dl)], dl


def deform_piece(bp, frame, anchors, moves, size, full=True):
    """Copy of base piece bp for `size`, anchors moved by `moves` (mm, measuring frame).
    full=False (while solving): internal lines, cutouts and drill holes are left as in the base, as no
    measurement uses them; the slow part on pieces with many pleat lines."""
    fpts = bp.framed_boundary(frame)
    newf, dl = deform_outline(fpts, anchors, moves)
    tof = lambda q: bp.from_frame(q, frame)
    frm = lambda q: bp.to_frame(q, frame)
    p = bp.transformed(lambda q: q)
    p.size = size
    p.grade = {}
    p.boundary = [tof(q) for q in newf]
    # notches stay on the line, in proportion (what the CAD does with a notch without a rule)
    p.notches = []
    for n in bp.notches:
        fq = frm(n["pt"])
        p.notches.append(dict(n, pt=tof(geom.add(fq, delta_at_s(fpts, dl, geom.project(fpts, fq)[0])))))
    order = list(p.notches)
    move_free = lambda q: tof(geom.add(frm(q), idw(fpts, dl, frm(q))))
    new_sew = []
    for line, cl in zip(bp.sew, bp.sew_closed or [True] * len(bp.sew)):
        fl = [frm(q) for q in line]
        if cl and len(fl) >= 3 and anchors:
            sm = {}
            for k in sorted(set(anchors)):
                q = geom.corresponding_point(fpts, fl, k)
                j = min(range(len(fl)), key=lambda i: geom.dist(fl[i], q))
                sm.setdefault(j, dl[k])
            nl, _ = deform_outline(fl, list(sm), sm)
            new_sew.append([tof(q) for q in nl])
        else:
            new_sew.append([move_free(q) for q in line])
    p.sew = new_sew
    if full:
        p.internal = [_move_line(l, move_free) for l in bp.internal]
        p.cutouts = [[move_free(q) for q in l] for l in bp.cutouts]
        p.drills = [move_free(q) for q in bp.drills]
    if bp.grain:
        mid = geom.lerp(bp.grain[0], bp.grain[1], 0.5)
        d = geom.sub(move_free(mid), mid)
        p.grain = (geom.add(bp.grain[0], d), geom.add(bp.grain[1], d))
    if bp.mirror:
        p.mirror = (move_free(bp.mirror[0]), move_free(bp.mirror[1]))
    p.recompute_notch_params()
    # notch j of every size is notch j of the base (re-sorting by place would swap two notches
    # that stand at the same place, a cut-line and a sew-line notch, and pair the wrong ones)
    p.notches.sort(key=lambda n: next(i for i, m in enumerate(order) if m is n))
    return p, newf, None


def line_keys(line):
    """Vertices of an open internal line that carry its shape: both ends and its sharp corners."""
    n = len(line)
    if n <= 2:
        return list(range(n))
    return [0] + [k for k in range(1, n - 1) if geom.angle_at(line, k) < 165] + [n - 1]


def _move_line(line, move):
    """An internal line: its ends and corners follow the outline, the points between them move in
    proportion along the line (as the CAD does), so the line keeps its shape and needs a rule only
    at its ends and corners."""
    if len(line) <= 2:
        return [move(q) for q in line]
    keys = line_keys(line)
    own = {k: geom.sub(move(line[k]), line[k]) for k in keys}
    return [geom.add(q, d) for q, d in zip(line, interp_open(line, own))]


# ---------------------------------------------------------------- what to grade
def frame_of(p, pmap):
    return pmap.get("frame", "grain") if p.grain else "dxf"


def anchors_of(bp, pmap, R, alias_of):
    """Vertices that drive the piece: its turn points (corners) and the vertices the map names.
    A piece without turn points in the file gets corners detected by angle (< 165 degrees)."""
    fpts = bp.framed_boundary(frame_of(bp, pmap))
    turns = set(bp.turn)
    notes = []
    if len(turns) < 2:
        turns = {k for k in range(len(fpts)) if geom.angle_at(fpts, k) < 165}
        notes.append("%s: no turn points in the file, %d corners detected by angle" % (bp.name, len(turns)))
    named = set()
    for alias in alias_of.get(bp.name, []):
        for pname, d in (pmap.get("points", {}).get(alias) or {}).items():
            if isinstance(d, dict) and "vertex" in d:
                try:
                    named.add(int(R.point(alias, pname, R.base)["vertex"]))
                except (measure.MapError, ValueError, KeyError):
                    pass
            elif isinstance(d, int):
                named.add(int(d))
    named = {k for k in named if 0 <= k < len(fpts)}
    # map "control": "named" (or {"FRONT": "named"}): only the named points drive the piece; the other
    # corners (pleat tips, small steps) move in proportion between them. Far fewer variables: fast on
    # pieces with many small corners, and the pleats keep their shape.
    ctl = pmap.get("control")
    if isinstance(ctl, dict):
        ctl = next((ctl[a] for a in alias_of.get(bp.name, []) + [bp.name] if a in ctl), ctl.get("default"))
    if ctl == "named" and len(named) >= 2:
        notes.append("%s: graded by its %d named points only (map control: named)" % (bp.name, len(named)))
        return sorted(named), notes
    return sorted(turns | named), notes


def fold_dirs(bp, frame, anchors):
    """{vertex: unit direction} for anchors lying on the fold (mirror) line: they slide along it."""
    if not bp.mirror:
        return {}
    a, b = bp.to_frame(bp.mirror[0], frame), bp.to_frame(bp.mirror[1], frame)
    L = geom.dist(a, b)
    if L < 1:
        return {}
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    fpts = bp.framed_boundary(frame)
    out = {}
    for k in anchors:
        q = fpts[k]
        perp = abs((q[0] - a[0]) * u[1] - (q[1] - a[1]) * u[0])
        if perp < 0.5:
            out[k] = u
    return out


def zero_anchor(bp, pmap, R, alias_of, anchors, fold):
    """The corner that stays put in every size (the nest is built around it): map "zero":
    {"FRONT": "CF_HEM"}, else the lowest point of the fold line, else none (the piece grows
    evenly around its centre)."""
    z = pmap.get("zero", {}) or {}
    for alias in alias_of.get(bp.name, []) + [bp.name]:
        if alias in z:
            try:
                k = R.point(alias, z[alias], R.base).get("vertex")
                if k is not None:
                    return int(k)
            except measure.MapError:
                pass
    if fold:
        fpts = bp.framed_boundary(frame_of(bp, pmap))
        return min(fold, key=lambda k: (fpts[k][1], fpts[k][0]))
    return None


def target_pieces(pmap, kind, code, R, piece_names):
    """Pieces a target is measured on (None = cannot tell: then it couples every piece)."""
    d = pmap.get("poms", {}).get(code) if kind == "pom" else {s.get("name", "seam"): s for s in pmap.get("seams", [])}.get(code)
    if not d:
        return None
    words = set(re.findall(r"[^\s\"'.,:;()\[\]{}+*/=<>|]+", json.dumps(d, ensure_ascii=False)))
    poms = {str(c).upper() for c in pmap.get("poms", {})}
    if kind == "pom" and any(w.upper() in poms - {str(code).upper()} for w in words):
        return None   # built from other POMs
    known = set(pmap.get("points", {})) | set(pmap.get("aliases", {})) | set(piece_names)
    out = set()
    for w in words:
        if w in known:
            try:
                out.add(R.piece_name(w))
            except measure.MapError:
                pass
    return out or None


def targets(pmap, spec, R, sizes, base):
    """[(kind, code, {size: target mm}, weight mm, tolerance mm)]: base measured value + spec increment."""
    unit = norm_unit(pmap.get("unit", "cm"))
    spec_unit = norm_unit(spec["unit"])
    ptol = to_mm(float(pmap.get("pattern_tolerance", 0.3 if unit == "cm" else (0.125 if unit == "in" else 3))), unit)
    sp = {p["code"].upper(): p for p in spec["poms"]}
    out = []
    for code, d in pmap.get("poms", {}).items():
        if d.get("grade") is False or d.get("fit") is False:
            continue
        p = sp.get(str(d.get("spec", code)).upper())
        if not p or p["values"].get(base) is None:
            continue
        try:
            b = R.pom_value(code, base)[0]
        except (measure.MapError, KeyError, ValueError, ZeroDivisionError, IndexError):
            continue
        e0 = measure.expected_mm(p["values"][base], spec_unit, d, pmap)
        tg = {s: b + measure.expected_mm(p["values"][s], spec_unit, d, pmap) - e0 for s in sizes if p["values"].get(s) is not None}
        w = to_mm(float(d["ptol"]), unit) if d.get("ptol") is not None else ptol
        out.append(("pom", code, tg, max(0.25 * w, 0.3), w))
    seams = pmap.get("seams", [])
    for sd in seams:
        if sd.get("grade") is False or sd.get("fit") is False:
            continue
        name = sd.get("name", "seam")
        tol = to_mm(float(sd.get("tol", pmap.get("seam_tolerance", 0.1 if unit == "cm" else (0.0625 if unit == "in" else 1)))), unit)
        try:
            b = measure.side_len(R, sd["a"], base)[0] - measure.side_len(R, sd["b"], base)[0]
        except (measure.MapError, KeyError, ValueError):
            continue

        def ease(s, sd=sd):
            ev = sd.get("ease", 0)
            if isinstance(ev, dict):
                ev = ev.get(s, ev.get("default", 0))
            return to_mm(float(ev), unit)
        tg = {s: b + ease(s) - ease(base) for s in sizes}
        out.append(("seam", name, tg, max(0.25 * tol, 0.3), tol))
    return out


def measure_targets(R, pmap, tg, size, only=None):
    seams = {sd.get("name", "seam"): sd for sd in pmap.get("seams", [])}
    vals = []
    for i, (kind, code, *_) in enumerate(tg):
        if only is not None and i not in only:
            vals.append(None)
            continue
        try:
            if kind == "pom":
                vals.append(R.pom_value(code, size)[0])
            else:
                sd = seams[code]
                vals.append(measure.side_len(R, sd["a"], size)[0] - measure.side_len(R, sd["b"], size)[0])
        except (measure.MapError, KeyError, ValueError, ZeroDivisionError, IndexError):
            vals.append(None)
    return vals


def solve_linear(A, b):
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-14:
            continue
        M[c], M[piv] = M[piv], M[c]
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            if f:
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        if abs(M[i][i]) < 1e-14:
            continue
        x[i] = (M[i][n] - sum(M[i][k] * x[k] for k in range(i + 1, n))) / M[i][i]
    return x


# ---------------------------------------------------------------- pre-grade check
def precheck(ps, pmap, spec, base):
    """Everything that makes a grading go wrong, checked on the base size BEFORE grading.
    Rows {level FAIL|WARN|INFO, piece, size, msg}. FAIL stops the grading (unless forced)."""
    rows = []
    add = lambda lvl, pc, msg: rows.append({"level": lvl, "piece": pc, "size": base, "msg": msg})
    if base not in spec["sizes"]:
        add("FAIL", "SPEC", "base size %s is not a column of the spec (%s): give --base" % (base, ", ".join(spec["sizes"])))
        return rows
    for i in spec.get("issues", []):
        if i["level"] in ("FAIL", "WARN"):
            add(i["level"], "SPEC " + i["code"], i["msg"])
    bps = base_set(ps, base)
    R = measure.Resolver(bps, dict(pmap, base_size=base))
    # integrity of every base piece
    for p in bps.pieces:
        for i in checks.piece_issues(p, {"detail": False}):
            if i["level"] == "FAIL" or "spike" in i["msg"] or "duplicate" in i["msg"]:
                lvl = "FAIL" if ("crosses itself" in i["msg"] or "spike" in i["msg"]) else i["level"]
                if "no grain line" in i["msg"]:
                    lvl, i["msg"] = "WARN", "no grain line: graded along the DXF axes"
                add(lvl, p.name, i["msg"])
        _, _, fixes, fails = repair.repair_piece(p)
        for f in fixes:
            if "móc" in f or "vòng" in f or f.startswith("dời"):
                add("FAIL", p.name, "%s: chưa sửa (khi nhảy, lỗi này to ra ở mọi size). `grade` tự sửa khi rập không có "
                    "RUL của khách và không có --no-fix; có RUL thì sửa trong CAD" % f)
        for f in fails:
            add("FAIL", p.name, f)
        if len(p.turn) < 2:
            add("WARN", p.name, "the file marks no corner (turn) points: corners are taken where the outline turns more than 15 degrees")
    # map against the base size
    sp = {p["code"].upper() for p in spec["poms"]}
    mapped = set()
    for code, d in pmap.get("poms", {}).items():
        sc = str(d.get("spec", code)).upper()
        mapped.add(sc)
        if sc not in sp:
            add("WARN", "MAP " + code, "POM not in the spec: measured, not graded")
            continue
        try:
            R.pom_value(code, base)
        except (measure.MapError, KeyError, ValueError, ZeroDivisionError, IndexError) as e:
            add("FAIL", "MAP " + code, "cannot be measured on the base size: %s" % e)
    unm = [p["code"] for p in spec["poms"] if p["code"].upper() not in mapped]
    if unm:
        add("INFO", "SPEC", "POM not measured on the pattern (not in the map, so they do not drive the grading): %s" % ", ".join(unm))
    # base size against the spec
    res = measure.run(bps, pmap, spec, [base])
    for r in res["rows"]:
        if r.get("status") in ("WARN", "FAIL"):
            add("WARN", "POM " + r["code"], "base size %s is %+.1f mm from the spec: it is NOT changed; every size gets the "
                "exact spec increment from it, so the same difference stays in every size" % (base, r["diff_mm"]))
    for r in res["seams"]:
        if r.get("status") == "FAIL":
            add("WARN", "SEAM " + r["name"], "seams of the base size differ by %+.1f mm: the same difference stays in every size" % r["diff_mm"])
        elif r.get("status") == "ERR":
            add("FAIL", "SEAM " + r["name"], r.get("error", ""))
    # pieces nothing grades
    tg = targets(pmap, spec, R, spec["sizes"], base)
    driven = set()
    for kind, code, *_ in tg:
        dp = target_pieces(pmap, kind, code, R, bps.piece_names())
        driven |= dp if dp else set(bps.piece_names())
    for nm in bps.piece_names():
        if nm not in driven:
            add("WARN", nm, "no POM and no seam of the map is measured on this piece: it keeps the base shape in every size. "
                "Add the POM or a seam that joins it to a graded piece")
    if not pmap.get("seams"):
        add("WARN", "MAP", "no seams in the map: pieces sewn together are graded on their own POM only, their seams may not walk")
    return rows


def rul_check(ps, pmap, spec, base, sizes):
    """Base size + customer's RUL: what the grading will keep and what it will correct, per size."""
    rows = []
    add = lambda lvl, pc, msg, sz="": rows.append({"level": lvl, "piece": pc, "size": sz, "msg": msg})
    add("INFO", "RUL", "bảng nhảy của khách `%s`, size %s, size gốc %s: giữ đúng bước nhảy của RUL; size nào lệch thông số "
        "quá dung sai rập mới chỉnh, chỉnh ít nhất có thể" % (ps.meta.get("rul", ""), ", ".join(ps.sizes), base))
    for w in getattr(ps, "warnings", []):
        if "rule" in w or "grade point" in w:
            add("WARN", "RUL", w)
    miss = [s for s in sizes if s not in ps.sizes]
    if miss:
        add("WARN", "RUL", "size %s có trong bảng thông số nhưng không có trong RUL: nối tiếp bước nhảy của RUL rồi chỉnh theo "
            "thông số; file RUL xuất ra có thêm các size này" % ", ".join(miss))
    extra = [s for s in ps.sizes if s not in spec["sizes"]]
    if extra:
        add("INFO", "RUL", "size %s có trong RUL nhưng không có trong bảng thông số: giữ nguyên như RUL" % ", ".join(extra))
    for p in ps.pieces:
        if str(p.size) == str(base) and not p.grade:
            add("WARN", p.name, "chi tiết không có quy tắc nhảy trong file của khách: nhảy theo thông số, thêm quy tắc ở điểm góc")
    pm = dict(pmap, base_size=base)
    tg = targets(pm, spec, measure.Resolver(base_set(ps, base), pm), sizes, base)
    R = measure.Resolver(ps, pm)
    unit = norm_unit(pmap.get("unit", "cm"))
    for s in ps.sizes:
        if s == base or s not in sizes:
            continue
        vals = measure_targets(R, pm, tg, s)
        off = [(code, v - t[s]) for (kind, code, t, w, tl), v in zip(tg, vals) if s in t and v is not None and abs(v - t[s]) > tl]
        if off:
            add("INFO", "RUL size " + s, "RUL của khách lệch bước nhảy thông số: %s: size này sẽ được chỉnh" % ", ".join(
                "%s %+.2f %s" % (c, d / to_mm(1, unit), unit) for c, d in off), s)
        else:
            add("INFO", "RUL size " + s, "đạt thông số: giữ nguyên như RUL của khách", s)
    return rows


def base_set(ps, base):
    out = PatternSet()
    out.style, out.sample_size, out.sizes = ps.style, base, [base]
    out.encoding = getattr(ps, "encoding", None)
    src = [p for p in ps.pieces if str(p.size) == str(base)]
    if not src and len(ps.sizes) <= 1:
        src = list(ps.pieces)
    if not src:
        raise ValueError("no piece in base size %s (sizes in the file: %s)" % (base, ", ".join(ps.sizes)))
    for p in src:
        q = p.transformed(lambda t: t)
        q.size = base
        out.pieces.append(q)
    return out


# ---------------------------------------------------------------- grading
W_ANGLE = 1.5      # 1.5 degrees of corner angle change cost as much as a quarter of a POM tolerance
W_AFFINE = 2.0     # mm of non-affine corner movement per cost unit
W_STEP = 2.0       # mm away from the previous size's step
W_ZERO = 300.0     # mm: keeps the piece where it is (removes the free translation)
W_HOLD = 0.05      # mm: the zero point of a piece
W_ANGLE_RUL = 5.0  # degrees: RUL mode, the steps of the customer's grading keep the shape
W_REG = 2.0        # mm: tie-break of RUL corrections, toward regular steps of the customer's grading
W_DIR = 0.5        # degrees: every edge (chord between two corners) keeps its direction, so the sizes nest
                   # parallel like a CAD grade (no piece turning around a corner, no fan)
W_DIR_RUL = 3.0    # degrees: RUL mode, against the customer's own size (loose: a wrong rule of the customer turns edges too)
DIR_LEN = 30.0     # mm
NEST_WARN, NEST_FAIL = 2.0, 5.0   # degrees an edge may turn against the base before it shows in the nest: shorter edges count less (their direction is less visible)
W_KEEP = 4.0       # mm: a change of the customer's rule (RUL mode) costs as much as a quarter of a POM tolerance


def merge_sizes(spec_sizes, grade_sizes, rul_sizes):
    """Sizes of the output: the spec sizes to grade and every size of the customer's RUL, in order."""
    out = [s for s in spec_sizes if s in grade_sizes or s in rul_sizes]
    out += [s for s in grade_sizes if s not in out]
    for i, r in enumerate(rul_sizes):
        if r in out:
            continue
        prev = next((rul_sizes[j] for j in range(i - 1, -1, -1) if rul_sizes[j] in out), None)
        out.insert(out.index(prev) + 1 if prev else 0, r)
    return out


def _extend(seq, order):
    """{size: (dx, dy)} known for some sizes -> every size of `order` (straight on from the nearest steps)."""
    known = [i for i, s in enumerate(order) if s in seq]
    out = {}
    for i, s in enumerate(order):
        if s in seq:
            out[s] = seq[s]
            continue
        lo = [j for j in known if j < i]
        hi = [j for j in known if j > i]
        if lo and hi:
            a, b = lo[-1], hi[0]
        elif len(lo) >= 2:
            a, b = lo[-2], lo[-1]
        elif len(hi) >= 2:
            a, b = hi[0], hi[1]
        else:
            out[s] = seq[order[known[0]]] if known else (0.0, 0.0)
            continue
        da, db = seq[order[a]], seq[order[b]]
        t = (i - a) / float(b - a)
        out[s] = (da[0] + (db[0] - da[0]) * t, da[1] + (db[1] - da[1]) * t)
    return out


def _rul_piece(bp, cust, order, base):
    """Builder of one piece graded by the customer's RUL plus a correction at its control points.
    Returns (build(moves, size) -> (piece, outline, None), control vertices, customer outline of a size)."""
    ruled = sorted(bp.grade)
    vd = {k: {} for k in ruled}
    nd = {j: {} for j, n in enumerate(bp.notches) if n.get("rule")}
    for s in order:
        p = cust.get(bp.name, s)
        if p is None or len(p.boundary) != len(bp.boundary) or len(p.notches) != len(bp.notches):
            continue
        for k in ruled:
            vd[k][s] = geom.sub(p.boundary[k], bp.boundary[k])
        for j in nd:
            nd[j][s] = geom.sub(p.notches[j]["pt"], bp.notches[j]["pt"])
    xd = {key: {} for key in bp.xgrade}
    for s in order:
        p = cust.get(bp.name, s)
        if p is None:
            continue
        for key in xd:
            try:
                xd[key][s] = geom.sub(p.xget(key), bp.xget(key))
            except (IndexError, ValueError):
                pass
    vd = {k: _extend(v, order) for k, v in vd.items()}
    nd = {j: _extend(v, order) for j, v in nd.items()}
    xd = {key: _extend(v, order) for key, v in xd.items()}

    def build(moves, s, ctrl):
        corr = interpolate_deltas(bp.boundary, {k: moves.get(k, (0.0, 0.0)) for k in ctrl}) if moves else None
        t = bp.transformed(lambda q: q)
        t.size = base
        t.grade = {k: "v%d" % k for k in ruled}
        rules = {}
        for k in ruled:
            d = vd[k].get(s, (0.0, 0.0))
            rules["v%d" % k] = {s: geom.add(d, corr[k]) if corr else d}
        for j, n in enumerate(t.notches):
            if j in nd:
                d = nd[j].get(s, (0.0, 0.0))
                n["rule"] = "n%d" % j
                rules[n["rule"]] = {s: geom.add(d, delta_at_s(bp.boundary, corr, bp.notches[j]["s"])) if corr else d}
            else:
                n["rule"] = None
        # internal lines, drills, sew lines with their own rule keep the customer's rule (a placement
        # mark is placed by the customer, not by the spec); only a point standing on a corrected
        # outline point moves with it
        t.xgrade = {}
        for key in xd:
            d = xd[key].get(s, (0.0, 0.0))
            t.xgrade[key] = "x" + key
            if corr:
                q0 = bp.xget(key)
                on = next((i for i, q in enumerate(bp.boundary) if geom.dist(q, q0) <= SAME_MM), None)
                if on is not None:
                    d = geom.add(d, corr[on])
            rules["x" + key] = {s: d}
        one = PatternSet()
        one.pieces, one.sizes, one.sample_size = [t], [base], base
        q = expand_rul(one, rules, [s], base).pieces[0]
        q.grade = dict(bp.grade)
        q.xgrade = dict(bp.xgrade)
        for j, n in enumerate(q.notches):
            n["rule"] = bp.notches[j].get("rule")
        q.block, q.extra = bp.block, dict(bp.extra)
        return q, q.boundary, None
    return build, ruled


def _grade_once(ps, pmap, spec, base, sizes=None, log=print, use_rul=False, extra=None):
    """Grade the base size of ps into every size of the spec. Returns (PatternSet, info).

    use_rul: ps is the customer's base size + RUL (every size built from it). The customer's grade
    steps are KEPT; a size is corrected only where it misses the spec (beyond the pattern
    tolerance), by the smallest change of the rules that brings every POM and seam back, the
    customer's shape of that size kept. Spec sizes missing from the RUL continue its steps, then are
    fitted to the spec."""
    sizes = sizes or list(spec["sizes"])
    if base not in sizes:
        raise ValueError("base size %s is not in the size list %s" % (base, sizes))
    grade_sizes = list(sizes)
    rul_sizes = list(ps.sizes) if use_rul else []
    if use_rul:
        sizes = merge_sizes(list(spec["sizes"]), grade_sizes, rul_sizes)
    pm = dict(pmap, base_size=base)
    bps = base_set(ps, base)
    R = measure.Resolver(bps, pm)
    names = bps.piece_names()
    alias_of = {}
    for a in set(pm.get("points", {})) | set(pm.get("aliases", {})) | set(names):
        try:
            alias_of.setdefault(R.piece_name(a), []).append(a)
        except measure.MapError:
            pass
    tg = targets(pm, spec, R, grade_sizes, base)
    deps = [target_pieces(pm, k, c, R, names) for k, c, *_ in tg]
    info = {"notes": [], "sizes": {}, "anchors": {}, "mode": "rul" if use_rul else "spec",
            "rul_sizes": rul_sizes, "sizes_out": list(sizes), "added_sizes": [s for s in sizes if use_rul and s not in rul_sizes]}
    # variables: every anchor of every driven piece, x and y (fold points: along the fold)
    pieces = {}
    for bp in bps.pieces:
        fr = frame_of(bp, pm)
        anc, notes = anchors_of(bp, pm, R, alias_of)
        info["notes"] += notes
        if use_rul and bp.grade:
            rb, ruled = _rul_piece(bp, ps, sizes, base)
            ctrl = [k for k in anc if k in bp.grade]
            if len(ctrl) < 2:
                ctrl = ruled
            fd = fold_dirs(bp, "dxf", ctrl)
            refs = {}

            def ref(s, rb=rb, refs=refs, ctrl=ctrl):
                if s not in refs:
                    refs[s] = rb({}, s, ctrl)[1]
                return refs[s]
            pieces[bp.name] = {"bp": bp, "frame": "dxf", "anchors": ctrl, "fold": fd, "fpts": list(bp.boundary), "zero": None,
                               "build": (lambda mv, s, rb=rb, ctrl=ctrl: rb(mv, s, ctrl)), "ref": ref, "rul": True}
            info["anchors"][bp.name] = ctrl
            continue
        if use_rul:
            info["notes"].append("%s: no grade rule in the customer's file: graded from the spec, rules added at its corners" % bp.name)
        if extra and extra.get(bp.name):
            anc = sorted(set(anc) | set(extra[bp.name]))
        fd = fold_dirs(bp, fr, anc)
        pieces[bp.name] = {"bp": bp, "frame": fr, "anchors": anc, "fold": fd, "fpts": bp.framed_boundary(fr),
                           "zero": zero_anchor(bp, pm, R, alias_of, anc, fd),
                           "build": (lambda mv, s, bp=bp, fr=fr, anc=anc: deform_piece(bp, fr, anc, mv, s)),
                           "fast": (lambda mv, s, bp=bp, fr=fr, anc=anc: deform_piece(bp, fr, anc, mv, s, False))}
        info["anchors"][bp.name] = anc
    driven = set()
    for d in deps:
        driven |= d if d else set(names)
    # components: pieces linked by a target are solved together
    parent = {n: n for n in names}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n
    for d in deps:
        grp = list(d) if d else list(names)
        for o in grp[1:]:
            parent[find(o)] = find(grp[0])
    comps = {}
    for n in sorted(driven):
        comps.setdefault(find(n), []).append(n)
    bi = sizes.index(base)
    order = [sizes[bi + 1:], list(reversed(sizes[:bi]))]
    result = {base: {n: {} for n in names}}          # size -> piece -> {anchor: (dx, dy)}
    for comp in comps.values():
        cset = set(comp)
        ti = [i for i, d in enumerate(deps) if (d is None) or (d & cset)]
        vs = []
        for n in comp:
            pc = pieces[n]
            for k in pc["anchors"]:
                if k in pc["fold"]:
                    vs.append((n, k, pc["fold"][k]))
                else:
                    vs.append((n, k, (1.0, 0.0)))
                    vs.append((n, k, (0.0, 1.0)))
        aff = _affine_rows(vs, pieces)
        first_up = None
        rulc = use_rul and all(pieces[n].get("rul") for n in comp)
        absd = {}                       # RUL mode: size -> rule delta along each variable (customer + correction)

        def cust_along(s):
            out = []
            for n, k, u in vs:
                d = geom.sub(pieces[n]["ref"](s)[k], pieces[n]["bp"].boundary[k])
                out.append(d[0] * u[0] + d[1] * u[1])
            return out
        for run in order:
            prev, prev2 = {j: 0.0 for j in range(len(vs))}, None
            if first_up is not None and not use_rul:
                prev2 = first_up        # the first smaller size mirrors the first larger step
            for i_s, s in enumerate(run):
                opts = {}
                if rulc:
                    # the customer's own grading is the model: a corrected size should continue the steps
                    # of the sizes before it (the first size beyond the base mirrors the first one on the
                    # other side). This only decides between corrections that all meet the spec.
                    cj = cust_along(s)
                    if i_s >= 1:
                        # a rule that was wrong in the previous size is most likely wrong the same way here
                        pr = [c + prev[j] for j, c in enumerate(cj)]
                    else:
                        other = order[1] if run is order[0] else order[0]
                        m = other[0] if other else None
                        mir = [-v for v in (absd.get(m) or cust_along(m))] if m else None
                        pr = _ratio_pred(vs, [0.0] * len(vs), mir, cj) if mir else list(cj)
                    opts = {"w_zero": W_KEEP, "w_first": 1e6, "w_step": 1e6, "keep_if_ok": True, "sparse": True,
                            "reg": (cj, pr, W_REG), "w_angle": W_ANGLE_RUL, "w_dir": W_DIR_RUL}
                x, st = _solve_size(s, vs, prev, prev2, comp, pieces, bps, pm, tg, ti, deps, [] if rulc else aff, base, opts)
                info["sizes"].setdefault(s, []).append(st)
                if rulc:
                    absd[s] = [c + v for c, v in zip(opts["reg"][0], x)]
                result.setdefault(s, {n: {} for n in names})
                for (n, k, u), v in zip(vs, x):
                    d = result[s][n].get(k, (0.0, 0.0))
                    result[s][n][k] = (d[0] + v * u[0], d[1] + v * u[1])
                if first_up is None and run is order[0]:
                    first_up = {j: v for j, v in enumerate(x)}
                prev2, prev = prev, {j: v for j, v in enumerate(x)}
    out = PatternSet()
    out.style, out.sample_size, out.sizes = ps.style, base, list(sizes)
    out.encoding = getattr(ps, "encoding", None)
    out.grade_table = getattr(ps, "grade_table", None) or "DATPM"
    out.source_unit, out.units_note = ps.source_unit, ps.units_note
    out.meta = dict(ps.meta)
    for n in names:
        pc = pieces[n]
        for s in sizes:
            if s == base:
                q = pc["bp"].transformed(lambda t: t)
                q.size = s
                out.pieces.append(q)
                continue
            mv = result.get(s, {}).get(n, {})
            q, _, _ = pc["build"](mv, s)
            out.pieces.append(q)
    info["undriven"] = [n for n in names if n not in driven and not pieces[n].get("rul")]
    info["refs"] = {n: pc["ref"] for n, pc in pieces.items() if "ref" in pc}
    info["targets"] = len(tg)
    return out, info


CORNER_KEEP_DEG = 2.5   # a corner that turns more than this in some size gets help: one graded point
                        # on the curve beside it (what a pattern maker does by hand)
CURVE_SAG_MM = 3.0      # ... only on a real curve: its deepest point this far from the chord


def _worst_corners(out, base, info):
    """{piece: {corner: worst angle change (degrees) over the sizes}} for the spec-graded pieces."""
    res = {}
    for n in out.piece_names():
        bp = out.get(n, base)
        anc = info.get("anchors", {}).get(n)
        if bp is None or not anc or n in info.get("refs", {}):
            continue
        b = bp.boundary
        for sz in out.sizes:
            p = out.get(n, sz)
            if sz == base or p is None or len(p.boundary) != len(b):
                continue
            for k in anc:
                d = abs(geom.angle_at(p.boundary, k) - geom.angle_at(b, k))
                d = min(d, 360 - d)
                if d > res.setdefault(n, {}).get(k, 0.0):
                    res[n][k] = d
    return res


def _curve_helpers(out, base, info, extra):
    """Curve points to add as graded points: for every corner turning more than CORNER_KEEP_DEG,
    the deepest point of each real curve beside it (at most one per curve)."""
    add = {}
    for n, ks in _worst_corners(out, base, info).items():
        b = out.get(n, base).boundary
        m = len(b)
        anc = sorted(set(info["anchors"][n]))
        if len(anc) < 2:
            continue
        for k, deg in ks.items():
            if deg <= CORNER_KEEP_DEG:
                continue
            t = anc.index(k)
            for i, j in ((anc[t - 1], k), (k, anc[(t + 1) % len(anc)])):
                run, v = [], (i + 1) % m
                while v != j:
                    run.append(v)
                    v = (v + 1) % m
                if len(run) < 3:
                    continue
                a, c = b[i], b[j]
                L = geom.dist(a, c) or 1.0
                sag = lambda q: abs((c[0] - a[0]) * (a[1] - q[1]) - (a[0] - q[0]) * (c[1] - a[1])) / L
                best = max(run, key=lambda v: sag(b[v]))
                if sag(b[best]) >= CURVE_SAG_MM and best not in extra.get(n, ()):
                    add.setdefault(n, set()).add(best)
    return add


def _subset(ps, names):
    out = PatternSet()
    out.style, out.sample_size, out.sizes = ps.style, ps.sample_size, list(ps.sizes)
    out.encoding = getattr(ps, "encoding", None)
    out.grade_table, out.source_unit, out.units_note = ps.grade_table, ps.source_unit, ps.units_note
    out.meta = dict(ps.meta)
    out.pieces = [p for p in ps.pieces if p.name in names]
    return out


def _grade_mixed(ps, pmap, spec, base, sizes, log):
    """map "method": {piece alias: "affine"}: those pieces grow by one even stretch (affinegrade),
    the others by their corners (this module). A POM or seam goes to the group its pieces are in;
    one that spans both groups is left out (reported)."""
    bps = base_set(ps, base)
    R = measure.Resolver(bps, pmap)
    names = set(bps.piece_names())
    aff = set()
    for a, v in pmap["method"].items():
        if v == "affine":
            try:
                aff.add(R.piece_name(a))
            except measure.MapError:
                pass
    groups = [("affine", aff), ("corner", names - aff)]
    outs, infos, cross = [], [], []
    poms = pmap.get("poms", {})
    seams = pmap.get("seams", [])
    for kind, grp in groups:
        if not grp:
            continue
        sub = dict(pmap)
        sub["method"] = "affine" if kind == "affine" else "corner"
        # only the aliases of this group's pieces (a name of the other group must not fall back
        # to a look-alike piece of this one)
        own = set()
        for a in set(pmap.get("aliases", {})) | set(pmap.get("points", {})):
            try:
                if R.piece_name(a) in grp:
                    own.add(a)
            except measure.MapError:
                pass
        sub["aliases"] = {a: v for a, v in pmap.get("aliases", {}).items() if a in own}
        for key in ("points", "zero", "polar", "control", "frame_of", "grain"):
            if isinstance(pmap.get(key), dict):
                sub[key] = {a: v for a, v in pmap[key].items() if a in own or a in grp or a not in set(pmap.get("aliases", {})) | set(pmap.get("points", {}))}
        sub["poms"] = {}
        for k, d in poms.items():
            tp = target_pieces(pmap, "pom", k, R, names)
            if tp and tp <= grp:
                sub["poms"][k] = d
            elif tp and tp & grp and kind == "affine":
                cross.append(k)
        sub["seams"] = []
        for d in seams:
            tp = target_pieces(pmap, "seam", d.get("name", "seam"), R, names)
            if tp and tp <= grp:
                sub["seams"].append(d)
            elif tp and tp & grp and kind == "affine":
                cross.append(d.get("name", "seam"))
        o, inf = grade(_subset(ps, grp), sub, spec, base, sizes, log)
        outs.append(o)
        infos.append(inf)
    out = outs[0]
    for o in outs[1:]:
        out.pieces += o.pieces
    info = infos[0]
    for inf in infos[1:]:
        info["notes"] += inf.get("notes", [])
        for s, sts in inf.get("sizes", {}).items():
            info["sizes"].setdefault(s, []).extend(sts)
        info["anchors"].update(inf.get("anchors", {}))
        info["undriven"] = info.get("undriven", []) + inf.get("undriven", [])
        for k in ("curve_points",):
            if k in inf:
                info[k] = inf[k]
    info["polar"] = infos[0].get("polar", [])
    info["mode"] = "mixed"
    if cross:
        info["notes"].append("left out (spans pieces graded by different methods): %s" % ", ".join(sorted(set(cross))))
    return out, info


def grade(ps, pmap, spec, base, sizes=None, log=print, use_rul=False):
    """Grade the base size of ps into every size of the spec. Returns (PatternSet, info).

    Rules sit at the corners (and the points the map names); curve points move in proportion, as
    in the CAD. When a corner still turns more than CORNER_KEEP_DEG in some size, the deepest point
    of the curve beside it becomes a graded point too and the sizes are solved again: one point per
    curve, only where the shape needs it, kept only when the corners really improve.
    See _grade_once for use_rul."""
    if isinstance(pmap.get("method"), dict) and not use_rul:
        return _grade_mixed(ps, pmap, spec, base, sizes, log)
    if pmap.get("method") == "affine" and not use_rul:
        import sys as _sys
        import affinegrade
        sz = sizes or list(spec["sizes"])
        if base not in sz:
            raise ValueError("base size %s is not in the size list %s" % (base, sz))
        return affinegrade.grade(ps, dict(pmap, base_size=base), spec, base, sz, _sys.modules[__name__])
    out, info = _grade_once(ps, pmap, spec, base, sizes, log, use_rul)
    if use_rul:
        return out, info
    extra = {}
    worst = lambda o, inf: max((d for ks in _worst_corners(o, base, inf).values() for d in ks.values()), default=0.0)
    missed = lambda inf: sum(len(st.get("unreached", [])) for sts in inf["sizes"].values() for st in sts)
    for _ in range(2):
        add = _curve_helpers(out, base, info, extra)
        if not add:
            break
        trial = {n: set(extra.get(n, ())) | set(add.get(n, ())) for n in set(extra) | set(add)}
        o2, i2 = _grade_once(ps, pmap, spec, base, sizes, log, use_rul, extra=trial)
        if missed(i2) > missed(info) or worst(o2, i2) > worst(out, info) - 0.3:
            break
        out, info, extra = o2, i2, trial
    info["curve_points"] = {n: sorted(v) for n, v in extra.items() if v}
    if info["curve_points"]:
        info["notes"].append("graded curve points added to keep corner angles: " + "; ".join(
            "%s %s" % (n, ", ".join(str(k) for k in v)) for n, v in sorted(info["curve_points"].items())))
    return out, info


def _ratio_pred(vs, last, step, cust_step):
    """First size beyond the base: where each rule 'should' be, judged from the customer's own
    grading on the other side of the base (mirrored step). The points of one piece along one axis
    share a ratio between the two sides (a size break at the base); it is the median over the
    points, so a rule that is wrong does not set it."""
    groups = {}
    for j, (n, k, u) in enumerate(vs):
        if abs(step[j]) > 1.0:
            groups.setdefault((n, round(u[0], 3), round(u[1], 3)), []).append(cust_step[j] / step[j])
    med = {g: sorted(v)[len(v) // 2] for g, v in groups.items() if len(v) >= 3}
    out = []
    for j, (n, k, u) in enumerate(vs):
        r = med.get((n, round(u[0], 3), round(u[1], 3)))
        out.append(last[j] + (r * step[j] if r is not None else cust_step[j]))
    return out


def _affine_rows(vs, pieces):
    """Linear residual rows (as {var: coef}) of the non-affine part of each piece's corner movement."""
    rows = []
    by = {}
    for j, (n, k, u) in enumerate(vs):
        by.setdefault(n, {}).setdefault(k, []).append((j, u))
    for n, ks in by.items():
        pts = pieces[n]["fpts"]
        kk = sorted(ks)
        m = len(kk)
        if m < 4:
            continue
        cx = sum(pts[k][0] for k in kk) / m
        cy = sum(pts[k][1] for k in kk) / m
        sc = max(1.0, max(math.hypot(pts[k][0] - cx, pts[k][1] - cy) for k in kk))
        B = [(1.0, (pts[k][0] - cx) / sc, (pts[k][1] - cy) / sc) for k in kk]
        G = [[sum(b[i] * b[j] for b in B) for j in range(3)] for i in range(3)]
        Gi = _inv3(G)
        if Gi is None:
            continue
        # P = B Gi B^T ; residual = (I - P) d for each axis
        P = [[sum(B[a][i] * Gi[i][j] * B[c][j] for i in range(3) for j in range(3)) for c in range(m)] for a in range(m)]
        for axis in (0, 1):
            for a in range(m):
                row = {}
                for c in range(m):
                    coef = (1.0 if a == c else 0.0) - P[a][c]
                    if abs(coef) < 1e-12:
                        continue
                    for j, u in ks[kk[c]]:
                        if u[axis]:
                            row[j] = row.get(j, 0.0) + coef * u[axis]
                rows.append(row)
    return rows


def _inv3(m):
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        return None
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def _solve_size(s, vs, prev, prev2, comp, pieces, bps, pm, tg, ti, deps, aff, base, opts=None):
    """Corner moves (one value per variable, mm) for size s: from the base (spec mode) or from the
    customer's RUL size (RUL mode: opts keep_if_ok, the size is kept as it is when it meets the spec)."""
    opts = opts or {}
    w_zero = opts.get("w_zero", W_ZERO)
    nv = len(vs)
    pred = [prev[j] + (prev[j] - prev2[j] if prev2 else 0.0) for j in range(nv)]
    w_step = opts.get("w_step", W_STEP) if prev2 else opts.get("w_first", W_ZERO / 10.0)
    wm = [w_zero] * nv
    reg = opts.get("reg")
    w_angle = opts.get("w_angle", W_ANGLE)
    tgi = [i for i in ti if s in tg[i][2]]
    var_of = {}
    for j, (n, k, u) in enumerate(vs):
        var_of.setdefault(n, []).append(j)
    held = [j for j, (n, k, u) in enumerate(vs) if pieces[n]["zero"] == k]

    def moves_of(x, n):
        m = {}
        for j in var_of.get(n, []):
            _, k, u = vs[j]
            d = m.get(k, (0.0, 0.0))
            m[k] = (d[0] + x[j] * u[0], d[1] + x[j] * u[1])
        return m

    def build(x, only=None, cache=None):
        cache = dict(cache or {})
        for n in (only or comp):
            pc = pieces[n]
            cache[n] = pc.get("fast", pc["build"])(moves_of(x, n), s)
        return cache

    def ps_of(cache):
        e = PatternSet()
        e.sizes = [base, s]
        e.sample_size = base
        e.pieces = list(bps.pieces) + [cache[n][0] for n in comp]
        return e

    w_dir = opts.get("w_dir", W_DIR)

    def angle_res(n, newf):
        pc = pieces[n]
        ref = pc["ref"](s) if "ref" in pc else pc["fpts"]
        out = [(geom.angle_at(newf, k) - geom.angle_at(ref, k)) / w_angle for k in pc["anchors"]]
        out += [d / w_dir for d in edge_turns(ref, newf, pc["anchors"])]
        return out

    def residuals(x, cache, only_t=None, only_p=None):
        R = measure.Resolver(ps_of(cache), pm)
        vals = measure_targets(R, pm, tg, s, set(tgi if only_t is None else only_t))
        rt = {}
        for i in (tgi if only_t is None else only_t):
            v = vals[i]
            rt[i] = 1e3 if v is None else (v - tg[i][2][s]) / tg[i][3]
        ra = {n: angle_res(n, cache[n][1]) for n in (only_p or comp)}
        return rt, ra

    def lin_res(x):
        out = []
        for row in aff:
            out.append(sum(c * x[j] for j, c in row.items()) / W_AFFINE)
        out += [(x[j] - pred[j]) / w_step for j in range(nv)]
        out += [x[j] / wm[j] for j in range(nv)]
        if reg:
            out += [(reg[0][j] + x[j] - reg[1][j]) / reg[2] for j in range(nv)]
        out += [x[j] / W_HOLD for j in held]
        return out

    def cost(rt, ra, x):
        return sum(v * v for v in rt.values()) + sum(v * v for l in ra.values() for v in l) + sum(v * v for v in lin_res(x))

    if opts.get("keep_if_ok"):
        x0 = [0.0] * nv
        c00 = build(x0)
        rt0, ra0 = residuals(x0, c00)
        if all(abs(v) * tg[i][3] <= tg[i][4] for i, v in rt0.items()):
            return x0, {"pieces": comp, "iterations": 0, "worst_target": max((abs(v) for v in rt0.values()), default=0.0),
                        "max_angle_change": 0.0, "unreached": [], "kept": True}
    x = list(pred)
    # sparse (RUL mode): re-weighted so the change goes to the few rules that are wrong, the others stay
    rounds = 4 if opts.get("sparse") else 1
    for rnd in range(rounds):
        if rnd:
            wm[:] = [math.sqrt(w_zero * (abs(v) + 0.1)) for v in x]
        cache = build(x)
        rt, ra = residuals(x, cache)
        c0 = cost(rt, ra, x)
        lam = None
        h = 0.5
        it = 0
        c_prev = float("inf")
        for it in range(12):
            if all(abs(v) <= 1.0 for v in rt.values()) and it > 0 and c_prev - c0 < 1e-3 * max(c0, 1e-9):
                break
            c_prev = c0
            # Jacobian of the measured part (targets + angles), one piece at a time
            rows_t = sorted(rt)
            rows_a = [(n, q) for n in comp for q in range(len(ra[n]))]
            Jt = {i: [0.0] * nv for i in rows_t}
            Ja = {key: [0.0] * nv for key in rows_a}
            for j, (n, k, u) in enumerate(vs):
                xp = list(x)
                xp[j] += h
                cp = build(xp, [n], cache)
                ti_n = [i for i in rows_t if deps[i] is None or n in deps[i]]
                rtp, rap = residuals(xp, cp, ti_n, [n])
                for i in ti_n:
                    Jt[i][j] = (rtp[i] - rt[i]) / h
                for q in range(len(ra[n])):
                    Ja[(n, q)][j] = (rap[n][q] - ra[n][q]) / h
            # linear part
            Jl = []
            for row in aff:
                r = [0.0] * nv
                for j, c in row.items():
                    r[j] = c / W_AFFINE
                Jl.append(r)
            for j in range(nv):
                r = [0.0] * nv
                r[j] = 1.0 / w_step
                Jl.append(r)
            for j in range(nv):
                r = [0.0] * nv
                r[j] = 1.0 / wm[j]
                Jl.append(r)
            if reg:
                for j in range(nv):
                    r = [0.0] * nv
                    r[j] = 1.0 / reg[2]
                    Jl.append(r)
            for j in held:
                r = [0.0] * nv
                r[j] = 1.0 / W_HOLD
                Jl.append(r)
            J = [Jt[i] for i in rows_t] + [Ja[key] for key in rows_a] + Jl
            r = [rt[i] for i in rows_t] + [ra[n][q] for n, q in rows_a] + lin_res(x)
            A = [[0.0] * nv for _ in range(nv)]
            g = [0.0] * nv
            for row, rv in zip(J, r):
                nz = [(j, v) for j, v in enumerate(row) if v]
                for a, va in nz:
                    g[a] += va * rv
                    Aa = A[a]
                    for b, vb in nz:
                        Aa[b] += va * vb
            if lam is None:
                lam = 1e-3 * (sum(A[i][i] for i in range(nv)) / max(nv, 1) or 1.0)
            accepted = False
            for _ in range(8):
                M = [list(rw) for rw in A]
                for i in range(nv):
                    M[i][i] += lam
                d = solve_linear(M, [-v for v in g])
                big = max((abs(v) for v in d), default=0.0)
                if big > 20.0:
                    d = [v * 20.0 / big for v in d]
                xn = [a + b for a, b in zip(x, d)]
                cn = build(xn)
                rtn, ran = residuals(xn, cn)
                c1 = cost(rtn, ran, xn)
                if c1 < c0:
                    x, cache, rt, ra, c0 = xn, cn, rtn, ran, c1
                    lam = max(lam / 5.0, 1e-12)
                    accepted = True
                    break
                lam *= 4.0
            if not accepted:
                break
    worst = max((abs(v) for v in rt.values()), default=0.0)
    ang = max((abs(v) * W_ANGLE for l in ra.values() for v in l), default=0.0)
    return x, {"pieces": comp, "iterations": it + 1, "worst_target": worst, "max_angle_change": ang,
               # a target is weighted at a quarter of its pattern tolerance: off by more than 4 = out of tolerance
               "unreached": [tg[i][1] for i, v in rt.items() if abs(v) * tg[i][3] > tg[i][4]], "kept": False}


def edge_turns(ref, new, anchors, min_len=5.0):
    """Turn (degrees, weighted by edge length up to DIR_LEN) of every edge between two consecutive
    anchors, new outline against ref. Zero for every edge = the size nests parallel to ref."""
    A = sorted(set(anchors))
    out = []
    n = len(ref)
    for t in range(len(A)):
        i, j = A[t], A[(t + 1) % len(A)]
        if i == j:
            continue
        c0 = complex(*ref[j]) - complex(*ref[i])
        c1 = complex(*new[j]) - complex(*new[i])
        L = abs(c0)
        if L < min_len or abs(c1) < 1e-6 or (len(A) == 2 and t == 1 and (j - i) % n == 0):
            out.append(0.0)
            continue
        r = c1 / c0
        out.append(math.degrees(math.atan2(r.imag, r.real)) * min(1.0, L / DIR_LEN))
    return out


# ---------------------------------------------------------------- after grading
def shape_check(out, base, pmap, info):
    """Shape of every graded size against the base: corner angles, self-crossing, curves turned,
    steps that go backwards. Rows {level, piece, size, msg}."""
    rows = []
    for n in out.piece_names():
        bp = out.get(n, base)
        if bp is None:
            continue
        fr = frame_of(bp, pmap)
        ref = info.get("refs", {}).get(n)
        anc = info.get("anchors", {}).get(n) or sorted(bp.turn)
        for s in out.sizes:
            if s == base:
                continue
            p = out.get(n, s)
            if p is None or len(p.boundary) != len(bp.boundary):
                continue
            # RUL mode: a change is a distortion only when the corner is far from both the base and the
            # customer's own size
            f0 = ref(s) if ref else bp.framed_boundary(fr)
            f1 = p.boundary if ref else p.framed_boundary(fr)
            fb = bp.boundary if ref else f0
            worst = max(((min(abs(geom.angle_at(f1, k) - geom.angle_at(f0, k)), abs(geom.angle_at(f1, k) - geom.angle_at(fb, k))), k)
                         for k in anc), default=(0.0, None))
            if worst[0] > 8:
                rows.append({"level": "FAIL", "piece": n, "size": s, "msg": ("corner %s changes angle by %.1f degrees: the shape is not the base shape" % (worst[1], worst[0])) + (" (customer's size)" if ref else "")})
            elif worst[0] > 3:
                rows.append({"level": "WARN", "piece": n, "size": s, "msg": "corner %s changes angle by %.1f degrees" % (worst[1], worst[0])})
            xs = geom.self_intersections(p.boundary)
            if xs and len(xs) <= len(geom.self_intersections(bp.boundary)):
                xs = []         # the base crosses itself there too (pleat tips, a folded hem mark): not the grading
            if xs:
                rows.append({"level": "FAIL", "piece": n, "size": s, "msg": "graded outline crosses itself near (%.1f, %.1f)" % xs[0][2]})
            # a fan piece graded around its centre: its edges turn with the fan by design
            A = sorted(set(anc)) if n not in info.get("polar", []) else []
            for t in range(len(A)):
                i, j = A[t], A[(t + 1) % len(A)]
                if (j - i) % len(f0) < 2:
                    continue
                c0 = complex(*f0[j]) - complex(*f0[i])
                c1 = complex(*f1[j]) - complex(*f1[i])
                if abs(c0) < 1 or abs(c1) < 1:
                    continue
                rot = abs(math.degrees(math.atan2((c1 / c0).imag, (c1 / c0).real)))
                if ref:     # RUL mode: the customer's own size is the reference when it turns too
                    cb = complex(*fb[j]) - complex(*fb[i])
                    if abs(cb) >= 1:
                        rot = min(rot, abs(math.degrees(math.atan2((c1 / cb).imag, (c1 / cb).real))))
                if rot > NEST_FAIL and abs(c0) >= DIR_LEN:
                    rows.append({"level": "FAIL", "piece": n, "size": s, "msg": "edge %d-%d turns %.1f degrees: the sizes do not nest "
                                 "parallel (the piece turns instead of growing)" % (i, j, rot)})
                elif rot > NEST_WARN and abs(c0) >= DIR_LEN:
                    rows.append({"level": "WARN", "piece": n, "size": s, "msg": "edge %d-%d turns %.1f degrees against the %s" % (
                        i, j, rot, "customer's size" if ref else "base")})
    for i in nest_checks(out, base):
        if "backwards" in i["msg"] or i["level"] == "FAIL":
            rows.append({"level": i["level"], "piece": i["piece"], "size": "", "msg": i["msg"]})
    for s, sts in info.get("sizes", {}).items():
        for st in sts:
            if st["unreached"]:
                rows.append({"level": "FAIL", "piece": ",".join(st["pieces"]), "size": s,
                             "msg": "could not reach the spec for %s without bending the shape: check the map or the spec" % ", ".join(st["unreached"])})
    for n in info.get("undriven", []):
        rows.append({"level": "WARN", "piece": n, "size": "", "msg": "not graded (no POM or seam on it): same as the base in every size"})
    return rows
