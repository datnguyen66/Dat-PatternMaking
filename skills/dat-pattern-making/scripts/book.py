"""The measurement book of a style: BANG_DO_<style>.xlsx (+ .pdf).

Sheet THONG SO, top to bottom:
  1. the customer's spec table exactly as sent (English / Chinese kept), every line followed by a
     line in small letters with its Vietnamese translation (comments too);
  2. the PATTERN measured at the very same positions, same rows, same columns, every size; each
     value coloured (green = on spec, yellow = within the customer's tolerance, red = off) with the
     difference in small letters under it;
  3. grade steps: the customer's step and the pattern's step between each pair of sizes.
Sheet KHOP DUONG MAY: the seams sewn together, both sides measured in every size, the difference
(e.g. how much the sleeve cap is longer than the armhole).
Sheet DO DUONG MAY: every edge of every sewing line, every size, and its steps.
Sheet BANG NHAY SIZE: the grade table by measuring position (what the grading follows).
Sheet CHI TIET: piece names (file / Vietnamese), sizes, points.

Built as blocks of cells first, then written to Excel (openpyxl when installed, else the plain
writer of report.py) and to PDF (fpdf2 + a Unicode TrueType font, when installed).
"""
import os
import re

import seamauto
import translate
from model import show, show_spec, to_mm

FILL = {"ok": "C6EFCE", "warn": "FFEB9C", "bad": "FFC7CE", "na": "EDEDED", "h": "D9E1F2", "base": "FCE4D6", "title": "1F4E78"}


def C(t, *st):
    return {"t": "" if t is None else str(t), "s": set(st)}


def _trim(rows):
    """Drop columns empty in every row, and empty rows at both ends."""
    rows = [[("" if c is None else c) for c in r] for r in rows]
    w = max((len(r) for r in rows), default=0)
    rows = [r + [""] * (w - len(r)) for r in rows]
    keep = [j for j in range(w) if any(str(r[j]).strip() for r in rows)]
    out = [[r[j] for j in keep] for r in rows]
    while out and not any(str(c).strip() for c in out[0]):
        out.pop(0)
    while out and not any(str(c).strip() for c in out[-1]):
        out.pop()
    return out, keep


def _cell_text(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).replace("\t", " ").strip()


def _vn_row(row, tm, skip=()):
    vals, any_ = [], False
    for j, c in enumerate(row):
        if j in skip:
            vals.append(C("", "vn"))
            continue
        v, guessed = translate.lookup(tm, _cell_text(c))
        if v:
            any_ = True
        vals.append(C(v + (" (?)" if guessed else ""), "vn"))
    return vals if any_ else None


def customer_block(raw, tm, sp):
    rows, keep = _trim(raw)
    hr = sp["header_row"] - 1 if sp else -1
    first = next(i for i, r in enumerate(raw) if any(str(c).strip() for c in r))
    out = []
    for i, r in enumerate(rows):
        src_i = first + i
        st = ("h",) if src_i == hr else ()
        out.append([C(_cell_text(c), *st) for c in r])
        vn = _vn_row(r, tm)
        if vn:
            out.append(vn)
    return {"title": "1. BẢNG THÔNG SỐ CỦA KHÁCH HÀNG (bản gốc; dòng chữ nhỏ bên dưới là bản dịch tiếng Việt)", "rows": out}, keep, first


def _status(r):
    return {"OK": "ok", "WARN": "warn", "FAIL": "bad", "ERR": "na"}.get(r.get("status"), "na")


def _res_by_spec_row(sp, res):
    """{spec pom index: {size: measure row}} following the map's "spec" codes, in order."""
    if not res:
        return {}
    pmap = res["resolver"].m
    by_code = {}
    for code, d in pmap.get("poms", {}).items():
        by_code.setdefault(str(d.get("spec", code)).upper(), []).append(code)
    rows = {}
    for r in res["rows"]:
        rows.setdefault(r["code"], {})[r["size"]] = r
    out, taken = {}, {}
    for k, p in enumerate(sp["poms"]):
        codes = by_code.get(p["code"].upper(), [])
        n = taken.get(p["code"].upper(), 0)
        if n < len(codes):
            out[k] = rows.get(codes[n], {})
            taken[p["code"].upper()] = n + 1
    return out


