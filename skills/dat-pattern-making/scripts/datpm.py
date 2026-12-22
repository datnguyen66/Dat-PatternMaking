#!/usr/bin/env python3
"""Dat-PatternMaking: check a production pattern against the customer's spec sheet and grade it
from that spec. One working folder, one working pattern.

  datpm.py review  rap.dxf --spec thongso.xlsx [--map pom_map.json]
        FIRST STEP. Reads the pattern and the spec, numbers the points, measures every POM and
        checks the pattern before grading. Writes BAO_CAO_KIEM_TRA.md/.xlsx. Changes nothing.
  datpm.py check   rap.dxf --spec thongso.xlsx --map pom_map.json
        Measure the working pattern (the graded / renamed one when there is one) against the spec.
  datpm.py grade   rap.dxf --spec thongso.xlsx --map pom_map.json [--base M]
        Grade the working pattern from the customer's spec (every POM gets the spec increment),
        keeping the shape of the base size. The base size is never changed. Re-measures.
  datpm.py rename  rap.dxf [--name-map ten.json]
        Piece names in Vietnamese without accents, upper case (THAN TRUOC), written into the working
        pattern (grade does it by itself; --keep-names keeps the customer's names).
  datpm.py translate rap.dxf --spec thongso.xlsx
        Every text of the spec into ban_dich.json, for the Vietnamese translation printed in small
        letters under each line of the measurement book BANG_DO_<style>.xlsx/.pdf (written by
        review, check and grade).
  datpm.py inspect rap.dxf | points rap.dxf [--piece X] | spec thongso.xlsx
  datpm.py selftest

Working folder: --out (default: the folder "out" next to the pattern file). It holds ONE working
pattern <name>_DATPM.dxf + <name>_DATPM.rul (all sizes nested on one piece), the last report
BAO_CAO_KIEM_TRA.md/.xlsx, NHAT_KY.md (what was done, when), hinh/ (pictures) and
datpm_state.json. Every command reads the working pattern when there is one: grade, check and
rename always go on from the last result. --new starts again from the original file.

Python 3.9+, standard library (openpyxl for a coloured Excel book and fpdf2 for the PDF when installed). Exit code 1 when the pattern is NOT READY.
"""
import argparse
import copy
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import book  # noqa: E402
import checks  # noqa: E402
import dxfio  # noqa: E402
import geom  # noqa: E402
import grade  # noqa: E402
import measure  # noqa: E402
import model  # noqa: E402
import names  # noqa: E402
import repair  # noqa: E402
import report  # noqa: E402
import specgrade  # noqa: E402
import translate  # noqa: E402
import spec as specmod  # noqa: E402
from model import fmt, norm_unit, show, show_spec, to_mm  # noqa: E402

STATE = "datpm_state.json"
VERIFY_MM = 0.15    # a written point may differ this much from the report: rule values kept as the
                    # customer's when within 0.1 mm (dxfio.write_like keep_mm) + the file's rounding
REPORT = "BAO_CAO_KIEM_TRA"
ST_VI = {"OK": "ĐẠT", "WARN": "Trong dung sai", "FAIL": "LỆCH", "ERR": "Không đo được", "INFO": "-"}
LV_VI = {"FAIL": "LỖI", "WARN": "Cảnh báo", "INFO": "Ghi chú", "FIXED": "Đã làm"}


def safe(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(s))


# ---------------------------------------------------------------- the working folder
def parse_pairs(text):
    """'00=OO, 前片#2=前片' -> {"00": "OO", "前片#2": "前片"} (also ';' between pairs)."""
    out = {}
    for part in (text or "").replace(";", ",").split(","):
        if not part.strip():
            continue
        if "=" not in part:
            raise ValueError("'%s': write old=new" % part.strip())
        k, v = part.split("=", 1)
        if not k.strip() or not v.strip():
            raise ValueError("'%s': write old=new" % part.strip())
        out[k.strip()] = v.strip()
    return out


def relabel(ps, pieces=None, sizes=None, inverse=False):
    """Copy of ps with the piece names and size labels shown in the file changed (output labels).
    Inside the skill the names of the customer's file are kept (the POM map, the spec use them);
    the labels are put on when the working pattern is written and taken off when it is read."""
    pieces, sizes = dict(pieces or {}), dict(sizes or {})
    if inverse:
        pieces = {v: k for k, v in pieces.items()}
        sizes = {v: k for k, v in sizes.items()}
    if not pieces and not sizes:
        return ps
    out = copy.copy(ps)
    out.meta = dict(ps.meta)
    out.pieces = []
    for p in ps.pieces:
        q = p.transformed(lambda t: t)
        q.name = pieces.get(p.name, p.name)
        q.size = sizes.get(str(p.size), p.size)
        out.pieces.append(q)
    out.sizes = [sizes.get(str(s), s) for s in ps.sizes]
    out.sample_size = sizes.get(str(ps.sample_size), ps.sample_size)
    seen = {}
    for p in out.pieces:
        k = (p.name.upper(), str(p.size))
        if k in seen:
            raise ValueError("two pieces would both be called %s in size %s: give each piece its own name" % k)
        seen[k] = 1
    if len(set(out.sizes)) != len(out.sizes):
        raise ValueError("two sizes would get the same label: %s" % ", ".join(out.sizes))
    return out


class GradingLost(ValueError):
    """Writing would throw the grading away: refused."""


