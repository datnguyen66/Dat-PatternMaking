"""Read and write pattern DXF files (AAMA / ASTM D6673 conventions), and RUL grade rule tables.

Pure standard library. Reads ASCII DXF R12 to R2018 entities that pattern CAD systems export:
POLYLINE/VERTEX, LWPOLYLINE, LINE, ARC, CIRCLE, POINT, TEXT, MTEXT, SPLINE, INSERT, BLOCK.
Binary DXF is not supported (export ASCII from the CAD system).
"""
import math
import os
import re

import geom
from model import Piece, PatternSet, UNIT_MM, sort_sizes

# ASTM D6673 layer numbers
L_BOUNDARY, L_TURN, L_CURVE, L_NOTCH, L_GRADEREF, L_MIRROR, L_GRAIN, L_INTERNAL = 1, 2, 3, 4, 5, 6, 7, 8
L_STRIPE, L_PLAID, L_CUTOUT, L_DRILL, L_SEW, L_ANNOT = 9, 10, 11, 13, 14, 15
NOTCH_TYPES = {4: "slit", 80: "T", 81: "castle", 82: "check", 83: "U"}
LAYER_NAMES = {1: "boundary (cut line)", 2: "turn points", 3: "curve points", 4: "notches", 5: "grade reference",
               6: "mirror line", 7: "grain line", 8: "internal lines", 9: "stripe reference", 10: "plaid reference",
               11: "internal cutouts", 13: "drill holes", 14: "sew lines", 15: "annotation text",
               80: "T-notch", 81: "castle notch", 82: "check notch", 83: "U-notch",
               84: "boundary validation curve", 85: "internal validation curve", 86: "cutout validation curve",
               87: "sew line validation curve"}

# Heuristic mapping for named layers (Lectra, Optitex, CLO, Illustrator, generic CAD)
NAME_HINTS = [
    (r"(^|[^A-Z])(CUT|OUTLINE|BOUNDARY|CUTLINE|CUT_LINE|PERIMETER|KONTUR|SCHNITT)", L_BOUNDARY),
    (r"(SEW|SEAM|STITCH|NAHT|MAY)", L_SEW),
    (r"(NOTCH|BAM|KNIPS)", L_NOTCH),
    (r"(GRAIN|FADENLAUF|CANH)", L_GRAIN),
    (r"(DRILL|HOLE|PUNCH|BOHR)", L_DRILL),
    (r"(MIRROR|FOLD|SYMM)", L_MIRROR),
    (r"(INTERNAL|INNER|MARK|PLACEMENT)", L_INTERNAL),
    (r"(TEXT|ANNOT|LABEL)", L_ANNOT),
]

KEYS = {
    "piece name": "name", "piecename": "name", "name": "name", "size": "size", "quantity": "qty",
    "qty": "qty", "material": "material", "category": "category", "annotation": "annotation",
    "rotation": "rotation", "style name": "style", "style": "style", "sample size": "sample_size",
    "base size": "sample_size", "grade rule table": "grade_table", "units": "units", "unit": "units",
    "creation date": "date", "author": "author", "version": "version", "fold": "fold", "flip": "flip",
    "tilt": "tilt", "piece quantity": "qty",
}


# ---------------------------------------------------------------- tokenizer
CODEPAGES = {"ANSI_936": "gbk", "ANSI_950": "big5", "ANSI_932": "cp932", "ANSI_949": "cp949",
             "ANSI_874": "cp874", "ANSI_1250": "cp1250", "ANSI_1251": "cp1251", "ANSI_1252": "cp1252",
             "ANSI_1253": "cp1253", "ANSI_1254": "cp1254", "ANSI_1255": "cp1255", "ANSI_1256": "cp1256",
             "ANSI_1257": "cp1257", "ANSI_1258": "cp1258", "UTF8": "utf-8", "UTF-8": "utf-8"}
CODEPAGE_OF = {"gbk": "ANSI_936", "gb2312": "ANSI_936", "gb18030": "ANSI_936", "big5": "ANSI_950",
               "cp932": "ANSI_932", "shift_jis": "ANSI_932", "cp949": "ANSI_949", "cp874": "ANSI_874",
               "cp1250": "ANSI_1250", "cp1251": "ANSI_1251", "cp1252": "ANSI_1252", "cp1258": "ANSI_1258",
               "ascii": "ANSI_1252", "latin-1": "ANSI_1252"}
LAST_ENCODING = {"encoding": None, "how": ""}


def _cjk_share(text):
    hi = [ch for ch in text if ord(ch) > 127]
    if not hi:
        return 0.0
    cjk = sum(1 for ch in hi if 0x3000 <= ord(ch) <= 0x9FFF or 0xAC00 <= ord(ch) <= 0xD7AF or 0xFF00 <= ord(ch) <= 0xFFEF)
    return cjk / len(hi)


def detect_encoding(raw, forced=None):
    """Text encoding of a DXF: forced, else $DWGCODEPAGE, else UTF-8, else Chinese/Japanese/Korean
    ANSI code pages when the non-ASCII text reads as CJK (Optitex/ET/Richpeace files made on a
    Chinese Windows), else cp1258 / cp1252. Returns (encoding, how)."""
    if forced:
        return forced, "given (--encoding)"
    m = re.search(rb"\$DWGCODEPAGE\s*\r?\n\s*3\s*\r?\n\s*([A-Za-z0-9_\-]+)", raw[:20000])
    if m:
        cp = m.group(1).decode("ascii", "ignore").upper()
        if cp in CODEPAGES:
            enc = CODEPAGES[cp]
            runs = re.findall(rb"[\x80-\xff]+", raw)
            if enc in ("cp1252", "cp1258") and runs and all(len(r) % 2 == 0 for r in runs):
                # many Asian CAD exports write ANSI_1252 in the header but store GBK text
                for alt in ("gbk", "big5", "cp932", "cp949"):
                    try:
                        t = raw.decode(alt)
                    except UnicodeDecodeError:
                        continue
                    if _cjk_share(t) > 0.9:
                        return alt, "header says %s but the text reads as %s" % (cp, alt)
            return enc, "$DWGCODEPAGE %s" % cp
    try:
        raw.decode("utf-8")
        return "utf-8", "UTF-8"
    except UnicodeDecodeError:
        pass
    runs = re.findall(rb"[\x80-\xff]+", raw)
    for alt in ("gbk", "big5", "cp932", "cp949"):
        if not runs or any(len(r) % 2 for r in runs):
            break
        try:
            t = raw.decode(alt)
        except UnicodeDecodeError:
            continue
        if _cjk_share(t) > 0.9:
            return alt, "text reads as %s (no code page in the header)" % alt
    for alt in ("cp1258", "cp1252"):
        try:
            raw.decode(alt)
            return alt, "fallback %s" % alt
        except UnicodeDecodeError:
            continue
    return "latin-1", "fallback latin-1"


def read_pairs(path, encoding=None):
    raw = open(path, "rb").read()
    if raw.startswith(b"AutoCAD Binary DXF"):
        raise ValueError("binary DXF is not supported: export ASCII DXF from the CAD system")
    enc, how = detect_encoding(raw, encoding)
    LAST_ENCODING["encoding"], LAST_ENCODING["how"] = enc, how
    text = raw.decode(enc, errors="replace")
    # AutoCAD unicode escapes \U+4E00
    text = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda mm: chr(int(mm.group(1), 16)), text)
    lines = text.splitlines()
    pairs = []
    i = 0
    n = len(lines)
    while i + 1 < n:
        c = lines[i].strip()
        if c == "":
            i += 1
            continue
        try:
            code = int(c)
        except ValueError:
            i += 1
            continue
        pairs.append((code, lines[i + 1].rstrip("\r")))
        i += 2
    return pairs


def split_entities(pairs, start, end_markers):
    """Group pairs into entities (each starts with code 0) until an end marker."""
    ents = []
    i = start
    cur = None
    while i < len(pairs):
        c, v = pairs[i]
        if c == 0:
            if v.strip() in end_markers:
                if cur:
                    ents.append(cur)
                return ents, i
            if cur:
                ents.append(cur)
            cur = [(c, v.strip())]
        elif cur is not None:
            cur.append((c, v))
        i += 1
    if cur:
        ents.append(cur)
    return ents, i


def gv(ent, code, default=None, cast=str):
    for c, v in ent:
        if c == code:
            try:
                return cast(v.strip()) if cast is not str else v.strip()
            except ValueError:
                return default
    return default


def gall(ent, code, cast=float):
    out = []
    for c, v in ent:
        if c == code:
            try:
                out.append(cast(v.strip()))
            except ValueError:
                pass
    return out


def parse_structure(pairs):
    header = {}
    blocks = {}       # name -> {"base": (x,y), "ents": [...]}
    entities = []
    layer_table = []
    i = 0
    while i < len(pairs):
        c, v = pairs[i]
        if c == 0 and v.strip() == "SECTION" and i + 1 < len(pairs):
            sec = pairs[i + 1][1].strip()
            i += 2
            if sec == "HEADER":
                var = None
                while i < len(pairs) and not (pairs[i][0] == 0 and pairs[i][1].strip() == "ENDSEC"):
                    cc, vv = pairs[i]
                    if cc == 9:
                        var = vv.strip()
                    elif var and var not in header:
                        header[var] = vv.strip()
                    i += 1
            elif sec == "TABLES":
                ents, i = split_entities(pairs, i, {"ENDSEC"})
                for e in ents:
                    if e[0][1] == "LAYER":
                        nm = gv(e, 2)
                        if nm:
                            layer_table.append(nm)
            elif sec == "BLOCKS":
                ents, i = split_entities(pairs, i, {"ENDSEC"})
                cur = None
                for e in ents:
                    t = e[0][1]
                    if t == "BLOCK":
                        cur = {"name": gv(e, 2, ""), "base": (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float)),
                               "ents": [], "layer": gv(e, 8, "0")}
                    elif t == "ENDBLK":
                        if cur is not None:
                            # two blocks with one name (a CAD export of a lining named like its shell
                            # piece): keep both, never let the second overwrite the first
                            key, k = cur["name"], 1
                            while key in blocks:
                                k += 1
                                key = "%s\x00%d" % (cur["name"], k)
                            blocks[key] = cur
                        cur = None
                    elif cur is not None:
                        cur["ents"].append(e)
            elif sec == "ENTITIES":
                entities, i = split_entities(pairs, i, {"ENDSEC"})
            else:
                while i < len(pairs) and not (pairs[i][0] == 0 and pairs[i][1].strip() == "ENDSEC"):
                    i += 1
        i += 1
    return header, blocks, entities, layer_table


