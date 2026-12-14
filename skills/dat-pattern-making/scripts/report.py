"""Reports: Markdown, CSV (Excel friendly), XLSX (standard library), SVG overlays at 1:1."""
import csv
import html
import zipfile
from xml.sax.saxutils import escape

import geom
from model import from_mm, fmt

PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2",
           "#7f7f7f", "#bcbd22", "#393b79", "#ad494a"]
STATUS_FILL = {"ĐẠT": 2, "OK": 2, "Trong dung sai": 3, "Cảnh báo": 3, "WARN": 3, "LỆCH": 4, "LỖI": 4, "FAIL": 4,
               "Không đo được": 4, "ERR": 4}
MARK = {"OK": "OK", "WARN": "! WARN", "FAIL": "!! FAIL", "ERR": "!! ERR", "INFO": "-"}


# ---------------------------------------------------------------- tables
def pom_table(result, unit):
    """Rows for the POM sheet: one row per POM, columns per size with measured/expected/diff."""
    rows = []
    for r in result["rows"]:
        rows.append([r["code"], r.get("desc", ""), r["size"],
                     num(r.get("spec")),
                     num(from_mm(r["expected_mm"], unit)) if r.get("expected_mm") is not None else "",
                     num(from_mm(r["measured_mm"], unit)) if r.get("measured_mm") is not None else "",
                     num(from_mm(r["diff_mm"], unit)) if r.get("diff_mm") is not None else "",
                     num(from_mm(r["tol_minus_mm"], unit)) if r.get("tol_minus_mm") is not None else "",
                     num(from_mm(r["tol_plus_mm"], unit)) if r.get("tol_plus_mm") is not None else "",
                     r.get("status", ""), r.get("error", "")])
    head = ["Code", "Description", "Size", "Spec", "Expected on pattern (%s)" % unit, "Measured (%s)" % unit,
            "Diff (%s)" % unit, "Tol -", "Tol +", "Status", "Note"]
    return head, rows


def num(v, nd=3):
    if v is None or v == "":
        return ""
    return round(float(v), nd)


def grade_table(result, unit):
    head = ["Code", "From", "To", "Spec increment (%s)" % unit, "Pattern increment (%s)" % unit, "Diff (%s)" % unit, "Status"]
    rows = [[g["code"], g["from"], g["to"],
             num(from_mm(g["spec_inc_mm"], unit)) if g.get("spec_inc_mm") is not None else "",
             num(from_mm(g["measured_inc_mm"], unit)), num(from_mm(g["diff_mm"], unit)) if g.get("diff_mm") is not None else "",
             g["status"]] for g in result["grade"]]
    return head, rows


def seam_table(result, unit):
    head = ["Seam", "Size", "Side A (%s)" % unit, "Side B (%s)" % unit, "Ease (%s)" % unit, "Diff after ease (%s)" % unit,
            "Status", "Notches", "Note"]
    rows = []
    for s in result["seams"]:
        rows.append([s["name"], s["size"], num(from_mm(s["a_mm"], unit)) if "a_mm" in s else "",
                     num(from_mm(s["b_mm"], unit)) if "b_mm" in s else "", num(from_mm(s["ease_mm"], unit)),
                     num(from_mm(s["diff_mm"], unit)) if "diff_mm" in s else "", s.get("status", ""),
                     s.get("notch_status", ""), s.get("notch_msg", s.get("error", ""))])
    return head, rows


def issue_table(issues):
    head = ["Level", "Piece", "Size", "Message"]
    order = {"FAIL": 0, "ERR": 0, "WARN": 1, "FIXED": 2, "INFO": 3}
    rows = [[i["level"], i.get("piece", i.get("code", "")), i.get("size", ""), i["msg"]]
            for i in sorted(issues, key=lambda i: order.get(i["level"], 3))]
    return head, rows


