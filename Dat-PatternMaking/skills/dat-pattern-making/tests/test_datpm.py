"""Tests for Dat-PatternMaking. Run: python tests/test_datpm.py   (or: python scripts/datpm.py selftest)
Standard library only; pytest also collects the test_* functions.
"""
import copy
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
import repair  # noqa: E402
import solve  # noqa: E402
import spec as specmod  # noqa: E402
from model import PatternSet  # noqa: E402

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


def test_grade_from_rules():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    pm = load("pom_map.json")
    out, rep = grade.apply(ps, load("grade_rules.json"), pm, sp)
    assert out.sizes == ["S", "M", "L", "XL"]
    assert not rep["warnings"], rep["warnings"]
    res = measure.run(out, pm, sp)
    bad = [(r["code"], r["size"], round(r.get("diff_mm") or 0, 2)) for r in res["rows"] if r["status"] not in ("OK",)]
    assert not bad, bad
    # turn points land exactly where the size-by-size draft puts them
    ref = make_example.build()
    for nm in ("FRONT", "BACK", "SLEEVE"):
        for s in ("S", "L", "XL"):
            g, r = out.get(nm, s), ref.get(nm, s)
            for k in r.turn:
                d = geom.dist(g.sew[0][k], r.sew[0][k])
                assert d < 0.05, (nm, s, k, d)


def test_rul_roundtrip():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    out, rep = grade.apply(ps, load("grade_rules.json"), load("pom_map.json"), sp)
    d = os.path.join(TMP, "rul")
    os.makedirs(d, exist_ok=True)
    base = PatternSet()
    base.pieces = [p for p in out.pieces if p.size == "M"]
    base.sizes = ["M"]
    base.sample_size = "M"
    dxfio.write_pattern(base, os.path.join(d, "b.dxf"), with_grade=True)
    dxfio.write_rul(os.path.join(d, "b.rul"), out.sizes, "M", rep["rules_mm"])
    ps2 = dxfio.read_pattern(os.path.join(d, "b.dxf"))
    info = dxfio.read_rul(os.path.join(d, "b.rul"))
    assert info["sizes"] == ["S", "M", "L", "XL"] and info["sample"] == "M"
    ex = grade.expand_rul(ps2, info["rules_mm"], info["sizes"], "M")
    for p in out.pieces:
        q = ex.get(p.name, p.size)
        assert max(geom.dist(a, b) for a, b in zip(p.boundary, q.boundary)) < 0.02, (p.name, p.size)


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


def test_cli():
    d = os.path.join(TMP, "cli")
    code = datpm.main(["check", os.path.join(EX, "tee_graded.dxf"), "--spec", os.path.join(EX, "spec.csv"),
                       "--map", os.path.join(EX, "pom_map.json"), "--out", d, "--nest"])
    assert code == 0
    for f in ("report.md", "report.xlsx", "measurements.csv", "nest_FRONT.svg"):
        assert os.path.exists(os.path.join(d, f)), f
    code = datpm.main(["grade", os.path.join(EX, "tee_base_M.dxf"), "--rules", os.path.join(EX, "grade_rules.json"),
                       "--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json"), "--out", os.path.join(TMP, "g")])
    assert code == 0
    for f in ("graded.dxf", "graded.rul", "report.xlsx"):
        assert os.path.exists(os.path.join(TMP, "g", f)), f
    assert not any("tach_size" in f for f in os.listdir(os.path.join(TMP, "g")))   # sizes never split unless asked
    assert datpm.main(["inspect", os.path.join(TMP, "g", "graded.dxf"), "--out", os.path.join(TMP, "i")]) == 0
    assert datpm.main(["rules", os.path.join(EX, "tee_graded.dxf"), "--out", os.path.join(TMP, "r")]) == 0
    assert datpm.main(["expand", os.path.join(TMP, "g", "graded.dxf"), "--rul", os.path.join(TMP, "g", "graded.rul"),
                       "--out", os.path.join(TMP, "e")]) == 0


def test_adjust_fixes_error():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    pm = load("pom_map.json")
    k = pm["points"]["FRONT"]["UA"]["vertex"]
    f = ps.get("FRONT", "L")
    f.boundary[k] = (f.boundary[k][0] + 6, f.boundary[k][1])
    f.sew[0][k] = (f.sew[0][k][0] + 6, f.sew[0][k][1])
    res = measure.run(ps, pm, sp)
    assert [r for r in res["rows"] if r["code"] == "A" and r["size"] == "L"][0]["status"] != "OK"
    out, log = grade.adjust(ps, {"unit": "cm", "moves": [{"piece": "FRONT", "sizes": ["L"], "point": "UA", "dx": -0.6}]}, pm)
    res = measure.run(out, pm, sp)
    a = [r for r in res["rows"] if r["code"] == "A" and r["size"] == "L"][0]
    assert a["status"] == "OK", a
    # other sizes untouched
    assert out.get("FRONT", "M").boundary == ps.get("FRONT", "M").boundary