class Work:
    """The one output folder of a job and its one working pattern."""

    def __init__(self, a):
        src = os.path.abspath(a.file)
        self.dir = os.path.abspath(a.out) if getattr(a, "out", None) else os.path.join(os.path.dirname(src), "out")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, STATE)
        self.state = {}
        if os.path.exists(self.path) and not getattr(a, "new", False):
            with open(self.path, encoding="utf-8") as f:
                self.state = json.load(f)
        pat = self.pattern_path()
        if self.state.get("source") and src not in (self.state["source"], pat):
            if pat and os.path.exists(pat):
                raise ValueError("the folder %s already holds the working pattern of %s. Use another --out for %s, "
                                 "or --new to start this folder again from it" % (self.dir, os.path.basename(self.state["source"]), a.file))
            self.state = {}
        self.state.setdefault("source", src)
        self.state.setdefault("history", [])
        self.state.setdefault("names", {})
        self.from_source = bool(getattr(a, "from_source", False))

    def pattern_path(self):
        p = self.state.get("pattern")
        return os.path.join(self.dir, p) if p else None

    def current(self):
        p = self.pattern_path()
        if p and os.path.exists(p) and not self.from_source:
            return p
        return self.state["source"]

    def source_rul(self):
        """The customer's own RUL (sent with the base size), or None."""
        r = self.state.get("source_rul")
        if r and os.path.exists(r):
            return r
        r = dxfio.sibling_rul(self.state["source"]) if self.state.get("source") else None
        return r

    def is_working(self):
        return self.current() != self.state["source"]

    def stem(self):
        return os.path.splitext(os.path.basename(self.state["source"]))[0]

    def save_state(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=1)

    def log(self, action, detail):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self.state["history"].append({"time": now, "action": action, "detail": detail})
        self.save_state()
        log = os.path.join(self.dir, "NHAT_KY.md")
        new = not os.path.exists(log)
        with open(log, "a", encoding="utf-8") as f:
            if new:
                f.write("# Nhật ký: %s\n\nRập gốc: `%s`\n\n" % (self.stem(), self.state["source"]))
            f.write("- %s **%s**: %s\n" % (now, action, detail))

    def save_pattern(self, ps, action, detail, layer_map=None):
        """Write THE working pattern: one file, sizes nested on one piece, never split.

        When the pattern came as base size + RUL (the customer's), the output IS the customer's file:
        the same DXF (geometry, layers, texts untouched; only rule labels and piece names change) and
        the same RUL (header, rule numbers, number format), only the changed rule values rewritten.
        So the CAD system that wrote the customer's file reads ours the same way. Otherwise: base size
        with a rule ONLY where the CAD needs one (corners, line ends, drills, points that do not move in
        proportion; dxfio.write_graded) + an ASTM .rul. Never a rule on every point.

        Two guards, never skipped:
        - grading is never thrown away: a graded pattern is never written as one size, or with every
          size equal to the base (GradingLost is raised, nothing is written);
        - the written file is read back the way the CAD builds the sizes and compared point by point
          with what the report shows (every size, every point). Customer format not exact -> the ASTM
          format is written instead; still not exact -> a FAIL row (the pattern is NOT READY).
        Returns issue rows; self.last_write tells how it was written and verified."""
        why = grade.grading_lost(ps, self.state.get("sizes") or self.state.get("source_sizes"))
        if why:
            raise GradingLost(why)
        ps_int = ps
        lab = self.state.get("labels") or {}
        ps = relabel(ps, lab.get("pieces"), lab.get("sizes"))
        name = self.stem() + "_DATPM.dxf"
        path = os.path.join(self.dir, name)
        tpl, trul = ps.meta.get("file"), ps.meta.get("rul")
        self.last_write = None
        rows = []
        lmp = os.path.abspath(layer_map) if layer_map else (self.state.get("read") or {}).get("layer_map")
        if tpl and trul and os.path.exists(tpl) and os.path.exists(trul) and len(ps.sizes) > 1 and not lab.get("sizes"):
            tmp = os.path.join(self.dir, ".datpm_tmp.dxf")
            tmp_rul = os.path.splitext(tmp)[0] + ".rul"
            lm = None
            if lmp and os.path.exists(lmp):
                with open(lmp, encoding="utf-8") as f:
                    lm = json.load(f)
            try:
                res = dxfio.write_like(ps, tmp, tpl, trul, ps.source_unit, base=ps.sample_size, layer_map=lm)
            except (OSError, ValueError, KeyError, IndexError) as e:
                print("  ! không ghi được theo định dạng file của khách (%s): ghi theo định dạng ASTM của skill" % e)
                res = None
            if res:
                rd = {"units": ps.source_unit, "encoding": getattr(ps, "encoding", None), "layer_map": lmp}
                worst, probs = self.verify(ps, tmp, rd)
                if probs:
                    print("  ! file theo định dạng của khách không dựng lại đúng từng điểm (lệch tới %.2f mm): "
                          "ghi theo định dạng ASTM (quy tắc ở điểm góc và điểm cần)" % worst)
                    for m in probs[:5]:
                        print("    - " + m)
                    res = None
            if res:
                rul_t, notes, summ = res
                os.replace(tmp, path)
                os.replace(rul_t, os.path.splitext(path)[0] + ".rul")
                self.last_write = {"mode": "customer", "notes": notes, "summary": summ, "worst": worst, "problems": []}
                self.state["pattern"] = name
                self.state["read"] = rd
                self.state["sizes"] = list(ps_int.sizes)
                self.state["write_mode"] = "customer"
                self.log(action, detail + " → `%s` + `%s` (định dạng file của khách, chỉ đổi số trong RUL: %d quy tắc đổi giá trị, "
                         "%d quy tắc tách, %d quy tắc thêm; đọc lại khớp từng điểm mọi size, lệch lớn nhất %.3f mm)" % (
                             name, os.path.splitext(name)[0] + ".rul", len(summ["changed"]), len(summ["split"]), len(summ["added"]), worst))
                return [{"level": "WARN", "piece": "DXF", "size": "", "msg": n} for n in notes]
            for f in (tmp, tmp_rul):
                if os.path.exists(f):
                    os.remove(f)
        # the skill's own format. With the customer's RUL: written in ITS unit and layout. Without:
        # in inches unless asked otherwise, the one unit every CAD reads the same way ("METRIC" is
        # read as mm by some systems and as cm by others, which makes sizes grade 10 times too far)
        like = self.source_rul() if len(ps.sizes) > 1 else None
        ou = getattr(self, "out_units", None) or "in"
        rul, fails = dxfio.write_graded(ps, path, unit=ou, base=ps.sample_size, like_rul=like,
                                         rule_tol=getattr(self, "rule_tol", None))
        if not rul:   # one size only: no rule table, remove an old one
            old = os.path.splitext(path)[0] + ".rul"
            if os.path.exists(old):
                os.remove(old)
        self.state["read"] = {}
        self.state["pattern"] = name
        self.state["sizes"] = list(ps_int.sizes)
        self.state["write_mode"] = "astm"
        worst, probs = self.verify(ps, path, {})
        self.last_write = {"mode": "astm", "worst": worst, "problems": probs}
        self.log(action, detail + " → `%s`%s (%s)" % (
            name, " + `%s`" % os.path.basename(rul) if rul else "",
            "đọc lại khớp từng điểm mọi size, lệch lớn nhất %.3f mm" % worst if not probs else
            "**ĐỌC LẠI KHÔNG KHỚP: %d chỗ, lệch tới %.2f mm**" % (len(probs), worst)))
        rows += [{"level": "FAIL" if ("cannot" in m or "not written" in m or "without rules" in m) else "WARN", "piece": m.split(":")[0],
                  "size": "", "msg": "DXF output: " + m.split(":", 1)[1].strip()} for m in fails]
        rows += [{"level": "FAIL", "piece": m.split(" size ")[0] if " size " in m else "DXF", "size": "",
                  "msg": "File xuất ra đọc lại không đúng như báo cáo: " + m} for m in probs]
        return rows

    def verify(self, ps, path, rd):
        """Read the written file back as the CAD does and compare it with ps, point by point."""
        lm = None
        if rd.get("layer_map") and os.path.exists(rd["layer_map"]):
            with open(rd["layer_map"], encoding="utf-8") as f:
                lm = json.load(f)
        try:
            back = dxfio.read_graded(path, layer_map=lm, units=rd.get("units"), encoding=rd.get("encoding"))
        except (OSError, ValueError, KeyError, IndexError) as e:
            return float("inf"), ["the written file cannot be read back: %s" % e]
        if len(ps.sizes) <= 1:
            back.sizes = [str(s) for s in back.sizes]
        rt = getattr(self, "rule_tol", None)
        return grade.verify_roundtrip(ps, back, tol=max(VERIFY_MM, (rt or 0) + 0.1))

    def sub(self, name):
        d = os.path.join(self.dir, name)
        os.makedirs(d, exist_ok=True)
        return d


def load_pattern(work, a):
    path = work.current()
    lm = None
    if getattr(a, "layer_map", None):
        with open(a.layer_map, encoding="utf-8") as f:
            lm = json.load(f)
    sizes = [s.strip() for s in a.sizes.split(",")] if getattr(a, "sizes", None) else None
    src = not work.is_working()
    srul = None if getattr(a, "no_rul", False) else work.source_rul()
    if not src and srul and work.state.get("write_mode") != "customer":
        # the working pattern was written in the skill's own ASTM format (older version, or a fallback)
        # although the customer sent base size + RUL: never go on from it. Start again from the
        # customer's files (base size and names kept), so the output is written the customer's way.
        print("  ! rập làm việc đang ở định dạng ASTM của skill (DATPM) trong khi khách gửi DXF + RUL: "
              "làm lại từ file của khách %s + %s, giữ tên chi tiết đã đổi" % (
                  os.path.basename(work.state["source"]), os.path.basename(srul)))
        path, src = work.state["source"], True
    healed = work.is_working() and path == work.state["source"]
    if src and getattr(a, "no_rul", False):
        ps = dxfio.read_pattern(path, layer_map=lm, units=getattr(a, "units", None), size_list=sizes, encoding=getattr(a, "encoding", None))
    elif src:
        ps = dxfio.read_graded(path, rul=getattr(a, "rul", None), layer_map=lm, units=getattr(a, "units", None),
                               size_list=sizes, encoding=getattr(a, "encoding", None))
    else:
        ps = read_working(work)
    if healed:
        for p in ps.pieces:     # names given by `rename` before, on the working pattern
            p.name = work.state["names"].get(p.name, p.name)
    inv = {new: old for old, new in work.state.get("names", {}).items()}
    for p in ps.pieces:
        if p.name in inv:
            p.extra["original_name"] = inv[p.name]
    ps.meta["file"] = path
    if src and ps.meta.get("rul") and path == work.state["source"]:
        work.state["source_rul"] = os.path.abspath(ps.meta["rul"])
    if src and not work.state.get("source_sizes"):
        work.state["source_sizes"] = list(ps.sizes)
    print("Rập đang dùng: %s%s" % (path, " (rập làm việc)" if not src else " (rập gốc)"))
    if ps.meta.get("rul"):
        print("  size gốc + bảng nhảy %s: các size %s" % (os.path.basename(ps.meta["rul"]), ", ".join(ps.sizes)))
    return ps


def read_working(work, path=None):
    """The working pattern, read the way it was written (customer's format: its unit, code page, layers)."""
    rd = work.state.get("read") or {}
    lm = None
    if rd.get("layer_map") and os.path.exists(rd["layer_map"]):
        with open(rd["layer_map"], encoding="utf-8") as f:
            lm = json.load(f)
    ps = dxfio.read_graded(path or work.pattern_path(), layer_map=lm, units=rd.get("units"), encoding=rd.get("encoding"))
    lab = work.state.get("labels") or {}
    return relabel(ps, lab.get("pieces"), lab.get("sizes"), inverse=True)