def pivot(result, unit, sizes):
    """Compact matrix: rows = POM, columns = size, cell = 'measured (diff)'."""
    head = ["Code", "Description"] + sizes
    by = {}
    desc = {}
    for r in result["rows"]:
        by.setdefault(r["code"], {})[r["size"]] = r
        desc[r["code"]] = r.get("desc", "")
    rows = []
    for code, d in by.items():
        line = [code, desc[code]]
        for s in sizes:
            r = d.get(s)
            if not r or r.get("measured_mm") is None:
                line.append("ERR" if r and r.get("status") == "ERR" else "")
                continue
            m = fmt(r["measured_mm"], unit)
            if r.get("diff_mm") is not None:
                line.append("%s (%+.2f) %s" % (m, from_mm(r["diff_mm"], unit), "" if r["status"] == "OK" else r["status"]))
            else:
                line.append(m)
        rows.append(line)
    return head, rows


# ---------------------------------------------------------------- markdown
def md_table(head, rows):
    out = ["| " + " | ".join(str(h) for h in head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "/") for c in r) + " |")
    return "\n".join(out)


def summary_counts(result, issues):
    c = {"OK": 0, "WARN": 0, "FAIL": 0, "ERR": 0, "INFO": 0}
    for r in result["rows"] if result else []:
        c[r.get("status", "INFO")] = c.get(r.get("status", "INFO"), 0) + 1
    g = {"OK": 0, "WARN": 0, "FAIL": 0, "INFO": 0}
    for r in result["grade"] if result else []:
        g[r["status"]] = g.get(r["status"], 0) + 1
    s = {"OK": 0, "FAIL": 0, "ERR": 0}
    for r in result["seams"] if result else []:
        s[r.get("status", "ERR")] = s.get(r.get("status", "ERR"), 0) + 1
    i = {"FAIL": 0, "WARN": 0, "INFO": 0}
    for x in issues:
        i[x["level"]] = i.get(x["level"], 0) + 1
    return c, g, s, i


def markdown(ps, result, issues, spec, unit, title="Pattern check", extra_md=""):
    c, g, s, i = summary_counts(result, issues)
    verdict = "PASS" if (c["FAIL"] + c["ERR"] + s["FAIL"] + s["ERR"] + i["FAIL"] + g["FAIL"]) == 0 else "NOT READY"
    L = ["# %s: %s" % (title, ps.style or ps.meta.get("file", "")), "",
         "**Verdict: %s**" % verdict, "",
         "- File: `%s`" % ps.meta.get("file", ""),
         "- Unit of the DXF: %s (%s)" % (ps.source_unit, ps.units_note),
         "- Sizes: %s; base: %s" % (", ".join(ps.sizes), result["base"] if result else ps.sample_size),
         "- Pieces: %s" % ", ".join(ps.piece_names()),
         "- Report unit: %s; pattern tolerance: ±%s %s" % (unit, fmt(result["ptol_mm"], unit) if result else "-", unit)]
    if spec:
        L.append("- Spec: `%s` (%s)" % (spec.get("source", ""), spec["unit"]))
    L += ["", "| Check | OK | WARN | FAIL |", "|---|---|---|---|",
          "| POM vs spec | %d | %d | %d (+%d errors) |" % (c["OK"], c["WARN"], c["FAIL"], c["ERR"]),
          "| Grading increments | %d | %d | %d |" % (g["OK"], g["WARN"], g["FAIL"]),
          "| Seam walking | %d | - | %d (+%d errors) |" % (s["OK"], s["FAIL"], s["ERR"]),
          "| Pieces, spec, nest | - | %d | %d |" % (i["WARN"], i["FAIL"]), ""]
    if result:
        L += ["## Measurements by size", "", "Cell: measured on the pattern (difference to the expected value). "
              "Expected = spec × shrinkage. OK = within the pattern tolerance; WARN = outside it but inside the customer tolerance; FAIL = outside the customer tolerance.", "",
              md_table(*pivot(result, unit, ps.sizes)), ""]
        bad = [r for r in result["rows"] if r.get("status") in ("FAIL", "WARN", "ERR")]
        if bad:
            L += ["## POM to correct", ""]
            for r in bad:
                if r.get("status") == "ERR":
                    L.append("- !! `%s` %s: %s" % (r["code"], r["size"], r.get("error", "")))
                else:
                    L.append("- %s `%s` %s size %s: measured %s, expected %s (%+.2f %s)" % (
                        MARK[r["status"]], r["code"], r.get("desc", ""), r["size"], fmt(r["measured_mm"], unit),
                        fmt(r["expected_mm"], unit), from_mm(r["diff_mm"], unit), unit))
            L.append("")
        gb = [x for x in result["grade"] if x["status"] in ("FAIL", "WARN")]
        if gb:
            L += ["## Grading increments off the spec", "", md_table(*grade_table({"grade": gb}, unit)), ""]
        if result["seams"]:
            L += ["## Seam walking", "", md_table(*seam_table(result, unit)), ""]
        if result["notes"] or result["errors"]:
            L += ["## Notes", ""] + ["- %s" % n for n in result["notes"]] + ["- !! %s" % e for e in result["errors"]] + [""]
    if extra_md:
        L += [extra_md]
    if issues:
        L += ["## Issues: pieces, spec, nest", "", "FAIL must be fixed before production; WARN to check; FIXED = cleaned automatically; INFO for the record.", "",
              md_table(*issue_table(issues)), ""]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- csv / xlsx
