"""Customer measurement spec (size chart / spec sheet / POM table): read, normalise, sanity-check.

Reads CSV, TSV, XLSX (standard library zip+xml) and JSON. Understands inch fractions
("12 1/2", "12-1/2", "12½"), decimal commas ("12,5"), tolerance cells ("+/-1/2", "±1", "+1/-0.5").
"""
import csv
import json
import re
import statistics
import zipfile
import xml.etree.ElementTree as ET

UNICODE_FRAC = {"½": " 1/2", "¼": " 1/4", "¾": " 3/4", "⅛": " 1/8", "⅜": " 3/8", "⅝": " 5/8", "⅞": " 7/8",
                "⅓": " 1/3", "⅔": " 2/3", "⅙": " 1/6", "⅚": " 5/6", "⅕": " 1/5", "⅖": " 2/5", "⅗": " 3/5",
                "⅘": " 4/5", "⅟": " 1/", "⁄": "/"}

SIZE_RE = re.compile(
    r"^(XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|XXXXL|[2-6]X[SL]?|[2-6]XL|OS|ONE ?SIZE|FREE ?SIZE|F|"
    r"\d{1,3}(?:[./]\d{1,3})?|\d{1,2}[TY]|\d{1,2}-\d{1,2}[MY]?|\d{1,2}M|P|PP|G|GG|"
    r"[0-9]{2}[A-H]{1,2}|W\d{2}(?:L\d{2})?|\d{2}[RSL])$", re.I)


