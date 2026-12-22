"""Vietnamese translation of the customer's spec sheet (English or Chinese), cell by cell.

The translation lives in ONE file of the working folder, ban_dich.json:
    {"_huong_dan": "...", "Waist Band Height": "Chiều cao cạp", ...}
Claude (or the user) writes the Vietnamese; the scripts never invent free text. `prepare` adds every
text cell of the spec that still has no translation, pre-filled from the garment glossary below when
every word of it is known, and lists those keys under "_can_kiem" (guessed, to be read again); a key
with "" is not translated yet. The report prints the Vietnamese in small letters under the line.
"""
import json
import os
import re

TM_FILE = "ban_dich.json"
GUIDE = ("Bản dịch bảng thông số của khách. Mỗi dòng: \"chữ của khách\": \"tiếng Việt\". Dòng \"\" là chưa dịch. "
         "Các khoá trong _can_kiem do máy ghép từ từ điển, cần đọc lại. Dịch xong chạy lại lệnh để in vào báo cáo.")

# garment / measuring terms; longest first when used. Value: Vietnamese.
GLOSSARY = {
    # whole phrases met on spec sheets
    "waist band height": "cao cạp", "waistband height": "cao cạp", "bottom sweep opening": "rộng vòng lai",
    "skirt length": "dài váy", "leg opening": "rộng ống", "hip width": "rộng mông", "waist width": "rộng eo",
    "front rise": "dài đáy trước", "back rise": "dài đáy sau", "elastic height": "cao thun",
    # lengths
    "body length": "dài áo", "front length": "dài thân trước", "back length": "dài thân sau", "center front length": "dài giữa trước",
    "center back length": "dài giữa sau", "cf length": "dài giữa trước", "cb length": "dài giữa sau", "skirt length": "dài váy",
    "dress length": "dài đầm", "sleeve length": "dài tay", "inseam": "dài giàng", "outseam": "dài dọc quần",
    "front rise": "đáy trước", "back rise": "đáy sau", "rise": "đáy", "hps": "đỉnh vai", "high point shoulder": "đỉnh vai",
    # widths, girths
    "chest width": "rộng ngực", "chest": "ngực", "bust": "ngực", "waist width": "rộng eo", "waist": "eo",
    "hip width": "rộng mông", "hip": "mông", "low hip": "mông dưới", "high hip": "mông trên", "sweep": "rộng lai",
    "bottom sweep": "rộng lai", "bottom opening": "rộng lai", "hem": "lai", "shoulder width": "rộng vai",
    "across shoulder": "ngang vai", "across front": "ngang ngực", "across back": "ngang lưng", "shoulder": "vai",
    "armhole": "vòng nách", "arm hole": "vòng nách", "bicep": "bắp tay", "biceps": "bắp tay", "upper arm": "bắp tay",
    "elbow": "khuỷu tay", "sleeve opening": "cửa tay", "cuff": "măng sét", "cuff height": "cao măng sét",
    "thigh": "đùi", "knee": "gối", "leg opening": "rộng ống", "neck width": "rộng cổ", "neck opening": "vòng cổ",
    "front neck drop": "hạ cổ trước", "back neck drop": "hạ cổ sau", "neck drop": "hạ cổ", "neck": "cổ",
    "collar": "cổ áo", "collar height": "cao cổ áo", "collar point": "đầu cổ", "placket": "nẹp", "pocket": "túi",
    "pleat": "ly", "pleat depth": "độ sâu ly", "dart": "chiết", "yoke": "cầu vai", "hood": "mũ", "zipper": "dây kéo",
    "zip": "dây kéo", "elastic": "thun", "elastic height": "cao thun", "waist band": "cạp", "waistband": "cạp",
    "band": "bo", "rib": "bo", "binding": "viền", "lining": "lót", "slit": "xẻ", "vent": "xẻ", "button": "cúc",
    "buttonhole": "khuyết",
    # how to measure
    "width": "rộng", "length": "dài", "height": "cao", "depth": "sâu", "opening": "rộng miệng", "circumference": "vòng",
    "along edge": "đo dọc theo mép", "along seam": "đo dọc đường may", "along curve": "đo theo đường cong",
    "straight": "đo thẳng", "relaxed": "để tự nhiên", "extended": "kéo giãn", "stretched": "kéo giãn",
    "half": "1/2", "full": "cả vòng", "total": "tổng", "from": "từ", "to": "đến", "at": "tại", "below": "dưới",
    "above": "trên", "down from": "cách xuống từ", "top edge": "mép trên", "top of wb": "đỉnh cạp", "top": "trên",
    "bottom": "dưới", "edge": "mép", "seam": "đường may", "side seam": "sườn", "center front": "giữa trước",
    "center back": "giữa sau", "cf": "giữa trước", "cb": "giữa sau", "front": "trước", "back": "sau",
    "center": "giữa", "centre": "giữa", "point": "điểm", "pt": "điểm", "2 pt": "2 điểm", "pleats open": "mở ly",
    "pleats closed": "đóng ly", "not graded": "không nhảy size", "graded": "nhảy size", "skirt": "váy",
    "shorts": "quần short", "pants": "quần", "legging": "legging", "only": "chỉ", "and": "và", "or": "hoặc",
    "of": "của", "the": "", "a": "", "with": "có", "without": "không có", "shorter than": "ngắn hơn",
    "longer than": "dài hơn", "measured": "đo", "measure": "đo", "tol": "dung sai", "tolerance": "dung sai",
    "description": "mô tả", "pom": "vị trí đo", "pom code": "mã vị trí đo", "code": "mã", "size": "cỡ",
    "sizes": "các cỡ", "comment": "ghi chú", "comments": "ghi chú", "note": "ghi chú", "notes": "ghi chú",
    "style": "mã hàng", "measurements in inches": "số đo tính bằng inch", "inches": "inch", "inch": "inch",
    "grade": "bước nhảy", "grading": "nhảy cỡ", "sample": "mẫu", "fit": "dáng", "approved": "đã duyệt",
    "please": "vui lòng", "correct": "sửa", "increase": "tăng", "decrease": "giảm", "reduce": "giảm",
    # Chinese
    "衣长": "dài áo", "前长": "dài trước", "后长": "dài sau", "胸围": "vòng ngực", "胸宽": "rộng ngực", "腰围": "vòng eo",
    "臀围": "vòng mông", "下摆": "rộng lai", "摆围": "vòng lai", "肩宽": "rộng vai", "袖长": "dài tay", "袖肥": "bắp tay",
    "袖口": "cửa tay", "袖窿": "vòng nách", "夹圈": "vòng nách", "领围": "vòng cổ", "领宽": "rộng cổ", "前领深": "hạ cổ trước",
    "后领深": "hạ cổ sau", "裤长": "dài quần", "裙长": "dài váy", "前浪": "đáy trước", "后浪": "đáy sau", "前裆": "đáy trước",
    "后裆": "đáy sau", "内长": "dài giàng", "脾围": "vòng đùi", "腿围": "vòng đùi", "膝围": "vòng gối", "脚口": "rộng ống",
    "腰头高": "cao cạp", "腰高": "cao cạp", "褶": "ly", "褶深": "độ sâu ly", "松紧": "thun", "拉开": "kéo giãn",
    "平量": "đo thẳng", "弯量": "đo cong", "公差": "dung sai", "尺码": "cỡ", "部位": "vị trí đo", "备注": "ghi chú",
}

