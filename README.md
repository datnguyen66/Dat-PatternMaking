# Dat-PatternMaking

**🇻🇳 Tiếng Việt** | [🇬🇧 English](README.en.md)

👤 **Tác giả:** [Quang Đạt](https://quangdat-pattern.netlify.app/)

Skill cho AI agent (Claude Code và các agent đọc được skill) để **kiểm tra rập sản xuất theo bảng thông số khách hàng** và **nhảy size theo thông số**, rồi xuất rập cho sản xuất.

Bạn đưa cho agent file rập DXF của khách (có hoặc không có RUL) và bảng thông số (Excel/CSV). Agent sẽ:
- **dịch toàn bộ bảng thông số và ghi chú của khách sang tiếng Việt**, giữ bản tiếng Anh/tiếng Trung, bản dịch chữ nhỏ ngay dưới từng dòng;
- **đổi tên chi tiết sang tiếng Việt không dấu** (前片 → `THAN TRUOC`, `FRONT LINING` → `LOT TRUOC`);
- **đo mọi đường may** của từng chi tiết và **khớp đường may** giữa các chi tiết (sườn, vai, cạp, tay – nách: tay lớn hơn nách bao nhiêu);
- đo **từng điểm đo (POM) ở mọi size**;
- so với thông số, có tính **dung sai** và **co rút vải**;
- **đi đường may** (cử động, bấm);
- chỉ ra **chỗ sai, size nào, lệch bao nhiêu** (inch giữ phân số: `20 1/2`, không đổi thành 20.5);
- **nhảy size** từ size gốc theo bảng thông số của khách, giữ dáng size gốc;
- lập **bảng đo rập** ngay dưới bảng thông số của khách, cùng vị trí, cùng thứ tự, mọi cỡ, kèm **bước nhảy**, tô màu chỗ không khớp: `BANG_DO_<mã>.xlsx` + `.pdf`;
- rập chưa nhảy: lập **bảng nhảy cỡ** theo từng vị trí đo rồi nhảy rập theo bảng đó;
- ghi **một rập đầu ra duy nhất** (DXF AAMA/ASTM + RUL, các size lồng nhau).

Mọi con số do engine Python tính, agent không bao giờ đo nhẩm. Engine dùng Python 3.9+ thuần; `openpyxl` (Excel có màu) và `fpdf2` (PDF) là tuỳ chọn: `pip install openpyxl fpdf2`.

```bash
python skills/dat-pattern-making/scripts/datpm.py grade rap.dxf --spec thongso.xlsx --map pom_map.json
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
| **Bước đầu tiên**: đọc rập và bảng thông số, đánh số điểm, đo mọi POM, kiểm tra rập trước khi nhảy size, **không sửa gì**, rồi hỏi bạn có muốn nhảy size không | `review` | `BAO_CAO_KIEM_TRA.md` + `.xlsx`, `hinh/diem/` |
| **Nhảy size theo bảng thông số của khách** (chỉ khi bạn đồng ý). Khách gửi size gốc + RUL: **giữ đúng bước nhảy RUL**, size nào lệch thông số mới chỉnh, chỉ ra quy tắc nào của khách sai. Không có RUL: nhảy thẳng từ thông số, giữ dáng size gốc. Size gốc không bị sửa | `grade` | `<tên>_DATPM.dxf` + `.rul`, báo cáo |
| **Đo rập** (rập đang làm việc: đã nhảy, đã đổi tên) theo thông số: POM, bước nhảy, đi đường may, dáng | `check` | báo cáo |
| **Đổi tên chi tiết** sang tiếng Việt không dấu, hoặc đặt tên chi tiết / tên size tuỳ ý (`--piece-names`, `--size-names`), trên chính rập đang làm việc | `rename` | `<tên>_DATPM.dxf` + `.rul` |
| Xem file rập: chi tiết, size, đơn vị, layer, canh sợi, bấm, đường may | `inspect` | bảng tóm tắt, SVG |
| Đánh số điểm rập để viết map đo | `points` | danh sách điểm + SVG |
| Đọc và soát lỗi bảng thông số | `spec` | bảng thông số, cảnh báo |
| Tự kiểm tra engine | `selftest` | 42 bài test |

### Một thư mục, một rập

Mọi lệnh ghi vào **một thư mục** (`--out`, mặc định `out` cạnh file rập):

```
out/
  <tên>_DATPM.dxf + .rul     rập đầu ra duy nhất (size gốc + quy tắc, các size lồng nhau)
  BAO_CAO_KIEM_TRA.md/.xlsx  báo cáo của lệnh vừa chạy
  NHAT_KY.md                 đã làm gì, lúc nào
  hinh/                      hình điểm rập, hình chồng size
  datpm_state.json
```

`check` đo rập này; `grade` nhảy tiếp trên rập này; `rename` đổi tên trên rập đã nhảy. `--new` để bắt đầu lại từ file gốc.

Khách gửi size gốc + RUL thì `<tên>_DATPM.dxf/.rul` **chính là file của khách**: DXF giữ nguyên từng byte, RUL giữ nguyên tiêu đề, số hiệu quy tắc, cách ghi số; chỉ các con số của quy tắc cần chỉnh thay đổi. Optitex, Gerber hay Lectra đọc được file của khách thì đọc được file này (các size lồng trên một chi tiết, không chỉ size gốc).

**Rập xuất ra đúng như hình báo cáo, và nhẹ.** Chỉ điểm góc (và điểm thật sự cần) có quy tắc nhảy; điểm cong, điểm dọc đường thẳng, bấm, đường may để CAD tự dời tỷ lệ như khi thợ rập nhảy trong CAD. Mở trong Modaris/Gerber/Optitex chỉ thấy ô vuông ở góc, không phải vài chục ô trên một đường. Điểm nhảy giống nhau dùng chung một số quy tắc. Skill không thêm điểm nào vào rập. Mỗi lần ghi, skill đọc lại file vừa xuất như CAD dựng các size và so **từng điểm của mọi size** với báo cáo; không khớp thì báo LỖI. Skill **không bao giờ bỏ nhảy size** để "sửa" dáng: rập có nhiều size mà ghi ra chỉ còn size gốc thì bị từ chối.

**Import vào CAD:** để `.dxf` và `.rul` cùng tên, cùng thư mục. Optitex: định dạng AAMA, **bỏ tích "Don't build Sizes"** (tích ô này thì mỗi size thành một chi tiết rời chồng lên nhau, không phải rập đã nhảy; sang Lectra sẽ thấy các size tách rời). Khách không gửi RUL thì skill ghi **inch** (CAD nào cũng hiểu giống nhau); khách có RUL thì ghi đúng đơn vị và cách ghi của khách. Báo cáo có mục **"Đối chiếu sau khi import vào CAD"** để so số quy tắc trong CAD.

### Đọc được
- **DXF AAMA / ASTM D6673** (Gerber AccuMark, Lectra Modaris, Optitex, Tukatech, Browzwear, CLO3D, Valentina/Seamly2D) và DXF thường (AutoCAD, Illustrator) với layer đặt tên.
- POLYLINE, LWPOLYLINE (cả cung bulge), LINE, ARC, CIRCLE, SPLINE, TEXT, MTEXT, INSERT/BLOCK.
- Chữ `Piece Name / Size / Quantity / Material`, điểm nhảy `# n`, file **.RUL**.
- Đơn vị mm/cm/inch (tự nhận, hoặc chỉ định).
- Tên chi tiết tiếng Trung (GBK, Big5…, kể cả khi bị lỗi font thành `Ç°Æ¬`), tiếng Anh và tiếng Việt có dấu được **tự đổi sang tiếng Việt không dấu, viết hoa** khi nhảy size: 前片 → `THAN TRUOC`, 后腰 → `CAP SAU`, 袖子 → `TAY`, `FRONT LINING` → `LOT TRUOC`, `Thân Trước` → `THAN TRUOC`. Lót trùng tên thân thành `LOT …`. Từ điển hơn 150 thuật ngữ may, bổ sung được bằng `--name-map`; `--keep-names` để giữ tên của khách.
- Bảng thông số **.xlsx, .csv, .tsv, .json**: phân số inch (`12 1/2`, `12½`), dấu phẩy thập phân, dung sai `±1/2`, `+1/-0.5`, hai cột Tol.

### Kiểm tra
- **POM theo thông số**: mỗi POM là công thức đo trên mảnh (đường cong, thẳng, ngang/dọc theo canh sợi, bề rộng ở một cao độ…), đo trên **đường may**, quy về **thành phẩm**, có **co rút dọc/ngang**. Kết quả OK / WARN (vượt dung sai rập) / FAIL (vượt dung sai khách).
- **Bước nhảy** rập so với bước nhảy thông số giữa từng cặp size.
- **Đi đường may**: sườn, vai, đầu tay/vòng nách với cử động theo size, giàng, cạp, cùng số và vị trí bấm.
- **Mảnh**: tên, size, số lượng, chất liệu, canh sợi, đường viền tự cắt, gai nhọn, đường may ra ngoài đường cắt, đường may từng cạnh, lỗ khoan, đường gập.
- **Bộ nhảy (nest)**: đủ mảnh và đủ bấm ở mọi size, bước nhảy đều, điểm "đi lùi", đường viền giao nhau, diện tích tăng theo size.
- **Bảng đo `BANG_DO_<mã>.xlsx` + `.pdf`**: (1) bảng thông số của khách nguyên bản + bản dịch chữ nhỏ dưới từng dòng, (2) bảng đo rập cùng vị trí mọi cỡ, xanh/vàng/đỏ và chênh lệch chữ nhỏ, (3) bước nhảy khách/rập, sheet khớp đường may, đo mọi đường may, bảng nhảy cỡ, tên chi tiết. Đơn vị theo bảng thông số, inch ghi phân số 1/16.
- **Báo cáo** `BAO_CAO_KIEM_TRA.md/.xlsx`: kết luận, lỗi, kiểm tra dáng.

### Nhảy size
- **Có RUL của khách**: size đạt thông số giữ nguyên từng con số của RUL. Size lệch thì chỉnh ít quy tắc nhất cho tới khi mọi POM và đường may đạt; khi nhiều cách cùng đạt, chọn cách giống bước nhảy các size khác của khách. Báo cáo có bảng **Quy tắc đã chỉnh** (RUL khách → mới). Size có trong bảng thông số mà RUL không có được thêm vào RUL. `--regrade` để bỏ RUL, nhảy lại hoàn toàn theo thông số.
- **Không cần viết quy tắc nhảy.** `grade` đọc bảng thông số, tính mục tiêu của từng POM ở từng size (đo trên size gốc + bước nhảy của khách, có co rút) và của từng đường may, rồi tìm cách dời các điểm góc thoả mọi mục tiêu cùng lúc.
- **Tự sửa rập gốc trước khi nhảy**: bỏ điểm trùng, móc nhỏ (đường quay lại < 0,6 mm, hay gặp ở đỉnh ly), vòng tự cắt nhỏ, dời dấu bấm vẽ nhầm trên đường may ra đường cắt. Đây là những lỗi làm các size "mọc ra chi tiết nhỏ" trong Modaris/Optitex. Không điểm nào dời quá 0,6 mm; báo cáo ghi từng chỗ; `--no-fix` để tắt.
- **Chi tiết nhiều ly** (váy xếp ly, cạp chun): map `"method": {"FRONT": "affine"}` cho cả chi tiết nở đều, chi tiết hình quạt nở quanh tâm quạt (`polar`); đường ly đi theo chi tiết, không toả lung tung.
- **Giữ nguyên cấu trúc rập**: đủ chi tiết (kể cả lót trùng tên thân), chữ ghi chú, loại điểm góc/cong trên đường ly và đường may, không thêm vạch dấu bấm.
- **Kiểm tra kỹ trước khi nhảy**: gai nhọn, vòng tự cắt, điểm trùng, thiếu canh sợi, POM không đo được, đường may size gốc lệch, chi tiết không có POM, lỗi trong bảng thông số. Còn LỖI thì dừng, không nhảy.
- **Giữ dáng size gốc**: góc tại mỗi điểm góc giữ nguyên, đường cong giữa hai điểm góc giữ dáng (chỉ co giãn và xoay), bước nhảy giữa các size đều nhau, size xa (XXS, 3XL) không méo. Bấm, đường may, canh sợi, lỗ khoan đi theo.
- **Kiểm tra dáng sau khi nhảy**: góc đổi > 3° cảnh báo, > 8° LỖI; đường viền tự cắt; đường cong xoay; điểm "đi lùi".
- Size gốc giữ nguyên dáng và số đo (chỉ sửa lỗi vẽ). Size gốc lệch thông số thì báo cáo ghi rõ, các size khác mang cùng độ lệch.
- Ghi **size gốc + RUL ASTM** (mọi đỉnh có quy tắc), đọc lại chính file đó để đo mọi size.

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

`skills/dat-pattern-making/examples/basic-tee/` là một áo thun 4 size (S–XL, gốc M) gồm thân trước, thân sau gập vải và tay áo, có đường may, bấm, canh sợi. Kèm bảng thông số và map đo POM.

```bash
cd skills/dat-pattern-making
python scripts/datpm.py review examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py grade examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py check examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py rename examples/basic-tee/tee_base_M.dxf --out out/tee
```

Khi dùng với agent, chỉ cần nói, ví dụ:
- "Kiểm tra rập `ST1234.dxf` theo bảng thông số `ST1234_spec.xlsx`, co rút dọc 3%, ngang 2%."
- "Nhảy size áo này từ size M ra XS–XXL theo bảng thông số, xuất DXF cho Gerber."
- "Đo lại rập vừa nhảy, rồi đổi tên chi tiết sang tiếng Việt."

Agent luôn bắt đầu bằng `review`, xuất báo cáo `BAO_CAO_KIEM_TRA.md/.xlsx`, hỏi những gì còn thiếu (đơn vị, cách đo, đường may, co rút), rồi **hỏi bạn có muốn nhảy size không**. Agent không tự nhảy size, không tự đổi tên, không sửa size gốc.

## Cấu trúc

```
.claude-plugin/              plugin.json, marketplace.json (cài bằng Claude Code)
skills/dat-pattern-making/
  SKILL.md                   agent đọc đầu tiên: quy tắc, quy trình, cách báo cáo
  scripts/
    datpm.py                 dòng lệnh
    dxfio.py                 đọc/ghi DXF AAMA/ASTM, đọc/ghi RUL, ghi theo đúng định dạng file của khách
    spec.py                  đọc bảng thông số (xlsx/csv/json), soát lỗi
    measure.py               điểm đặt tên, phép đo, POM, so thông số, đi đường may
    specgrade.py             nhảy size theo bảng thông số, kiểm tra trước và sau khi nhảy
    grade.py                 RUL, kiểm tra bộ nhảy (nest)
    repair.py                dò gai nhọn, vòng tự cắt, điểm trùng (dùng khi kiểm tra trước khi nhảy)
    names.py                 đổi tên chi tiết sang tiếng Việt không dấu (前片 → THAN TRUOC)
    translate.py             bản dịch bảng thông số (ban_dich.json, từ điển thuật ngữ đo)
    seamauto.py              đo mọi đường may, tự ghép đường may giữa các chi tiết
    book.py                  bảng đo BANG_DO_<mã>.xlsx + .pdf
    checks.py                kiểm tra toàn vẹn mảnh
    report.py                Markdown, CSV, XLSX, SVG 1:1
    geom.py, model.py        hình học, mô hình dữ liệu
  references/                quy trình, đặc tả map, cách đo POM, nhảy size,
                             DXF AAMA/ASTM, bảng thông số, dung sai & co rút,
                             đi đường may, checklist sản xuất, sự cố, thuật ngữ
  templates/                 map đo áo/quần, layer map, spec mẫu, từ điển tên chi tiết
  examples/basic-tee/        ví dụ hoàn chỉnh
  tests/                     test_datpm.py (33 test), make_example.py
```

## Độ tin cậy và giới hạn

- Engine đã được kiểm chứng bằng test: đọc lại rập do chính nó ghi; đọc DXF do thư viện ezdxf tạo (R2018: LWPOLYLINE bulge, MTEXT, SPLINE, INSERT); DXF/XLSX nó ghi được ezdxf/openpyxl mở không lỗi; phát hiện lỗi cố ý cài vào rập (nách lệch 15 mm, sườn dài 10 mm); vòng RUL ghi → đọc → dựng lại trùng < 0,05 mm. Nhảy áo thun từ M ra S–XL theo bảng thông số: mọi POM lệch < 0,7 mm, mọi đường may khớp, không cảnh báo dáng, dưới 0,5 giây. Nhảy ra 8 size XXS–3XL: mọi POM đạt, góc đổi nhiều nhất 4,4° ở 3XL, các size chồng đều. Rập gốc có gai nhọn: `grade` dừng trước khi nhảy. RUL của khách có một quy tắc nhập sai 5 mm ở L và XL: `grade` chỉnh đúng quy tắc đó (về lại 4,6–4,9 mm), các quy tắc khác dời dưới 0,6 mm, DXF xuất ra giống file khách từng byte; RUL đúng thông số thì xuất ra giống hệt file khách.
- Bản 3.0: rập 3080 điểm (mỗi đường 3 mm một điểm) nhảy ra 4 size chỉ có **41 điểm mang quy tắc** (bản 2.x: 3080), file RUL từ 260 KB còn 1,9 KB, đọc lại khớp 0,000 mm, mọi POM đạt.
- Rập xuất ra luôn giữ **các size lồng nhau trên một chi tiết** như rập gốc (`.dxf` size gốc + `.rul` cùng tên; đọc lại khớp từng điểm và từng bấm < 0,05 mm). Không tách size thành chi tiết riêng.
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
