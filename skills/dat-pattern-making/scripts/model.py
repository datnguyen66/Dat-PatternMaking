"""Pattern data model: pieces, pattern sets, units. Pure standard library."""
import json
import math

import geom

UNIT_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "inch": 25.4, "m": 1000.0}


def to_mm(v, unit):
    return v * UNIT_MM[norm_unit(unit)]


def from_mm(v, unit):
    return v / UNIT_MM[norm_unit(unit)]


def norm_unit(u):
    u = (u or "mm").strip().lower().replace('"', "in")
    if u in ("inch", "inches", "in", "english", "imperial", "''"):
        return "in"
    if u in ("cm", "centimeter", "centimetre"):
        return "cm"
    if u in ("mm", "millimeter", "millimetre", "metric"):
        return "mm"
    if u == "m":
        return "m"
    raise ValueError("unknown unit: %s" % u)


def fmt(v, unit, nd=None):
    if v is None:
        return "-"
    u = norm_unit(unit)
    if nd is None:
        nd = {"mm": 1, "cm": 2, "in": 3, "m": 4}[u]
    return ("%." + str(nd) + "f") % from_mm(v, u)


class Piece:
    """One pattern piece in one size. Coordinates in mm."""

    def __init__(self, name, size="", boundary=None):
        self.name = name
        self.size = size
        self.boundary = boundary or []
        self.turn = set()        # vertex indices that are turn (corner) points
        self.xturn = None        # turn points of internal / sew lines ("i:L:V", "s:L:V"); None = the
                                 # file marks no point type on its lines (then none is written)
        self.grade = {}          # vertex index -> grade rule id (str)
        self.xgrade = {}         # other graded points -> rule id: "i:L:V" internal line L vertex V,
                                 # "d:I" drill I, "s:L:V" sew line L vertex V
        self.notches = []        # dicts {pt, s, type, rule, inward}
        self.sew = []            # list of polylines (list of pts), closed if first==last or flagged
        self.sew_closed = []     # parallel flags
        self.internal = []       # list of polylines
        self.cutouts = []        # list of closed polylines
        self.drills = []         # list of pts
        self.grain = None        # (p0, p1)
        self.mirror = None       # (p0, p1)
        self.texts = []          # raw strings
        self.annotations = []    # layer 15 text
        self.labels = []         # free texts of the file on the piece: [pt, text, height, rotation, layer],
                                 # written back where they were (a "topstitch 2in" note, an elastic length)
        self.qty = ""
        self.material = ""
        self.category = ""
        self.rotation = ""
        self.block = ""
        self.warnings = []
        self.extra = {}          # other key: value texts

    # ---- graded points other than the outline and notches
    def xpoints(self):
        """(key, point) of every internal line vertex, drill and sew line vertex (keys as in xgrade)."""
        for L, l in enumerate(self.internal):
            for V, q in enumerate(l):
                yield "i:%d:%d" % (L, V), q
        for I, q in enumerate(self.drills):
            yield "d:%d" % I, q
        for L, l in enumerate(self.sew):
            for V, q in enumerate(l):
                yield "s:%d:%d" % (L, V), q

    def xget(self, key):
        t = key.split(":")
        if t[0] == "i":
            return self.internal[int(t[1])][int(t[2])]
        if t[0] == "d":
            return self.drills[int(t[1])]
        return self.sew[int(t[1])][int(t[2])]

    # ---- geometry helpers
    def perimeter(self):
        return geom.polyline_length(self.boundary, True)

    def area(self):
        return geom.area(self.boundary)

    def grain_angle(self):
        """Angle (radians) to rotate the piece so its grain line points along +Y."""
        if not self.grain:
            return 0.0
        (x0, y0), (x1, y1) = self.grain
        ang = math.atan2(y1 - y0, x1 - x0)
        rot = math.pi / 2 - ang
        # choose the sign of the grain so the rotation stays within +-90 degrees
        while rot > math.pi:
            rot -= 2 * math.pi
        while rot < -math.pi:
            rot += 2 * math.pi
        if rot > math.pi / 2:
            rot -= math.pi
        elif rot < -math.pi / 2:
            rot += math.pi
        return rot

    def to_frame(self, p, frame="grain"):
        if frame != "grain":
            return p
        return geom.rotate(p, self.grain_angle())

    def from_frame(self, p, frame="grain"):
        if frame != "grain":
            return p
        return geom.rotate(p, -self.grain_angle())

    def framed_boundary(self, frame="grain"):
        return [self.to_frame(p, frame) for p in self.boundary]

    def recompute_notch_params(self):
        for n in self.notches:
            s, q, d, _ = geom.project(self.boundary, n["pt"])
            n["s"] = s
            n["off"] = d
        self.notches.sort(key=lambda n: n["s"])

    def transformed(self, fn):
        """Copy of the piece with fn applied to every coordinate."""
        p = Piece(self.name, self.size, [fn(q) for q in self.boundary])
        p.turn = set(self.turn)
        p.xturn = None if self.xturn is None else set(self.xturn)
        p.grade = dict(self.grade)
        p.xgrade = dict(self.xgrade)
        p.notches = [dict(n, pt=fn(n["pt"])) for n in self.notches]
        p.sew = [[fn(q) for q in l] for l in self.sew]
        p.sew_closed = list(self.sew_closed)
        p.internal = [[fn(q) for q in l] for l in self.internal]
        p.cutouts = [[fn(q) for q in l] for l in self.cutouts]
        p.drills = [fn(q) for q in self.drills]
        if self.labels:
            o = fn((0.0, 0.0))
            k = geom.dist(o, fn((1.0, 0.0))) or 1.0
            p.labels = [[fn(l[0]), l[1], l[2] * k if abs(k - 1) > 0.5 else l[2], l[3], l[4]] for l in self.labels]
        p.grain = (fn(self.grain[0]), fn(self.grain[1])) if self.grain else None
        p.mirror = (fn(self.mirror[0]), fn(self.mirror[1])) if self.mirror else None
        for k in ("texts", "annotations", "qty", "material", "category", "rotation", "block", "extra"):
            v = getattr(self, k)
            setattr(p, k, list(v) if isinstance(v, list) else (dict(v) if isinstance(v, dict) else v))
        p.recompute_notch_params()
        return p

    # ---- serialisation
    def to_json(self):
        r = lambda pt: [round(pt[0], 4), round(pt[1], 4)]
        return {
            "name": self.name, "size": self.size, "qty": self.qty, "material": self.material,
            "category": self.category, "rotation": self.rotation, "block": self.block,
            "boundary": [r(p) for p in self.boundary],
            "turn": sorted(self.turn),
            "xturn": None if self.xturn is None else sorted(self.xturn),
            "grade": {str(k): v for k, v in sorted(self.grade.items())},
            "xgrade": dict(sorted(self.xgrade.items())),
            "notches": [{"pt": r(n["pt"]), "type": n.get("type", "slit"), "rule": n.get("rule")} for n in self.notches],
            "sew": [[r(p) for p in l] for l in self.sew], "sew_closed": self.sew_closed,
            "internal": [[r(p) for p in l] for l in self.internal],
            "cutouts": [[r(p) for p in l] for l in self.cutouts],
            "drills": [r(p) for p in self.drills],
            "grain": [r(self.grain[0]), r(self.grain[1])] if self.grain else None,
            "mirror": [r(self.mirror[0]), r(self.mirror[1])] if self.mirror else None,
            "texts": self.texts, "annotations": self.annotations, "extra": self.extra,
            "labels": [[r(l[0]), l[1], l[2], l[3], l[4]] for l in self.labels],
        }

    @staticmethod
    def from_json(d):
        t = lambda a: (float(a[0]), float(a[1]))
        p = Piece(d["name"], d.get("size", ""), [t(q) for q in d["boundary"]])
        p.turn = set(d.get("turn", []))
        p.xturn = None if d.get("xturn") is None else set(d["xturn"])
        p.grade = {int(k): str(v) for k, v in d.get("grade", {}).items()}
        p.xgrade = {str(k): str(v) for k, v in d.get("xgrade", {}).items()}
        p.notches = [{"pt": t(n["pt"]), "type": n.get("type", "slit"), "rule": n.get("rule")} for n in d.get("notches", [])]
        p.sew = [[t(q) for q in l] for l in d.get("sew", [])]
        p.sew_closed = d.get("sew_closed", [True] * len(p.sew))
        p.internal = [[t(q) for q in l] for l in d.get("internal", [])]
        p.cutouts = [[t(q) for q in l] for l in d.get("cutouts", [])]
        p.drills = [t(q) for q in d.get("drills", [])]
        p.grain = (t(d["grain"][0]), t(d["grain"][1])) if d.get("grain") else None
        p.mirror = (t(d["mirror"][0]), t(d["mirror"][1])) if d.get("mirror") else None
        for k in ("qty", "material", "category", "rotation", "block"):
            setattr(p, k, d.get(k, ""))
        p.texts = d.get("texts", [])
        p.annotations = d.get("annotations", [])
        p.labels = [[t(l[0]), l[1], l[2], l[3], l[4]] for l in d.get("labels", [])]
        p.extra = d.get("extra", {})
        p.recompute_notch_params()
        return p


