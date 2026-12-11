# Dat-PatternMaking

**🇻🇳 Tiếng Việt** | [🇬🇧 English](README.en.md)

👤 **Tác giả:** [Quang Đạt](https://quangdat-pattern.netlify.app/)

Skill cho AI agent (Claude Code và các agent đọc được skill) để **kiểm tra rập sản xuất theo bảng thông số khách hàng** và **nhảy size theo thông số**, rồi xuất rập cho sản xuất.

Bạn đưa cho agent file rập DXF của khách và bảng thông số (Excel/CSV). Agent sẽ:
- đo **từng điểm đo (POM) ở mọi size**;
- so với thông số, có tính **dung sai** và **co rút vải**;
- **đi đường may** (cử động, bấm);
- chỉ ra **chỗ sai, size nào, lệch bao nhiêu, sửa điểm nào**;
- **nhảy size** từ size gốc theo đúng bước nhảy của bảng thông số;
- xuất **DXF AAMA/ASTM + RUL** và **báo cáo Excel** cho sản xuất.

Mọi con số do engine Python tính, agent không bao giờ đo nhẩm. Engine dùng Python 3.9+ thuần, **không cần cài thêm thư viện nào**.

```bash
python skills/dat-pattern-making/scripts/datpm.py check rap.dxf --spec thongso.xlsx --map pom_map.json --nest --out ketqua
```

```
**Verdict: PASS**
| Check              | OK | WARN | FAIL |
| POM vs spec        | 40 | 0    | 0    |
| Grading increments | 30 | 0    | 0    |
| Seam walking       | 12 | -    | 0    |
```

## Skill làm được gì

| Việc | Lệnh | Đầu ra |
|---|---|---|
| **Bước đầu tiên khi gọi skill**: chạy liền inspect → spec → points → check, **không sửa gì**, đề xuất sửa và hỏi người dùng có muốn sửa không | `review` | `BAO_CAO_KIEM_TRA.md` + `.xlsx` (tiếng Việt), thư mục `points/`, `check/` |
| Xem file rập: mảnh, size, đơn vị, layer, canh sợi, bấm, đường may | `inspect` | bảng tóm tắt, `pieces.json`, SVG chồng size 1:1 |
| Đọc và **soát lỗi** bảng thông số (bước nhảy đổi dấu, nhảy giật, thiếu size, phân số inch) | `spec` | `spec.json`, `spec_check.md` |
| Đánh số điểm rập để đặt tên điểm mốc (HPS, nách, đáy…) | `points` | danh sách điểm + SVG đánh số |
| **Kiểm tra rập theo thông số** ở mọi size: POM, bước nhảy, đi đường may, toàn vẹn mảnh, bộ nhảy | `check` | `report.md`, `report.xlsx` (tô màu), CSV, SVG |
| **Làm sạch rập lỗi**: điểm trùng, gai nhọn, vòng tự cắt nhỏ, bấm lệch/trùng; map tự đánh số lại | `repair` | `repaired.dxf` + `.rul`, `repair_log.csv` |
| **Tự sửa rập về đúng thông số** (chỉ khi người dùng đồng ý): dời điểm của size lỗi cho tới khi mọi POM đúng và mọi đường may khớp; tự tìm mảnh bị lệch. Không có `--confirm` thì chỉ đề xuất; **size gốc khoá**, chỉ sửa khi có `--fix-base` | `fix` | `fixed.dxf` + `.rul` + bảng điểm đã dời + báo cáo |
| **Sửa rập bằng tay**: dời điểm theo size, đường cong và đường may đi theo, tự kiểm tra lại | `adjust` | `adjusted.dxf` + `.rul` + báo cáo |
| **Nhảy size** từ size gốc theo bước nhảy của thông số rồi đo lại; tuỳ chọn `--repair` (làm sạch), `--fit` (hiệu chỉnh các size về đúng thông số), `--fix-base` (sửa cả size gốc) | `grade` | `graded.dxf` + `graded.rul`, báo cáo |
| Dựng đủ size từ size gốc + file RUL của khách | `expand`, `check --rul` | bộ nhảy + báo cáo |
| Rút quy tắc nhảy từ bộ rập đã nhảy, kiểm tra độ đều | `rules` | `grade_rules.csv`, `extracted.rul` |
| Ghi lại DXF/SVG | `export` | DXF AAMA, SVG |
| Tự kiểm tra engine | `selftest` | 23 bài test |

### Đọc được
- **DXF AAMA / ASTM D6673** (Gerber AccuMark, Lectra Modaris, Optitex, Tukatech, Browzwear, CLO3D, Valentina/Seamly2D) và DXF thường (AutoCAD, Illustrator) với layer đặt tên.
- POLYLINE, LWPOLYLINE (cả cung bulge), LINE, ARC, CIRCLE, SPLINE, TEXT, MTEXT, INSERT/BLOCK.
- Chữ `Piece Name / Size / Quantity / Material`, điểm nhảy `# n`, file **.RUL**.
- Đơn vị mm/cm/inch (tự nhận, hoặc chỉ định).
- Tên chi tiết tiếng Trung (GBK, Big5…, kể cả khi bị lỗi font thành `Ç°Æ¬`) và tiếng Việt có dấu được **tự đổi sang tiếng Việt không dấu, viết hoa, viết liền**: 前片 → `THANTRUOC`, 后片 → `THANSAU`, 袖子 → `TAY`, 领座 → `CHANCO`, `Thân Trước` → `THANTRUOC`. Từ điển hơn 150 thuật ngữ may, bổ sung được bằng `--name-map`; giữ tên gốc bằng `--keep-names`.
- Bảng thông số **.xlsx, .csv, .tsv, .json**: phân số inch (`12 1/2`, `12½`), dấu phẩy thập phân, dung sai `±1/2`, `+1/-0.5`, hai cột Tol.

### Kiểm tra
- **POM theo thông số**: mỗi POM là công thức đo trên mảnh (đường cong, thẳng, ngang/dọc theo canh sợi, bề rộng ở một cao độ…), đo trên **đường may**, quy về **thành phẩm**, có **co rút dọc/ngang**. Kết quả OK / WARN (vượt dung sai rập) / FAIL (vượt dung sai khách).
- **Bước nhảy** rập so với bước nhảy thông số giữa từng cặp size.
- **Đi đường may**: sườn, vai, đầu tay/vòng nách với cử động theo size, giàng, cạp, cùng số và vị trí bấm.
- **Mảnh**: tên, size, số lượng, chất liệu, canh sợi, đường viền tự cắt, gai nhọn, đường may ra ngoài đường cắt, đường may từng cạnh, lỗ khoan, đường gập.
- **Bộ nhảy (nest)**: đủ mảnh và đủ bấm ở mọi size, bước nhảy đều, điểm "đi lùi", đường viền giao nhau, diện tích tăng theo size.

### Nhảy size
- Quy tắc viết bằng **mã POM của bảng thông số**, ví dụ `"UA": {"dx": "CHEST/2", "dy": "LENGTH - AD"}`. Bước nhảy không đều (size break) được tính tự động.
- Hệ trục theo canh sợi, điểm gốc tuỳ chọn. Điểm cong nội suy theo tỷ lệ chiều dài; đường may, bấm, canh sợi, lỗ khoan đi theo.
- Xuất **DXF AAMA** đủ size và **size gốc + RUL ASTM** (mọi đỉnh có quy tắc, CAD đọc vào tái tạo chính xác từng size).
- **Rập gốc sai vẫn ra rập đúng, nhưng chỉ khi bạn cho phép**: `grade` mặc định chỉ cộng bước nhảy và báo cáo. Thêm `--repair --fit` thì size gốc được làm sạch và mỗi size được hiệu chỉnh (chỉ dời điểm có quy tắc, theo trục nó nhảy) cho tới khi mọi POM bằng thông số và mọi đường may khớp. Size gốc chỉ bị sửa khi có `--fix-base`.
- Tự kiểm tra lại bộ đã nhảy; điểm góc không có quy tắc bị báo FAIL.

## Cài đặt

**Claude Code** (dạng plugin):

```bash
claude plugin marketplace add datnguyen66/Dat-PatternMaking
```
```bash
claude plugin install dat-pattern-making@dat-pattern-making
```

**Agent bất kỳ đọc được skill** (Claude Code, Claude app, Codex, Cursor…): chép thư mục `skills/dat-pattern-making` vào thư mục skills của agent, ví dụ `~/.claude/skills/` (cá nhân) hoặc `.claude/skills/` trong dự án.

**Agent không có skill**: đưa `skills/dat-pattern-making/SKILL.md` làm hướng dẫn.

Yêu cầu: **Python 3.9+**, không cần thư viện ngoài. Kiểm tra:

```bash
python skills/dat-pattern-making/scripts/datpm.py selftest
```

## Dùng thử với ví dụ

`skills/dat-pattern-making/examples/basic-tee/` là một áo thun 4 size (S–XL, gốc M) gồm thân trước, thân sau gập vải và tay áo, có đường may, bấm, canh sợi. Kèm bảng thông số, map đo POM và quy tắc nhảy.

```bash
cd skills/dat-pattern-making
python scripts/datpm.py review examples/basic-tee/tee_graded.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/review
python scripts/datpm.py inspect examples/basic-tee/tee_graded.dxf --out out/inspect
python scripts/datpm.py spec examples/basic-tee/spec.csv --out out/spec
python scripts/datpm.py points examples/basic-tee/tee_graded.dxf --piece FRONT --size M --out out/points
python scripts/datpm.py check examples/basic-tee/tee_graded.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --nest --out out/check
python scripts/datpm.py grade examples/basic-tee/tee_base_M.dxf --rules examples/basic-tee/grade_rules.json --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/grade
```

Khi dùng với agent, chỉ cần nói, ví dụ:
- "Kiểm tra rập `ST1234.dxf` theo bảng thông số `ST1234_spec.xlsx`, co rút dọc 3%, ngang 2%."
- "Nhảy size áo này từ size M ra XS–XXL theo bảng thông số, xuất DXF cho Gerber."
- "Size L 1/2 ngực đang dư 0,6 cm, sửa giúp và đi lại đường may."

Agent luôn bắt đầu bằng `review` (inspect + spec + points + check), xuất báo cáo `BAO_CAO_KIEM_TRA.md/.xlsx`, hỏi những gì còn thiếu (đơn vị, cách đo, đường may, co rút), rồi **hỏi bạn có muốn sửa các thông số đang lệch không**. Với rập lớn, bước tính đề xuất tự dừng sau 2 phút (`--time-limit`), hoặc bỏ hẳn bằng `--no-proposal`. Agent không tự sửa rập, và không sửa size gốc nếu bạn không nói rõ.

## Cấu trúc

```
.claude-plugin/              plugin.json, marketplace.json (cài bằng Claude Code)
skills/dat-pattern-making/
  SKILL.md                   agent đọc đầu tiên: quy tắc, quy trình, cách báo cáo
  scripts/
    datpm.py                 dòng lệnh
    dxfio.py                 đọc/ghi DXF AAMA/ASTM, đọc/ghi RUL
    spec.py                  đọc bảng thông số (xlsx/csv/json), soát lỗi
    measure.py               điểm đặt tên, phép đo, POM, so thông số, đi đường may
    grade.py                 nhảy size, RUL, rút quy tắc, kiểm tra nest, sửa điểm
    repair.py                làm sạch rập lỗi, đánh số lại map
    names.py                 đổi tên chi tiết sang tiếng Việt không dấu (前片 → THANTRUOC)
    solve.py                 hiệu chỉnh từng size về đúng thông số và đường may
    checks.py                kiểm tra toàn vẹn mảnh
    report.py                Markdown, CSV, XLSX, SVG 1:1
    geom.py, model.py        hình học, mô hình dữ liệu
  references/                quy trình, đặc tả map/rules, cách đo POM, nhảy size,
                             DXF AAMA/ASTM, bảng thông số, dung sai & co rút,
                             đi đường may, làm sạch & hiệu chỉnh tự động,
                             checklist sản xuất, sự cố, thuật ngữ
  templates/                 map đo áo/quần, quy tắc nhảy áo/quần, layer map, file sửa, spec mẫu, từ điển tên chi tiết
  examples/basic-tee/        ví dụ hoàn chỉnh
  tests/                     test_datpm.py (23 test), make_example.py
```

## Độ tin cậy và giới hạn

- Engine đã được kiểm chứng bằng test: đọc lại rập do chính nó ghi; đọc DXF do thư viện ezdxf tạo (R2018: LWPOLYLINE bulge, MTEXT, SPLINE, INSERT); DXF/XLSX nó ghi được ezdxf/openpyxl mở không lỗi; phát hiện lỗi cố ý cài vào rập (nách lệch 15 mm, sườn dài 10 mm); nhảy size từ size gốc trùng tuyệt đối với rập vẽ từng size tại mọi điểm góc; vòng RUL ghi → đọc → dựng lại trùng < 0,02 mm. Rập gốc cố ý làm lỗi nặng (ngực +0,8 cm, dài −0,5 cm, vai, sườn trước/sau lệch 6 mm, đầu tay +7 mm, gai nhọn, điểm trùng): nhảy size kiểu cũ ra NOT READY (12 POM FAIL, 12 đường may lệch); nhảy size có làm sạch và hiệu chỉnh ra PASS (40/40 POM, 12/12 đường may) trong chưa tới 1 giây. Bộ rập đã nhảy có lỗi ở size S và L: `fix` tìm đúng mảnh sai và giữ nguyên các size đúng.
- Rập xuất ra luôn giữ **các size lồng nhau trên một chi tiết** như rập gốc (`.dxf` size gốc + `.rul` cùng tên; đọc lại khớp từng điểm và từng bấm < 0,05 mm). Chỉ tách mỗi size thành chi tiết riêng khi bạn yêu cầu (`--split-sizes`).
- **Chưa thử trên file xuất thật từ từng hệ CAD.** Lần đầu dùng với Gerber/Lectra/Optitex… hãy `inspect` và mở thử DXF đầu ra trong CAD đích. Nếu gặp khác biệt, xem `CONTRIBUTING.md`.
- Không đọc DXF nhị phân, file gốc của CAD (.MDL, .PDS, .ZPRJ…), .xls, PDF.
- Cách đo POM phụ thuộc định nghĩa của khách. Map đo do agent và người dùng lập và xác nhận; đây là chỗ cần kiểm tra kỹ nhất.
- Giá trị tham khảo (dung sai, cử động, bước nhảy) trong `references/` là thực hành thông dụng, không phải tiêu chuẩn. Bảng thông số và quy định của khách luôn thắng.
- Rập đã qua kiểm tra số vẫn cần may mẫu trước khi cắt hàng loạt.

## Tác giả

Skill và repo này do **[Quang Đạt](https://quangdat-pattern.netlify.app/)** xây dựng.
Website: [https://quangdat-pattern.netlify.app/](https://quangdat-pattern.netlify.app/)

## Giấy phép và ghi công

MIT, xem [LICENSE](LICENSE). Nguồn tham khảo và ghi công: [CREDITS.md](CREDITS.md). Đóng góp: [CONTRIBUTING.md](CONTRIBUTING.md).

Các tên Gerber AccuMark, Lectra Modaris, Optitex, Tukatech, Browzwear, CLO3D, AutoCAD là nhãn hiệu của chủ sở hữu tương ứng. Dự án này không liên kết với họ.