def load_spec(a):
    if not getattr(a, "spec", None):
        return None
    sp = specmod.load(a.spec, unit=getattr(a, "spec_unit", None), sizes=getattr(a, "spec_sizes", None),
                      sheet=getattr(a, "sheet", None), header_row=getattr(a, "header_row", None))
    specmod.check(sp)
    return sp


def order_sizes(ps, sp):
    if sp:
        ps.sizes = [s for s in sp["sizes"] if s in ps.sizes] + [s for s in ps.sizes if s not in sp["sizes"]]
    return ps.sizes


def pick_base(ps, sp, a):
    b = getattr(a, "base", None) or ps.sample_size
    if b and (not sp or b in sp["sizes"]):
        return str(b)
    if len(ps.sizes) == 1 and sp and ps.sizes[0] in sp["sizes"]:
        return ps.sizes[0]
    if sp and len(ps.sizes) > 1:
        both = [s for s in sp["sizes"] if s in ps.sizes]
        if both:
            return both[len(both) // 2]
    if sp:
        raise ValueError("the base size of the pattern (%s) is not a size of the spec (%s): give --base" % (b or ps.sizes, ", ".join(sp["sizes"])))
    return str(b or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else ""))


def as_base(ps, base):
    """A single-size pattern whose size label is not a spec size (BASE, blank) is the base size."""
    if len(ps.sizes) == 1 and ps.sizes[0] != base:
        for p in ps.pieces:
            p.size = base
        ps.sizes = [base]
    ps.sample_size = base
    return ps


# ---------------------------------------------------------------- report
def unit_of(a, sp, pmap):
    return norm_unit(getattr(a, "unit", None) or (sp["unit"] if sp else (pmap or {}).get("unit", "cm")))


def tol_text(r, u, den):
    lo, hi = r.get("tol_minus_mm"), r.get("tol_plus_mm")
    if lo is None and hi is None:
        return "-"
    if lo is not None and hi is not None and abs(lo - hi) < 1e-9:
        return "±" + show(lo, u, den)
    return "-%s / +%s" % (show(lo, u, den), show(hi, u, den))


def compare_tables(res, sp, u, den, sizes, base):
    """Spec vs pattern: one wide sheet (a row per POM) and one long sheet (a row per POM and size).
    Values in the spec unit; inch as fractions (20 1/2), as the customer writes them."""
    spec = {p["code"].upper(): p for p in (sp or {}).get("poms", [])}
    pmap = res["resolver"].m
    by = {}
    for r in res["rows"]:
        by.setdefault(r["code"], {})[r["size"]] = r
    wide_head = ["Mã POM", "Mô tả", "Dung sai"]
    for s in sizes:
        lab = s + (" (gốc)" if s == base else "")
        wide_head += ["%s Khách" % lab, "%s Rập" % lab, "%s Lệch" % lab]
    wide_head.append("Kết quả")
    wide, long = [], []
    for code, d in pmap.get("poms", {}).items():
        rs = by.get(code, {})
        p = spec.get(str(d.get("spec", code)).upper())
        any_r = next(iter(rs.values()), {})
        row = [code, any_r.get("desc", ""), tol_text(any_r, u, den)]
        off = []
        for s in sizes:
            r = rs.get(s)
            if r is None:
                row += ["-", "-", "-"]
                continue
            sv = show_spec(p["raw"].get(s) if p and p.get("raw") else None, r.get("spec"), u, den) if p else "-"
            if r.get("diff_mm") is not None and r.get("spec") is not None:
                meas = show(to_mm(r["spec"], u) + r["diff_mm"], u, den)
                dev = show(r["diff_mm"], u, den, signed=True)
            else:
                meas = show(r.get("measured_mm"), u, den) if r.get("measured_mm") is not None else "-"
                dev = "-"
            row += [sv, meas, dev]
            if r.get("status") in ("FAIL", "ERR", "WARN"):
                off.append("%s %s" % (s, ST_VI[r["status"]].lower()))
            long.append([code, r.get("desc", ""), s + (" (gốc)" if s == base else ""), sv, meas, dev, tol_text(r, u, den),
                         ST_VI.get(r.get("status"), "-")])
        row.append("ĐẠT" if not off else "; ".join(off))
        wide.append(row)
    long_head = ["Mã POM", "Mô tả", "Size", "Thông số khách", "Đo trên rập", "Lệch", "Dung sai", "Kết quả"]
    return (wide_head, wide), (long_head, long)


def grading_table(res, u, den):
    head = ["Mã POM", "Từ size", "Sang size", "Bước nhảy khách", "Bước nhảy rập", "Lệch", "Kết quả"]
    rows = [[r["code"], r["from"], r["to"], show(r.get("spec_inc_mm"), u, den, True), show(r["measured_inc_mm"], u, den, True),
             show(r.get("diff_mm"), u, den, True), ST_VI.get(r["status"], "-") if r["status"] != "WARN" else "Cảnh báo"]
            for r in res["grade"]]
    return head, rows


def seam_rows(res, u, den):
    head = ["Đường may", "Size", "Cạnh A", "Cạnh B", "Cử động", "Lệch", "Kết quả"]
    rows = [[r["name"], r["size"], show(r.get("a_mm"), u, den), show(r.get("b_mm"), u, den), show(r.get("ease_mm"), u, den),
             show(r.get("diff_mm"), u, den, True) if r.get("diff_mm") is not None else r.get("error", ""),
             {"OK": "ĐẠT", "FAIL": "LỆCH", "ERR": "Không đo được"}.get(r["status"], r["status"])] for r in res["seams"]]
    return head, rows


def issue_rows(issues):
    return ["Mức", "Chi tiết", "Size", "Nội dung"], [[LV_VI.get(i["level"], i["level"]), i.get("piece", ""), i.get("size", ""), i["msg"]]
                                                     for i in sorted(issues, key=lambda i: {"FAIL": 0, "WARN": 1}.get(i["level"], 2))]


def piece_rows(ps, u):
    rows = []
    for nm in ps.piece_names():
        p = ps.get(nm, ps.sample_size) or ps.by_name(nm)[0]
        rows.append([p.name, p.extra.get("original_name", "") or "-", p.qty or "-", len(p.boundary), len(p.turn), len(p.notches),
                     "có" if p.sew else "KHÔNG", "có" if p.grain else "KHÔNG", fmt(p.perimeter(), "cm")])
    return ["Chi tiết", "Tên gốc", "SL", "Điểm", "Góc", "Bấm", "Đường may", "Canh sợi", "Chu vi cm"], rows


