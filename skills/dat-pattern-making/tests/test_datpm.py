"""Tests for Dat-PatternMaking. Run: python tests/test_datpm.py   (or: python scripts/datpm.py selftest)
Standard library only; pytest also collects the test_* functions.
"""
import json
import os
import shutil
import sys
import tempfile

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SKILL, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import checks  # noqa: E402
import datpm  # noqa: E402
import dxfio  # noqa: E402
import geom  # noqa: E402
import grade  # noqa: E402
import make_example  # noqa: E402
import measure  # noqa: E402
import names  # noqa: E402
import specgrade  # noqa: E402
import spec as specmod  # noqa: E402

TMP = tempfile.mkdtemp(prefix="datpm_")
EX = os.path.join(TMP, "ex")
make_example.write_all(EX)


def load(name):
    with open(os.path.join(EX, name), encoding="utf-8") as f:
        return json.load(f)


def test_fractions():
    P = specmod.parse_num
    assert P("12 1/2") == 12.5
    assert P("12-1/2") == 12.5
    assert P("12½") == 12.5
    assert P("3/8") == 0.375
    assert P("12,5") == 12.5
    assert P('15 3/4"') == 15.75
    assert P("-1/4") == -0.25
    assert P("") is None and P("-") is None
    assert specmod.parse_tol("+/-1/2") == (0.5, 0.5)
    assert specmod.parse_tol("±1") == (1.0, 1.0)
    assert specmod.parse_tol("+1/-0.5") == (0.5, 1.0)
    assert specmod.parse_tol("+1/2 / -1/4") == (0.25, 0.5)


def test_spec_read():
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    assert sp["unit"] == "cm", sp["unit_note"]
    assert sp["sizes"] == ["S", "M", "L", "XL"], sp["sizes"]
    a = specmod.pom(sp, "A")
    assert a["values"]["XL"] == 57 and a["tol_minus"] == 1.0
    issues = specmod.check(sp)
    # XL breaks are bigger: reported as WARN (size break), never FAIL
    assert not [i for i in issues if i["level"] == "FAIL"], issues


def test_spec_typo():
    p = os.path.join(TMP, "typo.csv")
    with open(p, "w", encoding="utf-8") as f:
        f.write('Code,Description,Tol,XS,S,M,L,XL\nA,1/2 chest (inch),1/2,18,19,20,12,22\n')
    sp = specmod.load(p)
    assert sp["unit"] == "in"
    issues = specmod.check(sp)
    assert any(i["level"] == "FAIL" and i["code"] == "A" for i in issues), issues


def test_xlsx_roundtrip():
    import report
    p = os.path.join(TMP, "spec.xlsx")
    rows = [["POM", "Description", "Tol +/-", "S", "M", "L"], ["A", "1/2 chest cm", 1, 50, 52, 54], ["B", "Length cm", 1, 68, 70, 72]]
    report.write_xlsx(p, [("Spec", rows[0], rows[1:])])
    sp = specmod.load(p)
    assert sp["sizes"] == ["S", "M", "L"]
    assert specmod.pom(sp, "B")["values"]["L"] == 72


def test_read_dxf():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    assert ps.source_unit == "mm", ps.units_note
    assert ps.sizes == ["S", "M", "L", "XL"], ps.sizes
    assert set(ps.piece_names()) == {"FRONT", "BACK", "SLEEVE"}
    f = ps.get("FRONT", "M")
    assert f.grain and f.sew and len(f.notches) == 1 and f.qty == "1"
    ref = make_example.build([1])
    rf = ref.get("FRONT", "M")
    assert len(f.boundary) == len(rf.boundary)
    assert max(geom.dist(a, b) for a, b in zip(f.boundary, rf.boundary)) < 0.001


def test_check_pass():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    res = measure.run(ps, load("pom_map.json"), sp)
    bad = [(r["code"], r["size"], r.get("status"), r.get("diff_mm"), r.get("error")) for r in res["rows"] if r["status"] != "OK"]
    assert not bad, bad
    sb = [(s["name"], s["size"], s.get("diff_mm"), s.get("error")) for s in res["seams"] if s["status"] != "OK"]
    assert not sb, sb
    assert not [g for g in res["grade"] if g["status"] == "FAIL"]
    iss = [i for i in checks.run(ps) if i["level"] == "FAIL"]
    assert not iss, iss


def test_check_detects_error():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    pm = load("pom_map.json")
    f = ps.get("FRONT", "L")
    k = pm["points"]["FRONT"]["UA"]["vertex"]
    # move the underarm 15 mm out on the cut line and the sew line
    f.boundary[k] = (f.boundary[k][0] + 15, f.boundary[k][1])
    f.sew[0][k] = (f.sew[0][k][0] + 15, f.sew[0][k][1])
    res = measure.run(ps, pm, sp)
    a = [r for r in res["rows"] if r["code"] == "A" and r["size"] == "L"][0]
    assert a["status"] == "FAIL" and abs(a["diff_mm"] - 15) < 0.01, a
    g = [x for x in res["grade"] if x["code"] == "A" and x["from"] == "M"][0]
    assert g["status"] == "FAIL"
    # a side seam 10 mm longer on the front of size L: the seam walk must catch it
    k = pm["points"]["FRONT"]["SIDE_HEM"]["vertex"]
    f.boundary[k] = (f.boundary[k][0], f.boundary[k][1] - 10)
    f.sew[0][k] = (f.sew[0][k][0], f.sew[0][k][1] - 10)
    res = measure.run(ps, pm, sp)
    side = [s for s in res["seams"] if s["name"].startswith("Side") and s["size"] == "L"][0]
    assert side["status"] == "FAIL" and abs(side["diff_mm"] - 10) < 1.0, side


def test_shrinkage():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    pm = load("pom_map.json")
    pm["shrinkage"] = {"warp": 3.0, "weft": 0.0}
    res = measure.run(ps, pm, sp)
    b = [r for r in res["rows"] if r["code"] == "B" and r["size"] == "M"][0]
    assert abs(b["expected_mm"] - 700 * 1.03) < 1e-6
    assert b["status"] == "FAIL"  # pattern not enlarged for shrinkage


def test_extract_rules_and_nest():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    ex = grade.extract_rules(ps, "M")
    assert all(r["ok"] for r in ex.values())
    issues = grade.nest_checks(ps, "M")
    assert not [i for i in issues if i["level"] == "FAIL"], issues


def test_named_layers_and_flat():
    # a flat DXF (no blocks) with named layers: CUT, SEAM, NOTCH, GRAIN
    p = os.path.join(TMP, "flat.dxf")
    sq = [(0, 0), (300, 0), (300, 500), (0, 500)]
    sew = [(10, 10), (290, 10), (290, 490), (10, 490)]
    w = dxfio.DxfWriter("mm")
    body = w.polyline("CUT", sq, True) + w.polyline("SEAM", sew, True) + w.line("GRAINLINE", (150, 100), (150, 400))
    body += w.point("NOTCH", (300, 250)) + w.text("TEXT", (100, 250), "Piece Name: PANEL") + w.text("TEXT", (100, 230), "Size: 40")
    w.entities.append(body)
    w.save(p)
    ps = dxfio.read_pattern(p)
    assert ps.piece_names() == ["PANEL"], ps.piece_names()
    pc = ps.pieces[0]
    assert pc.size == "40" and pc.grain and len(pc.notches) == 1 and len(pc.sew) == 1
    assert abs(pc.perimeter() - 1600) < 1e-6