def pattern_block(raw, keep, first, sp, res, u, den, base, tm):
    """Section 2: the pattern measured at the customer's positions, the customer's layout."""
    hdr = raw[sp["header_row"] - 1]
    hdr = [hdr[j] if j < len(hdr) else "" for j in keep]
    size_col = {}
    for j, h in enumerate(hdr):
        if _cell_text(h) in sp["sizes"]:
            size_col[j] = _cell_text(h)
    out = [[C(_cell_text(h) + (" (gốc)" if size_col.get(j) == base else ""), "h", *(("base",) if size_col.get(j) == base else ()))
            for j, h in enumerate(hdr)]]
    vn = _vn_row(hdr, tm)
    if vn:
        out.append(vn)
    meas = _res_by_spec_row(sp, res)
    ptol = (res or {}).get("ptol_mm", 3.0)
    for k, p in enumerate(sp["poms"]):
        r = raw[p["row"] - 1] if p["row"] - 1 < len(raw) else []
        r = [r[j] if j < len(r) else "" for j in keep]
        mrow = meas.get(k)
        line, small = [], []
        for j, c in enumerate(r):
            s = size_col.get(j)
            if s is None:
                line.append(C(_cell_text(c)))
                v, g = translate.lookup(tm, _cell_text(c))
                small.append(C(v + (" (?)" if g and v else ""), "vn"))
                continue
            m = (mrow or {}).get(s)
            if not m or m.get("measured_mm") is None:
                line.append(C("chưa đo" if not mrow else "không đo được", "na"))
                small.append(C("", "vn"))
                continue
            if m.get("spec") is not None and m.get("diff_mm") is not None:
                val = to_mm(m["spec"], u) + m["diff_mm"]
                line.append(C(show(val, u, den), _status(m)))
                small.append(C("lệch " + show(m["diff_mm"], u, den, True) if abs(m["diff_mm"]) > 0.05 else "khớp", "vn", _status(m)))
            else:
                line.append(C(show(m["measured_mm"], u, den), "na"))
                small.append(C("", "vn"))
        out.append(line)
        out.append(small)
    note = ("Đo trên rập ở đúng vị trí của bảng khách (map đo pom_map.json). Màu: xanh = khớp (lệch ≤ %s), vàng = trong dung sai "
            "của khách, đỏ = vượt dung sai, xám = chưa có cách đo trong map." % show(ptol, u, den))
    return {"title": "2. BẢNG ĐO RẬP (cùng vị trí, cùng thứ tự với bảng thông số của khách)", "note": note, "rows": out}


def _code(p):
    return re.sub(r"#\d+$", "", p["code"])


def _desc(p, raw):
    """(text to show, Vietnamese) for a POM: the customer's own description cell (first one that is
    English / Chinese) and its translation; the spec's joined description when the row is not known."""
    r = raw[p["row"] - 1] if raw and 0 < p.get("row", 0) <= len(raw) else []
    for c in r:
        t = _cell_text(c)
        if translate.needs_translation(t) and t != _code(p):
            return t, translate.lookup(TM_HOLDER.get("tm") or {}, t)[0]
    d = p.get("desc", "")
    return d, translate.lookup(TM_HOLDER.get("tm") or {}, d)[0]


TM_HOLDER = {}


def steps_block(sp, res, u, den, base, tm, raw=None):
    sizes = sp["sizes"]
    pairs = list(zip(sizes[:-1], sizes[1:]))
    head = [C("Mã", "h"), C("Vị trí đo", "h"), C("", "h")] + [C("%s→%s" % ab, "h") for ab in pairs]
    out = [head]
    meas = _res_by_spec_row(sp, res)
    ptol = (res or {}).get("ptol_mm", 3.0)
    for k, p in enumerate(sp["poms"]):
        desc, vn = _desc(p, raw)
        sv = p["values"]
        r1 = [C(_code(p), "b"), C(desc), C("Khách")]
        r2 = [C(""), C(vn, "vn"), C("Rập")]
        m = meas.get(k) or {}
        for a, b in pairs:
            if sv.get(a) is not None and sv.get(b) is not None:
                si = to_mm(sv[b] - sv[a], u)
                r1.append(C(show(si, u, den, True)))
            else:
                si = None
                r1.append(C("-"))
            ma, mb = m.get(a), m.get(b)
            if ma and mb and ma.get("measured_mm") is not None and mb.get("measured_mm") is not None:
                mi = mb["measured_mm"] - ma["measured_mm"]
                st = "na" if si is None else ("ok" if abs(mi - si) <= ptol + 1e-6 else ("warn" if abs(mi - si) <= 2 * ptol else "bad"))
                r2.append(C(show(mi, u, den, True), st))
            else:
                r2.append(C("-", "na"))
        out += [r1, r2]
    return {"title": "3. BƯỚC NHẢY GIỮA CÁC CỠ (Khách = theo bảng thông số; Rập = đo trên rập)", "rows": out}