_WORD = re.compile(r"[A-Za-z]+")


SIZE_WORD = re.compile(r"(?i)^(\d?X{0,3}[SL]|M|XS|XXS|\d{1,2}X|\d{1,2}XL|OS|ONE SIZE|\d{1,3}[A-Z]?)$")


def is_code(t):
    """POM codes, size labels and numbers: 'WBH01', 'SLF01-54b', 'XL', '20 1/2', '1⁄8', '00'."""
    t = str(t).strip()
    if not t or SIZE_WORD.match(t):
        return True
    if re.fullmatch(r"[-+±]?\s*[\d\s./⁄½¼¾⅛⅜⅝⅞,]+\s*(\"|in|cm|mm)?", t):
        return True
    return bool(re.fullmatch(r"[A-Z]{1,6}\d[\w\-./]*", t)) or bool(re.fullmatch(r"[A-Z]{0,3}\d{1,3}[A-Z]?", t))


def has_vietnamese(t):
    return bool(re.search(r"[ăâđêôơưĂÂĐÊÔƠƯạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", t))


def needs_translation(t):
    t = str(t).strip()
    if is_code(t) or has_vietnamese(t):
        return False
    if re.search(r"[\u3400-\u9fff]", t):
        return True
    return any(len(w) >= 2 and not re.fullmatch(r"[A-Z]{1,5}\d+\w*", w) for w in re.findall(r"[A-Za-z][A-Za-z0-9]*", t))