def write_report(work, a, title, ps, sp, pmap, base, res, issues, intro, sections, next_step, extra_sheets=()):
    u = unit_of(a, sp, pmap)
    den = int(getattr(a, "frac", 16) or 16)
    sizes = ps.sizes
    L = ["# " + title, ""] + intro + [""]
    L += ["## 1. Rập", "", "- File đang dùng: `%s`" % ps.meta.get("file", ""), "- Rập gốc: `%s`" % work.state["source"],
          "- Đơn vị DXF: %s (%s)%s" % (ps.source_unit, ps.units_note, "  **⚠ cần xác nhận**" if "CHECK" in str(ps.units_note).upper() else ""),
          "- Size: %s; size gốc: **%s**" % (", ".join(sizes), base), ""]
    L += [report.md_table(*piece_rows(ps, u)), ""]
    L += ["## 2. Bảng thông số", ""]
    if sp:
        si = [i for i in sp.get("issues", []) if i["level"] in ("FAIL", "WARN")]
        L += ["- File `%s`, đơn vị **%s**%s, size %s, %d POM" % (a.spec, sp["unit"], " (số đo ghi phân số, làm tròn tới 1/%d inch)" % den if sp["unit"] == "in" else "",
                                                                 ", ".join(sp["sizes"]), len(sp["poms"]))]
        L += ["- %s `%s`: %s" % (LV_VI[i["level"]], i["code"], i["msg"]) for i in si] or ["- Không thấy lỗi trong bảng thông số."]
    else:
        L.append("Chưa có bảng thông số (`--spec`).")
    L.append("")
    k = 3
    for head, body in sections:
        L += ["## %d. %s" % (k, head), ""] + body + [""]
        k += 1
    if res:
        c, g, sm, ii = report.summary_counts(res, issues)
        L += ["## %d. So sánh thông số khách với rập (%s)" % (k, u), "",
              "| Hạng mục | Đạt | Trong dung sai | Lệch |", "|---|---|---|---|",
              "| POM | %d | %d | %d (+%d không đo được) |" % (c["OK"], c["WARN"], c["FAIL"], c["ERR"]),
              "| Bước nhảy | %d | %d | %d |" % (g["OK"], g["WARN"], g["FAIL"]),
              "| Đường may | %d | - | %d (+%d không đo được) |" % (sm["OK"], sm["FAIL"], sm["ERR"]), ""]
        (wh, wide), (lh, long) = compare_tables(res, sp, u, den, sizes, base)
        bad = [r for r in long if r[-1] not in ("ĐẠT", "-")]
        if bad:
            L += ["POM chưa đạt:", "", report.md_table(lh, bad), ""]
        else:
            L += ["Mọi POM đạt thông số ở mọi size.", ""]
        badg = [r for r in grading_table(res, u, den)[1] if r[-1] not in ("ĐẠT", "-")]
        if badg:
            L += ["Bước nhảy lệch so với bảng thông số:", "", report.md_table(grading_table(res, u, den)[0], badg), ""]
        bads = [r for r in seam_rows(res, u, den)[1] if r[-1] != "ĐẠT"]
        if bads:
            L += ["Đường may không khớp:", "", report.md_table(seam_rows(res, u, den)[0], bads), ""]
        k += 1
    fails = [i for i in issues if i["level"] == "FAIL"]
    if fails:
        L += ["## %d. Lỗi cần xử lý" % k, ""] + ["- %s %s: %s" % (i.get("piece", ""), i.get("size", ""), i["msg"]) for i in fails] + [""]
        k += 1
    L += ["## %d. Bước tiếp theo" % k, ""] + next_step + [""]
    md = "\n".join(L) + "\n"
    with open(os.path.join(work.dir, REPORT + ".md"), "w", encoding="utf-8") as f:
        f.write(md)
    sheets = []
    if res:
        (wh, wide), (lh, long) = compare_tables(res, sp, u, den, sizes, base)
        sheets += [("So sanh thong so", wh, wide), ("Chi tiet tung size", lh, long), ("Buoc nhay", *grading_table(res, u, den))]
        if res["seams"]:
            sheets.append(("Duong may", *seam_rows(res, u, den)))
    sheets += list(extra_sheets)
    sheets.append(("Kiem tra", *issue_rows(issues)))
    sheets.append(("Chi tiet rap", *piece_rows(ps, u)))
    report.write_xlsx(os.path.join(work.dir, REPORT + ".xlsx"), sheets)
    write_book(work, a, ps, sp, res, base)
    nd = work.sub("hinh")
    for nm in ps.piece_names():
        pcs = sorted(ps.by_name(nm), key=lambda p: 0 if p.size == base else 1 + (sizes.index(p.size) if p.size in sizes else 0))
        report.svg_overlay(os.path.join(nd, "chong_size_%s.svg" % safe(nm)), pcs, title="%s: %s" % (nm, ", ".join(p.size for p in pcs)))
    print(md)
    print("Đã ghi: %s/%s.md, %s.xlsx, hinh/" % (work.dir, REPORT, REPORT))
    return md


def piece_labels(work, ps, a=None):
    """Names shown for the pieces: the ones given, else the Vietnamese ones the next grade will write."""
    lab = {}
    if not getattr(a, "keep_names", False):
        lab = dict(names.auto_labels(ps, names.load_glossary(getattr(a, "name_map", None)))[0])
    lab.update((work.state.get("labels") or {}).get("pieces", {}))
    return lab


def spec_raw(a, sp):
    if not sp or not getattr(a, "spec", None) or str(a.spec).lower().endswith(".json"):
        return None
    try:
        return specmod.read_rows(a.spec, getattr(a, "sheet", None))[0]
    except (OSError, ValueError) as e:
        print("  ! không đọc lại được bảng thông số để in bản gốc: %s" % e)
        return None


def write_book(work, a, ps, sp, res, base):
    """BANG_DO_<mã>.xlsx/.pdf: customer's table + Vietnamese, the pattern measured at the same
    positions, grade steps, every sewing line, the seams that sew together."""
    raw = spec_raw(a, sp)
    tm_path = os.path.join(work.dir, translate.TM_FILE)
    tm = None
    if raw:
        tm, missing, guessed = translate.prepare(raw, tm_path)
    u = unit_of(a, sp, None)
    den = int(getattr(a, "frac", 16) or 16)
    try:
        xp, pp, notes, meas, guessed_pairs = book.build(work.dir, work.stem(), ps, sp, raw, res, u, den, base,
                                                        piece_labels(work, ps, a), tm)
    except Exception as e:  # noqa: BLE001  the book must never stop the grading
        print("  ! không ghi được bảng đo: %s" % e)
        return None
    print("Đã ghi bảng đo: %s%s" % (xp, " + " + os.path.basename(pp) if pp else ""))
    for n in notes:
        print("  ! " + n)
    if raw:
        miss = [t for t in translate.cell_texts(raw) if not (tm or {}).get(t)]
        chk = (tm or {}).get("_can_kiem", [])
        if miss or chk:
            print("  Bản dịch: %s (%d ô chưa dịch, %d ô máy ghép cần đọc lại)" % (tm_path, len(miss), len(chk)))
    return xp


def cmd_translate(a):
    """Put every text of the spec into ban_dich.json for translation; print what is still missing."""
    work = Work(a)
    sp = load_spec(a)
    raw = spec_raw(a, sp)
    if not raw:
        raise ValueError("translate needs the customer's spec as .xlsx or .csv (--spec)")
    path = os.path.join(work.dir, translate.TM_FILE)
    tm, missing, guessed = translate.prepare(raw, path)
    print("File dịch: %s" % path)
    print("Chưa dịch (%d):" % len(missing))
    for t in missing:
        print("  - " + t.replace("\n", " "))
    print("Máy ghép từ từ điển, cần đọc lại (%d):" % len(guessed))
    for t in guessed:
        print("  - %s  →  %s" % (t.replace("\n", " "), tm.get(t, "")))
    return 0 if not missing else 1


def verdict_of(res, issues):
    if not res:
        return None
    bad = [r for r in res["rows"] if r.get("status") in ("FAIL", "ERR")] + [r for r in res["seams"] if r.get("status") != "OK"]
    bad += [r for r in res["grade"] if r["status"] == "FAIL"]
    return not bad and not any(i["level"] == "FAIL" for i in issues)


def cmdline(a, cmd, work, extra=""):
    parts = ["python scripts/datpm.py", cmd, '"%s"' % work.state["source"]]
    if getattr(a, "spec", None):
        parts.append('--spec "%s"' % a.spec)
    if getattr(a, "map", None):
        parts.append('--map "%s"' % a.map)
    if getattr(a, "out", None):
        parts.append('--out "%s"' % a.out)
    return " ".join(parts) + extra


# ---------------------------------------------------------------- commands
def cmd_inspect(a):
    work = Work(a)
    ps = load_pattern(work, a)
    print("Đơn vị DXF: %s (%s)" % (ps.source_unit, ps.units_note))
    print("Mã hàng: %s | size gốc: %s | bảng nhảy: %s" % (ps.style or "-", ps.sample_size or "-", ps.grade_table or "-"))
    print("Layer: %s" % ", ".join(ps.meta.get("layers", [])))
    print("Size (%d): %s" % (len(ps.sizes), ", ".join(ps.sizes)))
    print(report.md_table(*piece_rows(ps, "cm")))
    for w in ps.warnings:
        print("  ! " + w)
    nd = work.sub("hinh")
    for nm in ps.piece_names():
        report.svg_overlay(os.path.join(nd, "chong_size_%s.svg" % safe(nm)), ps.by_name(nm), title=nm)
    print("Hình chồng size: %s" % nd)
    return 0


def write_points(ps, base, d, u="cm"):
    files = []
    for nm in ps.piece_names():
        p = ps.get(nm, base) or ps.by_name(nm)[0]
        R0 = measure.Resolver(ps, {"unit": u, "points": {}, "poms": {}, "base_size": p.size})
        f = R0.framed(nm, p.size)
        report.svg_overlay(os.path.join(d, "diem_%s.svg" % safe(nm)), [p], show_index=True,
                           title="%s %s: số điểm (đen = điểm góc)" % (p.name, p.size))
        report.write_csv(os.path.join(d, "diem_%s.csv" % safe(nm)), ["idx", "loai", "x " + u, "y " + u, "goc"],
                         [[i, "GOC" if i in p.turn else "cong", fmt(q[0], u), fmt(q[1], u), "%.0f" % geom.angle_at(f["pts"], i)]
                          for i, q in enumerate(f["pts"])])
        files.append(nm)
    return files


