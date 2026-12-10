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
    for f in ("graded_nest.dxf", "base_with_rules.dxf", "base_with_rules.rul", "report.xlsx"):
        assert os.path.exists(os.path.join(TMP, "g", f)), f
    assert datpm.main(["inspect", os.path.join(TMP, "g", "graded_nest.dxf"), "--out", os.path.join(TMP, "i")]) == 0
    assert datpm.main(["rules", os.path.join(EX, "tee_graded.dxf"), "--out", os.path.join(TMP, "r")]) == 0
    assert datpm.main(["expand", os.path.join(TMP, "g", "base_with_rules.dxf"), "--rul", os.path.join(TMP, "g", "base_with_rules.rul"),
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
