"""Piece names in Vietnamese, without accents, upper case, in one word: 前片 -> THANTRUOC.

Pattern files made on a Chinese Windows (Optitex, ET, Richpeace, Boke...) name the pieces in
Chinese. Read with the wrong code page they show as 'Ç°Æ¬'. Here:
  1. a garbled name is decoded again (cp1252/cp1258/latin-1 bytes read as GBK/Big5),
  2. Chinese garment terms are translated to Vietnamese with a built-in glossary (simplified and
     traditional characters), longest term first; Chinese puts the modifier first (前片 = front
     piece) and Vietnamese after (thân trước), so modifiers are moved behind the noun,
  3. Vietnamese with accents ('Thân Trước') loses its accents,
  4. the result is upper case, letters and digits only: THANTRUOC.
Names already in plain ASCII (FRONT, BACK) are left as they are, so existing POM maps keep working.
A user glossary (JSON {"领座": "Chân cổ"}) is added on top of the built-in one.
"""
import json
import re
import unicodedata

# whole terms (nouns); the value is Vietnamese, accents allowed
TERMS = {
    # bodies
    "前片": "Thân trước", "后片": "Thân sau", "後片": "Thân sau", "前幅": "Thân trước", "后幅": "Thân sau",
    "後幅": "Thân sau", "前身": "Thân trước", "后身": "Thân sau", "後身": "Thân sau", "前衣片": "Thân trước",
    "后衣片": "Thân sau", "後衣片": "Thân sau", "侧片": "Sườn", "側片": "Sườn", "前侧片": "Sườn trước",
    "后侧片": "Sườn sau", "前中片": "Giữa trước", "后中片": "Giữa sau", "衣身": "Thân", "身": "Thân",
    "前裤片": "Thân trước quần", "后裤片": "Thân sau quần", "前褲片": "Thân trước quần", "後褲片": "Thân sau quần",
    "前裙片": "Thân trước váy", "后裙片": "Thân sau váy", "前裙片": "Thân trước váy", "後裙片": "Thân sau váy",
    "裤片": "Thân quần", "褲片": "Thân quần", "裙片": "Thân váy", "裤": "Quần", "褲": "Quần", "裙": "Váy",
    # sleeves
    "袖子": "Tay", "袖片": "Tay", "袖": "Tay", "大袖": "Tay lớn", "小袖": "Tay nhỏ", "袖口": "Cửa tay",
    "袖克夫": "Măng sét", "克夫": "Măng sét", "介英": "Măng sét", "袖头": "Măng sét", "袖頭": "Măng sét",
    "袖衩": "Thép tay", "袖叉": "Thép tay", "袖窿": "Vòng nách", "袖笼": "Vòng nách", "袖籠": "Vòng nách",
    "袖贴": "Đáp tay", "袖貼": "Đáp tay",
    # collar, neck
    "领子": "Cổ", "領子": "Cổ", "领": "Cổ", "領": "Cổ", "领座": "Chân cổ", "領座": "Chân cổ", "底领": "Chân cổ",
    "底領": "Chân cổ", "下领": "Chân cổ", "下領": "Chân cổ", "上领": "Lá cổ", "上領": "Lá cổ", "翻领": "Lá cổ",
    "翻領": "Lá cổ", "领面": "Lá cổ ngoài", "領面": "Lá cổ ngoài", "领里": "Lá cổ trong", "領裡": "Lá cổ trong",
    "领底": "Lá cổ trong", "領底": "Lá cổ trong", "领口": "Vòng cổ", "領口": "Vòng cổ", "领圈": "Viền cổ",
    "領圈": "Viền cổ", "领贴": "Đáp cổ", "領貼": "Đáp cổ", "领条": "Bo cổ", "領條": "Bo cổ", "罗纹": "Bo",
    "羅紋": "Bo", "螺纹": "Bo", "帽子": "Mũ", "帽": "Mũ", "帽片": "Mũ", "帽中": "Giữa mũ", "帽檐": "Lưỡi trai",
    # front opening, facings
    "门襟": "Nẹp", "門襟": "Nẹp", "里襟": "Nẹp trong", "裡襟": "Nẹp trong", "门筒": "Nẹp", "門筒": "Nẹp",
    "挂面": "Nẹp ve", "掛面": "Nẹp ve", "贴边": "Nẹp", "貼邊": "Nẹp", "襟": "Nẹp", "驳头": "Ve áo", "駁頭": "Ve áo",
    # yoke, waist, hem
    "育克": "Cầu vai", "过肩": "Cầu vai", "過肩": "Cầu vai", "担干": "Cầu vai", "擔干": "Cầu vai", "覆肩": "Cầu vai",
    "腰头": "Cạp", "腰頭": "Cạp", "腰": "Cạp", "腰带": "Đai", "腰帶": "Đai", "腰贴": "Đáp cạp", "腰貼": "Đáp cạp",
    "下摆": "Lai", "下擺": "Lai", "脚口": "Lai quần", "腳口": "Lai quần", "裤脚": "Lai quần", "褲腳": "Lai quần",
    "肩": "Vai", "肩带": "Dây vai", "肩帶": "Dây vai",
    # pockets
    "口袋": "Túi", "袋": "Túi", "袋盖": "Nắp túi", "袋蓋": "Nắp túi", "袋布": "Lót túi", "贴袋": "Túi ốp",
    "貼袋": "Túi ốp", "袋唇": "Viền túi", "嵌条": "Viền túi", "嵌條": "Viền túi", "袋垫": "Đáp túi",
    "袋墊": "Đáp túi", "袋贴": "Đáp túi", "袋貼": "Đáp túi", "表袋": "Túi đồng hồ", "插袋": "Túi xéo",
    # small parts
    "裤袢": "Đỉa", "褲袢": "Đỉa", "耳仔": "Đỉa", "袢": "Đỉa", "襻": "Đỉa", "拉链": "Dây kéo", "拉鏈": "Dây kéo",
    "拉链贴": "Đáp khoá", "拉鏈貼": "Đáp khoá", "门襻": "Đáp khoá", "裆": "Đáy", "襠": "Đáy", "裆布": "Đáp đáy",
    "襠布": "Đáp đáy", "省": "Ly", "褶": "Ly xếp", "绊": "Đỉa", "絆": "Đỉa", "带": "Dây", "帶": "Dây",
    "飘带": "Dây nơ", "飄帶": "Dây nơ",
    # materials
    "里布": "Lót", "裡布": "Lót", "里": "Lót", "裡": "Lót", "面布": "Vải chính", "衬": "Mex", "襯": "Mex",
    "朴": "Mex", "粘衬": "Mex", "黏襯": "Mex", "棉": "Bông", "网布": "Lưới", "網布": "Lưới",
}