def test_inch_units_and_lwpolyline():
    p = os.path.join(TMP, "inch.dxf")
    txt = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "1", "0", "ENDSEC",
           "0", "SECTION", "2", "BLOCKS", "0", "BLOCK", "8", "0", "2", "P1", "70", "0", "10", "0", "20", "0",
           "0", "LWPOLYLINE", "8", "1", "90", "4", "70", "1", "10", "0", "20", "0", "10", "10", "20", "0",
           "10", "10", "20", "20", "10", "0", "20", "20",
           "0", "LINE", "8", "7", "10", "5", "20", "2", "11", "5", "20", "18",
           "0", "TEXT", "8", "1", "10", "1", "20", "1", "40", "0.2", "1", "Piece Name: BACK",
           "0", "ENDBLK", "8", "0", "0", "ENDSEC",
           "0", "SECTION", "2", "ENTITIES", "0", "INSERT", "8", "1", "2", "P1", "10", "0", "20", "0", "0", "ENDSEC", "0", "EOF"]
    with open(p, "w") as f:
        f.write("\n".join(txt) + "\n")
    ps = dxfio.read_pattern(p)
    assert ps.source_unit == "in"
    pc = ps.pieces[0]
    assert pc.name == "BACK" and abs(pc.perimeter() - 60 * 25.4) < 1e-6


def test_chinese_piece_names_gbk():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    for p, n in zip(ps.pieces, ["\u524d\u7247", "\u540e\u7247", "\u8896\u5b50"]):
        p.name = n
    ps.encoding = "gbk"
    path = os.path.join(TMP, "gbk.dxf")
    dxfio.write_pattern(ps, path)
    raw = open(path, "rb").read()
    assert b"ANSI_936" in raw and "\u524d\u7247".encode("gbk") in raw
    for variant in (raw, raw.replace(b"ANSI_936", b"ANSI_1252"), raw.replace(b"$DWGCODEPAGE", b"$XDWGCODEPAGE")):
        with open(path, "wb") as fh:
            fh.write(variant)
        q = dxfio.read_pattern(path)
        assert q.piece_names() == ["\u524d\u7247", "\u540e\u7247", "\u8896\u5b50"], (q.piece_names(), q.meta["encoding_how"])
    # unknown target code page: names kept with \\U+XXXX escapes
    q.encoding = None
    dxfio.write_pattern(q, path)
    assert dxfio.read_pattern(path).piece_names() == ["\u524d\u7247", "\u540e\u7247", "\u8896\u5b50"]


def test_vietnamese_piece_names():
    V = lambda n: names.vietnamese_name(n)[0]
    assert V("\u524d\u7247") == "THAN TRUOC"                    # 前片
    assert V("\u540e\u7247") == "THAN SAU"                       # 后片
    assert V("\u8896\u5b50") == "TAY"                           # 袖子
    assert V("\u5de6\u524d\u7247") == "THAN TRUOC TRAI"          # 左前片
    assert V("\u9886\u5ea7") == "CHAN CO"                        # 领座
    assert V("\u00c7\u00b0\u00c6\u00ac") == "THAN TRUOC"      # 'Ç°Æ¬' = 前片 read with the wrong code page
    assert V("Th\u00e2n Tr\u01b0\u1edbc") == "THAN TRUOC"      # 'Thân Trước'
    assert V("\u0110\u00e1p t\u00fai") == "DAP TUI"             # 'Đáp túi' is not garbled text
    assert V("FRONT") == "THAN TRUOC" and V("FRONT LINING") == "LOT TRUOC" and V("P1") == "P1"
    assert names.vietnamese_name("\u5947\u602a")[1]             # unknown word: a note asks for a --name-map
    assert V("\u5947\u602a") == "" and names.translate("\u5947\u602a", {"\u5947\u602a": "Chi ti\u1ebft ph\u1ee5"})[0] == "CHI TIET PHU"


# ---------------------------------------------------------------- grading from the spec
def _grade(spec_path=None, base_file="tee_base_M.dxf"):
    ps = dxfio.read_pattern(os.path.join(EX, base_file))
    pm = load("pom_map.json")
    sp = specmod.load(spec_path or os.path.join(EX, "spec.csv"))
    specmod.check(sp)
    out, info = specgrade.grade(ps, pm, sp, "M")
    return ps, pm, sp, out, info


def test_grade_from_spec():
    ps, pm, sp, out, info = _grade()
    assert out.sizes == ["S", "M", "L", "XL"]
    res = measure.run(out, pm, sp)
    bad = [(r["code"], r["size"], round(r.get("diff_mm") or 0, 2)) for r in res["rows"] if r["status"] != "OK"]
    assert not bad, bad
    assert all(s["status"] == "OK" for s in res["seams"]), [s for s in res["seams"] if s["status"] != "OK"]
    assert not [g for g in res["grade"] if g["status"] == "FAIL"]
    # the base size is never changed
    for p in ps.pieces:
        assert out.get(p.name, "M").boundary == p.boundary
    # shape: every corner keeps its angle, no crossing, close to the size-by-size draft (translation removed)
    sh = specgrade.shape_check(out, "M", pm, info)
    assert not [r for r in sh if r["level"] in ("FAIL", "WARN")], sh
    ref = make_example.build()
    for p in out.pieces:
        q = ref.get(p.name, p.size)
        n = len(p.boundary)
        dx = sum(b[0] - a[0] for a, b in zip(p.boundary, q.boundary)) / n
        dy = sum(b[1] - a[1] for a, b in zip(p.boundary, q.boundary)) / n
        dev = max(geom.dist((a[0] + dx, a[1] + dy), b) for a, b in zip(p.boundary, q.boundary))
        assert dev < 8.0, (p.name, p.size, dev)
    # the fold line (centre front / back) stays where it is
    for s in out.sizes:
        f = out.get("FRONT", s)
        assert abs(f.boundary[0][0] - ps.get("FRONT", "M").boundary[0][0]) < 0.05