def sew_block(meas, labels, sizes, base, u, den):
    head = [C("Chi tiết", "h"), C("Cạnh", "h"), C("Vị trí", "h"), C("Dấu bấm", "h")] + \
        [C(s + (" (gốc)" if s == base else ""), "h", *(("base",) if s == base else ())) for s in sizes] + \
        [C("Bước nhảy", "h")]
    out = [head]
    for nm, d in meas.items():
        for i, e in enumerate(d["base"]):
            vals = [d["sizes"].get(s, [None] * len(d["base"]))[i] for s in sizes]
            steps = [show(b - a, u, den, True) for a, b in zip(vals[:-1], vals[1:]) if a is not None and b is not None]
            out.append([C(labels.get(nm, nm), "b"), C(e["id"]), C(e["pos"] + (", cong" if e["curved"] else "")), C(e["notches"] or "")] +
                       [C(show(v, u, den) if v is not None else "-") for v in vals] + [C(" | ".join(steps))])
    note = ("Đo dọc đường may (layer 14) của từng chi tiết, cắt ở các góc; cạnh C1 bắt đầu ở góc dưới bên trái khi dựng canh sợi "
            "thẳng đứng, đếm ngược chiều kim đồng hồ. Chi tiết không có đường may thì đo trên đường cắt (ghi rõ ở sheet CHI TIET).")
    return {"title": "ĐO TẤT CẢ ĐƯỜNG MAY (ĐƯỜNG THÀNH PHẨM) CỦA TỪNG CHI TIẾT", "note": note, "rows": out}


def seam_block(res, meas, guessed, labels, sizes, base, u, den):
    head = [C("Đường may", "h"), C("Nguồn", "h"), C("", "h")] + \
        [C(s + (" (gốc)" if s == base else ""), "h", *(("base",) if s == base else ())) for s in sizes]
    out = [head]
    if res and res.get("seams"):
        by = {}
        for r in res["seams"]:
            by.setdefault(r["name"], {})[r["size"]] = r
        for name, rs in by.items():
            ra, rb, rd = [C(name, "b"), C("map"), C("Cạnh A")], [C(""), C(""), C("Cạnh B")], [C(""), C(""), C("A − B (cử động)")]
            for s in sizes:
                r = rs.get(s) or {}
                ra.append(C(show(r.get("a_mm"), u, den)))
                rb.append(C(show(r.get("b_mm"), u, den)))
                if r.get("diff_mm") is not None:
                    real = r["a_mm"] - r["b_mm"]
                    rd.append(C("%s (cần %s)" % (show(real, u, den, True), show(r.get("ease_mm", 0), u, den, True)),
                                "ok" if r.get("status") == "OK" else "bad"))
                else:
                    rd.append(C(r.get("error", "-"), "na"))
            out += [ra, rb, rd]
    for pr in guessed:
        def side(sd):
            return " + ".join("%s %s" % (labels.get(nm, nm), meas[nm]["base"][i]["id"]) for nm, i in sd)
        ra = [C(pr["name"], "b"), C(pr["kind"]), C(side(pr["a"]))]
        rb = [C(""), C(""), C(side(pr["b"]))]
        rd = [C(""), C(""), C("A − B")]
        base_d = None
        la_b, lb_b = seamauto.pair_lengths(meas, pr, base)
        if la_b is not None and lb_b is not None:
            base_d = la_b - lb_b
        for s in sizes:
            la, lb = seamauto.pair_lengths(meas, pr, s)
            ra.append(C(show(la, u, den)))
            rb.append(C(show(lb, u, den)))
            if la is None or lb is None:
                rd.append(C("-", "na"))
                continue
            d = la - lb
            if pr["kind"] == "tay – nách":
                # the ease of the cap should stay about the base size's
                st = "ok" if base_d is None or abs(d - base_d) <= 3.0 else ("warn" if abs(d - base_d) <= 6.0 else "bad")
                txt = ("tay lớn hơn nách " if d >= 0 else "tay nhỏ hơn nách ") + show(abs(d), u, den)
            else:
                st = "ok" if abs(d) <= 1.0 else ("warn" if abs(d) <= 3.0 else "bad")
                txt = show(d, u, den, True)
            rd.append(C(txt, st))
        out += [ra, rb, rd]
    note = ("'map' = đường may khai báo trong map đo (đáng tin). 'tự ghép' = máy ghép hai cạnh dài gần bằng nhau ở cỡ gốc, "
            "'tay – nách' = đầu tay với hai vòng nách: chỉ là gợi ý, cần xem lại trên hình. Đỏ: hai cạnh may với nhau lệch quá 3 mm "
            "(tay – nách: cử động đổi quá 6 mm so với cỡ gốc).")
    return {"title": "KHỚP ĐƯỜNG MAY GIỮA CÁC CHI TIẾT", "note": note, "rows": out}