# modifiers: written after the noun in Vietnamese (left/right last)
MODS = {
    "前": "Trước", "后": "Sau", "後": "Sau", "上": "Trên", "下": "Dưới", "内": "Trong", "內": "Trong",
    "外": "Ngoài", "中": "Giữa", "大": "Lớn", "小": "Nhỏ", "侧": "Sườn", "側": "Sườn", "面": "Ngoài",
    "底": "Dưới", "左": "Trái", "右": "Phải",
}
SIDE = {"左", "右"}
FILLER = {"片", "子", "的", "-", "_", " ", "　", "(", ")", "（", "）", "[", "]", "【", "】", "/", "\\", ".", "·", "、"}


def strip_accents(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def ascii_upper(s):
    return re.sub(r"[^A-Z0-9]", "", strip_accents(s).upper())


def is_cjk(ch):
    o = ord(ch)
    return 0x3400 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF


def _latin_letter(ch):
    """A letter of a Latin alphabet with accents (Vietnamese, French...): real text, not garbled."""
    if ch in "đĐ":
        return True
    base = unicodedata.normalize("NFD", ch)
    return unicodedata.category(ch).startswith("L") and base[0].isascii() and base[0].isalpha()


def rescue_mojibake(name):
    """'Ç°Æ¬' -> '前片' when the text is GBK/Big5 bytes read with a European code page."""
    if not any(128 <= ord(ch) <= 255 or ch in "ŒœŠšŸŽž€‚ƒ„…†‡ˆ‰‹›‘’“”•–—˜™" for ch in name):
        return name
    if all(ord(ch) < 128 or _latin_letter(ch) for ch in name) and re.search(r"[A-Za-z]{2}", strip_accents(name)):
        return name   # 'Đáp túi', 'Thân Trước': real Vietnamese
    for src in ("cp1252", "cp1258", "latin-1"):
        try:
            raw = name.encode(src)
        except UnicodeEncodeError:
            continue
        for enc in ("gbk", "big5"):
            try:
                t = raw.decode(enc)
            except UnicodeDecodeError:
                continue
            hi = [ch for ch in t if ord(ch) > 127]
            if hi and all(is_cjk(ch) for ch in hi):
                return t
    return name


def translate(name, glossary=None):
    """Returns (VIETNAMESE_NAME, unknown_chars). Empty name when nothing could be translated."""
    terms = dict(TERMS)
    terms.update(glossary or {})
    keys = sorted(terms, key=len, reverse=True)
    nouns, mods, sides, unknown = [], [], [], []
    i = 0
    while i < len(name):
        ch = name[i]
        hit = next((k for k in keys if name.startswith(k, i)), None)
        if hit:
            nouns.append(terms[hit])
            i += len(hit)
            continue
        if ch in MODS:
            (sides if ch in SIDE else mods).append(MODS[ch])
        elif ch.isascii() and ch.isalnum():
            j = i
            while j < len(name) and name[j].isascii() and name[j].isalnum():
                j += 1
            nouns.append(name[i:j])
            i = j
            continue
        elif ch in FILLER:
            pass
        elif is_cjk(ch):
            unknown.append(ch)
        else:
            nouns.append(ch)   # Vietnamese letter or other: kept, accents removed below
        i += 1
    if not nouns and mods:
        nouns, mods = mods[:1], mods[1:]
        if nouns == ["Giữa"]:
            nouns = ["Thân giữa"]
    out = ascii_upper("".join(nouns + mods + sides))
    return out, unknown


def vietnamese_name(name, glossary=None):
    """(new name, note or None). ASCII names are kept as they are."""
    fixed = rescue_mojibake(name)
    if all(ord(ch) < 128 for ch in fixed):
        return name, None
    if not any(is_cjk(ch) for ch in fixed):
        return ascii_upper(fixed) or name, None     # Vietnamese with accents
    out, unknown = translate(fixed, glossary)
    note = None
    if unknown:
        note = "%s: no Vietnamese for %s, add it to a --name-map file" % (fixed, " ".join(sorted(set(unknown))))
    return out, note


def load_glossary(path):
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        g = json.load(f)
    return {k: v for k, v in g.items() if not k.startswith("_")}


def rename_pieces(ps, glossary=None):
    """Rename every piece of a PatternSet in place. Returns (mapping {old: new}, notes).
    The old name is kept in piece.extra['original_name'] so POM maps written with it still work."""
    mapping, notes = {}, []
    used = {}
    for old in ps.piece_names():
        new, note = vietnamese_name(old, glossary)
        if note:
            notes.append(note)
        if not new:
            new = "CHITIET"
        if new == old:
            used[new] = old
            continue
        base, k = new, 2
        while new in used and used[new] != old:
            new = "%s%d" % (base, k)
            k += 1
        used[new] = old
        mapping[old] = new
    for p in ps.pieces:
        if p.name in mapping:
            p.extra.setdefault("original_name", rescue_mojibake(p.name))
            p.name = mapping[p.name]
    return mapping, notes