# ---------------------------------------------------------------- entity -> geometry
def clean_mtext(s):
    s = re.sub(r"\\[PpNn]", "\n", s)
    s = re.sub(r"\\[A-Za-z][^;\\]*;", "", s)
    s = s.replace("{", "").replace("}", "")
    s = s.replace("%%d", "°").replace("%%p", "±").replace("%%c", "Ø")
    return s


def entity_items(ents):
    """Convert raw entities to simple items: dict(type, layer, pts, closed, text, ...)."""
    items = []
    i = 0
    while i < len(ents):
        e = ents[i]
        t = e[0][1]
        layer = gv(e, 8, "0")
        if t == "POLYLINE":
            flags = gv(e, 70, 0, int)
            closed = bool(flags & 1)
            verts = []
            bul = []
            j = i + 1
            while j < len(ents) and ents[j][0][1] == "VERTEX":
                vf = gv(ents[j], 70, 0, int)
                if not (vf & 16):  # skip spline frame control points
                    verts.append((gv(ents[j], 10, 0.0, float), gv(ents[j], 20, 0.0, float)))
                    bul.append(gv(ents[j], 42, 0.0, float))
                j += 1
            if j < len(ents) and ents[j][0][1] == "SEQEND":
                j += 1
            items.append({"type": "PL", "layer": layer, "pts": expand_bulges(verts, bul, closed), "closed": closed,
                          "verts": verts})
            i = j
            continue
        if t == "LWPOLYLINE":
            flags = gv(e, 70, 0, int)
            closed = bool(flags & 1)
            verts, bul = [], []
            cur = None
            for c, v in e:
                if c == 10:
                    if cur is not None:
                        verts.append(cur)
                        bul.append(curb)
                    cur = [float(v), 0.0]
                    curb = 0.0
                elif c == 20 and cur is not None:
                    cur[1] = float(v)
                elif c == 42 and cur is not None:
                    curb = float(v)
            if cur is not None:
                verts.append(cur)
                bul.append(curb)
            verts = [tuple(p) for p in verts]
            items.append({"type": "PL", "layer": layer, "pts": expand_bulges(verts, bul, closed), "closed": closed,
                          "verts": verts})
        elif t == "LINE":
            items.append({"type": "PL", "layer": layer, "closed": False,
                          "pts": [(gv(e, 10, 0.0, float), gv(e, 20, 0.0, float)),
                                  (gv(e, 11, 0.0, float), gv(e, 21, 0.0, float))]})
        elif t == "ARC":
            c0 = (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float))
            items.append({"type": "PL", "layer": layer, "closed": False,
                          "pts": geom.arc_points(c0, gv(e, 40, 0.0, float), gv(e, 50, 0.0, float), gv(e, 51, 0.0, float))})
        elif t == "CIRCLE":
            items.append({"type": "CIRCLE", "layer": layer, "pt": (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float)),
                          "r": gv(e, 40, 0.0, float)})
        elif t == "POINT":
            items.append({"type": "POINT", "layer": layer, "pt": (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float))})
        elif t in ("TEXT", "ATTRIB", "ATTDEF"):
            txt = gv(e, 1, "")
            if t == "ATTDEF" and not txt:
                txt = gv(e, 3, "")
            items.append({"type": "TEXT", "layer": layer, "pt": (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float)),
                          "text": txt, "h": gv(e, 40, 0.0, float), "rot": gv(e, 50, 0.0, float)})
        elif t == "MTEXT":
            parts = [v for c, v in e if c == 3] + [v for c, v in e if c == 1]
            items.append({"type": "TEXT", "layer": layer, "pt": (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float)),
                          "text": clean_mtext("".join(parts))})
        elif t == "SPLINE":
            deg = gv(e, 71, 3, int)
            flags = gv(e, 70, 0, int)
            knots = gall(e, 40)
            cx, cy = gall(e, 10), gall(e, 20)
            fx, fy = gall(e, 11), gall(e, 21)
            if gall(e, 41):
                pass  # weights ignored: rational splines are rare in pattern files
            if len(cx) >= 2:
                pts = geom.bspline_points(list(zip(cx, cy)), deg, knots, samples=max(32, 8 * len(cx)))
            else:
                pts = geom.catmull_rom(list(zip(fx, fy)), 8, bool(flags & 1))
            items.append({"type": "PL", "layer": layer, "pts": pts, "closed": bool(flags & 1), "spline": True})
        elif t == "INSERT":
            items.append({"type": "INSERT", "layer": layer, "block": gv(e, 2, ""),
                          "pt": (gv(e, 10, 0.0, float), gv(e, 20, 0.0, float)),
                          "sx": gv(e, 41, 1.0, float), "sy": gv(e, 42, 1.0, float), "rot": gv(e, 50, 0.0, float)})
        i += 1
    return items


def expand_bulges(verts, bul, closed):
    if not verts:
        return []
    if not any(abs(b) > 1e-9 for b in bul):
        return list(verts)
    out = [verts[0]]
    n = len(verts)
    for k in range(n - 1 if not closed else n):
        p0, p1 = verts[k], verts[(k + 1) % n]
        seg = geom.bulge_points(p0, p1, bul[k])
        out.extend(seg)
    if closed and len(out) > 1 and geom.dist(out[0], out[-1]) < 1e-9:
        out.pop()
    return out


# ---------------------------------------------------------------- layer classification
def classify_layer(name, layer_map=None):
    if layer_map and name in layer_map:
        return int(layer_map[name])
    if layer_map:
        for k, v in layer_map.items():
            if k.upper() == str(name).upper():
                return int(v)
    s = str(name).strip()
    if re.fullmatch(r"\d+", s):
        return int(s)
    u = s.upper()
    for pat, code in NAME_HINTS:
        if re.search(pat, u):
            return code
    return None


# ---------------------------------------------------------------- chain open segments
def chain(polylines, tol):
    """Join open polylines whose ends touch into longer chains."""
    segs = [list(p) for p in polylines if len(p) >= 2]
    out = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while changed:
            changed = False
            for k, s in enumerate(segs):
                if geom.dist(cur[-1], s[0]) <= tol:
                    cur += s[1:]
                elif geom.dist(cur[-1], s[-1]) <= tol:
                    cur += list(reversed(s))[1:]
                elif geom.dist(cur[0], s[-1]) <= tol:
                    cur = s[:-1] + cur
                elif geom.dist(cur[0], s[0]) <= tol:
                    cur = list(reversed(s))[:-1] + cur
                else:
                    continue
                segs.pop(k)
                changed = True
                break
        out.append(cur)
    return out


def parse_kv(text):
    m = re.match(r"^\s*([A-Za-z][A-Za-z _]*?)\s*[:=]\s*(.*)$", text)
    if not m:
        return None, None
    key = m.group(1).strip().lower()
    return KEYS.get(key), m.group(2).strip()