def grade_block(sp, u, den, base, tm, raw=None):
    sizes = sp["sizes"]
    head = [C("Mã", "h"), C("Vị trí đo", "h"), C("Tiếng Việt", "h")] + \
        [C(s + (" (gốc)" if s == base else ""), "h", *(("base",) if s == base else ())) for s in sizes]
    out = [head]
    for p in sp["poms"]:
        desc, vn = _desc(p, raw)
        sv = p["values"]
        b = sv.get(base)
        row = [C(_code(p), "b"), C(desc), C(vn, "vn")]
        for s in sizes:
            if s == base:
                row.append(C(show_spec(p["raw"].get(s), sv.get(s), u, den) if sv.get(s) is not None else "-", "base"))
            elif sv.get(s) is not None and b is not None:
                row.append(C(show(to_mm(sv[s] - b, u), u, den, True)))
            else:
                row.append(C("-", "na"))
        out.append(row)
    note = ("Lượng nhảy của từng vị trí đo so với cỡ gốc %s (cột gốc ghi số đo của khách). Rập chưa nhảy cỡ được nhảy theo đúng "
            "bảng này; đường may đi kèm (sheet DO DUONG MAY) nhảy theo để các cạnh may với nhau vẫn khớp." % base)
    return {"title": "BẢNG NHẢY CỠ THEO VỊ TRÍ ĐO", "note": note, "rows": out}


def pieces_block(ps, labels, meas, base):
    head = [C("Tên trong file của khách", "h"), C("Tên chi tiết (tiếng Việt không dấu)", "h"), C("Số cỡ", "h"),
            C("Số điểm cỡ gốc", "h"), C("Đo trên", "h")]
    out = [head]
    import names
    for nm in ps.piece_names():
        p = ps.get(nm, base) or ps.by_name(nm)[0]
        out.append([C(names.rescue_mojibake(nm)), C(labels.get(nm, nm), "b"), C(len(ps.by_name(nm))), C(len(p.boundary)),
                    C("đường may" if meas.get(nm, {}).get("sew") else "đường cắt (rập không có đường may)")])
    return {"title": "CHI TIẾT RẬP", "rows": out}