def cmd_points(a):
    work = Work(a)
    ps = load_pattern(work, a)
    base = a.size or ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else "")
    sel = PatternSetView(ps, [a.piece] if a.piece else None)
    d = work.sub(os.path.join("hinh", "diem"))
    for nm in sel.names:
        p = ps.get(nm, base) or ps.by_name(nm)[0]
        R0 = measure.Resolver(ps, {"unit": "cm", "points": {}, "poms": {}, "base_size": p.size})
        f = R0.framed(nm, p.size)
        print("\n== %s size %s (%d điểm, hệ trục: %s, cm, Y = canh sợi)" % (p.name, p.size, len(f["pts"]), f["frame"]))
        for i, q in enumerate(f["pts"]):
            if a.turns_only and i not in p.turn:
                continue
            print("  %-4d %-5s %9s %9s  góc %3.0f" % (i, "GOC" if i in p.turn else "cong", fmt(q[0], "cm"), fmt(q[1], "cm"), geom.angle_at(f["pts"], i)))
        for i, n in enumerate(f["notches"]):
            print("  bấm %-3d (%s, %s)" % (i, fmt(n["pt"][0], "cm"), fmt(n["pt"][1], "cm")))
    write_points(ps, base, d)
    print("\nHình đánh số điểm: %s" % d)
    return 0


class PatternSetView:
    def __init__(self, ps, wanted):
        if not wanted:
            self.names = ps.piece_names()
        else:
            R = measure.Resolver(ps, {"points": {}, "poms": {}})
            self.names = [R.piece_name(w) for w in wanted]