class PatternSet:
    """All pieces of a style, in one or many sizes."""

    def __init__(self):
        self.style = ""
        self.sample_size = ""
        self.sizes = []           # ordered size labels
        self.pieces = []          # list of Piece
        self.units_note = ""      # how the unit was decided
        self.source_unit = "mm"
        self.grade_table = ""
        self.warnings = []
        self.rules = None         # {rule_id: {size: (dx, dy)}} in mm, from a RUL file
        self.meta = {}
        self.encoding = None      # text encoding of the source DXF (kept when writing)

    def piece_names(self):
        seen = []
        for p in self.pieces:
            if p.name not in seen:
                seen.append(p.name)
        return seen

    def get(self, name, size):
        for p in self.pieces:
            if p.name.upper() == name.upper() and (size is None or str(p.size) == str(size)):
                return p
        return None

    def by_name(self, name):
        return [p for p in self.pieces if p.name.upper() == name.upper()]

    def order_sizes(self, known=None):
        found = []
        for p in self.pieces:
            if p.size not in found:
                found.append(p.size)
        if known:
            ordered = [s for s in known if s in found] + [s for s in found if s not in known]
        else:
            ordered = sort_sizes(found)
        self.sizes = ordered
        return ordered

    def to_json(self):
        return {"style": self.style, "sample_size": self.sample_size, "sizes": self.sizes,
                "units": "mm", "source_unit": self.source_unit, "grade_table": self.grade_table,
                "warnings": self.warnings, "meta": self.meta, "encoding": self.encoding,
                "rules": {k: {s: list(v) for s, v in d.items()} for k, d in (self.rules or {}).items()} or None,
                "pieces": [p.to_json() for p in self.pieces]}

    @staticmethod
    def from_json(d):
        ps = PatternSet()
        ps.style = d.get("style", "")
        ps.sample_size = d.get("sample_size", "")
        ps.sizes = d.get("sizes", [])
        ps.source_unit = d.get("source_unit", "mm")
        ps.grade_table = d.get("grade_table", "")
        ps.warnings = d.get("warnings", [])
        ps.meta = d.get("meta", {})
        ps.encoding = d.get("encoding")
        if d.get("rules"):
            ps.rules = {k: {s: tuple(v) for s, v in r.items()} for k, r in d["rules"].items()}
        ps.pieces = [Piece.from_json(x) for x in d["pieces"]]
        if not ps.sizes:
            ps.order_sizes()
        return ps

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_json(), f, ensure_ascii=False, indent=1)

    @staticmethod
    def load(path):
        with open(path, encoding="utf-8") as f:
            return PatternSet.from_json(json.load(f))