# ---------------------------------------------------------------- writers
def write_xlsx(path, sheets):
    """sheets: [(name, [blocks])]."""
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    except ImportError:
        import report
        plain = []
        for name, blocks in sheets:
            rows = []
            for b in blocks:
                rows.append([b["title"]])
                if b.get("note"):
                    rows.append([b["note"]])
                rows += [[c["t"] for c in r] for r in b["rows"]]
                rows.append([])
            plain.append((name, rows[0] if rows else [], rows[1:]))
        report.write_xlsx(path, plain)
        return
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    thin = Side(style="thin", color="BFBFBF")
    for name, blocks in sheets:
        ws = wb.create_sheet(name[:31])
        y = 1
        width = {}
        for b in blocks:
            c = ws.cell(row=y, column=1, value=b["title"])
            c.font = Font(bold=True, size=12, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=FILL["title"])
            ncol = max((len(r) for r in b["rows"]), default=1)
            for j in range(2, ncol + 1):
                ws.cell(row=y, column=j).fill = PatternFill("solid", fgColor=FILL["title"])
            y += 1
            if b.get("note"):
                c = ws.cell(row=y, column=1, value=b["note"])
                c.font = Font(italic=True, size=9, color="595959")
                y += 1
            for r in b["rows"]:
                small = all("vn" in cell["s"] for cell in r)
                for j, cell in enumerate(r, 1):
                    v = cell["t"]
                    c = ws.cell(row=y, column=j, value=v if v != "" else None)
                    st = cell["s"]
                    if "vn" in st:
                        c.font = Font(italic=True, size=8, color="1F4E79")
                    else:
                        c.font = Font(bold=("h" in st or "b" in st), size=10)
                    fill = next((FILL[k] for k in ("bad", "warn", "ok", "na", "base", "h") if k in st), None)
                    if fill and not ("vn" in st and k_only_vn(st)):
                        c.fill = PatternFill("solid", fgColor=fill if "vn" not in st else _light(fill))
                    c.alignment = Alignment(wrap_text=not small and j <= 3 and len(v) > 30, vertical="center")
                    if not small:
                        c.border = Border(top=thin, left=thin, right=thin, bottom=None)
                    else:
                        c.border = Border(left=thin, right=thin, bottom=thin)
                    if sum(1 for cc in r if cc["t"]) >= 2:
                        width[j] = max(width.get(j, 6), min(48, len(v) * (0.85 if "vn" in st else 1.0) + 2))
                if small:
                    ws.row_dimensions[y].height = 12
                y += 1
            y += 1
        for j, w in width.items():
            ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = w
        ws.freeze_panes = None
        ws.sheet_view.zoomScale = 90
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToHeight = 0
    wb.save(path)


def k_only_vn(st):
    return not any(k in st for k in ("bad", "warn", "ok"))


def _light(hexc):
    r, g, b = int(hexc[0:2], 16), int(hexc[2:4], 16), int(hexc[4:6], 16)
    return "%02X%02X%02X" % tuple(int(x + (255 - x) * 0.55) for x in (r, g, b))