def _bad_base():
    """Base size M with heavy faults: wrong chest, length, shoulder, side seam, sleeve cap, plus a
    spike and a doubled point (the vertex numbers of FRONT shift by 2, as in a real customer file)."""
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    f, b, sl = ps.get("FRONT", "M"), ps.get("BACK", "M"), ps.get("SLEEVE", "M")
    grade.move_vertices(f, "grain", {2: (8.0, 3.0), 13: (0, -5.0)})
    grade.move_vertices(b, "grain", {1: (0, -6.0), 12: (4.0, 2.0)})
    grade.move_vertices(sl, "grain", {12: (0, 7.0)})
    bd = f.boundary
    f.boundary = bd[:6] + [(bd[5][0] + 2.0, bd[5][1] + 3.0), bd[5]] + bd[6:]
    f.turn = {k if k < 6 else k + 2 for k in f.turn}
    path = os.path.join(TMP, "bad_base_M.dxf")
    dxfio.write_pattern(ps, path)
    pm = load("pom_map.json")
    for nm in ("SP", "SNP", "CF_NECK"):
        pm["points"]["FRONT"][nm]["vertex"] += 2
    mp = os.path.join(TMP, "bad_map.json")
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump(pm, fh)
    return path, mp


def test_repair_spike_and_remap():
    path, mp = _bad_base()
    ps = dxfio.read_pattern(path)
    assert len(ps.get("FRONT", "M").boundary) == 26
    fixed, maps, rows = repair.repair_set(ps)
    assert len(fixed.get("FRONT", "M").boundary) == 24
    assert any(r["level"] == "FIXED" for r in rows)
    assert not any(r["level"] == "FAIL" for r in rows), rows
    pm, notes = repair.remap_map(measure.load_map(mp), maps, ps, "M")
    assert pm["points"]["FRONT"]["SNP"]["vertex"] == load("pom_map.json")["points"]["FRONT"]["SNP"]["vertex"]


def graded_pieces(d):
    from model import PatternSet
    return PatternSet.load(os.path.join(d, "graded_pieces.json"))


def test_grade_bad_base_is_fitted_to_spec():
    path, mp = _bad_base()
    out = os.path.join(TMP, "gbad")
    args = ["grade", path, "--rules", os.path.join(EX, "grade_rules.json"), "--spec", os.path.join(EX, "spec.csv"),
            "--map", mp, "--out"]
    # default = increments only, nothing corrected: the faults of the base go to every size
    assert datpm.main(args + [out + "0"]) == 1
    g0 = dxfio.read_graded(os.path.join(out + "0", "graded.dxf"))
    b0 = dxfio.read_pattern(path)
    assert max(geom.dist(x, y) for x, y in zip(g0.get("BACK", "M").boundary, b0.get("BACK", "M").boundary)) < 0.01
    # --fit without --fix-base: graded sizes fitted, the base size is NOT changed (still NOT READY)
    assert datpm.main(args + [out + "1", "--fit"]) == 1
    g1 = dxfio.read_graded(os.path.join(out + "1", "graded.dxf"))
    assert max(geom.dist(x, y) for x, y in zip(g1.get("BACK", "M").boundary, b0.get("BACK", "M").boundary)) < 0.01
    # the user asked for everything: clean + grade + fit, base included
    assert datpm.main(args + [out, "--repair", "--fit", "--fix-base"]) == 0
    g = graded_pieces(out)
    pm = measure.load_map(os.path.join(EX, "pom_map.json"))
    res = measure.run(g, pm, specmod.load(os.path.join(EX, "spec.csv")))
    assert all(r["status"] == "OK" for r in res["rows"]), [r for r in res["rows"] if r["status"] != "OK"]
    assert all(r["status"] == "OK" for r in res["seams"])
    assert max(abs(r["diff_mm"]) for r in res["rows"]) < 0.6
    # base + RUL written after the fit rebuild the same sizes
    b = dxfio.read_pattern(os.path.join(out, "graded.dxf"))
    assert b.sizes == ["M"]                                   # one piece per pattern, sizes nested via the RUL
    info = dxfio.read_rul(os.path.join(out, "graded.rul"))
    e = grade.expand_rul(b, info["rules_mm"], info["sizes"], info["sample"])
    for p in e.pieces:
        q = g.get(p.name, p.size)
        assert max(geom.dist(x, y) for x, y in zip(p.boundary, q.boundary)) < 0.05