def guess(text):
    """Glossary translation when EVERY word is known, else ''. Longest term first, left to right."""
    src = re.sub(r"\s+", " ", str(text).strip())
    low = src.lower()
    keys = sorted(GLOSSARY, key=len, reverse=True)
    out, i, gap = [], 0, False
    while i < len(low):
        ch = low[i]
        if ch.isspace():
            gap = True
            i += 1
            continue
        if out and gap:
            out.append(" ")
        gap = False
        hit = None
        for k in keys:
            if low.startswith(k, i):
                end = i + len(k)
                cjk = bool(re.search(r"[\u3400-\u9fff]", k))
                if cjk or ((i == 0 or not low[i - 1].isalnum()) and (end == len(low) or not low[end].isalnum())):
                    hit = k
                    break
        if hit:
            if GLOSSARY[hit]:
                if out and out[-1] != " " and re.match(r"\w", out[-1][-1:]):
                    out.append(" ")
                out.append(GLOSSARY[hit])
            elif out and out[-1] == " ":
                out.pop()
            i += len(hit)
            continue
        m = re.match(r"[a-z][a-z0-9]*", low[i:])
        if m:
            tok = src[i:i + len(m.group(0))]
            if re.fullmatch(r"[A-Z]{1,5}\d+[\w\-]*", tok) or re.fullmatch(r"[A-Z]{1,5}\d+[\w\-]*", src[i:].split(" ")[0]):
                tok = src[i:].split(" ")[0]
                out.append(tok)        # a POM code inside the text stays
                i += len(tok)
                continue
            return ""
        if re.match(r"[\u3400-\u9fff]", ch):
            return ""
        out.append(src[i])
        i += 1
    res = "".join(out)
    res = re.sub(r"\s+", " ", res).strip()
    return res[:1].upper() + res[1:] if res else ""


def load(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save(path, tm):
    meta = {k: tm[k] for k in ("_huong_dan", "_can_kiem") if k in tm}
    body = {k: v for k, v in tm.items() if not k.startswith("_")}
    meta["_huong_dan"] = GUIDE
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(meta, **body), f, ensure_ascii=False, indent=1)


def cell_texts(rows):
    seen = []
    for r in rows:
        for c in r:
            t = str(c).strip() if c is not None else ""
            if t and needs_translation(t) and t not in seen:
                seen.append(t)
    return seen


def prepare(rows, path):
    """Add every untranslated text of the spec to the translation file. Returns (tm, missing, guessed)."""
    tm = load(path)
    check = list(tm.get("_can_kiem", []))
    missing = []
    for t in cell_texts(rows):
        if tm.get(t):
            continue
        g = guess(t)
        tm[t] = g
        if g:
            if t not in check:
                check.append(t)
        else:
            missing.append(t)
    tm["_can_kiem"] = [k for k in check if k in tm]
    save(path, tm)
    return tm, missing, tm["_can_kiem"]


def lookup(tm, text):
    """(Vietnamese, guessed?) for one cell; ('', False) when none."""
    t = str(text).strip() if text is not None else ""
    if not t or not needs_translation(t):
        return "", False
    v = tm.get(t)
    if v:
        return v, t in tm.get("_can_kiem", [])
    g = guess(t)
    return g, bool(g)