FONT_DIRS = [r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "/System/Library/Fonts/Supplemental"]
FONT_SETS = [("arial.ttf", "arialbd.ttf", "ariali.ttf"), ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf"),
             ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf")]


def _fonts():
    for d in FONT_DIRS:
        for st in FONT_SETS:
            fs = [os.path.join(d, f) for f in st]
            if all(os.path.exists(f) for f in fs):
                return fs
    return None


def write_pdf(path, title, sheets):
    """PDF of the same blocks. Returns None when written, else why not."""
    try:
        from fpdf import FPDF
    except ImportError:
        return "chưa cài fpdf2 (pip install fpdf2): chỉ xuất Excel"
    fs = _fonts()
    if not fs:
        return "không tìm thấy font Unicode (Arial / DejaVu): chỉ xuất Excel"
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(True, 10)
    pdf.add_font("U", "", fs[0])
    pdf.add_font("U", "B", fs[1])
    pdf.add_font("U", "I", fs[2])
    pdf.set_margins(8, 8, 8)
    pdf.add_page()
    pdf.set_font("U", "B", 13)
    pdf.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
    W = pdf.w - 16
    for name, blocks in sheets:
        for b in blocks:
            rows = b["rows"]
            if not rows:
                continue
            ncol = max(len(r) for r in rows)
            need = [6.0] * ncol
            base_fs = 7.5
            for r in rows:
                if sum(1 for c in r if c["t"]) < 2:
                    continue      # a title line spans the table, it must not widen one column
                for j, c in enumerate(r):
                    small_ = "vn" in c["s"]
                    pdf.set_font("U", "I" if small_ else ("B" if ("h" in c["s"] or "b" in c["s"]) else ""), base_fs * (0.85 if small_ else 1))
                    need[j] = max(need[j], min(75.0, pdf.get_string_width(c["t"]) + 2.0))
            tot = sum(need)
            scale = min(1.5, W / tot)
            widths = [n * scale for n in need]
            fsz = max(4.5, base_fs * min(1.0, scale))
            if pdf.get_y() > pdf.h - 30:
                pdf.add_page()
            pdf.set_font("U", "B", 10)
            pdf.set_fill_color(31, 78, 120)
            pdf.set_text_color(255, 255, 255)
            pdf.cell(W, 6, b["title"], fill=True, new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0, 0, 0)
            if b.get("note"):
                pdf.set_font("U", "I", 7)
                pdf.multi_cell(W, 3.5, b["note"], new_x="LMARGIN", new_y="NEXT")
            for r in rows:
                small = all("vn" in c["s"] for c in r)
                h = 3.6 if small else 5.0
                if pdf.get_y() + h > pdf.h - 10:
                    pdf.add_page()
                lone = [c for c in r if c["t"]]
                if len(lone) == 1 and len(r) > 1 and not small:      # a title line of the customer's sheet: across the table
                    c = lone[0]
                    pdf.set_font("U", "I" if "vn" in c["s"] else "B", fsz * (0.85 if "vn" in c["s"] else 1))
                    pdf.set_text_color(*((31, 78, 121) if "vn" in c["s"] else (0, 0, 0)))
                    pdf.cell(sum(widths), h, c["t"], border="LR" + ("B" if small else "T"))
                    pdf.ln(h)
                    continue
                for j in range(ncol):
                    c = r[j] if j < len(r) else C("")
                    st = c["s"]
                    fill = next((FILL[k] for k in ("bad", "warn", "ok", "na", "base", "h") if k in st), None)
                    if fill and "vn" in st:
                        fill = _light(fill) if not k_only_vn(st) else None
                    if fill:
                        pdf.set_fill_color(int(fill[0:2], 16), int(fill[2:4], 16), int(fill[4:6], 16))
                    if "vn" in st:
                        pdf.set_font("U", "I", fsz * 0.85)
                        pdf.set_text_color(31, 78, 121)
                    else:
                        pdf.set_font("U", "B" if ("h" in st or "b" in st) else "", fsz)
                        pdf.set_text_color(0, 0, 0)
                    t = c["t"]
                    while t and pdf.get_string_width(t) > widths[j] - 0.8:
                        t = t[:-1]
                    if t != c["t"] and len(t) > 1:
                        t = t[:-1] + "…"
                    pdf.cell(widths[j], h, t, border="LR" + ("B" if small else "T"), fill=bool(fill))
                pdf.ln(h)
            pdf.ln(3)
    pdf.output(path)
    return None


# ---------------------------------------------------------------- the whole book
def build(out_dir, stem, ps, sp, raw, res, u, den, base, labels, tm, extra_note=None):
    """Write BANG_DO_<stem>.xlsx and .pdf. Returns (xlsx, pdf or None, notes)."""
    notes = []
    labels = labels or {}
    TM_HOLDER["tm"] = tm or {}
    sizes = list(ps.sizes)
    meas = seamauto.measure_all(ps, base)
    guessed = seamauto.guess_pairs(meas, labels)
    if res and res.get("seams"):
        # a guessed seam already in the map is shown once, as the map's
        guessed = [g for g in guessed if g["kind"] == "tay – nách"] if len(res["seams"]) else guessed
    sheet1 = []
    if sp and raw:
        cb, keep, first = customer_block(raw, tm, sp)
        sheet1.append(cb)
        sheet1.append(pattern_block(raw, keep, first, sp, res, u, den, base, tm))
        sheet1.append(steps_block(sp, res, u, den, base, tm, raw))
    sheets = [("THONG SO", sheet1)] if sheet1 else []
    sheets.append(("KHOP DUONG MAY", [seam_block(res, meas, guessed, labels, sizes, base, u, den)]))
    sheets.append(("DO DUONG MAY", [sew_block(meas, labels, sizes, base, u, den)]))
    if sp:
        sheets.append(("BANG NHAY SIZE", [grade_block(sp, u, den, base, tm, raw)]))
    sheets.append(("CHI TIET", [pieces_block(ps, labels, meas, base)]))
    safe = re.sub(r"[^\w\-]+", "_", stem).strip("_")
    xp = os.path.join(out_dir, "BANG_DO_%s.xlsx" % safe)
    write_xlsx(xp, sheets)
    pp = os.path.join(out_dir, "BANG_DO_%s.pdf" % safe)
    why = write_pdf(pp, "Bảng đo rập %s" % stem + (" – " + extra_note if extra_note else ""), sheets)
    if why:
        notes.append(why)
        pp = None
    if tm is not None and sp and raw:
        miss = [t for t in translate.cell_texts(raw) if not tm.get(t)]
        if miss:
            notes.append("còn %d ô chưa dịch trong ban_dich.json" % len(miss))
    return xp, pp, notes, meas, guessed