def write_csv(path, head, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, sheets):
    """sheets: list of (name, head, rows). Status cells coloured. Standard library only."""
    fills = {"OK": 2, "WARN": 3, "FAIL": 4, "ERR": 4}
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFC6EFCE"/></patternFill></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFFFEB9C"/></patternFill></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFFFC7CE"/></patternFill></fill></fills>'
              '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
              '<cellXfs count="6"><xf/><xf fontId="1" applyFont="1"/>'
              '<xf fillId="2" applyFill="1"/><xf fillId="3" applyFill="1"/><xf fillId="4" applyFill="1"/>'
              '<xf numFmtId="2" applyNumberFormat="1"/></cellXfs></styleSheet>')
    z = zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED)
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    wb = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>']
    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    used = set()
    for k, (name, head, rows) in enumerate(sheets, 1):
        nm = "".join(ch for ch in name if ch not in '[]:*?/\\')[:31] or "Sheet%d" % k
        while nm in used:
            nm = nm[:28] + str(k)
        used.add(nm)
        ct.append('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % k)
        wb.append('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(nm, {'"': "&quot;"}), k, k))
        rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (k, k))
        x = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
             '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
             '<cols>']
        for j in range(len(head)):
            wdt = max([len(str(head[j]))] + [len(str(r[j])) for r in rows[:200] if j < len(r)]) + 2
            x.append('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (j + 1, j + 1, min(60, max(8, wdt))))
        x.append('</cols><sheetData>')
        for i, r in enumerate([head] + rows, 1):
            x.append('<row r="%d">' % i)
            for j, v in enumerate(r):
                ref = "%s%d" % (col_letter(j), i)
                st = 1 if i == 1 else 0
                sv = str(v).split()[-1] if isinstance(v, str) and v.strip() else ""
                if i > 1 and isinstance(v, str) and v.strip() in STATUS_FILL:
                    st = STATUS_FILL[v.strip()]
                elif i > 1 and sv in fills and (v in fills or str(v).strip().endswith(sv)):
                    st = fills[sv]
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    x.append('<c r="%s" s="%d"><v>%s</v></c>' % (ref, 5 if st == 0 else st, repr(float(v))))
                elif v is None or v == "":
                    continue
                else:
                    x.append('<c r="%s" t="inlineStr" s="%d"><is><t xml:space="preserve">%s</t></is></c>' % (ref, st, escape(str(v))))
            x.append('</row>')
        x.append('</sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet%d.xml" % k, "".join(x))
    wb.append('</sheets></workbook>')
    rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' % (len(sheets) + 1))
    rels.append('</Relationships>')
    ct.append('</Types>')
    z.writestr("[Content_Types].xml", "".join(ct))
    z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    z.writestr("xl/workbook.xml", "".join(wb))
    z.writestr("xl/_rels/workbook.xml.rels", "".join(rels))
    z.writestr("xl/styles.xml", styles)
    z.close()


# ---------------------------------------------------------------- svg
def svg_overlay(path, pieces, frame="grain", labels=None, points=None, title="", show_index=False):
    """Pieces (several sizes of one piece, or one size of many) drawn at 1:1 in mm.

    points: optional {label: (x, y)} in the same frame, drawn as named markers.
    """
    if not pieces:
        return
    fr = lambda p: [p.to_frame(q, frame if p.grain else "dxf") for q in p.boundary]
    allpts = [q for p in pieces for q in fr(p)]
    bb = geom.bbox(allpts)
    m = 20
    w, h = bb[2] - bb[0] + 2 * m, bb[3] - bb[1] + 2 * m + 12
    X = lambda q: q[0] - bb[0] + m
    Y = lambda q: bb[3] - q[1] + m + 12
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="%.1fmm" viewBox="0 0 %.1f %.1f">' % (w, h, w, h),
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="%.1f" y="10" font-size="6" font-family="sans-serif">%s</text>' % (m, html.escape(title))]
    # 10 cm check square
    out.append('<rect x="%.1f" y="%.1f" width="100" height="100" fill="none" stroke="#bbb" stroke-width="0.3"/>' % (w - 105, h - 105))
    out.append('<text x="%.1f" y="%.1f" font-size="4" fill="#999">10 cm</text>' % (w - 103, h - 107))
    for k, p in enumerate(pieces):
        col = PALETTE[k % len(PALETTE)]
        pts = fr(p)
        d = "M " + " L ".join("%.2f %.2f" % (X(q), Y(q)) for q in pts) + " Z"
        out.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.2f"/>' % (d, col, 0.6 if k else 0.8))
        f2 = frame if p.grain else "dxf"
        for line in p.sew:
            q2 = [p.to_frame(q, f2) for q in line]
            out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="0.25" stroke-dasharray="2 1"/>' % (
                " ".join("%.2f,%.2f" % (X(q), Y(q)) for q in q2), col))
        for n in p.notches:
            q = p.to_frame(n["pt"], f2)
            out.append('<circle cx="%.2f" cy="%.2f" r="1.2" fill="%s"/>' % (X(q), Y(q), col))
        # internal lines and drill holes too: the picture must show everything the CAD will show
        for line in p.internal:
            q2 = [p.to_frame(q, f2) for q in line]
            out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="0.35"/>' % (
                " ".join("%.2f,%.2f" % (X(q), Y(q)) for q in q2), col))
        for dq in p.drills:
            q = p.to_frame(dq, f2)
            out.append('<circle cx="%.2f" cy="%.2f" r="1.0" fill="none" stroke="%s" stroke-width="0.35"/>' % (X(q), Y(q), col))
        if p.grain:
            a, b = p.to_frame(p.grain[0], f2), p.to_frame(p.grain[1], f2)
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="0.3"/>' % (X(a), Y(a), X(b), Y(b), col))
        lab = labels[k] if labels else "%s %s" % (p.name, p.size)
        c = geom.centroid(pts)
        out.append('<text x="%.1f" y="%.1f" font-size="5" fill="%s" font-family="sans-serif">%s</text>' % (X(c), Y(c) + 7 * k, col, html.escape(lab)))
        if show_index:
            for i, q in enumerate(pts):
                out.append('<circle cx="%.2f" cy="%.2f" r="0.7" fill="%s"/>' % (X(q), Y(q), "#000" if i in p.turn else "#888"))
                out.append('<text x="%.2f" y="%.2f" font-size="2.6" fill="#000">%d</text>' % (X(q) + 1, Y(q) - 1, i))
    for name, q in (points or {}).items():
        out.append('<circle cx="%.2f" cy="%.2f" r="1.6" fill="none" stroke="#e00" stroke-width="0.5"/>' % (X(q), Y(q)))
        out.append('<text x="%.2f" y="%.2f" font-size="3.5" fill="#e00" font-family="sans-serif">%s</text>' % (X(q) + 2, Y(q) + 1, html.escape(name)))
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