def cmd_spec(a):
    sp = specmod.load(a.file, unit=a.unit, sizes=a.sizes, sheet=a.sheet, header_row=a.header_row)
    specmod.check(sp)
    d = os.path.abspath(a.out) if a.out else os.path.join(os.path.dirname(os.path.abspath(a.file)), "out")
    os.makedirs(d, exist_ok=True)
    md = specmod.to_markdown(sp)
    with open(os.path.join(d, "BANG_THONG_SO.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    print("Đã ghi: %s/BANG_THONG_SO.md" % d)
    return 1 if any(i["level"] == "FAIL" for i in sp["issues"]) else 0


FIXED_MAP = "pom_map_DATPM.json"


def load_map_for(work, a, required=False):
    """The POM map for the pattern being read. After `grade` repaired the base size (points removed),
    the point numbers of the map were renumbered and kept as pom_map_DATPM.json in the working folder:
    that one is used whenever the working pattern is read, so every command measures the same points."""
    if not getattr(a, "map", None):
        if required:
            raise ValueError("this command needs the POM map (--map)")
        return None
    src = os.path.abspath(a.map)
    fx = work.state.get("map_fixed") or {}
    if work.is_working() and fx.get("src") == src and os.path.exists(fx.get("path", "")):
        if abs(os.path.getmtime(src) - fx.get("src_mtime", 0)) < 1e-3:
            print("Map đo: %s (số điểm đã đánh lại theo rập đã sửa)" % fx["path"])
            return measure.load_map(fx["path"])
        print("  ! map %s đã đổi sau lần nhảy size trước: dùng map mới như bạn viết (số điểm phải theo rập làm việc, "
              "xem hinh/diem sau khi chạy review)" % a.map)
    return measure.load_map(a.map)


def save_fixed_map(work, a, pmap):
    path = os.path.join(work.dir, FIXED_MAP)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pmap, f, ensure_ascii=False, indent=1)
    work.state["map_fixed"] = {"src": os.path.abspath(a.map), "src_mtime": os.path.getmtime(a.map), "path": path}
    work.save_state()


def measure_all(ps, pmap, sp, a):
    if not (pmap and sp):
        return None
    return measure.run(ps, pmap, sp, ps.sizes, default_tol=getattr(a, "default_tol", None))


def cmd_review(a):
    """First look: read, spec, points, measure, check before grading. Changes nothing."""
    work = Work(a)
    ps = load_pattern(work, a)
    sp = load_spec(a)
    pmap = load_map_for(work, a)
    order_sizes(ps, sp)
    base = pick_base(ps, sp, a)
    as_base(ps, base)
    pdir = work.sub(os.path.join("hinh", "diem"))
    write_points(ps, base, pdir)
    issues = checks.run(ps)
    pre = []
    if pmap and sp:
        pre = specgrade.precheck(ps, pmap, sp, base)
    res = measure_all(ps, pmap, sp, a)
    if res and len(ps.sizes) > 1:
        issues += [dict(i, size="") for i in grade.nest_checks(ps, base)]
    issues += pre
    ok = verdict_of(res, issues)
    pre_fail = [r for r in pre if r["level"] == "FAIL"]
    intro = ["**Kết luận: %s**" % ("CHƯA ĐO THÔNG SỐ (thiếu %s)" % " và ".join(x for x, v in (("--spec", sp), ("--map", pmap)) if not v)
                                   if ok is None else ("ĐẠT" if ok else "CHƯA ĐẠT")),
             "", "> Lệnh `review` **chỉ kiểm tra, không sửa gì**. Size gốc: **%s**." % base]
    sec = [("Điểm rập (để viết map đo)", ["Số điểm của từng chi tiết ở size %s: `hinh/diem/diem_<chi tiết>.svg` và `.csv`." % base])]
    if pre:
        sec.append(("Kiểm tra trước khi nhảy size", ["%s **%s** %s: %s" % ("-", LV_VI[r["level"]], r["piece"], r["msg"]) for r in pre]
                    or ["Không thấy vấn đề."]))
    elif pmap is None or sp is None:
        sec.append(("Kiểm tra trước khi nhảy size", ["Cần cả bảng thông số và map đo."]))
    nxt = []
    if ok is None:
        nxt = ["Xác nhận đơn vị và cách đo từng POM, viết map đo theo `hinh/diem/`, rồi chạy lại: `%s`" % cmdline(a, "review", work, ' --map "pom_map.json"')]
    else:
        if pre_fail:
            nxt.append("**Chưa nên nhảy size**: còn %d lỗi ở mục kiểm tra trước khi nhảy (sửa trong CAD rồi chạy lại `review`)." % len(pre_fail))
        if len(ps.sizes) == 1 or not ok:
            nxt.append("Bạn có muốn **nhảy size theo bảng thông số của khách** không? Size gốc %s giữ nguyên, các size khác cộng đúng "
                       "bước nhảy của bảng thông số, giữ dáng size gốc:  `%s`" % (base, cmdline(a, "grade", work)))
        nxt.append("Chưa có gì bị sửa. Lệnh nhảy size chỉ chạy khi bạn đồng ý.")
    write_report(work, a, "Báo cáo kiểm tra rập: %s" % work.stem(), ps, sp, pmap, base, res, issues, intro, sec, nxt,
                 [("Truoc nhay size", *issue_rows(pre))] if pre else [])
    work.log("review", "kiểm tra%s" % (", %s" % ("ĐẠT" if ok else "CHƯA ĐẠT") if ok is not None else ""))
    return 0 if ok else 1


def cmd_check(a):
    """Measure the working pattern against the spec."""
    work = Work(a)
    ps = load_pattern(work, a)
    sp = load_spec(a)
    pmap = load_map_for(work, a, required=True)
    order_sizes(ps, sp)
    base = pick_base(ps, sp, a)
    as_base(ps, base)
    issues = checks.run(ps)
    if len(ps.sizes) > 1:
        issues += [dict(i, size="") for i in grade.nest_checks(ps, base)]
        sh = specgrade.shape_check(ps, base, pmap, {})
        issues += [r for r in sh if "angle" in r["msg"] or "crosses" in r["msg"]]
    res = measure_all(ps, pmap, sp, a)
    ok = verdict_of(res, issues)
    intro = ["**Kết luận: %s**" % ("ĐẠT" if ok else "CHƯA ĐẠT"), "", "> Đo trên rập `%s`. Không sửa gì." % os.path.basename(ps.meta["file"])]
    nxt = ["Rập đạt thông số." if ok else "Xem các dòng LỆCH ở trên và sheet `So sanh thong so` trong file Excel."]
    write_report(work, a, "Báo cáo đo rập: %s" % work.stem(), ps, sp, pmap, base, res, issues, intro, [], nxt)
    work.log("check", "đo rập, %s" % ("ĐẠT" if ok else "CHƯA ĐẠT"))
    return 0 if ok else 1


def auto_names(work, ps, a, base=None):
    """Vietnamese names without accents for every piece named in Chinese or English (labels of the
    output file; the names inside stay the customer's so the POM map keeps working). A name the user
    gave (--piece-names, rename) is never replaced. Returns notes."""
    if getattr(a, "keep_names", False):
        return []
    lab, notes = names.auto_labels(ps, names.load_glossary(getattr(a, "name_map", None)), base)
    have = (work.state.get("labels") or {}).get("pieces", {})
    new = {k: v for k, v in lab.items() if k not in have}
    taken = set(have.values())
    for k in list(new):
        b, i = new[k], 2
        while new[k] in taken:
            new[k] = "%s %d" % (b, i)
            i += 1
        taken.add(new[k])
    if new:
        work.state.setdefault("labels", {}).setdefault("pieces", {}).update(new)
        work.save_state()
        print("Tên chi tiết trong file xuất ra (tiếng Việt không dấu): " + ", ".join(
            "%s → %s" % (names.rescue_mojibake(k), v) for k, v in new.items()))
    for n in notes:
        print("  ! " + n)
    return notes


def set_labels(work, a):
    """--piece-names / --size-names: the names the written file shows (kept in the working folder)."""
    pl, sl = parse_pairs(getattr(a, "piece_names", None)), parse_pairs(getattr(a, "size_names", None))
    if not pl and not sl:
        return False
    lab = work.state.setdefault("labels", {})
    if pl:
        lab.setdefault("pieces", {}).update(pl)
    if sl:
        lab.setdefault("sizes", {}).update(sl)
    work.save_state()
    return True


def repair_rows(rows):
    return ["- **%s** %s: %s" % ("ĐÃ SỬA" if r["level"] == "FIXED" else LV_VI[r["level"]], r["piece"], r["msg"]) for r in rows]


def cmd_grade(a):
    """Grade the working pattern from the customer's spec."""
    work = Work(a)
    ps = load_pattern(work, a)
    sp = load_spec(a)
    pmap = load_map_for(work, a, required=True)
    if not sp:
        raise ValueError("grade needs the customer's spec (--spec)")
    order_sizes(ps, sp)
    base = pick_base(ps, sp, a)
    as_base(ps, base)
    sizes = [s.strip() for s in a.grade_sizes.split(",")] if a.grade_sizes else list(sp["sizes"])
    work.out_units = getattr(a, "out_units", None)
    work.rule_tol = getattr(a, "rule_tol", None)
    use_rul = bool(ps.meta.get("rul")) and len(ps.sizes) > 1 and not a.regrade
    set_labels(work, a)
    work.name_notes = auto_names(work, ps, a, base)
    fixrows = []
    if use_rul:
        print("Rập có RUL của khách: không tự sửa điểm (số điểm phải giữ như RUL), lỗi rập được báo ở dưới.")
    elif not a.no_fix:
        # repair the base size first: doubled points, hooks, tiny loops, notches on the sew line.
        # Graded, each of them grows into a visible fault in every size.
        print("Sửa rập gốc trước khi nhảy (size %s)..." % base)
        ps, rmaps, fixrows = repair.repair_base(ps, base)
        pmap, rnotes = repair.remap_map(pmap, rmaps, ps, base)
        save_fixed_map(work, a, pmap)
        fixrows = [r for r in fixrows if r["level"] == "FIXED"]
        for r in fixrows:
            print("  ĐÃ SỬA %s: %s" % (r["piece"], r["msg"]))
        for n in rnotes:
            print("  map: " + n)
        if not fixrows:
            print("  rập gốc sạch, không phải sửa gì")
    print("Kiểm tra trước khi nhảy size (size gốc %s)..." % base)
    pre = specgrade.precheck(ps, pmap, sp, base)
    if use_rul:
        pre += specgrade.rul_check(ps, pmap, sp, base, sizes)
    for r in pre:
        if r["level"] != "INFO":
            print("  %s %s: %s" % (LV_VI[r["level"]], r["piece"], r["msg"]))
    fails = [r for r in pre if r["level"] == "FAIL"]
    if fails and not a.force:
        intro = ["**Kết luận: CHƯA NHẢY SIZE**: kiểm tra trước khi nhảy còn %d lỗi." % len(fails), "",
                 "> Không có gì bị sửa. Nhảy size trên một rập lỗi sẽ mang lỗi đó sang mọi size."]
        sec = [("Kiểm tra trước khi nhảy size", ["- **%s** %s: %s" % (LV_VI[r["level"]], r["piece"], r["msg"]) for r in pre])]
        nxt = ["Sửa các lỗi trên trong CAD (hoặc sửa map / bảng thông số) rồi chạy lại. Nếu bạn chắc chắn vẫn muốn nhảy: thêm `--force`."]
        write_report(work, a, "Nhảy size: %s" % work.stem(), ps, sp, pmap, base, None, pre, intro, sec, nxt,
                     [("Truoc nhay size", *issue_rows(pre))])
        work.log("grade", "DỪNG: %d lỗi trước khi nhảy" % len(fails))
        return 1
    if use_rul:
        print("Nhảy size theo RUL của khách (%s), chỉ chỉnh size lệch thông số..." % os.path.basename(ps.meta["rul"]))
    else:
        print("Nhảy size %s từ size gốc %s theo bảng thông số..." % (", ".join(sizes), base))
    out, info = specgrade.grade(ps, pmap, sp, base, sizes, use_rul=use_rul)
    sizes = info["sizes_out"]
    for n in info["notes"]:
        print("  " + n)
    shape = specgrade.shape_check(out, base, pmap, info)
    how = ("theo RUL của khách `%s`, chỉnh theo `%s`" % (os.path.basename(ps.meta["rul"]), os.path.basename(a.spec))) if use_rul \
        else "theo `%s`" % os.path.basename(a.spec)
    wrows = work.save_pattern(out, "grade", "nhảy size %s từ size gốc %s %s" % (", ".join(sizes), base, how), layer_map=getattr(a, "layer_map", None) if not work.is_working() else None)
    # measure what was written, read back from the file (what the CAD will see)
    back = read_working(work)
    inv = {new: old for old, new in work.state.get("names", {}).items()}
    for p in back.pieces:
        if p.name in inv:
            p.extra["original_name"] = inv[p.name]
    back.meta["file"] = work.pattern_path()
    order_sizes(back, sp)
    as_base(back, base)
    issues = checks.run(back) + shape + wrows + [r for r in pre if r["level"] != "INFO"]
    res = measure_all(back, pmap, sp, a)
    ok = verdict_of(res, issues)
    intro = ["**Kết luận: %s**" % ("ĐẠT: đã nhảy size, mọi POM và đường may đúng thông số, dáng giữ như size gốc" if ok else "CHƯA ĐẠT: xem các mục dưới"),
             "", "> Size gốc **%s %s**. Rập làm việc: `%s` + `.rul` (các size lồng trên một chi tiết)." % (
                 base, "giữ nguyên dáng và số đo, chỉ sửa %d lỗi vẽ (mục \"Sửa rập gốc trước khi nhảy size\")" % len(fixrows) if fixrows
                 else "không bị sửa", work.state["pattern"])]
    sts = [st for s in sizes for st in info["sizes"].get(s, [])]
    rul_body, rul_sheet = rul_section(ps, back, info, base, a) if use_rul else ([], None)
    lw = getattr(work, "last_write", None) or {}
    if lw.get("mode") == "customer":
        rul_body += ["", "File xuất ra **là file của khách**: DXF giữ nguyên hình, layer, chữ (chỉ đổi số hiệu quy tắc khi một quy tắc "
                     "phải tách và tên chi tiết khi đổi tên); RUL giữ nguyên tiêu đề, số hiệu quy tắc, cách ghi số. CAD đọc được file "
                     "của khách thì đọc được file này."]
    elif lw.get("mode") == "astm":
        rul_body += ["", "Ghi theo định dạng ASTM D6673: size gốc + quy tắc nhảy **chỉ ở điểm cần** (góc đường cắt, hai đầu đường nội bộ, "
                     "lỗ khoan, điểm mà CAD dời tỷ lệ sẽ lệch); điểm cong không có quy tắc, CAD tự dời tỷ lệ + `.rul`. Khi import vào CAD nhớ để file `.rul` cùng tên cùng thư mục; nếu CAD chỉ hiện "
                     "size gốc thì CAD chưa đọc file `.rul`."]
    if lw:
        rul_body += ["", ("**Đã đọc lại file vừa xuất** (như CAD dựng các size từ DXF + RUL) và so từng điểm của mọi size với hình "
                          "trong báo cáo: khớp, lệch lớn nhất %.3f mm." % lw.get("worst", 0.0)) if not lw.get("problems") else
                     ("**FILE XUẤT RA KHÔNG KHỚP BÁO CÁO** ở %d chỗ (lệch tới %.2f mm): KHÔNG dùng file này cho sản xuất, "
                      "xem các dòng LỖI 'File xuất ra đọc lại không đúng'." % (len(lw["problems"]), lw.get("worst", 0.0)))]
    cad_body, cad_sheet = cad_table(work)
    body = rul_body + ([""] if rul_body else []) + ["Mỗi size được nhảy từ size liền trước, theo hướng ra ngoài từ size gốc. Đường cong giữa hai điểm góc được giữ nguyên dáng "
            "(xoay và co giãn theo dây cung), góc ở mỗi điểm góc giữ như size gốc, điểm trên đường gập chỉ trượt dọc đường gập.", ""]
    body += [report.md_table(["Size", "Chi tiết", "Vòng lặp", "Góc đổi nhiều nhất (độ)", "Chưa đạt"],
                             [[s, ", ".join(st["pieces"]), st["iterations"], "%.1f" % st["max_angle_change"], ", ".join(st["unreached"]) or "-"]
                              for s in sizes for st in info["sizes"].get(s, [])])] if sts else []
    sw = [r for r in shape if r["level"] in ("FAIL", "WARN")]
    body += ["", "Kiểm tra dáng sau khi nhảy: " + ("không thấy méo dáng." if not sw else "%d điểm cần xem:" % len(sw))]
    body += ["- **%s** %s %s: %s" % (LV_VI[r["level"]], r["piece"], r["size"], r["msg"]) for r in sw]
    sec = [("Kiểm tra trước khi nhảy size", ["- **%s** %s: %s" % (LV_VI[r["level"]], r["piece"], r["msg"]) for r in pre] or ["Không thấy vấn đề."]),
           ("Nhảy size và kiểm tra dáng", body)]
    if fixrows:
        sec.insert(0, ("Sửa rập gốc trước khi nhảy size", [
            "Những lỗi vẽ dưới đây không thấy trên màn hình nhưng khi nhảy size sẽ to ra ở mọi size (vòng nhỏ, chi tiết lạ mọc ra, "
            "dấu bấm cắt vào trong chi tiết). Skill đã sửa trên size gốc trước khi nhảy; không điểm nào dời quá chính lỗi đó "
            "(dưới 0,6 mm), dáng rập giữ nguyên. File gốc của khách không bị sửa. Tắt bằng `--no-fix`.", ""] + repair_rows(fixrows)))
    if cad_body:
        sec.append(("Đối chiếu sau khi import vào CAD", cad_body))
    nxt = ["Mở `%s` trong CAD (để file `.rul` cùng thư mục) và xem chồng size; hình chồng size: `hinh/chong_size_<chi tiết>.svg`." % work.state["pattern"],
           "Đo lại bất cứ lúc nào: `%s`. Đổi tên chi tiết: `%s`." % (cmdline(a, "check", work), cmdline(a, "rename", work))]
    sheets = [("Truoc nhay size", *issue_rows(pre)), ("Kiem tra dang", *issue_rows(shape))]
    if rul_sheet:
        sheets.append(("Thay doi RUL", *rul_sheet))
    if cad_sheet:
        sheets.append(("Doi chieu CAD", *cad_sheet))
    write_report(work, a, "Nhảy size: %s" % work.stem(), back, sp, pmap, base, res, issues, intro, sec, nxt, sheets)
    return 0 if ok else 1


def cad_table(work):
    """Numbers to look at in the CAD after import: for each piece the rule of the point that moves
    most, every size, as written in the file. The CAD's rule table must show the same numbers
    (or their size-to-size steps when it shows steps); 10x or 25.4x bigger = a unit mix-up."""
    path = work.pattern_path()
    rul = path and dxfio.sibling_rul(path)
    if not rul:
        return [], None
    rd = work.state.get("read") or {}
    raw = dxfio.read_pattern(path, units=rd.get("units"), encoding=rd.get("encoding"))
    info = dxfio.read_rul(rul, raw.source_unit)
    u = {"in": "inch", "mm": "mm", "cm": "cm"}.get(info["unit"], info["unit"])
    sizes = info["sizes"]
    rows = []
    for p in raw.pieces:
        best = None
        for k, rid in p.grade.items():
            r = info["rules"].get(rid)
            if not r:
                continue
            m = max(abs(v[0]) + abs(v[1]) for v in r.values())
            if best is None or m > best[0]:
                best = (m, k, rid, r)
        if best:
            _, k, rid, r = best
            rows.append([p.name, k, rid] + ["%g, %g" % r.get(s, (0, 0)) for s in sizes])
    head = ["Chi tiết", "Điểm", "Quy tắc"] + ["%s (dx, dy %s)" % (s, u) for s in sizes]
    L = ["Sau khi import (Optitex: định dạng AAMA, **bỏ tích \"Don't build Sizes\"**; Lectra: DXF + RUL), mỗi chi tiết phải là "
         "**một** chi tiết có đủ %d size (%s), không phải %d chi tiết rời. Chọn điểm ghi dưới đây, bảng quy tắc của CAD phải ra "
         "**đúng các số này** (đơn vị %s, so với size gốc %s; CAD hiện theo bước thì là hiệu giữa hai size liền nhau). "
         "Số trong CAD gấp 10 lần hay 25,4 lần là CAD đọc sai đơn vị: chọn lại đơn vị khi import." % (
             len(sizes), " ".join(sizes), len(sizes) * len(raw.pieces), u, info["sample"]), "",
         report.md_table(head, rows)]
    return L, (head, rows)


def rul_section(cust, out, info, base, a):
    """What happened to the customer's RUL: per size kept / corrected / added, and every rule value changed."""
    k = model.UNIT_MM[cust.source_unit]
    f = "%.4f" if cust.source_unit == "in" else "%.2f"
    pair = lambda d: "%s, %s" % (f % (d[0] / k), f % (d[1] / k))
    rows, per = [], {}
    for n in out.piece_names():
        b = out.get(n, base)
        for s in info["sizes_out"]:
            p, c = out.get(n, s), cust.get(n, s)
            if s == base or p is None or c is None or len(c.boundary) != len(b.boundary):
                continue
            for v, rid in sorted(b.grade.items()):
                d0 = geom.sub(c.boundary[v], b.boundary[v])
                d1 = geom.sub(p.boundary[v], b.boundary[v])
                mv = geom.dist(d0, d1)
                if mv > 0.05:
                    rows.append([n, v, rid, s, pair(d0), pair(d1), "%.2f" % mv])
                    per[s] = max(per.get(s, 0.0), mv)
    L = ["Rập của khách là size gốc + RUL `%s`. Bước nhảy của RUL được **giữ nguyên**; size nào có POM hoặc đường may lệch "
         "thông số quá dung sai rập thì chỉnh quy tắc ít nhất có thể, giữ dáng size đó của khách. Size gốc không đổi." %
         os.path.basename(cust.meta.get("rul", "")), ""]
    tbl = []
    for s in info["sizes_out"]:
        if s == base:
            tbl.append([s, "size gốc, không đổi"])
        elif s in info.get("added_sizes", []):
            tbl.append([s, "size mới (không có trong RUL): nối tiếp bước nhảy RUL rồi chỉnh theo thông số"])
        elif s not in per:
            tbl.append([s, "giữ nguyên RUL của khách"])
        else:
            tbl.append([s, "đã chỉnh: dời nhiều nhất %.2f mm so với RUL của khách" % per[s]])
    L += [report.md_table(["Size", "Kết quả"], tbl), ""]
    head = ["Chi tiết", "Điểm", "Quy tắc", "Size", "RUL khách (dx, dy) %s" % cust.source_unit, "Mới (dx, dy) %s" % cust.source_unit, "Dời mm"]
    if rows:
        L += ["Quy tắc đã chỉnh (%d dòng%s):" % (len(rows), ", đủ trong sheet `Thay doi RUL`" if len(rows) > 60 else ""), "",
              report.md_table(head, rows[:60])]
    else:
        L += ["Không quy tắc nào của khách phải chỉnh."]
    return L, (head, rows)


def cmd_rename(a):
    """Piece names in Vietnamese without accents, in the working pattern."""
    work = Work(a)
    work.rule_tol = getattr(a, "rule_tol", None)
    if getattr(a, "piece_names", None) or getattr(a, "size_names", None):
        have = work.pattern_path() and os.path.exists(work.pattern_path())
        ps = read_working(work) if have else None     # read with the old labels, before they change
        if ps is not None:
            ps.meta["file"] = work.pattern_path()
            relabel(ps, *[dict((work.state.get("labels") or {}).get(k, {}), **parse_pairs(getattr(a, v, None)))
                          for k, v in (("pieces", "piece_names"), ("sizes", "size_names"))])   # refuse clashes before saving
        set_labels(work, a)
        lab = work.state["labels"]
        rows = [[o, n] for o, n in lab.get("pieces", {}).items()] + [["size " + o, "size " + n] for o, n in lab.get("sizes", {}).items()]
        print(report.md_table(["Trong file gốc", "File xuất ra"], rows))
        if ps is None:
            print("Chưa có rập làm việc: tên mới được ghi khi chạy `grade`.")
            work.log("rename", "đặt tên: %s (ghi khi nhảy size)" % ", ".join("%s → %s" % (o, n) for o, n in rows))
            return 0
        ps.sample_size = ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else "")
        work.save_pattern(ps, "rename", "đặt tên: %s" % ", ".join("%s → %s" % (o, n) for o, n in rows))
        print("Đã ghi tên mới vào %s." % work.pattern_path())
        return 0
    ps = load_pattern(work, a)
    before = dict((work.state.get("labels") or {}).get("pieces", {}))
    if getattr(a, "again", False):
        work.state.setdefault("labels", {})["pieces"] = {}
    auto_names(work, ps, a, ps.sample_size or None)
    lab = (work.state.get("labels") or {}).get("pieces", {})
    if lab == before:
        print("Tên chi tiết đã là tiếng Việt không dấu, không cần đổi.")
        return 0
    rows = [[names.rescue_mojibake(o), n] for o, n in lab.items()]
    print(report.md_table(["Tên trong file gốc", "Tên trong file xuất ra"], rows))
    if work.is_working():
        ps = read_working(work)
        ps.meta["file"] = work.pattern_path()
        ps.sample_size = ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else "")
        work.save_pattern(ps, "rename", "đổi tên %d chi tiết: %s" % (len(rows), ", ".join("%s → %s" % (o, n) for o, n in rows)))
        print("Đã đổi tên trong rập làm việc %s (map đo viết bằng tên gốc vẫn dùng được)." % work.pattern_path())
    else:
        ps.sample_size = ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else "")
        work.save_pattern(ps, "rename", "đổi tên %d chi tiết: %s" % (len(rows), ", ".join("%s → %s" % (o, n) for o, n in rows)),
                          layer_map=getattr(a, "layer_map", None))
        print("Đã ghi rập làm việc %s với tên mới." % work.pattern_path())
    return 0