def test_grade_far_sizes_keep_shape():
    """XXS..3XL from a base M: the far sizes must not be bent out of shape."""
    import csv
    rows = list(csv.reader(open(os.path.join(EX, "spec.csv"))))
    out_rows = []
    for r in rows:
        if r and r[0] == "POM":
            r = r[:3] + ["XXS", "XS"] + r[3:] + ["2XL", "3XL"]
        elif len(r) > 3 and r[0]:
            v = [float(x) for x in r[3:]]
            d, d2 = v[2] - v[1], v[3] - v[2]
            r = r[:3] + ["%g" % (v[0] - 2 * d), "%g" % (v[0] - d)] + r[3:] + ["%g" % (v[3] + d2), "%g" % (v[3] + 2 * d2)]
        out_rows.append(r)
    p = os.path.join(TMP, "spec8.csv")
    csv.writer(open(p, "w", newline="")).writerows(out_rows)
    ps, pm, sp, out, info = _grade(p)
    res = measure.run(out, pm, sp)
    assert not [r for r in res["rows"] if r["status"] in ("FAIL", "ERR")]
    assert all(s["status"] == "OK" for s in res["seams"])
    sh = specgrade.shape_check(out, "M", pm, info)
    assert not [r for r in sh if r["level"] == "FAIL"], sh
    for n in out.piece_names():
        b = out.get(n, "M").framed_boundary()
        for s in out.sizes:
            f = out.get(n, s).framed_boundary()
            assert max(abs(geom.angle_at(f, k) - geom.angle_at(b, k)) for k in out.get(n, "M").turn) < 6, (n, s)
            assert not geom.self_intersections(f)


def test_curve_points_move_in_proportion_like_the_cad():
    """A point between two graded corners moves in proportion to its arc length between them: the
    way every CAD grades a point without a rule, so curve points never need a rule of their own."""
    import math
    arc = [(100 * math.cos(math.radians(a)), 100 * math.sin(math.radians(a))) for a in range(0, 181, 10)]
    pts = arc + [(-100, -50), (100, -50)]
    new, dl = specgrade.deform_outline(pts, [0, 18, 19, 20], {0: (10, 0), 18: (-10, 0)})
    for k in range(1, 18):
        t = k / 18.0
        assert abs(dl[k][0] - (10 - 20 * t)) < 1e-9 and abs(dl[k][1]) < 1e-9


def test_only_corners_get_rules():
    """The written pattern carries a rule only where the CAD needs one: never one on every point."""
    ps, pm, sp, out, info = _grade()
    path = os.path.join(TMP, "few_rules.dxf")
    rul, fails = dxfio.write_graded(out, path, unit="mm", base="M")
    assert not fails, fails
    w = dxfio.read_pattern(path)
    total = ruled = 0
    for p in w.pieces:
        extra = set(info.get("curve_points", {}).get(p.name, []))
        assert set(p.grade) <= set(p.turn) | extra, (p.name, sorted(set(p.grade) - set(p.turn)))
        assert set(p.turn) <= set(p.grade)
        sew = [k for k, _ in p.xpoints() if k[0] == "s"]
        assert len([k for k in sew if k in p.xgrade]) <= len(p.turn) + 3, p.name
        total += len(p.boundary) + len(list(p.xpoints())) + len(p.notches)
        ruled += len(p.grade) + len(p.xgrade) + sum(1 for n in p.notches if n.get("rule"))
    assert ruled * 3 < total, (ruled, total)
    worst, probs = grade.verify_roundtrip(out, dxfio.read_graded(path))
    assert not probs and worst <= dxfio.RULE_TOL_MM + 0.01, (worst, probs[:3])
    # a straight line with many points: still only its two ends are graded
    line = [(float(x), 0.0) for x in range(0, 101, 5)]
    vals = {i: {"S": (-1.0 + 0.02 * q[0], 0.0), "L": (1.0 - 0.02 * q[0], 0.5)} for i, q in enumerate(line)}
    assert dxfio.fewest_keys(line, vals, ["S", "L"], closed=False) == {0, len(line) - 1}