ALPHA_ORDER = ["XXXS", "3XS", "XXS", "2XS", "XS", "S", "M", "L", "XL", "XXL", "2XL", "XXXL", "3XL",
               "4XL", "XXXXL", "5XL", "6XL"]


def size_key(s):
    u = str(s).strip().upper()
    if u in ALPHA_ORDER:
        idx = ALPHA_ORDER.index(u)
        # equivalent aliases share a rank
        rank = {"XXXS": 0, "3XS": 0, "XXS": 1, "2XS": 1, "XS": 2, "S": 3, "M": 4, "L": 5, "XL": 6,
                "XXL": 7, "2XL": 7, "XXXL": 8, "3XL": 8, "4XL": 9, "XXXXL": 9, "5XL": 10, "6XL": 11}[u]
        return (0, rank, u)
    import re
    m = re.match(r"^(\d+(?:\.\d+)?)", u)
    if m:
        return (1, float(m.group(1)), u)
    return (2, 0, u)


def sort_sizes(sizes):
    return sorted(sizes, key=size_key)


# ---------------------------------------------------------------- display in the customer's unit
def frac(v, den=16, signed=False):
    """Inch value as a garment fraction: 20.5 -> '20 1/2', -0.0625 -> '-1/16' (nearest 1/den)."""
    if v is None:
        return "-"
    n = int(round(abs(v) * den))
    whole, r = divmod(n, den)
    g = math.gcd(r, den) if r else den
    s = str(whole) if whole else ""
    if r:
        s += (" " if whole else "") + "%d/%d" % (r // g, den // g)
    if not s:
        return "0"
    if v < 0:
        return "-" + s
    return ("+" + s) if signed else s


def show(mm, unit, den=16, signed=False):
    """A length in the spec unit: inch as a fraction, cm/mm as a short decimal."""
    if mm is None:
        return "-"
    u = norm_unit(unit)
    v = from_mm(mm, u)
    if u == "in":
        return frac(v, den, signed)
    s = ("%+.2f" if signed else "%.2f") % v if u == "cm" else ("%+.1f" if signed else "%.1f") % v
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("+0", "-0", "") else s


def show_spec(raw, value, unit, den=16):
    """A spec cell as the customer wrote it; a decimal inch from Excel (20.5) becomes 20 1/2."""
    if value is None:
        return "-"
    raw = str(raw if raw is not None else "").strip()
    if norm_unit(unit) == "in":
        if "/" in raw or any(ch in raw for ch in "¼½¾⅛⅜⅝⅞"):
            return raw
        return frac(value, max(den, 64)) if abs(value * den - round(value * den)) > 1e-6 else frac(value, den)
    return raw or ("%g" % value)