# ---------------------------------------------------------------- piece assembly
def build_piece(items, name_hint, layer_map, tol, warnings):
    by = {}
    for it in items:
        code = classify_layer(it.get("layer", "0"), layer_map)
        it["code"] = code
        by.setdefault(code, []).append(it)
    texts = [it for it in items if it["type"] == "TEXT"]
    info = {}
    raw_texts = []
    grade_texts = []
    annotations = []
    labels = []
    for t in texts:
        for line in str(t["text"]).split("\n"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                grade_texts.append((t["pt"], line[1:].strip().split()[0] if line[1:].strip() else "", t.get("code")))
                continue
            k, v = parse_kv(line)
            if k:
                if k == "annotation":
                    annotations.append(v)
                else:
                    info.setdefault(k, v)
            elif t.get("code") == L_ANNOT:
                annotations.append(line)
            else:
                labels.append([t["pt"], line, t.get("h", 0.0) or 0.0, t.get("rot", 0.0) or 0.0, str(t.get("layer", "1"))])
            raw_texts.append(line)

    # boundary
    bl = [it for it in by.get(L_BOUNDARY, []) if it["type"] == "PL"]
    boundary = None
    if bl:
        is_closed = lambda it: it["closed"] or (len(it["pts"]) > 2 and geom.dist(it["pts"][0], it["pts"][-1]) <= tol)
        closed = [it["pts"] for it in bl if is_closed(it)]
        opened = [it["pts"] for it in bl if not is_closed(it)]
        cands = [geom.dedupe(c, tol * 0.01) for c in closed]
        if opened:
            for ch in chain(opened, tol):
                if len(ch) > 2 and geom.dist(ch[0], ch[-1]) <= tol:
                    cands.append(geom.dedupe(ch, tol * 0.01))
                elif len(ch) > 2:
                    warnings.append("%s: boundary chain is open (gap %.3f), closed automatically" % (name_hint, geom.dist(ch[0], ch[-1])))
                    cands.append(geom.dedupe(ch, tol * 0.01))
        cands = [c for c in cands if len(c) >= 3]
        if cands:
            cands.sort(key=lambda c: -geom.area(c))
            boundary = cands[0]
            if len(cands) > 1:
                warnings.append("%s: %d closed outlines on the boundary layer, the largest is used" % (name_hint, len(cands)))
    if boundary is None:
        return None, info, raw_texts
    p = Piece(info.get("name") or name_hint, info.get("size", ""), boundary)
    p.qty = info.get("qty", "")
    p.material = info.get("material", "")
    p.category = info.get("category", "")
    p.rotation = info.get("rotation", "")
    p.texts = raw_texts
    p.annotations = annotations
    p.labels = labels
    p.extra = {k: v for k, v in info.items() if k not in ("name", "size", "qty", "material", "category", "rotation")}

    def nearest_vertex(pt):
        best, bi = None, None
        for k, q in enumerate(p.boundary):
            d = geom.dist(pt, q)
            if best is None or d < best:
                best, bi = d, k
        return bi, best

    # turn and curve points
    for it in by.get(L_TURN, []):
        if it["type"] == "POINT":
            k, d = nearest_vertex(it["pt"])
            if d <= tol:
                p.turn.add(k)
    has_turn_layer = bool(by.get(L_TURN))
    if not has_turn_layer:
        # fall back: vertices of the original polyline (not bulge points) with a clear corner
        for k in range(len(p.boundary)):
            if geom.angle_at(p.boundary, k) < 165:
                p.turn.add(k)
        p.extra["turn_points"] = "estimated from angles (no layer 2 points)"
    # notches
    for code, ntype in NOTCH_TYPES.items():
        for it in by.get(code, []):
            if it["type"] == "POINT":
                p.notches.append({"pt": it["pt"], "type": ntype})
            elif it["type"] == "PL" and len(it["pts"]) >= 2:
                a, b = it["pts"][0], it["pts"][-1]
                da = geom.project(p.boundary, a)[2]
                db = geom.project(p.boundary, b)[2]
                on = a if da <= db else b
                # avoid duplicating a notch already given as a POINT
                if not any(geom.dist(n["pt"], on) <= tol for n in p.notches):
                    p.notches.append({"pt": on, "type": ntype})
    for n in p.notches:
        n["rule"] = None
    p.recompute_notch_params()
    for n in p.notches:
        if n["off"] > tol * 10:
            warnings.append("%s: notch at (%.2f, %.2f) is %.2f off the boundary" % (p.name, n["pt"][0], n["pt"][1], n["off"]))
    # grain, mirror
    gl = [it for it in by.get(L_GRAIN, []) if it["type"] == "PL"]
    if gl:
        pts = gl[0]["pts"]
        p.grain = (pts[0], pts[-1])
    ml = [it for it in by.get(L_MIRROR, []) if it["type"] == "PL"]
    if ml:
        p.mirror = (ml[0]["pts"][0], ml[0]["pts"][-1])
    # sew lines
    for it in by.get(L_SEW, []):
        if it["type"] == "PL" and it["closed"] and len(it["pts"]) >= 3:
            p.sew.append(geom.dedupe(it["pts"], tol * 0.01))
            p.sew_closed.append(True)
    sl = [it["pts"] for it in by.get(L_SEW, []) if it["type"] == "PL" and not it["closed"]]
    for ch in chain(sl, tol) if sl else []:
        closed = len(ch) > 2 and geom.dist(ch[0], ch[-1]) <= tol
        p.sew.append(geom.dedupe(ch, tol * 0.01) if closed else ch)
        p.sew_closed.append(closed)
    p.internal = [it["pts"] for it in by.get(L_INTERNAL, []) if it["type"] == "PL"]
    p.cutouts = [it["pts"] for it in by.get(L_CUTOUT, []) if it["type"] == "PL"]
    for it in by.get(L_DRILL, []):
        if it["type"] in ("POINT", "CIRCLE"):
            p.drills.append(it["pt"])
    # point types of the internal and sew lines (the CAD draws a line through its curve points as a
    # smooth curve and keeps its turn points sharp: a pleat zigzag must keep its turn points, or
    # the CAD rounds it into loops)
    typed = [it["pt"] for c in (L_TURN, L_CURVE) for it in by.get(c, []) if it["type"] == "POINT"]
    turns = [it["pt"] for it in by.get(L_TURN, []) if it["type"] == "POINT"]
    lines = [("i", L, l) for L, l in enumerate(p.internal)] + [("s", L, l) for L, l in enumerate(p.sew)]

    def on_lines(pt):
        for kind, L, l in lines:
            for V, q in enumerate(l):
                if geom.dist(pt, q) <= tol:
                    yield "%s:%d:%d" % (kind, L, V)
    if any(True for pt in typed for _ in on_lines(pt)):
        p.xturn = set()
        for pt in turns:
            p.xturn.update(on_lines(pt))
    if any(it["type"] == "PL" for c in NOTCH_TYPES for it in by.get(c, [])):
        p.extra["notch_slits"] = True
    attach_grade_texts(p, grade_texts, tol)
    return p, info, raw_texts


def _label_kind(code):
    if code in (L_BOUNDARY, L_TURN, L_CURVE):
        return "v"
    if code in NOTCH_TYPES:
        return "n"
    return {L_INTERNAL: "i", L_DRILL: "d", L_SEW: "s"}.get(code)


def attach_grade_texts(p, grade_texts, tol):
    """Give each grade rule label '# n' to the point it stands on, the way the CAD system reads it.

    ASTM D6673 puts the label at the graded point, on the layer of that point (cut line, notch,
    internal line, drill hole, sew line). The label goes to the nearest point of its own layer;
    a label on another layer (0, text) goes to the nearest point of any kind. Every point of the
    same kind at the same place gets it (an internal line made of LINEs has its ends twice)."""
    near = max(tol * 5, 1e-6)
    same = max(tol, 1e-6)
    cands = {"v": [(("v", k), q) for k, q in enumerate(p.boundary)],
                 "n": [(("n", j), n["pt"]) for j, n in enumerate(p.notches)],
                 "i": [(("x", key), q) for key, q in p.xpoints() if key[0] == "i"],
                 "d": [(("x", key), q) for key, q in p.xpoints() if key[0] == "d"],
                 "s": [(("x", key), q) for key, q in p.xpoints() if key[0] == "s"]}
    for pt, rid, code in grade_texts:
        if not rid:
            continue
        kind = _label_kind(code)
        best = None
        for kd in [kind] + [k for k in ("v", "n", "i", "d", "s") if k != kind] if kind else ("v", "n", "i", "d", "s"):
            for ref, q in cands[kd]:
                d = geom.dist(pt, q)
                if d <= near and (best is None or d < best[0]):
                    best = (d, ref, q, kd)
            if best and kd == kind:
                break           # a point of the label's own layer wins
        if best is None:
            p.extra.setdefault("unattached_grade_texts", []).append([rid, round(pt[0], 3), round(pt[1], 3)])
            continue
        d0, _, q0, kd = best
        for ref, q in cands[kd]:
            if geom.dist(q, q0) <= same:
                if ref[0] == "v":
                    if ref[1] not in p.grade or geom.dist(pt, q) < d0 + 1e-9:
                        p.grade[ref[1]] = rid
                elif ref[0] == "n":
                    p.notches[ref[1]]["rule"] = rid
                else:
                    p.xgrade[ref[1]] = rid
        # a label on the cut line also grades a notch standing exactly on that point (old behaviour)
        if kd == "v":
            for n in p.notches:
                if not n.get("rule") and geom.dist(n["pt"], q0) <= same:
                    n["rule"] = rid


def detect_units(header, style_info, pieces, forced=None):
    if forced:
        return forced, "forced by --units"
    u = (style_info.get("units") or "").strip().upper()
    if u:
        if u.startswith("METRIC") or u in ("MM", "MILLIMETER", "MILLIMETRE"):
            return "mm", "style text 'Units: %s'" % u
        if u.startswith("ENGLISH") or u.startswith("INCH") or u == "IN":
            return "in", "style text 'Units: %s'" % u
        if u in ("CM",):
            return "cm", "style text 'Units: %s'" % u
    ins = header.get("$INSUNITS")
    if ins in ("1",):
        return "in", "$INSUNITS=1 (inches)"
    if ins in ("4",):
        return "mm", "$INSUNITS=4 (mm)"
    if ins in ("5",):
        return "cm", "$INSUNITS=5 (cm)"
    # heuristic from piece size: a garment piece is 100-1600 mm long
    if pieces:
        spans = sorted(max(geom.bbox(p.boundary)[2] - geom.bbox(p.boundary)[0],
                           geom.bbox(p.boundary)[3] - geom.bbox(p.boundary)[1]) for p in pieces)
        med = spans[len(spans) // 2]
        if med > 150:
            return "mm", "guessed from piece sizes (median span %.0f): CHECK" % med
        if med > 60:
            return "cm", "guessed from piece sizes (median span %.1f), could be cm: CHECK" % med
        return "in", "guessed from piece sizes (median span %.1f), inches or cm: CHECK with --units" % med
    return "mm", "default"


def read_pattern(path, layer_map=None, units=None, size_list=None, rul=None, encoding=None):
    pairs = read_pairs(path, encoding)
    header, blocks, entities, layer_table = parse_structure(pairs)
    warnings = []
    pieces = []
    style_info = {}
    ent_items = entity_items(entities)
    inserts = [it for it in ent_items if it["type"] == "INSERT"]
    inserted = {it["block"] for it in inserts}
    # overall coordinate scale to set the matching tolerance
    allpts = []
    for b in blocks.values():
        for it in entity_items(b["ents"]):
            if it["type"] == "PL":
                allpts += it["pts"]
    for it in ent_items:
        if it["type"] == "PL":
            allpts += it["pts"]
    if allpts:
        bb = geom.bbox(allpts)
        diag = math.hypot(bb[2] - bb[0], bb[3] - bb[1])
    else:
        diag = 1000.0
    tol = max(1e-4, diag * 2e-5)

    used_blocks = 0
    for key, b in blocks.items():
        name = b["name"]
        if name.startswith("*"):
            continue
        items = entity_items(b["ents"])
        if not items:
            continue
        p, info, raw = build_piece(items, name, layer_map, tol, warnings)
        if p is None:
            # style block or text-only block
            for k, v in info.items():
                style_info.setdefault(k, v)
            continue
        p.block = name
        if name not in inserted and inserts:
            p.extra["not_inserted"] = True
        ins = [it for it in inserts if it["block"] == name]
        if ins and (abs(ins[0]["sx"]) != 1.0 or abs(ins[0]["sy"]) != 1.0):
            sx, sy = ins[0]["sx"], ins[0]["sy"]
            warnings.append("%s: block inserted with scale %.4f x %.4f, scale applied" % (name, sx, sy))
            p = p.transformed(lambda q: (q[0] * sx, q[1] * sy))
            p.block = name
        pieces.append(p)
        used_blocks += 1

    loose = [it for it in ent_items if it["type"] != "INSERT"]
    if loose:
        # style text in ENTITIES
        for it in loose:
            if it["type"] == "TEXT":
                for line in str(it["text"]).split("\n"):
                    k, v = parse_kv(line)
                    if k and k in ("style", "sample_size", "grade_table", "units", "author", "date", "version"):
                        style_info.setdefault(k, v)
        if used_blocks == 0:
            pieces += pieces_from_flat(loose, layer_map, tol, warnings)

    # sizes
    for p in pieces:
        if not p.size:
            m = re.search(r"[-_ ]([A-Za-z0-9/]+)$", p.block or "")
            if m and size_list and m.group(1) in size_list:
                p.size = m.group(1)
                p.name = re.sub(r"[-_ ]" + re.escape(m.group(1)) + "$", "", p.name)
        if not p.size:
            p.size = style_info.get("sample_size", "") or "BASE"
    unit, note = detect_units(header, style_info, pieces, units)
    k = UNIT_MM[unit]
    if k != 1.0:
        pieces = [rescale(p, k) for p in pieces]
    ps = PatternSet()
    ps.pieces = pieces
    ps.style = style_info.get("style", "")
    ps.sample_size = style_info.get("sample_size", "")
    ps.grade_table = style_info.get("grade_table", "")
    ps.source_unit = unit
    ps.units_note = note
    ps.meta = {"file": str(path), "layers": sorted(set(layer_table)), "header_insunits": header.get("$INSUNITS"),
               "acadver": header.get("$ACADVER"), "tolerance_file_units": tol, "style_info": style_info,
               "encoding": LAST_ENCODING["encoding"], "encoding_how": LAST_ENCODING["how"]}
    ps.encoding = LAST_ENCODING["encoding"]
    ps.warnings = warnings
    ps.order_sizes(size_list)
    # duplicate name/size: two different pieces with one name (a lining named like its shell piece).
    # Never drop one: the k-th piece of that name in a size becomes "name#k" (same k in every size,
    # in the file's order), the CAD shows it, the user renames it.
    seen = {}
    for p in pieces:
        key = (p.name.upper(), p.size)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            p.extra = dict(p.extra or {}, original_name=p.name)
            p.name = "%s#%d" % (p.name, seen[key])
    for (nm, sz), c in seen.items():
        if c > 1:
            warnings.append("piece %s size %s appears %d times: kept as %s" % (
                nm, sz, c, ", ".join([nm] + ["%s#%d" % (nm, k) for k in range(2, c + 1)])))
    if rul:
        ps.rules = read_rul(rul, unit)["rules_mm"]
    return ps


def rescale(p, k):
    q = p.transformed(lambda pt: (pt[0] * k, pt[1] * k))
    q.block = p.block
    q.warnings = p.warnings
    return q


def pieces_from_flat(items, layer_map, tol, warnings):
    """Files without blocks: each closed outline on the boundary layer is a piece."""
    for it in items:
        it["code"] = classify_layer(it.get("layer", "0"), layer_map)
    outlines = [it for it in items if it["type"] == "PL" and it["code"] == L_BOUNDARY]
    if not outlines:
        # no boundary layer: any closed polyline of significant area
        outlines = [it for it in items if it["type"] == "PL" and (it["closed"] or (len(it["pts"]) > 2 and geom.dist(it["pts"][0], it["pts"][-1]) <= tol))]
        if outlines:
            warnings.append("no boundary layer found: closed outlines on any layer used as pieces, check the layer map")
    polys = []
    for it in outlines:
        pts = it["pts"]
        if it["closed"] or (len(pts) > 2 and geom.dist(pts[0], pts[-1]) <= tol):
            polys.append(geom.dedupe(pts, tol * 0.01))
    if not polys:
        ch = chain([it["pts"] for it in outlines], tol)
        polys = [geom.dedupe(c, tol * 0.01) for c in ch if len(c) > 2 and geom.dist(c[0], c[-1]) <= tol * 10]
    polys = [p for p in polys if len(p) >= 3]
    polys.sort(key=lambda c: -geom.area(c))
    # keep outer outlines only
    outer = []
    for c in polys:
        if any(geom.contains(o, c[0]) for o in outer):
            continue
        outer.append(c)
    groups = {i: [] for i in range(len(outer))}
    for it in items:
        if it in outlines:
            continue
        ref = it.get("pt") or (it["pts"][0] if it.get("pts") else None)
        if ref is None:
            continue
        host = None
        for i, o in enumerate(outer):
            if geom.contains(o, ref) or geom.project(o, ref)[2] <= tol * 20:
                host = i
                break
        if host is not None:
            groups[host].append(it)
    out = []
    for i, o in enumerate(outer):
        its = [{"type": "PL", "layer": "1", "pts": o, "closed": True}] + groups[i]
        for it in its[1:]:
            if it.get("code") is not None:
                it["layer"] = str(it["code"])
        p, info, raw = build_piece(its, "PIECE%d" % (i + 1), None, tol, warnings)
        if p:
            out.append(p)
    return out


# ---------------------------------------------------------------- RUL grade rule tables
def read_rul(path, file_unit=None):
    """Parse an AAMA/ASTM .RUL grade rule table.

    Values are deltas (dx, dy) of each size relative to the sample size (ASTM D6673).
    Returns {"sizes", "sample", "unit", "rules": {id: {size: (dx, dy)}} in file units, "rules_mm"}.
    """
    text = open(path, "rb").read().decode("latin-1")
    lines = [l.strip() for l in text.splitlines()]
    info = {"sizes": [], "sample": "", "unit": file_unit or "mm", "rules": {}, "table": ""}
    cur = None
    buf = []

    def flush():
        if cur is None:
            return
        nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", " ".join(buf))]
        pairs = list(zip(nums[0::2], nums[1::2]))
        sizes = info["sizes"] or ["S%d" % (k + 1) for k in range(len(pairs))]
        info["rules"][cur] = {sizes[k]: pairs[k] for k in range(min(len(sizes), len(pairs)))}

    for l in lines:
        u = l.upper()
        if u.startswith("UNITS"):
            v = l.split(":", 1)[-1].strip().upper()
            info["unit"] = "in" if v.startswith("ENG") or v.startswith("INCH") else ("cm" if v == "CM" else "mm")
        elif u.startswith("GRADE RULE TABLE"):
            info["table"] = l.split(":", 1)[-1].strip()
        elif u.startswith("SIZE LIST"):
            info["sizes"] = l.split(":", 1)[-1].split()
        elif u.startswith("SAMPLE SIZE") or u.startswith("BASE SIZE"):
            info["sample"] = l.split(":", 1)[-1].strip()
        elif u.startswith("NUMBER OF SIZES"):
            info["n"] = int(re.findall(r"\d+", l)[0]) if re.findall(r"\d+", l) else None
        elif u.startswith("RULE"):
            flush()
            m = re.findall(r"[-+]?\d+", l.split(":", 1)[-1])
            cur = m[-1] if m else str(len(info["rules"]) + 1)
            buf = []
        elif u.startswith("END"):
            flush()
            cur = None
            buf = []
        elif cur is not None and l:
            buf.append(l)
    flush()
    k = UNIT_MM[info["unit"]]
    info["rules_mm"] = {rid: {s: (v[0] * k, v[1] * k) for s, v in r.items()} for rid, r in info["rules"].items()}
    if info["sample"]:
        for rid, r in info["rules"].items():
            v = r.get(info["sample"])
            if v and (abs(v[0]) > 1e-9 or abs(v[1]) > 1e-9):
                info.setdefault("warnings", []).append(
                    "rule %s: sample size delta is not 0,0: the table may be incremental (size to size), check" % rid)
                break
    return info


def write_rul(path, sizes, sample, rules_mm, unit="mm", table="DATPM"):
    k = UNIT_MM[unit]
    nd = 5 if unit == "in" else 2
    out = ["ASTM/D6673/10", "UNITS: %s" % ("ENGLISH" if unit == "in" else "METRIC"),
           "GRADE RULE TABLE: %s" % table, "NUMBER OF SIZES: %d" % len(sizes),
           "SIZE LIST: %s" % " ".join(sizes), "SAMPLE SIZE: %s" % sample]
    for rid in sorted(rules_mm, key=lambda x: (int(x) if re.fullmatch(r"-?\d+", str(x)) else 10 ** 9, str(x))):
        out.append("RULE: DELTA %s" % rid)
        vals = []
        for s in sizes:
            dx, dy = rules_mm[rid].get(s, (0.0, 0.0))
            vals.append(("%." + str(nd) + "f,%." + str(nd) + "f") % (dx / k, dy / k))
        for i in range(0, len(vals), 6):
            out.append(" ".join(vals[i:i + 6]))
    out.append("END")
    with open(path, "w", encoding="ascii", errors="replace", newline="\r\n") as f:
        f.write("\n".join(out) + "\n")


# ---------------------------------------------------------------- writer
def _dxf_text_encoding(enc):
    """Encoding used to write: the source code page if known, else ASCII (+ \\U+XXXX escapes)."""
    if not enc or enc in ("utf-8", "latin-1"):
        return "ascii"
    try:
        "a".encode(enc)
        return enc
    except LookupError:
        return "ascii"


def _escape_unencodable(err):
    if isinstance(err, UnicodeEncodeError):
        s = err.object[err.start:err.end]
        return ("".join("\\U+%04X" % ord(ch) for ch in s), err.end)
    raise err


import codecs  # noqa: E402
codecs.register_error("dxf_unicode", _escape_unencodable)


class DxfWriter:
    def __init__(self, unit="mm", encoding=None):
        self.encoding = _dxf_text_encoding(encoding)
        self.unit = unit
        self.k = 1.0 / UNIT_MM[unit]
        self.blocks = []
        self.inserts = []
        self.entities = []

    def c(self, v):
        return ("%.5f" if self.unit == "in" else "%.4f") % (v * self.k)

    @staticmethod
    def pair(code, val):
        return "%3d\n%s\n" % (code, val)

    def line(self, layer, a, b):
        return (self.pair(0, "LINE") + self.pair(8, layer) + self.pair(10, self.c(a[0])) + self.pair(20, self.c(a[1])) +
                self.pair(30, "0.0") + self.pair(11, self.c(b[0])) + self.pair(21, self.c(b[1])) + self.pair(31, "0.0"))

    def point(self, layer, p):
        return self.pair(0, "POINT") + self.pair(8, layer) + self.pair(10, self.c(p[0])) + self.pair(20, self.c(p[1])) + self.pair(30, "0.0")

    def text(self, layer, p, s, h=3.0):
        s = str(s).replace("\n", " ")
        return (self.pair(0, "TEXT") + self.pair(8, layer) + self.pair(10, self.c(p[0])) + self.pair(20, self.c(p[1])) +
                self.pair(30, "0.0") + self.pair(40, self.c(h)) + self.pair(1, s))

    def text_r(self, layer, p, s, h, rot):
        s = str(s).replace("\n", " ")
        out = (self.pair(0, "TEXT") + self.pair(8, layer) + self.pair(10, self.c(p[0])) + self.pair(20, self.c(p[1])) +
               self.pair(30, "0.0") + self.pair(40, self.c(h)) + self.pair(1, s))
        if rot:
            out += self.pair(50, "%.4f" % rot)
        return out

    def polyline(self, layer, pts, closed):
        s = self.pair(0, "POLYLINE") + self.pair(8, layer) + self.pair(66, "1") + self.pair(10, "0.0") + self.pair(20, "0.0") + self.pair(30, "0.0") + self.pair(70, "1" if closed else "0")
        for p in pts:
            s += self.pair(0, "VERTEX") + self.pair(8, layer) + self.pair(10, self.c(p[0])) + self.pair(20, self.c(p[1])) + self.pair(30, "0.0")
        s += self.pair(0, "SEQEND") + self.pair(8, layer)
        return s

    def piece_block(self, name, p, with_grade=False, notch_len=4.0):
        body = ""
        body += self.polyline("1", p.boundary, True)
        for k, q in enumerate(p.boundary):
            body += self.point("2" if k in p.turn else "3", q)
        for n in p.notches:
            code = {v: k for k, v in NOTCH_TYPES.items()}.get(n.get("type", "slit"), 4)
            body += self.point(str(code), n["pt"])
            if not (p.extra or {}).get("notch_slits"):
                continue      # the source gives its notches as points only: no lines added
            # short slit pointing inside the piece
            s, q, d, seg = geom.project(p.boundary, n["pt"])
            a = p.boundary[seg]
            b = p.boundary[(seg + 1) % len(p.boundary)]
            L = geom.dist(a, b) or 1.0
            nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
            if geom.signed_area(p.boundary) < 0:
                nx, ny = -nx, -ny
            # the slit starts AT the notch point (a notch placed on the sew line stays there): starting
            # it on the cut line made a second notch when the file is read back
            o = n["pt"]
            d0 = geom.project(p.boundary, o)[2]
            ends = [(o[0] + sx * nx * notch_len, o[1] + sx * ny * notch_len) for sx in (1, -1)]
            # inside the piece and further from the cut line than the notch itself, so the reader takes
            # the notch point (the end nearer the cut line) and not the tip of the slit
            e = max(ends, key=lambda t: (geom.contains(p.boundary, t), geom.project(p.boundary, t)[2] > d0, geom.project(p.boundary, t)[2]))
            body += self.line(str(code), o, e)
        if p.grain:
            body += self.line("7", p.grain[0], p.grain[1])
        if p.mirror:
            body += self.line("6", p.mirror[0], p.mirror[1])
        for L, (l, cl) in enumerate(zip(p.sew, p.sew_closed or [True] * len(p.sew))):
            body += self.polyline("14", l, cl)
            if p.xturn is not None:
                for V, q in enumerate(l):
                    body += self.point("2" if "s:%d:%d" % (L, V) in p.xturn else "3", q)
        for L, l in enumerate(p.internal):
            body += self.polyline("8", l, False)
            if p.xturn is not None:
                for V, q in enumerate(l):
                    body += self.point("2" if "i:%d:%d" % (L, V) in p.xturn else "3", q)
        for l in p.cutouts:
            body += self.polyline("11", l, True)
        for d in p.drills:
            body += self.point("13", d)
        bb = geom.bbox(p.boundary)
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        h = max(3.0, min(8.0, (bb[3] - bb[1]) / 40))
        lines = ["Piece Name: %s" % p.name, "Size: %s" % p.size]
        if p.qty:
            lines.append("Quantity: %s" % p.qty)
        if p.material:
            lines.append("Material: %s" % p.material)
        if p.category:
            lines.append("Category: %s" % p.category)
        if p.rotation:
            lines.append("Rotation: %s" % p.rotation)
        for k2, ln in enumerate(lines):
            body += self.text("1", (cx - 20 * h / 3, cy - k2 * h * 1.6), ln, h)
        for l in p.labels:
            body += self.text_r(l[4] or "1", l[0], l[1], l[2] or h, l[3] or 0.0)
        for a in p.annotations:
            body += self.text("15", (cx - 20 * h / 3, cy - (len(lines) + 1) * h * 1.6), "Annotation: %s" % a, h)
        if with_grade:
            for k, rid in sorted(p.grade.items()):
                body += self.text("1", p.boundary[k], "# %s" % rid, 1.0)
            for n in p.notches:
                if n.get("rule"):
                    code = {v: k for k, v in NOTCH_TYPES.items()}.get(n.get("type", "slit"), 4)
                    body += self.text(str(code), n["pt"], "# %s" % n["rule"], 1.0)
            for key, rid in sorted(p.xgrade.items()):
                body += self.text({"i": "8", "d": "13", "s": "14"}[key[0]], p.xget(key), "# %s" % rid, 1.0)
        self.blocks.append((name, body))
        return name

    def add_insert(self, name, at):
        self.inserts.append(self.pair(0, "INSERT") + self.pair(8, "1") + self.pair(2, name) +
                            self.pair(10, self.c(at[0])) + self.pair(20, self.c(at[1])) + self.pair(30, "0.0"))

    def add_text(self, p, s, h=5.0):
        self.entities.append(self.text("1", p, s, h))

    def save(self, path):
        out = self.pair(0, "SECTION") + self.pair(2, "HEADER")
        out += self.pair(9, "$ACADVER") + self.pair(1, "AC1009")
        out += self.pair(9, "$INSUNITS") + self.pair(70, {"mm": "4", "cm": "5", "in": "1"}[self.unit])
        out += self.pair(9, "$MEASUREMENT") + self.pair(70, "0" if self.unit == "in" else "1")
        out += self.pair(9, "$DWGCODEPAGE") + self.pair(3, CODEPAGE_OF.get(self.encoding, "ANSI_1252"))
        out += self.pair(0, "ENDSEC")
        layers = ["1", "2", "3", "4", "6", "7", "8", "11", "13", "14", "15", "80", "81", "82", "83"]
        out += self.pair(0, "SECTION") + self.pair(2, "TABLES")
        out += self.pair(0, "TABLE") + self.pair(2, "LTYPE") + self.pair(70, "1")
        out += self.pair(0, "LTYPE") + self.pair(2, "CONTINUOUS") + self.pair(70, "0") + self.pair(3, "Solid line") + self.pair(72, "65") + self.pair(73, "0") + self.pair(40, "0.0")
        out += self.pair(0, "ENDTAB")
        out += self.pair(0, "TABLE") + self.pair(2, "LAYER") + self.pair(70, str(len(layers) + 1))
        for nm in ["0"] + layers:
            out += self.pair(0, "LAYER") + self.pair(2, nm) + self.pair(70, "0") + self.pair(62, "7") + self.pair(6, "CONTINUOUS")
        out += self.pair(0, "ENDTAB") + self.pair(0, "ENDSEC")
        out += self.pair(0, "SECTION") + self.pair(2, "BLOCKS")
        for name, body in self.blocks:
            out += self.pair(0, "BLOCK") + self.pair(8, "0") + self.pair(2, name) + self.pair(70, "0") + self.pair(10, "0.0") + self.pair(20, "0.0") + self.pair(30, "0.0") + self.pair(3, name)
            out += body
            out += self.pair(0, "ENDBLK") + self.pair(8, "0")
        out += self.pair(0, "ENDSEC")
        out += self.pair(0, "SECTION") + self.pair(2, "ENTITIES")
        out += "".join(self.entities) + "".join(self.inserts)
        out += self.pair(0, "ENDSEC") + self.pair(0, "EOF")
        with open(path, "w", encoding=self.encoding, errors="dxf_unicode", newline="\r\n") as f:
            f.write(out)


def block_name(piece, size, used):
    base = re.sub(r"[^A-Za-z0-9_\-]", "_", "%s_%s" % (piece, size))[:31]
    name = base
    k = 2
    while name in used:
        name = "%s_%d" % (base[:28], k)
        k += 1
    used.add(name)
    return name


def write_pattern(ps, path, unit="mm", sizes=None, with_grade=False, style=None, gap=50.0, encoding=None):
    """Write pieces as an AAMA-style DXF: one block per piece and size, laid out in rows.

    with_grade adds '# rule' texts at grade points (use with write_rul for base size + rule table).
    """
    w = DxfWriter(unit, encoding or getattr(ps, "encoding", None))
    sizes = sizes or ps.sizes or sort_sizes(list({p.size for p in ps.pieces}))
    w.add_text((0, -40), "Style Name: %s" % (style or ps.style or "STYLE"))
    w.add_text((0, -50), "Sample Size: %s" % (ps.sample_size or (sizes[len(sizes) // 2] if sizes else "")))
    w.add_text((0, -60), "Units: %s" % ("ENGLISH" if unit == "in" else "METRIC"))
    if with_grade:
        w.add_text((0, -70), "Grade Rule Table: %s" % (ps.grade_table or "DATPM"))
    used = set()
    y = 0.0
    rows = []
    for name in ps.piece_names():
        # every piece of that name (two different pieces may share one name): one row each
        n = max(sum(1 for p in ps.pieces if p.name.upper() == name.upper() and str(p.size) == str(s)) for s in sizes) if sizes else 0
        for k in range(n):
            rows.append([([p for p in ps.pieces if p.name.upper() == name.upper() and str(p.size) == str(s)] + [None] * (k + 1))[k] for s in sizes])
    for row in rows:
        x = 0.0
        row_h = 0.0
        for p in row:
            if p is None:
                continue
            bn = block_name(p.name, p.size, used)
            w.piece_block(bn, p, with_grade=with_grade)
            bb = geom.bbox(p.boundary)
            w.add_insert(bn, (x - bb[0], y - bb[1]))
            x += (bb[2] - bb[0]) + gap
            row_h = max(row_h, bb[3] - bb[1])
        y += row_h + gap
    w.save(path)
    return path


# ---------------------------------------------------------------- graded output (sizes nested, never split)
RULE_TOL_MM = 0.05      # a point gets a rule of its own only when the CAD's proportional
                        # interpolation would put it further than this from where it must be


def corner_keys(pts, turn=None):
    """Corners of an outline: the file's turn points, else vertices sharper than 165 degrees."""
    t = sorted(k for k in (turn or []) if 0 <= k < len(pts))
    if len(t) >= 2:
        return t
    return [k for k in range(len(pts)) if geom.angle_at(pts, k) < 165]


def fewest_keys(pts, vals, sizes, init=(), closed=True, tol=RULE_TOL_MM):
    """The fewest vertices of a line that need a rule so that every other vertex, moved in
    proportion to its arc length between its ruled neighbours (how every CAD system grades a point
    without a rule), lands within tol of where it must be in every size.

    vals: {vertex: {size: (dx, dy)}}. init: vertices that always get a rule (corners, line ends).
    A straight line or a curve that keeps its shape needs no rule between its corners."""
    n = len(pts)
    if n == 0:
        return set()
    keys = {k for k in init if 0 <= k < n}
    if not closed:
        keys |= {0, n - 1}
    if not keys:
        keys = {0}
    cum = geom.cumulative(pts, closed)
    total = cum[n] if closed else cum[-1]
    while True:
        ks = sorted(keys)
        pairs = list(zip(ks, ks[1:] + ([ks[0]] if closed else [])))
        add = []
        for a, b in pairs:
            if closed:
                span = (cum[b] - cum[a]) % total or total
                idx, i = [], (a + 1) % n
                while i != b:
                    idx.append(i)
                    i = (i + 1) % n
            else:
                span = cum[b] - cum[a]
                idx = list(range(a + 1, b))
            worst, at = tol, None
            for i in idx:
                t = (((cum[i] - cum[a]) % total) if closed else (cum[i] - cum[a])) / span if span > 1e-9 else 0.0
                for sz in sizes:
                    va, vb, vi = vals[a][sz], vals[b][sz], vals[i][sz]
                    e = math.hypot(va[0] + (vb[0] - va[0]) * t - vi[0], va[1] + (vb[1] - va[1]) * t - vi[1])
                    if e > worst:
                        worst, at = e, i
            if at is not None:
                add.append(at)
        if not add:
            return keys
        keys |= set(add)


def write_graded(ps, path, unit="in", base=None, style=None, encoding=None, like_rul=None, rule_tol=None):
    """Write a graded pattern the way CAD systems exchange it: ONLY the base size, grade rule numbers
    at the points that need one, plus an ASTM .RUL table next to it (same name). The CAD system reads
    it back as ONE piece per pattern with every size nested on it. A single-size set is written as it is.

    A rule goes ONLY where the CAD cannot work the point out by itself: the corners (turn points)
    of the outline, the ends and corners of internal lines, drill holes, and any other point whose
    move is not the proportional one between its ruled neighbours (beyond RULE_TOL_MM). Curve points,
    points along straight lines and notches that stay in proportion get NO rule, so the CAD shows
    them as ordinary curve points (no square on every point, no slow pattern). Points that move the
    same in every size share ONE rule number.

    rule_tol (mm, default RULE_TOL_MM): how far the CAD's proportional move may put a point
    without a rule. Raise it (0.3) only for a pattern drawn size by size, to drop the rules on its
    curve points; the report is always measured on the file read back.

    Returns (rul path or None, [messages for pieces that cannot be written with rules])."""
    import grade as _g      # here: grade imports this module
    tol = RULE_TOL_MM if rule_tol is None else max(float(rule_tol), 0.005)
    sizes = list(ps.sizes or sort_sizes(list({p.size for p in ps.pieces})))
    if len(sizes) <= 1:
        write_pattern(ps, path, unit=unit, style=style, encoding=encoding)
        return None, []
    base = str(base or ps.sample_size or sizes[len(sizes) // 2])
    if base not in sizes:
        base = sizes[len(sizes) // 2]
    out = PatternSet()
    out.style, out.sample_size, out.sizes = ps.style, base, [base]
    out.encoding = getattr(ps, "encoding", None)
    out.grade_table = getattr(ps, "grade_table", None) or "DATPM"
    rules, fails = {}, []
    by_value = {}           # rounded deltas of every size -> rule number (one number per movement)

    def rule_for(vals):
        key = tuple((round(vals[s][0], 3) + 0.0, round(vals[s][1], 3) + 0.0) for s in sizes)
        if key not in by_value:
            rid = str(len(by_value) + 1)
            by_value[key] = rid
            rules[rid] = {s: vals[s] for s in sizes}
        return by_value[key]
    zero = {s: (0.0, 0.0) for s in sizes}
    for name in ps.piece_names():
        b = ps.get(name, base)
        if b is None:
            fails.append("%s: no base size %s, the piece was not written" % (name, base))
            continue
        q = b.transformed(lambda t: t)
        q.grade = {}
        q.xgrade = {}
        q.notches = [dict(n) for n in b.notches]
        for n in q.notches:
            n.pop("rule", None)
        per = {s: ps.get(name, s) for s in sizes}
        bad = [s for s in sizes if per[s] is not None and len(per[s].boundary) != len(b.boundary)]
        missing = [s for s in sizes if per[s] is None]
        if bad:
            fails.append("%s: sizes %s have a different number of points than the base %s, so they cannot be "
                         "written as grade rules; only the base size was written for this piece. Fix the point "
                         "count in the CAD system" % (name, ", ".join(bad), base))
            out.pieces.append(q)
            continue
        if missing:
            fails.append("%s: sizes %s are missing; they are graded 0 (same as the base)" % (name, ", ".join(missing)))
        dv = lambda p0, p1: (p1[0] - p0[0], p1[1] - p0[1])
        # ---- outline: corners always, other points only where proportion is not enough
        vd = {k: {s: (dv(b.boundary[k], per[s].boundary[k]) if per[s] is not None else (0.0, 0.0)) for s in sizes}
              for k in range(len(b.boundary))}
        keys = fewest_keys(b.boundary, vd, sizes, corner_keys(b.boundary, b.turn), closed=True, tol=tol)
        for k in sorted(keys):
            q.grade[k] = rule_for(vd[k])
        # what the CAD builds from those rules, size by size (notches and free points follow it)
        dl = {s: _g.interpolate_deltas(b.boundary, {k: vd[k][s] for k in keys}) for s in sizes}
        # ---- notches: in proportion along the line unless they move otherwise
        if all(per[s] is None or len(per[s].notches) == len(b.notches) for s in sizes):
            for j, n in enumerate(q.notches):
                vals = {s: (dv(b.notches[j]["pt"], per[s].notches[j]["pt"]) if per[s] is not None else (0.0, 0.0)) for s in sizes}
                ss = b.notches[j].get("s")
                if ss is None:
                    ss = geom.project(b.boundary, b.notches[j]["pt"])[0]
                if any(math.hypot(*geom.sub(vals[s], _g.delta_at_s(b.boundary, dl[s], ss))) > tol for s in sizes):
                    n["rule"] = rule_for(vals)
        # ---- internal lines, drill holes, sew lines
        shape = lambda p: [len(l) for l in p.internal] + [-1] + [len(p.drills)] + [-1] + [len(l) for l in p.sew]
        if not all(per[s] is None or shape(per[s]) == shape(b) for s in sizes):
            fails.append("%s: the internal lines / drill holes / sew lines do not have the same points in every "
                         "size; they were written without rules (the CAD system will move them its own way)" % name)
            out.pieces.append(q)
            continue
        xv = {}
        for key, pt in b.xpoints():
            xv[key] = {s: (dv(pt, per[s].xget(key)) if per[s] is not None else (0.0, 0.0)) for s in sizes}
        # internal lines (pleat lines, pockets...): a rule on EVERY point. CAD systems do not agree on
        # how to move an internal point without a rule (Optitex leaves it where it is, so pleat lines
        # fan out across the sizes); the outline is where the rule-free curve points matter
        for L, line in enumerate(b.internal):
            for V in range(len(line)):
                q.xgrade["i:%d:%d" % (L, V)] = rule_for(xv["i:%d:%d" % (L, V)])
        for I in range(len(b.drills)):
            q.xgrade["d:%d" % I] = rule_for(xv["d:%d" % I])
        for L, (line, cl) in enumerate(zip(b.sew, b.sew_closed or [True] * len(b.sew))):
            vals = {V: xv["s:%d:%d" % (L, V)] for V in range(len(line))}
            closed = bool(cl) and len(line) >= 3
            if closed:
                # the sew corners facing the ruled cut corners, then whatever proportion misses
                init = set()
                for k in keys:
                    cp = geom.corresponding_point(b.boundary, line, k)
                    init.add(min(range(len(line)), key=lambda i: geom.dist(line[i], cp)))
                init |= set(corner_keys(line))
            else:
                init = [0, len(line) - 1] + [k for k in range(1, len(line) - 1) if geom.angle_at(line, k) < 165]
            for V in sorted(fewest_keys(line, vals, sizes, init, closed=closed, tol=tol)):
                q.xgrade["s:%d:%d" % (L, V)] = rule_for(vals[V])
        out.pieces.append(q)
    if like_rul:
        # the customer's own RUL decides the unit of BOTH files and how the table is written: a CAD
        # system that reads the customer's files reads ours the same way
        unit = read_rul(like_rul)["unit"]
    write_pattern(out, path, unit=unit, sizes=[base], with_grade=True, style=style, encoding=encoding)
    rul = os.path.splitext(path)[0] + ".rul"
    if like_rul:
        k = UNIT_MM[unit]
        write_rul_like(like_rul, rul, sizes, base, {r: {sz: (v[0] / k, v[1] / k) for sz, v in vals.items()} for r, vals in rules.items()})
    else:
        write_rul(rul, sizes, base, rules, unit, out.grade_table)
    return rul, fails


def sibling_rul(path):
    """The .rul file next to a DXF with the same name (any letter case), or None."""
    stem = os.path.splitext(os.path.basename(path))[0].lower()
    d = os.path.dirname(os.path.abspath(path))
    try:
        for f in os.listdir(d):
            if f.lower() == stem + ".rul":
                return os.path.join(d, f)
    except OSError:
        pass
    return None


def read_graded(path, rul=None, **kw):
    """Read a pattern; a base-size DXF with a grade rule table (given, or <name>.rul next to it) is
    expanded into every size of the table, the way the CAD system shows it (sizes nested on one piece)."""
    ps = read_pattern(path, rul=rul, **kw)
    rul = rul or sibling_rul(path)
    if rul and len(ps.sizes) <= 1 and any(p.grade for p in ps.pieces):
        import grade  # here: grade imports this module
        info = read_rul(rul, kw.get("units") or ps.source_unit)
        if len(info["sizes"]) > 1:
            out = grade.expand_rul(ps, info["rules_mm"], info["sizes"], info["sample"] or ps.sample_size)
            out.meta = dict(ps.meta, rul=rul)
            out.source_unit, out.units_note, out.encoding = ps.source_unit, ps.units_note, getattr(ps, "encoding", None)
            out.grade_table = info.get("table") or getattr(ps, "grade_table", None)
            out.warnings = list(ps.warnings) + list(out.warnings)
            return out
    return ps


# ---------------------------------------------------------------- write in the customer's own format
_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def _rul_layout(path):
    """The customer's RUL file cut into header lines, rule blocks and tail, with its number format."""
    raw = open(path, "rb").read().decode("latin-1")
    nl = "\r\n" if "\r\n" in raw else "\n"
    head, blocks, tail = [], [], []
    cur = None
    for l in raw.splitlines():
        u = l.strip().upper()
        if cur == "tail":
            tail.append(l)
        elif u.startswith("RULE"):
            m = re.findall(r"[-+]?\d+", l.split(":", 1)[-1])
            cur = {"head": l, "rid": m[-1] if m else str(len(blocks) + 1), "vals": []}
            blocks.append(cur)
        elif u.startswith("END") and blocks:
            tail.append(l)
            cur = "tail"
        elif cur is None:
            head.append(l)
        else:
            cur["vals"].append(l)
    fmt = {"dec": 2, "inner": ",", "outer": " ", "indent": "", "per_line": 0}
    for b in blocks:
        for l in b["vals"]:
            ms = list(re.finditer(r"(%s)(\s*,\s*)(%s)" % (_NUM, _NUM), l))
            if not ms:
                continue
            tok = ms[0].group(1)
            fmt["dec"] = len(tok.split(".")[1]) if "." in tok else 0
            fmt["inner"] = ms[0].group(2)
            fmt["indent"] = l[:ms[0].start()]
            if len(ms) > 1:
                fmt["outer"] = l[ms[0].end():ms[1].start()]
            break
        else:
            continue
        break
    multi = [b for b in blocks if len([l for l in b["vals"] if l.strip()]) > 1]
    if multi:
        fmt["per_line"] = max(len(re.findall(r"%s\s*,\s*%s" % (_NUM, _NUM), multi[0]["vals"][0])), 1)
    return {"nl": nl, "head": head, "blocks": blocks, "tail": tail or ["END"], "fmt": fmt}


def _rul_lines(vals, fmt):
    """Value lines of one rule, [(dx, dy) per size] in file units, written the customer's way."""
    d = fmt["dec"]
    one = lambda v: "%.*f" % (d, 0.0 if abs(round(v, d)) < 0.5 * 10 ** -d else v)
    pairs = ["%s%s%s" % (one(a), fmt["inner"], one(b)) for a, b in vals]
    k = fmt["per_line"] or len(pairs) or 1
    return [fmt["indent"] + fmt["outer"].join(pairs[i:i + k]) for i in range(0, len(pairs), k)] or [fmt["indent"]]


def rewrite_rul(template, out, sizes, rules, keep_sizes):
    """Write `out` as a copy of the customer's RUL `template`: same header, same rule numbers, same
    number format; only the values of the rules in `rules` ({rid: {size: (dx, dy)}}, FILE units)
    that really changed are rewritten, new rule numbers are added at the end. keep_sizes: the size
    list is the template's (else the SIZE LIST / NUMBER OF SIZES lines are rewritten)."""
    L = _rul_layout(template)
    fmt = L["fmt"]
    tol = 0.5 * 10 ** -fmt["dec"] + 1e-9
    lines = []
    for l in L["head"]:
        u = l.strip().upper()
        if not keep_sizes and u.startswith("NUMBER OF SIZES"):
            l = l.split(":", 1)[0] + ": %d" % len(sizes)
        elif not keep_sizes and u.startswith("SIZE LIST"):
            l = l.split(":", 1)[0] + ": " + " ".join(sizes)
        lines.append(l)
    seen = set()
    for b in L["blocks"]:
        rid = b["rid"]
        seen.add(rid)
        old = [float(x) for x in re.findall(_NUM, " ".join(b["vals"]))]
        new = rules.get(rid)
        if new is None and keep_sizes:
            lines += [b["head"]] + b["vals"]
            continue
        if new is None:     # a rule no point uses: carried on as it is, a new size repeats the nearest one
            tsz = next((l.split(":", 1)[-1].split() for l in L["head"] if l.strip().upper().startswith("SIZE LIST")), [])
            have = {t: (old[2 * i], old[2 * i + 1]) for i, t in enumerate(tsz) if 2 * i + 1 < len(old)}
            new = {}
            for i, sz in enumerate(sizes):
                near = sorted((abs(i - j), sizes[j]) for j in range(len(sizes)) if sizes[j] in have)
                new[sz] = have[near[0][1]] if near else (0.0, 0.0)
        vals = [new.get(s) for s in sizes]
        if keep_sizes and len(old) == 2 * len(sizes) and all(
                v is None or (abs(v[0] - old[2 * i]) <= tol and abs(v[1] - old[2 * i + 1]) <= tol) for i, v in enumerate(vals)):
            lines += [b["head"]] + b["vals"]
            continue
        lines.append(b["head"])
        lines += _rul_lines([v if v is not None else (0.0, 0.0) for v in vals], fmt)
    proto = L["blocks"][0]["head"] if L["blocks"] else "RULE: DELTA 1"
    for rid in sorted((r for r in rules if r not in seen), key=lambda r: (len(r), r)):
        m = list(re.finditer(r"[-+]?\d+", proto))
        lines.append(proto[:m[-1].start()] + rid + proto[m[-1].end():] if m else "RULE: DELTA %s" % rid)
        lines += _rul_lines([rules[rid].get(s, (0.0, 0.0)) for s in sizes], fmt)
    lines += L["tail"]
    with open(out, "wb") as f:
        f.write((L["nl"].join(lines) + L["nl"]).encode("latin-1", errors="replace"))
    return fmt


def write_rul_like(template, out, sizes, sample, rules):
    """A NEW rule table (rules {rid: {size: (dx, dy)}} in FILE units) written exactly the way the
    customer's RUL `template` is written: its header lines (version, product, units...), its number
    format, values per line, line ends. Only SIZE LIST / NUMBER OF SIZES / SAMPLE SIZE are set."""
    L = _rul_layout(template)
    fmt = L["fmt"]
    lines = []
    for l in L["head"]:
        u = l.strip().upper()
        if u.startswith("NUMBER OF SIZES"):
            l = l.split(":", 1)[0] + ": %d" % len(sizes)
        elif u.startswith("SIZE LIST"):
            l = l.split(":", 1)[0] + ": " + " ".join(sizes)
        elif u.startswith("SAMPLE SIZE") or u.startswith("BASE SIZE"):
            l = l.split(":", 1)[0] + ": " + str(sample)
        lines.append(l)
    proto = L["blocks"][0]["head"] if L["blocks"] else "RULE: DELTA 1"
    m = list(re.finditer(r"[-+]?\d+", proto))
    for rid in sorted(rules, key=lambda r: (int(r) if re.fullmatch(r"\d+", str(r)) else 10 ** 9, str(r))):
        lines.append(proto[:m[-1].start()] + rid + proto[m[-1].end():] if m else "RULE: DELTA %s" % rid)
        lines += _rul_lines([rules[rid].get(sz, (0.0, 0.0)) for sz in sizes], fmt)
    lines += L["tail"]
    with open(out, "wb") as f:
        f.write((L["nl"].join(lines) + L["nl"]).encode("latin-1", errors="replace"))


def _dxf_scan(raw):
    """Pairs of a DXF text with what the patcher needs: text entities with their block and place."""
    lines = raw.splitlines(keepends=True)
    n = len(lines) // 2
    ents, endblk = [], {}
    section, block, cur, prev = None, None, None, (None, None)
    for i in range(n):
        c = lines[2 * i].strip()
        v = lines[2 * i + 1].rstrip("\r\n")
        if c == "0":
            if cur is not None:
                cur["end"] = i
                ents.append(cur)
            cur = None
            vs = v.strip()
            if vs == "ENDBLK":
                endblk[block] = i
                block = None
            elif vs not in ("SECTION", "ENDSEC", "EOF"):
                cur = {"type": vs, "start": i, "block": block, "section": section, "x": None, "y": None, "text": [], "name": None,
                       "layer": None}
        elif c == "2" and prev == ("0", "SECTION"):
            section = v.strip()
        elif cur is not None:
            if c == "2" and cur["type"] == "BLOCK" and cur["name"] is None:
                cur["name"] = v.strip()
                block = v.strip()
                cur["block"] = block
            elif c == "2" and cur["type"] == "INSERT":
                cur["name"] = v.strip()
                cur["name_line"] = 2 * i + 1
            elif c == "8" and cur["layer"] is None:
                cur["layer"] = v.strip()
            elif c == "10" and cur["x"] is None:
                cur["x"] = float(v)
            elif c == "20" and cur["y"] is None:
                cur["y"] = float(v)
            elif c in ("1", "3") and cur["type"] in ("TEXT", "MTEXT", "ATTRIB", "ATTDEF"):
                cur["text"].append(2 * i + 1)
        prev = (c, v.strip())
    if cur is not None:
        cur["end"] = n
        ents.append(cur)
    return lines, ents, endblk


def patch_dxf(template, out, relabel, add, rename, encoding=None, layer_map=None):
    """Copy the customer's DXF to `out`, changing only text: grade rule labels '# n' (relabel:
    [(block, (x, y) file units, old rid, new rid, kind)]), new rule labels cloned from an existing one
    (add: [(block, (x, y), rid, kind)]) and piece names (rename: {block: new name}). kind is the kind
    of point the label is for ("v" cut line, "n" notch, "i" internal, "d" drill, "s" sew): a label of
    that layer is preferred, so a label never lands on another kind of point. Geometry is never
    touched. Returns notes for what could not be done."""
    kind_of = lambda e: _label_kind(classify_layer(e.get("layer") or "0", layer_map))
    raw = open(template, "rb").read().decode("latin-1")
    lines, ents, endblk = _dxf_scan(raw)
    notes = []
    enc = encoding if encoding and encoding not in ("utf-8",) else None
    rid_of = lambda e, L: (lines[L].strip()[1:].strip().split() or [""])[0] if lines[L].strip().startswith("#") else None
    labels = [(e, L) for e in ents if e["type"] == "TEXT" for L in e["text"][:1] if rid_of(e, L) is not None]
    used = set()
    for block, (x, y), old, new, kind in relabel:
        cands = [(e, L) for e, L in labels if e["block"] == block and rid_of(e, L) == old and L not in used and e["x"] is not None]
        own = [c for c in cands if kind_of(c[0]) == kind]
        if own and min(math.hypot(e["x"] - x, e["y"] - y) for e, L in own) <= min(math.hypot(e["x"] - x, e["y"] - y) for e, L in cands) + 1e-3:
            cands = own
        if not cands:
            notes.append("rule label # %s of block %s not found: rule %s not split" % (old, block, old))
            continue
        e, L = min(cands, key=lambda t: math.hypot(t[0]["x"] - x, t[0]["y"] - y))
        used.add(L)
        end = lines[L][len(lines[L].rstrip("\r\n")):]
        lines[L] = re.sub(r"(#\s*)\S+", lambda m: m.group(1) + new, lines[L].rstrip("\r\n"), count=1) + end
    inserts = {}
    for block, (x, y), rid, kind in add:
        src = [(e, L) for e, L in labels if e["block"] == block] or labels
        if not src:
            notes.append("no grade rule label in the file to copy: rule %s not added" % rid)
            continue
        e, L = next(((e2, L2) for e2, L2 in src if kind_of(e2) == kind), src[0])
        layer = None
        if kind_of(e) != kind:
            # no label of that layer to copy: put the copy on the layer of that kind of point
            layer = next((e2["layer"] for e2 in ents if e2["block"] == block and e2.get("layer") and
                          _label_kind(classify_layer(e2["layer"], layer_map)) == kind), None)
        nl = lines[0][len(lines[0].rstrip("\r\n")):] or "\n"
        body = []
        for i in range(e["start"], e["end"]):
            c, v = lines[2 * i], lines[2 * i + 1]
            cs = c.strip()
            if cs in ("10", "11"):
                v = "%.4f" % x + nl
            elif cs in ("20", "21"):
                v = "%.4f" % y + nl
            elif 2 * i + 1 == L:
                v = re.sub(r"(#\s*)\S+", lambda m: m.group(1) + rid, v.rstrip("\r\n"), count=1) + nl
            elif cs == "5":         # handle: let the CAD give a new one
                continue
            elif cs == "8" and layer:
                v = layer + nl
            body += [c, v]
        at = e["end"] if e["block"] == block else endblk.get(block)
        if at is None:
            notes.append("block %s not found: rule %s not added" % (block, rid))
            continue
        inserts.setdefault(at, []).extend(body)
    for block, name in rename.items():
        nm = name.encode(enc or "latin-1", errors="replace").decode("latin-1") if enc else name.encode("ascii", "replace").decode("ascii")
        hit = False
        for e in ents:
            if e["block"] != block or e["type"] not in ("TEXT", "MTEXT"):
                continue
            for L in e["text"]:
                s = lines[L].rstrip("\r\n")
                if re.search(r"(?i)piece\s*name\s*:", s):
                    end = lines[L][len(s):]
                    lines[L] = re.sub(r"(?i)(piece\s*name\s*:\s*)([^\\]*)", lambda m: m.group(1) + nm, s, count=1) + end
                    hit = True
        if not hit:
            notes.append("block %s has no 'Piece Name:' text: name kept in the file" % block)
    out_lines = []
    n = len(lines) // 2
    for i in range(n):
        if i in inserts:
            out_lines += inserts[i]
        out_lines += [lines[2 * i], lines[2 * i + 1]]
    out_lines += lines[2 * n:]
    with open(out, "wb") as f:
        f.write("".join(out_lines).encode("latin-1", errors="replace"))
    return notes


def write_like(ps, out_dxf, template_dxf, template_rul, file_unit, base=None, tol_mm=0.02, layer_map=None, keep_mm=0.1):
    """Write the graded pattern ps in the CUSTOMER'S OWN FORMAT: a copy of template_dxf (the base size
    the customer sent, geometry untouched) + a copy of template_rul with only the changed rule values
    rewritten. Every point keeps its rule number; a rule shared by points that now move differently
    is split (new number); a point with no rule that no longer follows its neighbours gets one.
    A rule value that moved less than keep_mm from the customer's is written as the customer's
    (unchanged digits). Returns (rul path, notes, summary) or None when ps does not fit the template
    (then use write_graded)."""
    import grade as _g
    info = read_rul(template_rul, file_unit)
    sizes = list(ps.sizes)
    base = str(base or ps.sample_size)
    if not info["sizes"] or str(info["sample"] or base) != base:
        return None
    k = UNIT_MM[file_unit]
    L = _rul_layout(template_rul)
    tol = max(0.5 * 10 ** -L["fmt"]["dec"], tol_mm / k)
    old = info["rules"]                     # file units
    keep_sizes = sizes == list(info["sizes"])
    want = {}                               # rid -> [(owner, {size: (dx, dy)})]
    adds, owners = [], []
    for name in ps.piece_names():
        b = ps.get(name, base)
        if b is None or b.block is None:
            return None
        per = {s: ps.get(name, s) for s in sizes}
        if any(p is not None and (len(p.boundary) != len(b.boundary) or len(p.notches) != len(b.notches) or
                                  [k for k, _ in p.xpoints()] != [k for k, _ in b.xpoints()]) for p in per.values()):
            return None
        d = lambda q0, q1: ((q1[0] - q0[0]) / k, (q1[1] - q0[1]) / k)
        vd = {i: {s: (d(b.boundary[i], p.boundary[i]) if p is not None else (0.0, 0.0)) for s, p in per.items()} for i in range(len(b.boundary))}
        snap = keep_mm / k

        def keep_old(rid, vals):
            ov = old.get(rid) or {}
            return {s: (ov[s] if s in ov and math.hypot(ov[s][0] - v[0], ov[s][1] - v[1]) <= snap else v) for s, v in vals.items()}
        for i, rid in b.grade.items():
            vd[i] = keep_old(rid, vd[i])
            want.setdefault(rid, []).append((("v", name, i, b.block, b.boundary[i]), vd[i]))
        for j, nn in enumerate(b.notches):
            if nn.get("rule"):
                nd = keep_old(nn["rule"], {s: (d(nn["pt"], p.notches[j]["pt"]) if p is not None else (0.0, 0.0)) for s, p in per.items()})
                want.setdefault(nn["rule"], []).append((("n", name, j, b.block, nn["pt"]), nd))
        for key, rid in b.xgrade.items():
            xv = keep_old(rid, {s: (d(b.xget(key), p.xget(key)) if p is not None else (0.0, 0.0)) for s, p in per.items()})
            want.setdefault(rid, []).append(((key[0], name, key, b.block, b.xget(key)), xv))
        # points without a rule: the CAD moves them in proportion between their ruled neighbours
        if any(any(abs(v[0]) > tol or abs(v[1]) > tol for v in vd[i].values()) for i in vd):
            free = [i for i in range(len(b.boundary)) if i not in b.grade]
            if free:
                miss = []
                for s in sizes:
                    ip = _g.interpolate_deltas(b.boundary, {i: vd[i][s] for i in b.grade}) if b.grade else [(0.0, 0.0)] * len(b.boundary)
                    miss += [i for i in free if math.hypot(ip[i][0] - vd[i][s][0], ip[i][1] - vd[i][s][1]) > snap]
                for i in sorted(set(miss)):
                    adds.append((name, i, b.block, b.boundary[i], vd[i]))
        owners.append(name)
    nums = [int(r) for r in list(old) + list(want) if re.fullmatch(r"\d+", str(r))]
    nxt = [max(nums or [0]) + 1]

    def new_id():
        nxt[0] += 1
        return str(nxt[0] - 1)
    same = lambda a, c: all(abs(a[s][0] - c[s][0]) <= tol and abs(a[s][1] - c[s][1]) <= tol for s in sizes)
    rules, relabel, summary = {}, [], {"changed": [], "split": [], "added": []}
    for rid, users in want.items():
        groups = []
        for u, vals in users:
            for g in groups:
                if same(g[0], vals):
                    g[1].append(u)
                    break
            else:
                groups.append([vals, [u]])
        ov = old.get(rid)
        orig = {s: ov.get(s, (0.0, 0.0)) for s in sizes} if ov else None
        keep = next((g for g in groups if orig and same(g[0], orig)), None) or max(groups, key=lambda g: len(g[1]))
        for g in groups:
            r = rid if g is keep else new_id()
            rules[r] = g[0]
            if g is not keep:
                for kind, name, i, block, pt in g[1]:
                    relabel.append((block, (pt[0] / k, pt[1] / k), rid, r, kind))
                summary["split"].append((rid, r, [(u[1], u[0], u[2]) for u in g[1]]))
        if orig and not same(keep[0], orig):
            summary["changed"].append((rid, [(u[1], u[0], u[2]) for u in keep[1]], orig, keep[0]))
    add = []
    for name, i, block, pt, vals in adds:
        r = new_id()
        rules[r] = vals
        add.append((block, (pt[0] / k, pt[1] / k), r, "v"))
        summary["added"].append((r, name, i))
    rename = {}
    tps = read_pattern(template_dxf, layer_map=layer_map, units=file_unit, encoding=getattr(ps, "encoding", None))
    tname = {p.block: p.name for p in tps.pieces}
    for name in owners:
        b = ps.get(name, base)
        if tname.get(b.block) not in (None, name):
            rename[b.block] = name
    rul = os.path.splitext(out_dxf)[0] + ".rul"
    rewrite_rul(template_rul, rul, sizes, rules, keep_sizes)
    notes = patch_dxf(template_dxf, out_dxf, relabel, add, rename, getattr(ps, "encoding", None), layer_map)
    summary["renamed"] = rename
    return rul, notes, summary