def test_precheck_stops_a_faulty_base():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    f = ps.get("BACK", "M")
    k = 6
    a = f.boundary[k]
    tip = (a[0] + 40, a[1] + 1)                         # a spike: out 40 mm and back to the same point
    f.boundary = f.boundary[:k + 1] + [tip, (a[0] + 0.5, a[1])] + f.boundary[k + 1:]
    f.turn = {t + 2 if t > k else t for t in f.turn}
    path = os.path.join(TMP, "spike.dxf")
    dxfio.write_pattern(ps, path)
    pre = specgrade.precheck(dxfio.read_pattern(path), load("pom_map.json"), specmod.load(os.path.join(EX, "spec.csv")), "M")
    assert any(r["level"] == "FAIL" and r["piece"] == "BACK" for r in pre), pre
    out = os.path.join(TMP, "spike_out")
    assert datpm.main(["grade", path, "--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out]) == 1
    assert not [f for f in os.listdir(out) if f.endswith(".dxf")]           # nothing graded, nothing written
    assert "CHƯA NHẢY SIZE" in open(os.path.join(out, "BAO_CAO_KIEM_TRA.md"), encoding="utf-8").read()


# ---------------------------------------------------------------- one working folder, one pattern
def test_working_folder_one_pattern():
    job = os.path.join(TMP, "job")
    os.makedirs(job)
    src = os.path.join(job, "tee.dxf")
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    for p, n in zip(ps.pieces, ["前片", "后片", "袖子"]):   # 前片 后片 袖子
        p.name = n
    ps.encoding = "gbk"
    dxfio.write_pattern(ps, src)
    before = open(src, "rb").read()
    pm = load("pom_map.json")
    for old, new in (("FRONT", "前片"), ("BACK", "后片"), ("SLEEVE", "袖子")):
        pm.setdefault("aliases", {})[old] = new
    mp = os.path.join(job, "map.json")
    json.dump(pm, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", mp]
    out = os.path.join(job, "out")
    # review changes nothing and writes no pattern
    assert datpm.main(["review", src] + args) == 0
    assert not [f for f in os.listdir(out) if f.endswith(".dxf")]
    # grade -> ONE pattern: tee_DATPM.dxf + .rul, sizes nested on one piece
    assert datpm.main(["grade", src] + args + ["--keep-names"]) == 0
    pats = sorted(f for f in os.listdir(out) if f.endswith((".dxf", ".rul")))
    assert pats == ["tee_DATPM.dxf", "tee_DATPM.rul"], pats
    raw = dxfio.read_pattern(os.path.join(out, "tee_DATPM.dxf"))
    assert raw.sizes == ["M"] and len(raw.pieces) == 3
    # rename works on the GRADED pattern, in place (no new folder)
    assert datpm.main(["rename", src]) == 0
    g = dxfio.read_graded(os.path.join(out, "tee_DATPM.dxf"))
    assert g.piece_names() == ["THAN TRUOC", "THAN SAU", "TAY"] and g.sizes == ["S", "M", "L", "XL"]
    assert sorted(f for f in os.listdir(out) if f.endswith((".dxf", ".rul"))) == pats
    # check measures the working pattern (graded + renamed); the map with the Chinese names still works
    assert datpm.main(["check", src] + args) == 0
    # grade again goes on from the working pattern (renamed) and keeps one file
    assert datpm.main(["grade", src] + args) == 0
    assert dxfio.read_graded(os.path.join(out, "tee_DATPM.dxf")).piece_names() == ["THAN TRUOC", "THAN SAU", "TAY"]
    assert sorted(f for f in os.listdir(out) if f.endswith((".dxf", ".rul"))) == pats
    log = open(os.path.join(out, "NHAT_KY.md"), encoding="utf-8").read()
    assert log.count("**grade**") == 2 and "**rename**" in log and "THAN TRUOC" in log
    assert open(src, "rb").read() == before                                   # the original is never changed
    # another pattern in the same folder is refused unless --new / another --out
    other = os.path.join(job, "other.dxf")
    shutil.copy(src, other)
    assert datpm.main(["check", other] + args + ["--out", out]) == 2


def test_written_pattern_rebuilds_every_size():
    ps, pm, sp, out, info = _grade()
    d = os.path.join(TMP, "nested")
    os.makedirs(d)
    rul, fails = dxfio.write_graded(out, os.path.join(d, "p.dxf"), base="M")
    assert not fails and os.path.exists(rul)
    back = dxfio.read_graded(os.path.join(d, "p.dxf"))
    assert back.sizes == out.sizes
    for p in out.pieces:
        q = back.get(p.name, p.size)
        assert max(geom.dist(x, y) for x, y in zip(p.boundary, q.boundary)) < 0.05, (p.name, p.size)
        assert all(geom.dist(n["pt"], m["pt"]) < 0.05 for n, m in zip(p.notches, q.notches))


# ---------------------------------------------------------------- report in the customer's unit
def test_excel_compares_in_inch_fractions():
    from model import frac, show_spec
    assert frac(20.5) == "20 1/2" and frac(-0.0625, signed=True) == "-1/16" and frac(0.0001) == "0"
    assert show_spec("20.5", 20.5, "in") == "20 1/2" and show_spec("20 1/2", 20.5, "in") == "20 1/2"
    rows = []
    for r in open(os.path.join(EX, "spec.csv"), encoding="utf-8").read().splitlines():
        c = r.split(",")
        if len(c) > 3 and c[0] not in ("POM", ""):
            c = c[:2] + ["1/4"] + [frac(round(float(v) / 2.54 * 8) / 8) for v in c[3:]]
        rows.append(",".join(c))
    sp = os.path.join(TMP, "spec_in.csv")
    open(sp, "w", encoding="utf-8").write("\n".join(rows).replace("(cm)", "(inch)") + "\n")
    out = os.path.join(TMP, "inch")
    datpm.main(["check", os.path.join(EX, "tee_graded.dxf"), "--spec", sp, "--map", os.path.join(EX, "pom_map.json"), "--out", out])
    import zipfile
    z = zipfile.ZipFile(os.path.join(out, "BAO_CAO_KIEM_TRA.xlsx"))
    wb = z.read("xl/workbook.xml").decode()
    assert "So sanh thong so" in wb
    sheet = z.read("xl/worksheets/sheet1.xml").decode()
    assert "M (gốc) Khách" in sheet and "20 1/2" in sheet and "±1/4" in sheet
    assert "20.5" not in sheet


# ---------------------------------------------------------------- customer's base size + RUL
def _customer(d, err=0.0, chinese=False):
    """A customer's pattern the way a CAD system sends it: base size M + a RUL of its own format
    (other header, 3 decimals, 2 sizes per line, rules on the corners only, one shared 0,0 rule).
    err: mm added to the x of the front underarm rule at L and XL (a wrong rule)."""
    os.makedirs(d, exist_ok=True)
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    sizes, base = ps.sizes, "M"
    from model import PatternSet
    out = PatternSet()
    out.style, out.sample_size, out.sizes, out.grade_table = "TEE", base, [base], "CUST"
    rules, rid, bad = {"1": {s: (0.0, 0.0) for s in sizes}}, 1, None
    for n in ps.piece_names():
        b = ps.get(n, base)
        q = b.transformed(lambda t: t)
        q.grade = {}
        for k in sorted(b.turn):
            dl = {s: geom.sub(ps.get(n, s).boundary[k], b.boundary[k]) for s in sizes}
            if all(abs(v[0]) < 1e-6 and abs(v[1]) < 1e-6 for v in dl.values()):
                q.grade[k] = "1"
                continue
            rid += 1
            q.grade[k], rules[str(rid)] = str(rid), dl
        for nn in q.notches:
            nn.pop("rule", None)
        out.pieces.append(q)
        if chinese:
            q.name = {"FRONT": "前片", "BACK": "后片", "SLEEVE": "袖子"}[n]
        if n == "FRONT":
            k = max((k for k in q.grade if q.grade[k] != "1"), key=lambda k: q.boundary[k][0])
            bad = q.grade[k]
    for s in ("L", "XL"):
        rules[bad][s] = (rules[bad][s][0] + err, rules[bad][s][1])
    if chinese:
        out.encoding = "gbk"
    dxf = os.path.join(d, "cust.dxf")
    dxfio.write_pattern(out, dxf, unit="mm", sizes=[base], with_grade=True)
    L = ["ASTM/D13Proposal 1 VERSION: D 13.1", "PRODUCT: TEE", "UNITS: METRIC", "GRADE RULE TABLE: CUST",
         "NUMBER OF SIZES: %d" % len(sizes), "SIZE LIST: " + " ".join(sizes), "SAMPLE SIZE: " + base]
    for r in sorted(rules, key=int):
        vals = ["%.3f,%.3f" % rules[r][s] for s in sizes]
        L += ["RULE: DELTA %s" % r, "  ".join(vals[:2]), "  ".join(vals[2:])]
    open(os.path.join(d, "cust.rul"), "w", newline="\r\n").write("\n".join(L + ["END"]) + "\n")
    return dxf, bad


def _rul_blocks(path):
    out, cur = {}, None
    for l in open(path, encoding="latin-1").read().splitlines():
        if l.startswith("RULE"):
            cur = l.split()[-1]
            out[cur] = []
        elif l.startswith("END"):
            cur = None
        elif cur:
            out[cur] += [float(v) for x in l.split() for v in x.split(",")]
    return out


def test_grade_keeps_customer_rul_fixes_wrong_rule():
    d = os.path.join(TMP, "cust1")
    dxf, bad = _customer(d, err=5.0)
    out = os.path.join(d, "out")
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out]
    assert datpm.main(["grade", dxf] + args + ["--keep-names"]) == 0
    # the output IS the customer's file: same DXF bytes, same RUL header and rule numbers
    assert open(os.path.join(out, "cust_DATPM.dxf"), "rb").read() == open(dxf, "rb").read()
    a = open(os.path.join(d, "cust.rul"), encoding="latin-1").read().splitlines()
    b = open(os.path.join(out, "cust_DATPM.rul"), encoding="latin-1").read().splitlines()
    assert len(a) == len(b) and a[:7] == b[:7] and [l for l in a if l.startswith("RULE")] == [l for l in b if l.startswith("RULE")]
    # the wrong rule is the one corrected (back about 5 mm at L and XL); the base never changes
    ra, rb = _rul_blocks(os.path.join(d, "cust.rul")), _rul_blocks(os.path.join(out, "cust_DATPM.rul"))
    assert rb[bad][2:4] == [0.0, 0.0]
    assert 4.0 < ra[bad][4] - rb[bad][4] < 5.5 and 4.0 < ra[bad][6] - rb[bad][6] < 5.5, (ra[bad], rb[bad])
    others = max(abs(x - y) for r in ra if r != bad for x, y in zip(ra[r], rb[r]))
    assert others < 0.6, others
    rep = open(os.path.join(out, "BAO_CAO_KIEM_TRA.md"), encoding="utf-8").read()
    assert "Quy tắc đã chỉnh" in rep and "là file của khách" in rep


def test_grade_keeps_a_correct_rul_untouched():
    d = os.path.join(TMP, "cust2")
    dxf, bad = _customer(d, err=0.0)
    pm = load("pom_map.json")
    for sd in pm["seams"]:
        if "cap" in sd["name"].lower():
            sd["grade"] = False     # the corner-only rules of this example move the cap curve a little
    mp = os.path.join(d, "map.json")
    json.dump(pm, open(mp, "w", encoding="utf-8"))
    out = os.path.join(d, "out")
    datpm.main(["grade", dxf, "--spec", os.path.join(EX, "spec.csv"), "--map", mp, "--out", out, "--keep-names"])
    assert open(os.path.join(out, "cust_DATPM.rul"), "rb").read() == open(os.path.join(d, "cust.rul"), "rb").read()
    assert open(os.path.join(out, "cust_DATPM.dxf"), "rb").read() == open(dxf, "rb").read()


def test_grade_adds_a_spec_size_missing_from_the_rul_and_rename_keeps_the_format():
    d = os.path.join(TMP, "cust3")
    dxf, bad = _customer(d, err=0.0, chinese=True)
    pm = load("pom_map.json")
    pm["aliases"] = {"FRONT": "前片", "BACK": "后片", "SLEEVE": "袖子"}
    mp = os.path.join(d, "map.json")
    json.dump(pm, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    rows = open(os.path.join(EX, "spec.csv"), encoding="utf-8").read().splitlines()
    hdr = next(i for i, r in enumerate(rows) if ",XL" in r)
    new = []
    for i, r in enumerate(rows):
        c = r.split(",")
        if i == hdr:
            c.append("XXL")
        elif i > hdr and len(c) > 4 and c[-1]:
            c.append("%g" % (2 * float(c[-1]) - float(c[-2])))
        new.append(",".join(c))
    sp = os.path.join(d, "spec.csv")
    open(sp, "w", encoding="utf-8").write("\n".join(new) + "\n")
    out = os.path.join(d, "out")
    args = ["--spec", sp, "--map", mp, "--out", out]
    datpm.main(["grade", dxf] + args + ["--keep-names"])
    rul = open(os.path.join(out, "cust_DATPM.rul"), encoding="latin-1").read()
    assert "SIZE LIST: S M L XL XXL" in rul and "NUMBER OF SIZES: 5" in rul and "D 13.1" in rul
    g = dxfio.read_graded(os.path.join(out, "cust_DATPM.dxf"))
    assert g.sizes == ["S", "M", "L", "XL", "XXL"]
    res = measure.run(g, pm, specmod.load(sp), ["XXL"])
    assert all(r["status"] in ("OK", "WARN") for r in res["rows"]), [(r["code"], r["diff_mm"]) for r in res["rows"]]
    # rename: only the piece name texts change in the customer's DXF, the RUL stays as it is
    before = open(os.path.join(out, "cust_DATPM.rul"), "rb").read()
    dbefore = open(os.path.join(out, "cust_DATPM.dxf"), "rb").read()
    assert datpm.main(["rename", dxf, "--out", out]) == 0
    assert open(os.path.join(out, "cust_DATPM.rul"), "rb").read() == before
    g = dxfio.read_graded(os.path.join(out, "cust_DATPM.dxf"))
    assert g.piece_names() == ["THAN TRUOC", "THAN SAU", "TAY"] and g.sizes == ["S", "M", "L", "XL", "XXL"]
    a = dbefore.splitlines()
    b = open(os.path.join(out, "cust_DATPM.dxf"), "rb").read().splitlines()
    assert len(a) == len(b) and [x for x, y in zip(a, b) if x != y] == [x for x in a if b"Piece Name" in x]


def _customer_inner(d, err=0.0):
    """_customer + a pocket mark on FRONT made of two LINEs that share a corner, and a drill hole,
    each point with its OWN rule on its own layer (8, 13), as Optitex / Gerber write them."""
    dxf, bad = _customer(d, err=err)
    rul = os.path.join(d, "cust.rul")
    ps = dxfio.read_pattern(dxf)
    info = dxfio.read_rul(rul, "mm")
    f = ps.get("FRONT", "M")
    bb = geom.bbox(f.boundary)
    cx, cy = bb[0] * 0.4 + bb[2] * 0.6, bb[1] * 0.3 + bb[3] * 0.7
    f.internal = [[(cx, cy), (cx + 60, cy)], [(cx + 60, cy), (cx + 60, cy - 50)]]
    f.drills = [(cx + 20, cy - 20)]
    nxt = max(int(r) for r in info["rules"]) + 1
    g = {"S": -1, "M": 0, "L": 1, "XL": 2}
    own = {}
    for nm, (gx, gy) in (("a", (3, 4)), ("b", (6, 4)), ("c", (6, 2)), ("d", (4, 3))):
        own[nm] = str(nxt)
        nxt += 1
    f.xgrade = {"i:0:0": own["a"], "i:0:1": own["b"], "i:1:0": own["b"], "i:1:1": own["c"], "d:0": own["d"]}
    ps.sizes = ["M"]
    dxfio.write_pattern(ps, dxf, unit="mm", sizes=["M"], with_grade=True)
    L = [l for l in open(rul).read().splitlines() if l.strip() != "END"]
    for nm, (gx, gy) in (("a", (3, 4)), ("b", (6, 4)), ("c", (6, 2)), ("d", (4, 3))):
        vals = ["%.3f,%.3f" % (gx * g[s], gy * g[s]) for s in info["sizes"]]
        L += ["RULE: DELTA %s" % own[nm], "  ".join(vals[:2]), "  ".join(vals[2:])]
    open(rul, "w", newline="\r\n").write("\n".join(L + ["END"]) + "\n")
    return dxf, bad, own


def test_internal_lines_and_drills_move_by_their_own_rules():
    d = os.path.join(TMP, "inner0")
    dxf, bad, own = _customer_inner(d)
    g = dxfio.read_graded(dxf)
    b = g.get("FRONT", "M")
    # both ends of the two LINEs at the shared corner carry the label; every point its own rule
    assert b.xgrade == {"i:0:0": own["a"], "i:0:1": own["b"], "i:1:0": own["b"], "i:1:1": own["c"], "d:0": own["d"]}
    xl = g.get("FRONT", "XL")
    assert geom.dist(geom.sub(xl.internal[0][1], b.internal[0][1]), (12, 8)) < 1e-6
    assert geom.dist(geom.sub(xl.internal[1][0], b.internal[1][0]), (12, 8)) < 1e-6
    assert geom.dist(geom.sub(xl.drills[0], b.drills[0]), (8, 6)) < 1e-6


def test_grade_keeps_the_customer_rules_of_internal_lines_and_verifies_the_file():
    d = os.path.join(TMP, "inner1")
    dxf, bad, own = _customer_inner(d, err=5.0)
    out = os.path.join(d, "out")
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out]
    assert datpm.main(["grade", dxf] + args) == 0
    ra, rb = _rul_blocks(os.path.join(d, "cust.rul")), _rul_blocks(os.path.join(out, "cust_DATPM.rul"))
    for r in own.values():
        assert ra[r] == rb[r], (r, ra[r], rb[r])          # placement marks keep the customer's rules
    assert 4.0 < ra[bad][4] - rb[bad][4] < 5.5            # the wrong outline rule is still the one corrected
    log = open(os.path.join(out, "NHAT_KY.md"), encoding="utf-8").read()
    assert "đọc lại khớp từng điểm mọi size" in log
    svg = open(os.path.join(out, "hinh", "chong_size_FRONT.svg"), encoding="utf-8").read()
    assert svg.count('stroke-width="0.35"') >= 4 * 3     # internal lines and drills of every size drawn


def test_regrade_writes_rules_only_where_needed_and_reads_back_exactly():
    d = os.path.join(TMP, "inner2")
    dxf, bad, own = _customer_inner(d)
    out = os.path.join(d, "out")
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out, "--regrade"]
    datpm.main(["grade", dxf] + args + ["--keep-names"])
    w = dxfio.read_pattern(os.path.join(out, "cust_DATPM.dxf"))
    f = w.get("FRONT", "M")
    keys = [k for k, _ in f.xpoints()]
    assert all(k in f.xgrade for k in keys if k[0] == "d")             # every drill hole graded
    for L, line in enumerate(f.internal):                               # every internal line end graded
        assert "i:%d:0" % L in f.xgrade and "i:%d:%d" % (L, len(line) - 1) in f.xgrade
    sew = [k for k in keys if k[0] == "s"]
    assert len([k for k in sew if k in f.xgrade]) < len(sew)            # NOT a rule on every sew point
    assert len(f.grade) < len(f.boundary)                                # NOT a rule on every outline point
    assert f.xgrade["i:0:1"] == f.xgrade["i:1:0"]           # one place, one rule number
    want = read_working_for(out)
    log = open(os.path.join(out, "NHAT_KY.md"), encoding="utf-8").read()
    assert "đọc lại khớp từng điểm mọi size" in log, log
    assert want.sizes == ["S", "M", "L", "XL"]


def read_working_for(out):
    return dxfio.read_graded(os.path.join(out, "cust_DATPM.dxf"))


def test_a_file_that_does_not_rebuild_the_sizes_is_caught():
    d = os.path.join(TMP, "inner3")
    dxf, bad, own = _customer_inner(d)
    g = dxfio.read_graded(dxf)
    path = os.path.join(d, "w.dxf")
    rul, fails = dxfio.write_graded(g, path, unit="mm", base="M")
    worst, probs = grade.verify_roundtrip(g, dxfio.read_graded(path))
    assert not probs and worst <= dxfio.RULE_TOL_MM + 0.01, probs
    # a rule value changed by hand in the RUL: the check finds the point and the size
    lines = open(rul).read().splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith("RULE: DELTA 1")) + 1
    lines[i] = lines[i].replace(lines[i].split()[0], "9.0,9.0", 1)
    open(rul, "w").write("\n".join(lines) + "\n")
    worst, probs = grade.verify_roundtrip(g, dxfio.read_graded(path))
    assert probs and worst > 5


