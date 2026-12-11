"""Measure a pattern against a customer spec: named points, measurement operations, POM values,
spec comparison with shrinkage and tolerances, seam walking. Pure standard library.

The POM map (JSON) says how each point of measure (POM) of the finished garment is obtained from
the pattern pieces. See references/pom-map-format.md.
"""
import fnmatch
import json
import math

import geom
from model import to_mm, from_mm, norm_unit

DIRECTIONS = {
    "top": (0, 1), "bottom": (0, -1), "left": (-1, 0), "right": (1, 0),
    "top-left": (-1, 1), "top-right": (1, 1), "bottom-left": (-1, -1), "bottom-right": (1, -1),
}


class MapError(Exception):
    pass


def load_map(path):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    m.setdefault("unit", "cm")
    m.setdefault("frame", "grain")
    m.setdefault("points", {})
    m.setdefault("poms", {})
    m.setdefault("seams", [])
    m.setdefault("aliases", {})
    return m


class Resolver:
    """Resolves named points and measurement terms on every size of a pattern set."""

    def __init__(self, ps, pmap):
        self.ps = ps
        self.m = pmap
        self.unit = norm_unit(pmap.get("unit", "cm"))
        self.frame = pmap.get("frame", "grain")
        self.base = str(pmap.get("base_size") or ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else ""))
        if self.base not in ps.sizes and ps.sizes:
            self.base = ps.sizes[len(ps.sizes) // 2]
        self.cache = {}
        self.fcache = {}
        self.notes = []

    # ---- pieces
    def piece_name(self, alias):
        real = self.m.get("aliases", {}).get(alias, alias)
        names = self.ps.piece_names()
        for n in names:
            if n.upper() == real.upper():
                return n
        for p in self.ps.pieces:   # name before translation (前片), see names.py
            if str(p.extra.get("original_name", "")).upper() == str(real).upper():
                return p.name
        hits = [n for n in names if fnmatch.fnmatch(n.upper(), real.upper())]
        if len(hits) == 1:
            return hits[0]
        if not hits:
            raise MapError("piece '%s' not found (pieces: %s)" % (real, ", ".join(names)))
        raise MapError("piece pattern '%s' matches several pieces: %s" % (real, ", ".join(hits)))

    def framed(self, alias, size):
        key = (alias, size)
        if key in self.fcache:
            return self.fcache[key]
        name = self.piece_name(alias)
        p = self.ps.get(name, size)
        if p is None:
            raise MapError("piece %s has no size %s" % (name, size))
        fr = self.frame if p.grain or self.frame != "grain" else "dxf"
        f = {"piece": p, "pts": p.framed_boundary(fr), "frame": fr}
        f["notches"] = sorted(({"pt": p.to_frame(n["pt"], fr), "s": geom.project(f["pts"], p.to_frame(n["pt"], fr))[0],
                                "rule": n.get("rule")} for n in p.notches), key=lambda n: n["s"])
        f["sew"] = None
        self.fcache[key] = f
        return f

    def sew_polygon(self, alias, size):
        f = self.framed(alias, size)
        if f["sew"] is not None:
            return f["sew"]
        p = f["piece"]
        closed = [l for l, c in zip(p.sew, p.sew_closed or [True] * len(p.sew)) if c and len(l) >= 3]
        if closed:
            best = max(closed, key=geom.area)
            f["sew"] = [p.to_frame(q, f["frame"]) for q in best]
            f["sew_src"] = "sew line (layer 14)"
        else:
            sa = self.seam_allowance(alias)
            if sa is None:
                raise MapError("piece %s has no closed sew line and no seam_allowance is set in the map" % p.name)
            f["sew"] = geom.offset_polygon(f["pts"], to_mm(sa, self.unit))
            f["sew_src"] = "cut line offset by %.3g %s" % (sa, self.unit)
        return f["sew"]

    def seam_allowance(self, alias):
        sa = self.m.get("seam_allowance")
        if sa is None:
            return None
        if isinstance(sa, (int, float)):
            return float(sa)
        return sa.get(alias, sa.get(self.piece_name(alias), sa.get("default")))

    # ---- points
    def point(self, alias, pname, size):
        key = (alias, pname, size)
        if key in self.cache:
            return self.cache[key]
        defs = self.m["points"].get(alias) or self.m["points"].get(self.piece_name(alias)) or {}
        if pname not in defs:
            raise MapError("point '%s' is not defined for piece %s" % (pname, alias))
        r = self._resolve(alias, defs[pname], size, pname)
        self.cache[key] = r
        return r

    def _vertex(self, f, k):
        return {"pt": f["pts"][k], "s": geom.cumulative(f["pts"])[k], "vertex": k, "on": True}

    def _on_boundary(self, f, pt):
        s, q, d, _ = geom.project(f["pts"], pt)
        return {"pt": q, "s": s, "on": True, "off": d}

    def _corresponding_vertex(self, alias, k_base, size):
        """Vertex of size matching vertex k_base of the base size."""
        fb = self.framed(alias, self.base)
        f = self.framed(alias, size)
        if len(fb["pts"]) == len(f["pts"]):
            return k_base
        # different vertex counts: nearest in normalised bounding box
        bb0 = geom.bbox(fb["pts"])
        bb1 = geom.bbox(f["pts"])
        u = ((fb["pts"][k_base][0] - bb0[0]) / max(1e-9, bb0[2] - bb0[0]), (fb["pts"][k_base][1] - bb0[1]) / max(1e-9, bb0[3] - bb0[1]))
        tgt = (bb1[0] + u[0] * (bb1[2] - bb1[0]), bb1[1] + u[1] * (bb1[3] - bb1[1]))
        best = min(range(len(f["pts"])), key=lambda i: geom.dist(f["pts"][i], tgt))
        self.notes.append("%s size %s: vertex count differs from base, point matched by position (check)" % (alias, size))
        return best

    def _resolve(self, alias, d, size, pname):
        f = self.framed(alias, size)
        pts = f["pts"]
        if isinstance(d, (int,)):
            d = {"vertex": d}
        if not isinstance(d, dict) or any(v is None for v in d.values()):
            raise MapError("%s.%s is not filled in yet (%s): run 'datpm.py points' and complete the map" % (alias, pname, d))
        if "vertex" in d:
            k = int(d["vertex"])
            if size != self.base:
                k = self._corresponding_vertex(alias, k, size)
            if not 0 <= k < len(pts):
                raise MapError("%s.%s: vertex %d out of range (0..%d)" % (alias, pname, k, len(pts) - 1))
            return self._vertex(f, k)
        if "rule" in d:
            rid = str(d["rule"])
            for k, r in f["piece"].grade.items():
                if str(r) == rid:
                    return self._vertex(f, k)
            for n in f["notches"]:
                if str(n.get("rule")) == rid:
                    return {"pt": n["pt"], "s": n["s"], "on": True}
            raise MapError("%s.%s: grade rule %s not found on size %s" % (alias, pname, rid, size))
        if "notch" in d:
            k = int(d["notch"])
            if not f["notches"]:
                raise MapError("%s has no notches" % alias)
            if size != self.base and len(self.framed(alias, self.base)["notches"]) != len(f["notches"]):
                raise MapError("%s: notch count differs between size %s and base %s" % (alias, size, self.base))
            n = f["notches"][k]
            return {"pt": n["pt"], "s": n["s"], "on": True}
        if "extreme" in d:
            v = DIRECTIONS[d["extreme"]]
            n = math.hypot(*v)
            v = (v[0] / n, v[1] / n)
            k = max(range(len(pts)), key=lambda i: pts[i][0] * v[0] + pts[i][1] * v[1])
            return self._vertex(f, k)
        if "near" in d:
            fb = self.framed(alias, self.base)
            tgt = (to_mm(d["near"][0], self.unit), to_mm(d["near"][1], self.unit))
            if d.get("snap", "vertex") == "vertex":
                kb = min(range(len(fb["pts"])), key=lambda i: geom.dist(fb["pts"][i], tgt))
                if geom.dist(fb["pts"][kb], tgt) > to_mm(1.0, "cm"):
                    self.notes.append("%s.%s: nearest vertex is %.1f mm from the given point" % (alias, pname, geom.dist(fb["pts"][kb], tgt)))
                k = kb if size == self.base else self._corresponding_vertex(alias, kb, size)
                return self._vertex(f, k)
            sb = geom.project(fb["pts"], tgt)[0]
            ratio = sb / geom.polyline_length(fb["pts"], True)
            s = ratio * geom.polyline_length(pts, True)
            return {"pt": geom.point_at(pts, s), "s": s, "on": True}
        if "along" in d:
            a = self.point(alias, d["along"], size)
            dd = to_mm(float(d.get("dist", 0)), self.unit)
            if "toward" in d:
                b = self.point(alias, d["toward"], size)
                fwd = (b["s"] - a["s"]) % geom.polyline_length(pts, True)
                bwd = (a["s"] - b["s"]) % geom.polyline_length(pts, True)
                sign = 1 if fwd <= bwd else -1
            else:
                sign = 1 if dd >= 0 else -1
                dd = abs(dd)
            s = a["s"] + sign * dd
            return {"pt": geom.point_at(pts, s), "s": s % geom.polyline_length(pts, True), "on": True}
        if "offset" in d:
            a = self.point(alias, d["offset"], size)
            q = (a["pt"][0] + to_mm(float(d.get("dx", 0)), self.unit), a["pt"][1] + to_mm(float(d.get("dy", 0)), self.unit))
            if d.get("snap"):
                return self._on_boundary(f, q)
            return {"pt": q, "s": None, "on": False}
        if "between" in d:
            a = self.point(alias, d["between"][0], size)
            b = self.point(alias, d["between"][1], size)
            t = float(d.get("t", 0.5))
            return {"pt": geom.lerp(a["pt"], b["pt"], t), "s": None, "on": False}
        if "intersect" in d:
            # boundary crossing of the horizontal (y) or vertical (x) line through another point
            a = self.point(alias, d["intersect"], size)
            axis = d.get("axis", "y")
            side = d.get("side", "far")
            if axis == "y":
                y = a["pt"][1] + to_mm(float(d.get("dy", 0)), self.unit)
                xs = [x for span in geom.horizontal_spans(pts, y) for x in span]
                if not xs:
                    raise MapError("%s.%s: no boundary at that level" % (alias, pname))
                x = {"left": min(xs), "right": max(xs)}.get(side) or max(xs, key=lambda v: abs(v - a["pt"][0]))
                return self._on_boundary(f, (x, y))
            x = a["pt"][0] + to_mm(float(d.get("dx", 0)), self.unit)
            ys = [y for span in geom.vertical_spans(pts, x) for y in span]
            if not ys:
                raise MapError("%s.%s: no boundary at that position" % (alias, pname))
            y = {"bottom": min(ys), "top": max(ys)}.get(side) or max(ys, key=lambda v: abs(v - a["pt"][1]))
            return self._on_boundary(f, (x, y))
        raise MapError("%s.%s: unknown point definition %s" % (alias, pname, d))

    def ref(self, alias, pname, size, line="cut"):
        """Point coordinates; on the sew line when line == 'sew' and the point lies on the outline."""
        r = self.point(alias, pname, size)
        if line == "sew" and r.get("on"):
            f = self.framed(alias, size)
            return geom.corresponding_point(f["pts"], self.sew_polygon(alias, size), r.get("vertex"),
                                            None if r.get("vertex") is not None else r["s"])
        return r["pt"]

    # ---- operations (results in mm)
    def path_len(self, alias, a, b, size, via=None, direction=None, line="cut"):
        f = self.framed(alias, size)
        poly = f["pts"] if line == "cut" else self.sew_polygon(alias, size)
        sa = geom.project(poly, self.ref(alias, a, size, line))[0]
        sb = geom.project(poly, self.ref(alias, b, size, line))[0]
        total = geom.polyline_length(poly, True)
        fwd = (sb - sa) % total
        bwd = (sa - sb) % total
        if via:
            sv = geom.project(poly, self.ref(alias, via, size, line))[0]
            inside = (sv - sa) % total <= fwd
            d = "forward" if inside else "backward"
        elif direction in ("forward", "backward"):
            d = direction
        elif direction == "long":
            d = "forward" if fwd >= bwd else "backward"
        else:
            d = "forward" if fwd <= bwd else "backward"
        length, pts = geom.path_between(poly, sa, sb, d)
        return length, pts, (sa, sb, d, poly)

    def term(self, t, size):
        op = t.get("op", "path")
        alias = t.get("piece")
        line = t.get("line", "cut")
        if op == "value":
            return to_mm(float(t["value"]), self.unit)
        if op == "path":
            return self.path_len(alias, t["from"], t["to"], size, t.get("via"), t.get("dir"), line)[0]
        if op in ("dist", "dx", "dy"):
            a = self.ref(alias, t["from"], size, line)
            b = self.ref(alias, t["to"], size, line)
            if op == "dist":
                return geom.dist(a, b)
            return abs(b[0] - a[0]) if op == "dx" else abs(b[1] - a[1])
        if op in ("width", "height"):
            f = self.framed(alias, size)
            poly = f["pts"] if line == "cut" else self.sew_polygon(alias, size)
            ref = self.ref(alias, t["at"], size, line) if "at" in t else (0.0, 0.0)
            if op == "width":
                y = ref[1] + to_mm(float(t.get("dy", 0)), self.unit)
                spans = geom.horizontal_spans(poly, y)
                c = ref[0]
            else:
                x = ref[0] + to_mm(float(t.get("dx", 0)), self.unit)
                spans = geom.vertical_spans(poly, x)
                c = ref[1]
            if not spans:
                raise MapError("%s: %s found no material at that level on size %s" % (alias, op, size))
            mode = t.get("span", "sum")
            if mode == "max":
                return max(b - a for a, b in spans)
            if mode == "outer":
                return spans[-1][1] - spans[0][0]
            if mode == "nearest":
                return min(spans, key=lambda s: 0 if s[0] <= c <= s[1] else min(abs(c - s[0]), abs(c - s[1])))[1] - \
                    min(spans, key=lambda s: 0 if s[0] <= c <= s[1] else min(abs(c - s[0]), abs(c - s[1])))[0]
            return sum(b - a for a, b in spans)
        if op == "perimeter":
            f = self.framed(alias, size)
            poly = f["pts"] if line == "cut" else self.sew_polygon(alias, size)
            return geom.polyline_length(poly, True)
        if op == "pom":
            return self.pom_value(t["code"], size)[0]
        raise MapError("unknown op '%s'" % op)

    def pom_value(self, code, size):
        d = self.m["poms"][code]
        total = 0.0
        parts = []
        for t in d.get("terms", []):
            v = self.term(t, size)
            minus = to_mm(float(t.get("minus", 0)), self.unit)
            f = float(t.get("factor", 1))
            total += f * (v - minus)
            parts.append((t.get("op", "path"), t.get("piece", ""), v, f, minus))
        total += to_mm(float(d.get("add", 0)), self.unit)
        total *= float(d.get("factor", 1))
        return total, parts


def expected_mm(spec_val, spec_unit, pom_def, pmap):
    """Pattern value expected for a spec value: spec converted to mm, with shrinkage."""
    if spec_val is None:
        return None
    v = to_mm(spec_val, spec_unit)
    sh = pmap.get("shrinkage", {}) or {}
    pct = pom_def.get("shrink")
    if pct is None:
        dr = pom_def.get("dir", "none")
        pct = float(sh.get(dr, 0) or 0) if dr in ("warp", "weft") else 0.0
        if dr == "both":
            pct = (float(sh.get("warp", 0) or 0) + float(sh.get("weft", 0) or 0)) / 2
    pct = float(pct) / 100.0
    if sh.get("method", "multiply") == "divide":
        return v / (1 - pct) if pct < 1 else v
    return v * (1 + pct)


def run(ps, pmap, spec=None, sizes=None, default_tol=None):
    """Measure every POM in every size and compare with the spec.

    Returns dict(rows=[...], grade=[...], seams=[...], notes=[...], errors=[...]).
    """
    R = Resolver(ps, pmap)
    sizes = sizes or ps.sizes
    spec_unit = norm_unit(spec["unit"]) if spec else R.unit
    ptol = pmap.get("pattern_tolerance", 0.3 if R.unit == "cm" else (0.125 if R.unit == "in" else 3))
    ptol_mm = to_mm(float(ptol), R.unit)
    rows, errors = [], []
    spec_poms = {}
    if spec:
        for p in spec["poms"]:
            spec_poms[p["code"].upper()] = p
    for code, d in pmap["poms"].items():
        sp = spec_poms.get(str(d.get("spec", code)).upper())
        for s in sizes:
            row = {"code": code, "desc": d.get("desc") or (sp.get("desc") if sp else ""), "size": s}
            try:
                val, parts = R.pom_value(code, s)
                row["measured_mm"] = val
                row["parts"] = parts
            except (MapError, KeyError, ValueError, ZeroDivisionError, IndexError) as e:
                row["measured_mm"] = None
                row["status"] = "ERR"
                row["error"] = str(e)
                errors.append("%s %s: %s" % (code, s, e))
            if sp is not None:
                sv = sp["values"].get(s)
                row["spec"] = sv
                row["expected_mm"] = expected_mm(sv, spec_unit, d, pmap)
                tm = sp.get("tol_minus")
                tp = sp.get("tol_plus")
                if tm is None and default_tol is not None:
                    tm = default_tol
                if tp is None and default_tol is not None:
                    tp = default_tol
                row["tol_minus_mm"] = to_mm(tm, spec_unit) if tm is not None else None
                row["tol_plus_mm"] = to_mm(tp, spec_unit) if tp is not None else None
            else:
                row["spec"] = None
                row["expected_mm"] = None
            ptol_row = to_mm(float(d["ptol"]), R.unit) if d.get("ptol") is not None else ptol_mm
            row["ptol_mm"] = ptol_row
            if row.get("status") != "ERR":
                if row["expected_mm"] is None or row["measured_mm"] is None:
                    row["status"] = "INFO"
                    row["diff_mm"] = None
                else:
                    diff = row["measured_mm"] - row["expected_mm"]
                    row["diff_mm"] = diff
                    lo = row.get("tol_minus_mm")
                    hi = row.get("tol_plus_mm")
                    if abs(diff) <= ptol_row + 1e-6:
                        row["status"] = "OK"
                    elif lo is not None and hi is not None and -lo - 1e-6 <= diff <= hi + 1e-6:
                        row["status"] = "WARN"
                    else:
                        row["status"] = "FAIL"
            rows.append(row)
    # grading: measured increment vs spec increment
    grade = []
    for code in pmap["poms"]:
        rs = [r for r in rows if r["code"] == code]
        for a, b in zip(rs[:-1], rs[1:]):
            if a.get("measured_mm") is None or b.get("measured_mm") is None:
                continue
            mi = b["measured_mm"] - a["measured_mm"]
            if a.get("expected_mm") is None or b.get("expected_mm") is None:
                grade.append({"code": code, "from": a["size"], "to": b["size"], "measured_inc_mm": mi, "spec_inc_mm": None,
                              "diff_mm": None, "status": "INFO"})
                continue
            si = b["expected_mm"] - a["expected_mm"]
            dd = mi - si
            pt = a.get("ptol_mm", ptol_mm)
            st = "OK" if abs(dd) <= pt + 1e-6 else ("WARN" if abs(dd) <= 2 * pt else "FAIL")
            grade.append({"code": code, "from": a["size"], "to": b["size"], "measured_inc_mm": mi, "spec_inc_mm": si,
                          "diff_mm": dd, "status": st})
    seams = walk(R, pmap, sizes, errors)
    return {"rows": rows, "grade": grade, "seams": seams, "notes": sorted(set(R.notes)), "errors": errors,
            "unit": R.unit, "spec_unit": spec_unit, "base": R.base, "ptol_mm": ptol_mm, "resolver": R}


def walk(R, pmap, sizes, errors):
    out = []
    for sd in pmap.get("seams", []):
        name = sd.get("name", "seam")
        tol = to_mm(float(sd.get("tol", pmap.get("seam_tolerance", 0.1 if R.unit == "cm" else (0.0625 if R.unit == "in" else 1)))), R.unit)
        for s in sizes:
            ev = sd.get("ease", 0)
            if isinstance(ev, dict):  # ease per size: {"S": 1.0, "M": 1.2, "default": 1.0}
                ev = ev.get(s, ev.get("default", 0))
            ease = to_mm(float(ev), R.unit)
            row = {"name": name, "size": s, "ease_mm": ease, "tol_mm": tol}
            try:
                la, pa, ia = side_len(R, sd["a"], s)
                lb, pb, ib = side_len(R, sd["b"], s)
                row["a_mm"] = la
                row["b_mm"] = lb
                row["diff_mm"] = la - lb - ease
                row["status"] = "OK" if abs(row["diff_mm"]) <= tol + 1e-6 else "FAIL"
                if sd.get("notches", True):
                    na = notch_positions(R, sd["a"], s, ia)
                    nb = notch_positions(R, sd["b"], s, ib)
                    row["notches_a"] = len(na)
                    row["notches_b"] = len(nb)
                    if len(na) != len(nb):
                        row["notch_status"] = "FAIL"
                        row["notch_msg"] = "notch count %d vs %d" % (len(na), len(nb))
                    else:
                        diffs = [x - y for x, y in zip(na, nb)]
                        row["notch_diffs_mm"] = diffs
                        if "notch_tol" in sd:
                            ntol = to_mm(float(sd["notch_tol"]), R.unit)
                        else:
                            ntol = max(tol, 1.0)
                        # expected drift at each notch (part of the ease placed before it), map unit
                        nease = sd.get("notch_ease") or [0.0] * len(diffs)
                        nease = [to_mm(float(v), R.unit) for v in nease] + [0.0] * len(diffs)
                        bad = [k for k, dv in enumerate(diffs) if abs(dv - nease[k]) > ntol + 1e-6]
                        row["notch_status"] = "OK" if not bad else "WARN"
                        if bad:
                            row["notch_msg"] = "notch %s off by %s mm" % (",".join(str(k + 1) for k in bad), ",".join("%.1f" % diffs[k] for k in bad))
            except (MapError, KeyError, ValueError) as e:
                row["status"] = "ERR"
                row["error"] = str(e)
                errors.append("seam %s %s: %s" % (name, s, e))
            out.append(row)
    return out


def side_len(R, sd, size):
    f = float(sd.get("factor", 1))
    if "terms" in sd:  # several segments (e.g. yoke + body)
        tot = 0.0
        for t in sd["terms"]:
            tot += side_len(R, t, size)[0]
        return tot * f, None, None
    length, pts, info = R.path_len(sd["piece"], sd["from"], sd["to"], size, sd.get("via"), sd.get("dir"), sd.get("line", "sew"))
    return length * f, pts, ((sd["piece"], info) if f == 1 else None)


def notch_positions(R, sd, size, info):
    """Distances from the start of the seam to each notch lying on it."""
    if info is None:
        return []
    alias, (sa, sb, d, poly) = info
    f = R.framed(alias, size)
    total = geom.polyline_length(poly, True)
    length = (sb - sa) % total if d == "forward" else (sa - sb) % total
    out = []
    for n in f["notches"]:
        s, q, dist, _ = geom.project(poly, n["pt"])
        if dist > to_mm(2.5, "cm"):
            continue
        u = (s - sa) % total if d == "forward" else (sa - s) % total
        if 0.5 < u < length - 0.5:
            out.append(u)
    return sorted(out)