def cmd_selftest(a):
    test = os.path.join(HERE, "..", "tests", "test_datpm.py")
    if not os.path.exists(test):
        print("!! tests/test_datpm.py not found next to scripts/")
        return 2
    import subprocess
    return subprocess.call([sys.executable, test])


def _utf8_console():
    """Windows: when Claude Code runs the script, stdout is a pipe in the ANSI code page (cp1252) and
    Vietnamese or Chinese text would stop the script with UnicodeEncodeError. Write UTF-8 instead."""
    for st in (sys.stdout, sys.stderr):
        try:
            if (st.encoding or "").lower().replace("-", "") != "utf8":
                st.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(prog="datpm", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("file", help="pattern file (DXF, or DXF + .rul of the same name)")
        p.add_argument("--out", help="working folder (default: 'out' next to the pattern file)")
        p.add_argument("--new", action="store_true", help="start the working folder again from this file")
        p.add_argument("--from-source", action="store_true", help="read the original file, not the working pattern")
        p.add_argument("--units", help="unit of the DXF coordinates if not detected: mm, cm, in")
        p.add_argument("--layer-map", help="JSON {layer name: ASTM layer number} for named layers")
        p.add_argument("--sizes", help="size order of the DXF, comma separated (also read from block names)")
        p.add_argument("--rul", help="RUL grade rule table of the DXF (default: <name>.rul next to it)")
        p.add_argument("--no-rul", action="store_true", help="ignore a .rul next to the DXF")
        p.add_argument("--encoding", help="text encoding of the DXF if names read wrong: gbk, big5, cp1258, cp1252, utf-8")
        p.add_argument("--unit", help="unit of the report (default: the spec's unit)")
        p.add_argument("--frac", type=int, default=16, help="inch fractions to 1/N in the report (default 16)")
        p.add_argument("--base", help="base (sample) size, if the file does not say it")

    def specargs(p, required=False):
        p.add_argument("--spec", required=required, help="customer spec sheet (xlsx, csv, json)")
        p.add_argument("--spec-unit", help="unit of the spec if not detected: cm, in, mm")
        p.add_argument("--spec-sizes", help="size columns of the spec, comma separated, if not detected")
        p.add_argument("--sheet", help="sheet name of the spec workbook")
        p.add_argument("--header-row", type=int, help="row of the size labels in the spec (1 = first)")
        p.add_argument("--default-tol", type=float, help="tolerance (spec unit) for POM without one")

    p = sub.add_parser("review", help="first step: check everything, change nothing")
    common(p)
    specargs(p)
    p.add_argument("--map", help="POM map JSON (how each POM is measured on the pattern)")
    p.set_defaults(fn=cmd_review)
    p = sub.add_parser("check", help="measure the working pattern against the spec")
    common(p)
    specargs(p, True)
    p.add_argument("--map", required=True)
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("grade", help="grade from the customer's spec, keeping the base shape")
    common(p)
    specargs(p, True)
    p.add_argument("--map", required=True)
    p.add_argument("--grade-sizes", help="only these sizes, comma separated (default: every size of the spec)")
    p.add_argument("--force", action="store_true", help="grade even when the check before grading found errors")
    p.add_argument("--keep-names", action="store_true", help="keep the piece names of the customer's file (default: "
                   "Vietnamese without accents, THAN TRUOC)")
    p.add_argument("--name-map", help="JSON glossary for piece names, e.g. {\"领座\": \"Chân cổ\"}")
    p.add_argument("--no-fix", action="store_true", help="do not repair the base size before grading (doubled points, "
                   "hooks, tiny loops, notches on the sew line)")
    p.add_argument("--piece-names", help="names the written file shows, old=new pairs: \"前片#2=前片,前片=LOT TRUOC\"")
    p.add_argument("--size-names", help="size labels the written file shows, old=new pairs: \"00=OO\"")
    p.add_argument("--regrade", action="store_true", help="base size + RUL: ignore the customer's grade steps and grade again "
                   "from the spec only (default: keep the RUL steps, correct only the sizes that miss the spec)")
    p.add_argument("--out-units", choices=["in", "mm"], help="unit of the written DXF + RUL when the customer sent no RUL "
                   "(default: in, read the same way by every CAD; with the customer's RUL its unit is always used)")
    p.add_argument("--rule-tol", type=float, help="mm (default 0.05): a point gets its own grade rule only when the CAD's "
                   "proportional move would miss it by more than this. 0.3 drops the rules on curve points of a pattern drawn size by size")
    p.set_defaults(fn=cmd_grade)
    p = sub.add_parser("rename", help="piece names in Vietnamese, no accents, upper case")
    common(p)
    p.add_argument("--name-map", help="JSON glossary, e.g. {\"领座\": \"Chân cổ\"}")
    p.add_argument("--again", action="store_true", help="name every piece again from the glossary (drops earlier names)")
    p.add_argument("--piece-names", help="give these names exactly, old=new pairs (names of the customer's file): "
                   "\"前片#2=前片,前片=LOT TRUOC\"; no Vietnamese translation then")
    p.add_argument("--size-names", help="size labels the file shows, old=new pairs: \"00=OO\"")
    p.add_argument("--rule-tol", type=float, help="mm (default 0.05): a point gets its own grade rule only when the CAD's "
                   "proportional move would miss it by more than this. 0.3 drops the rules on curve points of a pattern drawn size by size")
    p.set_defaults(fn=cmd_rename)
    p = sub.add_parser("translate", help="spec texts into ban_dich.json for the Vietnamese translation")
    common(p)
    specargs(p, required=True)
    p.set_defaults(fn=cmd_translate)
    p = sub.add_parser("inspect", help="what is in the file")
    common(p)
    p.set_defaults(fn=cmd_inspect)
    p = sub.add_parser("points", help="numbered points of each piece, to write the POM map")
    common(p)
    p.add_argument("--piece")
    p.add_argument("--size")
    p.add_argument("--turns-only", action="store_true")
    p.set_defaults(fn=cmd_points)
    p = sub.add_parser("spec", help="read and check the customer spec")
    p.add_argument("file")
    p.add_argument("--out")
    p.add_argument("--unit")
    p.add_argument("--sizes")
    p.add_argument("--sheet")
    p.add_argument("--header-row", type=int)
    p.set_defaults(fn=cmd_spec)
    p = sub.add_parser("selftest")
    p.set_defaults(fn=cmd_selftest)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (ValueError, measure.MapError, OSError) as e:
        print("!! %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