def test_fix_finds_the_faulty_piece():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    grade.move_vertices(ps.get("FRONT", "L"), "grain", {2: (6.0, 0)})
    grade.move_vertices(ps.get("SLEEVE", "L"), "grain", {12: (0, 5.0)})
    grade.move_vertices(ps.get("BACK", "S"), "grain", {1: (0, -7.0)})
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    pm = load("pom_map.json")
    out, infos = solve.fit(ps, pm, sp, ps.sizes, None, {"goal": 0.25})
    res = measure.run(out, pm, sp)
    assert all(r["status"] == "OK" for r in res["rows"]) and all(r["status"] == "OK" for r in res["seams"])
    mv = {(i["size"], m["piece"], m["point"], m["axis"]): m["mm"] for i in infos for m in i["moves"]}
    assert abs(mv[("L", "FRONT", "UA", "x")] + 6.0) < 1.0      # the front carries the chest error
    assert abs(mv.get(("L", "BACK", "UA", "x"), 0.0)) < 1.0     # the back, which was right, stays
    assert abs(mv[("L", "SLEEVE", "CAP_TOP", "y")] + 5.0) < 1.0
    assert abs(mv[("S", "BACK", "SIDE_HEM", "y")] - 7.0) < 1.0
    # sizes already right are not touched
    assert out.get("FRONT", "M").boundary == ps.get("FRONT", "M").boundary
    assert out.get("FRONT", "XL").boundary == ps.get("FRONT", "XL").boundary


def test_fit_reports_what_it_cannot_reach():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    grade.move_vertices(ps.get("FRONT", "L"), "grain", {2: (6.0, 0)})
    sp = specmod.load(os.path.join(EX, "spec.csv"))
    pm = load("pom_map.json")
    pm["fit"] = {"move": {"SLEEVE": {"CAP_TOP": "y"}}}   # nothing that changes the chest may move
    out, infos = solve.fit(ps, pm, sp, ["L"], None)
    assert infos[0]["status"] == "PARTIAL" and any("A" in t for t in infos[0]["unreachable"])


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
    assert V("\u524d\u7247") == "THANTRUOC"                     # 前片
    assert V("\u540e\u7247") == "THANSAU"                       # 后片
    assert V("\u8896\u5b50") == "TAY"                           # 袖子
    assert V("\u5de6\u524d\u7247") == "THANTRUOCTRAI"          # 左前片
    assert V("\u9886\u5ea7") == "CHANCO"                        # 领座
    assert V("\u00c7\u00b0\u00c6\u00ac") == "THANTRUOC"       # 'Ç°Æ¬' = 前片 read with the wrong code page
    assert V("Th\u00e2n Tr\u01b0\u1edbc") == "THANTRUOC"       # 'Thân Trước'
    assert V("\u0110\u00e1p t\u00fai") == "DAPTUI"             # 'Đáp túi' is not garbled text
    assert V("FRONT") == "FRONT"
    assert names.vietnamese_name("\u5947\u602a")[1]             # unknown word: a note asks for a --name-map
    assert V("\u5947\u602a") == "" and names.translate("\u5947\u602a", {"\u5947\u602a": "Chi ti\u1ebft ph\u1ee5"})[0] == "CHITIETPHU"
    # through the command line: Chinese names in a GBK file (header wrongly says ANSI_1252)
    ps = dxfio.read_pattern(os.path.join(EX, "tee_base_M.dxf"))
    for p, n in zip(ps.pieces, ["\u524d\u7247", "\u540e\u7247", "\u8896\u5b50"]):
        p.name = n
    ps.encoding = "gbk"
    path = os.path.join(TMP, "cn.dxf")
    dxfio.write_pattern(ps, path)
    raw = open(path, "rb").read().replace(b"ANSI_936", b"ANSI_1252")
    with open(path, "wb") as fh:
        fh.write(raw)
    class A:
        pass
    a = A()
    q = datpm.load_pattern(path, a)
    assert q.piece_names() == ["THANTRUOC", "THANSAU", "TAY"]
    # a POM map written with the Chinese names still finds the pieces
    pm = load("pom_map.json")
    pm["points"]["\u524d\u7247"] = pm["points"].pop("FRONT")
    R = measure.Resolver(q, pm)
    assert R.piece_name("\u524d\u7247") == "THANTRUOC"
    out = os.path.join(TMP, "cn_out.dxf")
    dxfio.write_pattern(q, out)
    assert dxfio.read_pattern(out).piece_names() == ["THANTRUOC", "THANSAU", "TAY"]
    a.keep_names = True
    assert datpm.load_pattern(path, a).piece_names() == ["\u524d\u7247", "\u540e\u7247", "\u8896\u5b50"]