def test_grading_is_never_thrown_away():
    g = dxfio.read_graded(os.path.join(EX, "tee_graded.dxf"))
    assert grade.grading_lost(g, g.sizes) is None
    one = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    assert "would be lost" in grade.grading_lost(one, g.sizes)
    flat = dxfio.read_graded(os.path.join(EX, "tee_graded.dxf"))
    base = flat.sample_size or "M"
    for p in flat.pieces:
        p.boundary = list(flat.get(p.name, base).boundary)
    assert "same as the base" in grade.grading_lost(flat, flat.sizes)
    # the command refuses to write it: nothing is written, exit code 2
    d = os.path.join(TMP, "lost")
    os.makedirs(d, exist_ok=True)
    w = datpm.Work(type("A", (), {"file": os.path.join(EX, "tee_graded.dxf"), "out": d, "new": True})())
    try:
        w.save_pattern(flat, "test", "x")
        assert False, "a pattern with its grading removed was written"
    except datpm.GradingLost:
        pass
    assert not os.path.exists(os.path.join(d, "tee_graded_DATPM.dxf"))


def test_an_old_skill_format_working_pattern_is_rebuilt_from_the_customer_files():
    d = os.path.join(TMP, "heal")
    dxf, bad = _customer(d, err=0.0, chinese=True)
    pm = load("pom_map.json")
    pm["aliases"] = {"FRONT": "前片", "BACK": "后片", "SLEEVE": "袖子"}
    mp = os.path.join(d, "map.json")
    json.dump(pm, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    out = os.path.join(d, "out")
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", mp, "--out", out]
    datpm.main(["grade", dxf] + args + ["--regrade"])       # skill's own format (like an older version)
    st = json.load(open(os.path.join(out, "datpm_state.json"), encoding="utf-8"))
    assert st["write_mode"] == "astm"
    # even then the table is written the customer's way: same header, unit, number format
    a = open(os.path.join(d, "cust.rul"), encoding="latin-1").read().splitlines()
    b = open(os.path.join(out, "cust_DATPM.rul"), encoding="latin-1").read().splitlines()
    assert a[:7] == b[:7]
    datpm.main(["rename", dxf, "--out", out])
    datpm.main(["grade", dxf] + args)                        # goes back to the customer's files
    st = json.load(open(os.path.join(out, "datpm_state.json"), encoding="utf-8"))
    assert st["write_mode"] == "customer"
    log = open(os.path.join(out, "NHAT_KY.md"), encoding="utf-8").read().splitlines()[-1]
    assert "định dạng file của khách" in log and "đọc lại khớp" in log, log
    g = dxfio.read_graded(os.path.join(out, "cust_DATPM.dxf"))
    assert g.piece_names() == ["THAN TRUOC", "THAN SAU", "TAY"] and g.sizes == ["S", "M", "L", "XL"]
    rep = open(os.path.join(out, "BAO_CAO_KIEM_TRA.md"), encoding="utf-8").read()
    assert "Đối chiếu sau khi import vào CAD" in rep


def test_without_a_customer_rul_the_skill_writes_inches():
    d = os.path.join(TMP, "inch")
    os.makedirs(d, exist_ok=True)
    src = os.path.join(d, "tee.dxf")
    shutil.copy(os.path.join(EX, "tee_base_M.dxf"), src)
    out = os.path.join(d, "out")
    rc = datpm.main(["grade", src, "--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out])
    assert rc == 0
    rul = open(os.path.join(out, "tee_DATPM.rul"), encoding="latin-1").read()
    assert "UNITS: ENGLISH" in rul
    g = dxfio.read_graded(os.path.join(out, "tee_DATPM.dxf"))
    assert g.source_unit == "in" and g.sizes == ["S", "M", "L", "XL"]


def test_a_size_that_turns_instead_of_growing_is_a_fail():
    g = dxfio.read_graded(os.path.join(EX, "tee_graded.dxf"))
    pm = measure.load_map(os.path.join(EX, "pom_map.json"))
    ok = specgrade.shape_check(g, "M", pm, {})
    assert not [r for r in ok if "nest parallel" in r["msg"]], ok
    p = g.get("FRONT", "XL")
    c = p.boundary[0]
    p.boundary = [geom.add(c, geom.rotate(geom.sub(q, c), 0.12)) for q in p.boundary]     # about 7 degrees
    bad = specgrade.shape_check(g, "M", pm, {})
    assert [r for r in bad if r["level"] == "FAIL" and r["size"] == "XL" and "nest parallel" in r["msg"]], bad


def test_a_corner_that_changes_angle_a_lot_is_reported_not_a_crash():
    g = dxfio.read_graded(os.path.join(EX, "tee_graded.dxf"))
    pm = measure.load_map(os.path.join(EX, "pom_map.json"))
    p, b = g.get("FRONT", "XL"), g.get("FRONT", "M")
    cust = list(p.boundary)                 # the customer's XL before the bad change
    k = sorted(b.turn)[1]
    p.boundary[k] = geom.add(p.boundary[k], (40.0, 60.0))
    for info in ({}, {"refs": {"FRONT": lambda s: cust}}):
        rows = specgrade.shape_check(g, "M", pm, info)
        assert [r for r in rows if r["level"] == "FAIL" and "changes angle" in r["msg"]], rows


def test_no_message_glues_a_string_onto_a_format():
    """'a %s' + b % x formats b, not 'a %s': the grade stopped on such a line (2.0.0 to 2.3.0)."""
    import ast
    bad = []
    for f in sorted(os.listdir(os.path.join(SKILL, "scripts"))):
        if f.endswith(".py"):
            t = ast.parse(open(os.path.join(SKILL, "scripts", f), encoding="utf-8").read())
            for n in ast.walk(t):
                if (isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and isinstance(n.right, ast.BinOp)
                        and isinstance(n.right.op, ast.Mod) and isinstance(n.left, ast.Constant)
                        and isinstance(n.left.value, str) and "%" in n.left.value):
                    bad.append("%s:%d" % (f, n.lineno))
    assert not bad, bad


def test_file_structure_is_kept_duplicate_names_line_point_types_notes():
    """What the CAD shows must be what the file had: two blocks with one name (a lining named like
    its shell) are both kept, the turn/curve points of internal and sew lines are written back (else
    the CAD rounds a pleat zigzag into loops), free notes stay, and no notch lines are added."""
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    a, b = ps.pieces[0], ps.pieces[1]
    b.name = a.name
    bb = geom.bbox(a.boundary)
    zig = [(bb[0] + 20, bb[1] + 20), (bb[0] + 40, bb[1] + 60), (bb[0] + 60, bb[1] + 20), (bb[0] + 80, bb[1] + 60)]
    a.internal = [zig]
    a.xturn = {"i:0:0", "i:0:1", "i:0:2", "i:0:3"}
    a.labels = [[(bb[0] + 30, bb[1] + 80), "topstitch 2in", 4.0, 0.0, "1"]]
    path = os.path.join(TMP, "structure.dxf")
    dxfio.write_pattern(ps, path)
    raw = open(path, "rb").read().decode("latin-1")
    q = dxfio.read_pattern(path)
    assert len(q.pieces) == len(ps.pieces), q.piece_names()
    assert a.name + "#2" in q.piece_names(), q.piece_names()
    qa = q.get(a.name, a.size)
    assert qa.xturn and {"i:0:0", "i:0:1", "i:0:2", "i:0:3"} <= qa.xturn, qa.xturn
    assert any(l[1] == "topstitch 2in" for l in qa.labels), qa.labels
    assert "\nLINE\n  8\n4\n" not in raw.replace("\r\n", "\n")


# ---------------------------------------------------------------- repair before grading, output labels
def _hooked_back():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    f = ps.get("BACK", "M")
    n0 = len(f.boundary)
    k = 6
    a, c = f.boundary[k], f.boundary[k + 1]
    L = geom.dist(a, c)
    u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
    hook = [(a[0] + u[0] * 10.2, a[1] + u[1] * 10.2), (a[0] + u[0] * 10.0 + 0.01, a[1] + u[1] * 10.0)]
    dup = (a[0] + 0.01, a[1])
    f.boundary = f.boundary[:k + 1] + [dup] + hook + f.boundary[k + 1:]
    f.turn = {t + 3 if t > k else t for t in f.turn}
    return ps, f, n0


def test_repair_removes_hooks_and_doubled_points_keeps_corners():
    import repair
    ps, f, n0 = _hooked_back()
    q, idx, fixes, fails = repair.repair_piece(f)
    assert len(q.boundary) == n0 + 1, (len(q.boundary), n0)      # the doubled point and the hook tip go
    assert not geom.self_intersections(q.boundary)
    assert len(q.turn) == len(f.turn), (q.turn, f.turn)
    assert any("móc" in x for x in fixes) and any("trùng" in x for x in fixes), fixes
    assert not [x for x in fails if "gai" in x], fails
    # a real spike (two long legs) is never cut: the pattern maker fixes it
    g = ps.get("FRONT", "M")
    a = g.boundary[6]
    g.boundary = g.boundary[:7] + [(a[0] + 40, a[1] + 1), (a[0] + 0.5, a[1])] + g.boundary[7:]
    q2, _, fx2, fl2 = repair.repair_piece(g)
    assert len(q2.boundary) == len(g.boundary) and fl2, (fx2, fl2)


def test_repair_moves_lone_sew_line_notches_keeps_paired_ones():
    import repair
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    p = next(x for x in ps.pieces if x.sew)
    sew = p.sew[0]
    m1, m2 = sew[len(sew) // 4], sew[len(sew) // 2]
    foot = geom.project(p.boundary, m2)[1]
    p.notches = [dict(p.notches[0], pt=m1) if p.notches else {"pt": m1, "type": "slit"},
                 {"pt": m2, "type": "slit"}, {"pt": foot, "type": "slit"}]
    q, _, fixes, fails = repair.repair_piece(p)
    offs = sorted(round(geom.project(q.boundary, n["pt"])[2], 1) for n in q.notches)
    assert offs[0] == 0 and offs[1] == 0, offs                    # the lone one is on the cut line now
    assert offs[2] > 1, offs                                      # the paired marker stays on the sew line
    assert any("dời 1 dấu bấm" in x for x in fixes), fixes


def test_grade_repairs_the_base_and_writes_the_labels_asked():
    ps, f, n0 = _hooked_back()
    job = os.path.join(TMP, "labels")
    os.makedirs(job)
    src = os.path.join(job, "hook.dxf")
    dxfio.write_pattern(ps, src)
    out = os.path.join(job, "out")
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out]
    assert datpm.main(["grade", src] + args + ["--size-names", "S=SS", "--piece-names", "FRONT=BACK,BACK=FRONT"]) in (0, 1)
    rep = open(os.path.join(out, "BAO_CAO_KIEM_TRA.md"), encoding="utf-8").read()
    assert "Sửa rập gốc trước khi nhảy size" in rep and "CHƯA NHẢY SIZE" not in rep
    dx = [x for x in os.listdir(out) if x.endswith(".dxf")][0]
    raw = dxfio.read_graded(os.path.join(out, dx))
    assert "SS" in raw.sizes and "S" not in raw.sizes, raw.sizes
    # names swapped in the file: the written FRONT is the customer's BACK (fewer points after repair)
    assert len(raw.get("FRONT", "M").boundary) == n0 + 1, len(raw.get("FRONT", "M").boundary)
    assert not any(geom.self_intersections(p.boundary) for p in raw.pieces)
    # inside the skill the customer's names and sizes are kept: check reads the file back with them
    assert datpm.main(["check", src] + args) in (0, 1)
    rep = open(os.path.join(out, "BAO_CAO_KIEM_TRA.md"), encoding="utf-8").read()
    assert "Không đo được" not in rep.split("## 3")[0] if "## 3" in rep else True
    # rename afterwards: labels change, the grading stays
    assert datpm.main(["rename", src, "--out", out, "--size-names", "S=XS1"]) == 0
    raw = dxfio.read_graded(os.path.join(out, dx))
    assert "XS1" in raw.sizes and len(raw.sizes) == 4, raw.sizes


# ---------------------------------------------------------------- 4.0: book, translation, names, seams
def test_translation_keeps_codes_and_fills_only_known_words():
    import translate as T
    assert not T.needs_translation("WBH01") and not T.needs_translation("20 1/2") and not T.needs_translation("XL")
    assert not T.needs_translation("Chi\u1ec1u cao l\u01b0ng thun")            # already Vietnamese
    assert T.needs_translation("Waist Band Height") and T.needs_translation("\u80f8\u56f4")
    assert T.guess("Pleat Depth") == "\u0110\u1ed9 s\u00e2u ly"
    assert T.guess("Inseam - Not Graded INL02").endswith("INL02")              # the code inside stays
    assert T.guess("Waist width at Center WB - Relaxed blah") == ""            # an unknown word: Claude translates
    rows = [["POM", "Description", "S", "M"], ["A", "Pleat Depth", 1, 1], ["B", "Strange words here", 2, 2]]
    path = os.path.join(TMP, "ban_dich.json")
    tm, missing, guessed = T.prepare(rows, path)
    assert missing == ["Strange words here"] and "Pleat Depth" in guessed
    tm = json.load(open(path, encoding="utf-8"))
    tm["Strange words here"] = "Ch\u1eef l\u1ea1"
    json.dump(tm, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    assert T.prepare(rows, path)[1] == []                                       # a translation is kept


def test_spec_rows_with_the_same_code_are_kept_apart():
    sp = os.path.join(TMP, "dup.csv")
    open(sp, "w", encoding="utf-8").write("Code,Description,S,M\nL1,CF length,10,11\nL1,CB length,12,13\n")
    d = specmod.load(sp, unit="cm")
    assert [p["code"] for p in d["poms"]] == ["L1", "L1#2"] and d["poms"][1]["values"]["M"] == 13


def test_grade_names_pieces_in_vietnamese_and_writes_the_book():
    job = os.path.join(TMP, "book")
    os.makedirs(job)
    src = os.path.join(job, "tee.dxf")
    shutil.copy(os.path.join(EX, "tee_base_M.dxf"), src)
    out = os.path.join(job, "out")
    args = ["--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", out]
    assert datpm.main(["grade", src] + args) == 0
    g = dxfio.read_graded(os.path.join(out, "tee_DATPM.dxf"))
    assert g.piece_names() == ["THAN TRUOC", "THAN SAU", "TAY"], g.piece_names()
    xl = os.path.join(out, "BANG_DO_tee.xlsx")
    assert os.path.exists(xl) and os.path.exists(os.path.join(out, "ban_dich.json"))
    try:
        import openpyxl
    except ImportError:
        return
    wb = openpyxl.load_workbook(xl)
    assert wb.sheetnames[:2] == ["THONG SO", "KHOP DUONG MAY"] and "DO DUONG MAY" in wb.sheetnames
    cells = [str(c.value) for row in wb["THONG SO"].iter_rows() for c in row if c.value is not None]
    assert any(x.startswith("1. B\u1ea2NG TH\u00d4NG S\u1ed0") for x in cells)
    assert any(x.startswith("2. B\u1ea2NG \u0110O R\u1eacP") for x in cells) and any(x.startswith("3. B\u01af\u1edaC NH\u1ea2Y") for x in cells)
    seams = [str(c.value) for row in wb["KHOP DUONG MAY"].iter_rows() for c in row if c.value is not None]
    assert any("tay l\u1edbn h\u01a1n n\u00e1ch" in x for x in seams), seams[:40]   # sleeve cap against the armholes
    # check measures the same as grade (the renumbered map is kept with the working pattern)
    assert datpm.main(["check", src] + args) == 0


def test_sewing_edges_found_again_in_every_size():
    import seamauto
    ps = dxfio.read_graded(os.path.join(EX, "tee_graded.dxf")) if os.path.exists(os.path.join(EX, "tee_graded.dxf")) else None
    if ps is None:
        return
    m = seamauto.measure_all(ps, ps.sizes[len(ps.sizes) // 2])
    for nm, d in m.items():
        assert len(d["base"]) >= 3, nm
        for s, v in d["sizes"].items():
            assert len(v) == len(d["base"]) and all(x and x > 0 for x in v), (nm, s, v)
    pairs = seamauto.guess_pairs(m, {"SLEEVE": "TAY"})
    assert any(p["kind"] == "tay \u2013 n\u00e1ch" for p in pairs)


if __name__ == "__main__":
    import io
    import contextlib
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for name, fn in tests:
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                fn()
            print("PASS", name)
        except Exception as e:  # noqa: BLE001
            failed += 1
            import traceback
            print("FAIL", name, "->", repr(e))
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print("\n%d/%d tests passed" % (len(tests) - failed, len(tests)))
    sys.exit(1 if failed else 0)