def parse_num(v):
    """Number from a cell. Returns float or None. Fractions and decimal commas accepted."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s or s in ("-", "--", "—", "N/A", "NA", "n/a", "x", "X"):
        return None
    for k, r in UNICODE_FRAC.items():
        s = s.replace(k, r)
    s = s.replace('"', "").replace("''", "").replace("”", "").replace("″", "")
    s = re.sub(r"(?i)\s*(cm|mm|inch(es)?|in)\.?$", "", s).strip()
    neg = False
    if s[:1] in ("+", "-"):
        neg = s[0] == "-"
        s = s[1:].strip()
    if re.fullmatch(r"\d+,\d+", s):
        s = s.replace(",", ".")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)?\s*(?:[ -]\s*)?(\d+)\s*/\s*(\d+)", s)
    if m:
        whole = float(m.group(1)) if m.group(1) else 0.0
        den = float(m.group(3))
        if den == 0:
            return None
        val = whole + float(m.group(2)) / den
        return -val if neg else val
    try:
        val = float(s)
        return -val if neg else val
    except ValueError:
        return None


def parse_tol(v):
    """Tolerance cell -> (minus, plus) as positive numbers, or (None, None)."""
    if v is None:
        return None, None
    if isinstance(v, (int, float)):
        return abs(float(v)), abs(float(v))
    s = str(v).strip()
    if not s:
        return None, None
    for k, r in UNICODE_FRAC.items():
        s = s.replace(k, r)
    m = re.match(r"^\s*\+\s*([^/]+?(?:\s*/\s*\d+)?)\s*[/;,]\s*-\s*(.+)$", s)
    if m:
        p, n = parse_num(m.group(1)), parse_num(m.group(2))
        return (abs(n) if n is not None else None), (abs(p) if p is not None else None)
    s2 = re.sub(r"^(\+/-|\+-|±|\+ /-|\+/ -)\s*", "", s)
    x = parse_num(s2)
    if x is None:
        return None, None
    return abs(x), abs(x)


# ---------------------------------------------------------------- readers
def read_xlsx(path, sheet=None):
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    relmap = {r.get("Id"): r.get("Target") for r in rels}
    sheets = []
    for s in wb.find("m:sheets", ns):
        rid = s.get("{%s}id" % ns["r"])
        tgt = relmap.get(rid, "")
        tgt = tgt.lstrip("/")
        if not tgt.startswith("xl/"):
            tgt = "xl/" + tgt
        sheets.append((s.get("name"), tgt))
    if not sheets:
        raise ValueError("no sheet in workbook")
    chosen = sheets[0]
    if sheet is not None:
        for nm, tgt in sheets:
            if nm == sheet or str(sheet) == str(sheets.index((nm, tgt)) + 1):
                chosen = (nm, tgt)
    root = ET.fromstring(z.read(chosen[1]))
    rows = []
    for row in root.iter("{%s}row" % ns["m"]):
        r = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r")
            col = col_index(re.match(r"[A-Z]+", ref).group(0))
            t = c.get("t")
            v = c.find("m:v", ns)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            elif v is not None:
                val = v.text
                if t not in ("str", "e", "b"):
                    try:
                        f = float(val)
                        val = int(f) if f.is_integer() and abs(f) < 1e12 else f
                    except (TypeError, ValueError):
                        pass
            else:
                val = ""
            r[col] = val
        rnum = int(row.get("r", len(rows) + 1))
        while len(rows) < rnum - 1:
            rows.append([])
        width = max(r) + 1 if r else 0
        rows.append([r.get(i, "") for i in range(width)])
    return rows, [nm for nm, _ in sheets], chosen[0]


def col_index(letters):
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_rows(path, sheet=None):
    p = str(path).lower()
    if p.endswith((".xlsx", ".xlsm")):
        rows, sheets, used = read_xlsx(path, sheet)
        return rows, {"sheets": sheets, "sheet": used}
    if p.endswith(".xls"):
        raise ValueError(".xls (Excel 97) is not readable without libraries: save as .xlsx or .csv")
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1258", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4000]
    delim = "\t" if sample.count("\t") > sample.count(",") and sample.count("\t") > sample.count(";") else (
        ";" if sample.count(";") > sample.count(",") else ",")
    return list(csv.reader(text.splitlines(), delimiter=delim)), {"delimiter": delim}


# ---------------------------------------------------------------- normalise
def is_size_label(v):
    s = str(v).strip()
    return bool(s) and bool(SIZE_RE.match(s)) and len(s) <= 8


def detect_unit(rows, values):
    head = " ".join(str(c) for r in rows[:12] for c in r).lower()
    if re.search(r"\b(inch|inches)\b|\(in\)|\bin\.|\"", head):
        return "in", "header mentions inches"
    if re.search(r"\bcm\b|centim", head):
        return "cm", "header mentions cm"
    if re.search(r"\bmm\b", head):
        return "mm", "header mentions mm"
    frac = any(isinstance(v, str) and "/" in v for v in values)
    if frac:
        return "in", "fractions found in values"
    return None, "unit not found in the sheet"


def load(path, unit=None, sizes=None, sheet=None, header_row=None):
    """Read a spec table and return the normalised spec dict."""
    if str(path).lower().endswith(".json"):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d.setdefault("issues", [])
        for p in d["poms"]:
            p["values"] = {k: parse_num(v) for k, v in p["values"].items()}
            if "tol" in p and ("tol_minus" not in p):
                p["tol_minus"], p["tol_plus"] = parse_tol(p["tol"])
        if unit:
            d["unit"] = unit
        return d
    rows, meta = read_rows(path, sheet)
    rows = [[("" if c is None else c) for c in r] for r in rows]
    # header row: the one with the most size labels
    # Data rows of numbers also look like numeric sizes, so take the TOP-most row that has
    # at least 2 size labels and at least 60 % of the best count.
    forced = [s.strip() for s in sizes.split(",")] if isinstance(sizes, str) else sizes
    counts = []
    for i, r in enumerate(rows[:80]):
        if header_row is not None and i != header_row - 1:
            counts.append(0)
            continue
        if forced:
            cnt = sum(1 for c in r if str(c).strip() in forced)
        else:
            cnt = sum(1 for c in r if is_size_label(c) and not isinstance(c, float))
        counts.append(cnt)
    best = max(counts) if counts else 0
    hi = None
    for i, cnt in enumerate(counts):
        if cnt >= 2 and cnt >= 0.6 * best or (header_row is not None and cnt >= 1):
            hi = i
            break
    if hi is None or best < 1:
        raise ValueError("no header row with size labels found: pass --sizes S,M,L or --header-row N")
    header = [str(c).strip() for c in rows[hi]]
    size_cols = [(j, h) for j, h in enumerate(header) if (h in forced if forced else is_size_label(h))]
    first_size = size_cols[0][0]
    issues = []
    # roles of the columns before the first size column
    roles = {}
    for j, h in enumerate(header):
        hl = h.lower()
        if j in [c for c, _ in size_cols]:
            continue
        if re.search(r"tol|dung sai|\+/-|±|toler", hl):
            if re.search(r"(\(-\)|-\s*$|minus|\btol\s*-|âm)", hl) and not re.search(r"\+/-|±", hl):
                roles[j] = "tol_minus"
            elif re.search(r"(\(\+\)|\+\s*$|plus|\btol\s*\+|dương)", hl) and not re.search(r"\+/-|±", hl):
                roles[j] = "tol_plus"
            else:
                roles[j] = "tol"
        elif re.search(r"^(code|pom ?(code|#|no\.?)|ref\.?|no\.?|#|stt|mã|ma|id|item)$", hl):
            roles[j] = "code"
        elif re.search(r"desc|description|point of measure|vị trí|vi tri|mô tả|mo ta|measurement|pom|position|name", hl):
            roles[j] = "desc"
        elif re.search(r"grade|inc|bước|buoc|jump", hl):
            roles[j] = "grade"
        elif re.search(r"how|method|cách đo|cach do|comment|note|ghi chú", hl):
            roles[j] = "note"
    # two text columns and no code column: the one with the shorter values holds the codes
    descs = [j for j, r in roles.items() if r == "desc"]
    if "code" not in roles.values() and len(descs) >= 2:
        def avg_len(j):
            vals = [str(r[j]).strip() for r in rows[hi + 1:hi + 40] if j < len(r) and str(r[j]).strip()]
            return sum(len(v) for v in vals) / len(vals) if vals else 99
        roles[min(descs, key=avg_len)] = "code"
    poms = []
    blank_run = 0
    for i in range(hi + 1, len(rows)):
        r = rows[i] + [""] * (len(header) - len(rows[i]))
        vals = {s: r[j] for j, s in size_cols}
        nums = {s: parse_num(v) for s, v in vals.items()}
        if not any(v is not None for v in nums.values()):
            if any(str(c).strip() for c in r):
                blank_run = 0
            else:
                blank_run += 1
                if blank_run >= 3:
                    break
            continue
        blank_run = 0
        p = {"row": i + 1, "code": "", "desc": "", "values": nums, "raw": {s: str(v) for s, v in vals.items()}}
        texts = []
        for j in range(len(header)):
            if j in dict(size_cols):
                continue
            role = roles.get(j)
            cell = r[j]
            if role == "code":
                p["code"] = str(cell).strip()
            elif role == "desc":
                p["desc"] = (p["desc"] + " " + str(cell).strip()).strip()
            elif role == "tol":
                p["tol_minus"], p["tol_plus"] = parse_tol(cell)
            elif role == "tol_minus":
                p["tol_minus"] = parse_tol(cell)[0]
            elif role == "tol_plus":
                p["tol_plus"] = parse_tol(cell)[1]
            elif role == "note":
                p["note"] = str(cell).strip()
            elif role is None and str(cell).strip() and j < first_size:
                texts.append(str(cell).strip())
        if not p["code"] and texts:
            short = [t for t in texts if len(t) <= 8]
            if short:
                p["code"] = short[0]
                texts.remove(short[0])
        if not p["desc"] and texts:
            p["desc"] = max(texts, key=len)
        if not p["code"]:
            p["code"] = "P%d" % (len(poms) + 1)
        poms.append(p)
    all_raw = [v for p in poms for v in p["raw"].values()]
    u, why = (unit, "given") if unit else detect_unit(rows, all_raw)
    if not u:
        mags = [v for p in poms for v in p["values"].values() if v]
        med = statistics.median(mags) if mags else 0
        u = "cm"
        why = "unit not stated; assumed cm (median value %.1f): CONFIRM with the customer" % med
        issues.append({"level": "WARN", "code": "-", "msg": why})
    codes = {}
    for p in poms:
        codes[p["code"]] = codes.get(p["code"], 0) + 1
    for c, n in codes.items():
        if n > 1:
            issues.append({"level": "WARN", "code": c, "msg": "mã %s dùng cho %d dòng: dòng thứ 2 trở đi đọc là %s#2, %s#3... "
                                                             "(map đo ghi \"spec\": \"%s#2\")" % (c, n, c, c, c)})
    seen = {}
    for p in poms:     # the same code on two rows (CF and CB lengths): kept apart as CODE#2
        k = seen.get(p["code"], 0) + 1
        seen[p["code"]] = k
        if k > 1:
            p["code"] = "%s#%d" % (p["code"], k)
    spec = {"source": str(path), "unit": u, "unit_note": why, "sizes": [s for _, s in size_cols],
            "header_row": hi + 1, "columns": {header[j]: r for j, r in roles.items()}, "poms": poms,
            "issues": issues, "meta": meta}
    return spec


# ---------------------------------------------------------------- queries
def pom(spec, code):
    for p in spec["poms"]:
        if p["code"].upper() == str(code).upper():
            return p
    return None


def increments(spec, code):
    """Increments between consecutive sizes: list of (from, to, inc or None)."""
    p = pom(spec, code)
    out = []
    sz = spec["sizes"]
    for a, b in zip(sz[:-1], sz[1:]):
        va, vb = p["values"].get(a), p["values"].get(b)
        out.append((a, b, None if va is None or vb is None else vb - va))
    return out


def check(spec):
    """Sanity checks on the customer spec itself. Appends to spec['issues'] and returns them."""
    issues = spec.setdefault("issues", [])
    sizes = spec["sizes"]
    small = {"in": 1 / 16, "cm": 0.1, "mm": 1.0}.get(spec["unit"], 0.1)
    for p in spec["poms"]:
        code = p["code"]
        vals = [p["values"].get(s) for s in sizes]
        missing = [s for s, v in zip(sizes, vals) if v is None]
        if missing and len(missing) < len(sizes):
            issues.append({"level": "WARN", "code": code, "msg": "no value for sizes %s" % ", ".join(missing)})
        if p.get("tol_minus") is None and p.get("tol_plus") is None:
            issues.append({"level": "INFO", "code": code, "msg": "no tolerance given: the default tolerance applies"})
        incs = [b - a for a, b in zip(vals[:-1], vals[1:]) if a is not None and b is not None]
        if not incs:
            continue
        pos = [i for i in incs if i > small / 2]
        neg = [i for i in incs if i < -small / 2]
        if pos and neg:
            issues.append({"level": "FAIL", "code": code,
                           "msg": "grading goes up and down across sizes (%s): likely a typo" % ", ".join("%+.3g" % i for i in incs)})
        nz = [i for i in incs if abs(i) > small / 2]
        if len(nz) >= 3:
            med = statistics.median(nz)
            for k, (a, b) in enumerate(zip(sizes[:-1], sizes[1:])):
                va, vb = p["values"].get(a), p["values"].get(b)
                if va is None or vb is None:
                    continue
                inc = vb - va
                if abs(inc - med) > max(abs(med) * 0.6, small * 2):
                    issues.append({"level": "WARN", "code": code,
                                   "msg": "%s->%s increment %+.3g differs from the usual %+.3g: check (size break or typo)" % (a, b, inc, med)})
        tol = max(p.get("tol_minus") or 0, p.get("tol_plus") or 0)
        if tol and nz and tol * 2 > min(abs(i) for i in nz) + 1e-9:
            issues.append({"level": "INFO", "code": code,
                           "msg": "tolerance range (%.3g) is wider than the smallest increment (%.3g): neighbouring sizes overlap" % (tol * 2, min(abs(i) for i in nz))})
    return issues


def to_markdown(spec):
    u = spec["unit"]
    lines = ["# Spec: %s" % spec.get("source", ""), "",
             "Unit: **%s** (%s). Sizes: %s. Header row: %s." % (u, spec.get("unit_note", ""), ", ".join(spec["sizes"]), spec.get("header_row", "-")),
             "", "| Code | Description | Tol - | Tol + | " + " | ".join(spec["sizes"]) + " |",
             "|---|---|---|---|" + "---|" * len(spec["sizes"])]
    for p in spec["poms"]:
        f = lambda v: "-" if v is None else ("%.4g" % v)
        lines.append("| %s | %s | %s | %s | %s |" % (p["code"], p.get("desc", ""), f(p.get("tol_minus")), f(p.get("tol_plus")),
                                                    " | ".join(f(p["values"].get(s)) for s in spec["sizes"])))
    lines += ["", "## Increments (size to size)", "", "| Code | " + " | ".join("%s→%s" % (a, b) for a, b in zip(spec["sizes"][:-1], spec["sizes"][1:])) + " |",
              "|---|" + "---|" * (len(spec["sizes"]) - 1)]
    for p in spec["poms"]:
        incs = increments(spec, p["code"])
        lines.append("| %s | %s |" % (p["code"], " | ".join("-" if i is None else "%+.4g" % i for _, _, i in incs)))
    lines += ["", "## Issues in the spec", ""]
    if not spec.get("issues"):
        lines.append("None found.")
    for i in spec.get("issues", []):
        mark = {"FAIL": "!!", "WARN": "! ", "INFO": "  "}.get(i["level"], "")
        lines.append("- %s **%s** `%s`: %s" % (mark, i["level"], i["code"], i["msg"]))
    return "\n".join(lines) + "\n"


def save(spec, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