def test_review_and_fix_need_consent():
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    grade.move_vertices(ps.get("FRONT", "L"), "grain", {2: (6.0, 0)})
    grade.move_vertices(ps.get("FRONT", "M"), "grain", {2: (5.0, 0)})
    path = os.path.join(TMP, "rv.dxf")
    dxfio.write_pattern(ps, path)
    before = open(path, "rb").read()
    common = ["--spec", os.path.join(EX, "spec.csv"), "--map", os.path.join(EX, "pom_map.json")]
    out = os.path.join(TMP, "rv")
    assert datpm.main(["review", path] + common + ["--out", out]) == 1
    md = open(os.path.join(out, "BAO_CAO_KIEM_TRA.md"), encoding="utf-8").read()
    assert "CHƯA ĐẠT" in md and "Bạn có muốn sửa không" in md and "SIZE GỐC" in md and "--fix-base" in md
    assert os.path.exists(os.path.join(out, "BAO_CAO_KIEM_TRA.xlsx")) and os.path.exists(os.path.join(out, "points"))
    assert not any(f.endswith(".dxf") for f in os.listdir(out))          # review writes no pattern
    # fix without --confirm: proposal only
    fx = os.path.join(TMP, "fx")
    datpm.main(["fix", path] + common + ["--out", fx])
    assert not os.path.exists(os.path.join(fx, "fixed.dxf"))
    # fix --confirm: L corrected, base M untouched
    assert datpm.main(["fix", path] + common + ["--out", fx, "--confirm"]) == 1     # base M still off
    f = dxfio.read_graded(os.path.join(fx, "fixed.dxf"))
    assert len(f.sizes) == 4 and dxfio.read_pattern(os.path.join(fx, "fixed.dxf")).sizes == ["M"]
    assert max(geom.dist(x, y) for x, y in zip(f.get("FRONT", "M").boundary, ps.get("FRONT", "M").boundary)) < 0.01
    res = measure.run(f, load("pom_map.json"), specmod.load(os.path.join(EX, "spec.csv")))
    assert [r for r in res["rows"] if r["code"] == "A" and r["size"] == "L"][0]["status"] == "OK"
    # with --fix-base the base is corrected too
    assert datpm.main(["fix", path] + common + ["--out", fx + "b", "--confirm", "--fix-base"]) == 0
    assert open(path, "rb").read() == before                                     # source file never changed



def test_output_keeps_sizes_nested():
    """A written pattern is base size + rules (one piece per pattern in the CAD), rebuilt point for point;
    sizes are split into separate pieces only on request."""
    ps = dxfio.read_pattern(os.path.join(EX, "tee_graded.dxf"))
    d = os.path.join(TMP, "nested")
    assert datpm.main(["repair", os.path.join(EX, "tee_graded.dxf"), "--out", d]) == 0
    assert sorted(f for f in os.listdir(d) if f.endswith((".dxf", ".rul"))) == ["repaired.dxf", "repaired.rul"]
    raw = dxfio.read_pattern(os.path.join(d, "repaired.dxf"))
    assert raw.sizes == [ps.sample_size or "M"] and len(raw.pieces) == len(ps.piece_names())
    back = dxfio.read_graded(os.path.join(d, "repaired.dxf"))
    assert back.sizes == ps.sizes
    for p in ps.pieces:
        q = back.get(p.name, p.size)
        assert max(geom.dist(x, y) for x, y in zip(p.boundary, q.boundary)) < 0.05, (p.name, p.size)
        assert len(q.notches) == len(p.notches)
        assert all(geom.dist(n["pt"], m["pt"]) < 0.05 for n, m in zip(p.notches, q.notches))
    # check reads base + .rul next to it as the full size set
    assert datpm.main(["check", os.path.join(d, "repaired.dxf"), "--spec", os.path.join(EX, "spec.csv"),
                       "--map", os.path.join(EX, "pom_map.json"), "--out", d + "c"]) == 0
    # split only on request
    assert datpm.main(["repair", os.path.join(EX, "tee_graded.dxf"), "--out", d + "s", "--split-sizes"]) == 0
    assert os.path.exists(os.path.join(d + "s", "repaired_tach_size.dxf"))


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
