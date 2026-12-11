---
name: dat-pattern-making
description: Kiểm tra rập sản xuất theo bảng thông số khách hàng và nhảy size (grading) để xuất rập cho sản xuất. Production pattern QA and grading for garment factories. Đọc file rập DXF AAMA/ASTM (Gerber AccuMark, Lectra Modaris, Optitex, CLO3D, Tukatech, Browzwear, Valentina/Seamly2D), file nhảy size RUL, bảng thông số (spec sheet, size chart, POM, tech pack) dạng Excel/CSV, đo từng POM trên rập theo từng size, so với thông số + dung sai + co rút vải, đi đường may (seam walking, cử động/ease, bấm/notch), kiểm tra bước nhảy, nhảy size từ size gốc theo bảng thông số, sửa điểm rập, xuất DXF AAMA + RUL + báo cáo Excel. Dùng khi có: kiểm tra rập, đo rập, nhảy size, grading, grade rule, DXF, RUL, bảng thông số, thông số thành phẩm, dung sai, co rút, đi đường may, rập sản xuất, pattern check, spec check, measurement chart, size set.
---

# Dat-PatternMaking: kiểm tra rập và nhảy size theo thông số khách hàng

Skill cho thợ rập / bộ phận kỹ thuật nhà máy may. Nhiệm vụ: nhận rập (thường là DXF) và bảng thông số của khách hàng, **đo từng điểm đo (POM) trên rập ở mọi size, so với thông số, chỉ ra chỗ sai và sửa**, **nhảy size theo bước nhảy của bảng thông số**, rồi **xuất rập và báo cáo cho sản xuất**.

Mọi phép đo và mọi toạ độ đi qua `scripts/datpm.py` (Python 3.9+, chỉ thư viện chuẩn). Engine đọc/ghi DXF, đọc Excel/CSV, đo, so sánh, nhảy size và xuất báo cáo.

Trả lời người dùng bằng ngôn ngữ họ dùng (thường là tiếng Việt), giữ thuật ngữ tiếng Anh trong ngoặc khi có ích.

## Khi được gọi: luôn bắt đầu bằng `review`, rồi hỏi

Việc đầu tiên khi có file rập (và bảng thông số) là chạy:

```bash
python scripts/datpm.py review rap.dxf --spec thongso.xlsx [--map pom_map.json] --out out/review
```

Lệnh này chạy liền **inspect → spec → points → check**, **không sửa gì**, và xuất `out/review/BAO_CAO_KIEM_TRA.md` + `BAO_CAO_KIEM_TRA.xlsx`. Báo cáo gồm: kết luận ĐẠT/CHƯA ĐẠT, POM lệch theo size, bước nhảy lệch, đường may không khớp, lỗi chi tiết, **đề xuất sửa chưa áp dụng** (size gốc được đánh dấu riêng), và mục "Bạn có muốn sửa không?" với các lựa chọn đánh số.
- Rập lớn (nhiều chi tiết, nhiều size): bước tính đề xuất sửa tự dừng sau `--time-limit` giây (mặc định 120) và ghi rõ là kết quả một phần. Thêm `--no-proposal` để chỉ kiểm tra, không tính đề xuất. Chạy lệnh ở tiền cảnh và chờ nó kết thúc; không dùng vòng lặp `until ... sleep` để chờ file báo cáo.
- Chưa có map: báo cáo dừng ở mục 3 (điểm rập). Viết map theo `points/` và hỏi người dùng các điểm chưa rõ, rồi chạy lại `review` với `--map`.
- Sau khi chạy: gửi người dùng đường dẫn báo cáo, tóm tắt kết luận và các POM lệch, rồi **hỏi họ chọn lựa chọn nào. Dừng lại chờ trả lời.**

## Quy tắc đồng ý (bắt buộc)

- **Không bao giờ sửa rập khi người dùng chưa đồng ý rõ ràng** trong tin nhắn của họ. Các lệnh làm thay đổi rập (`fix --confirm`, `grade --fit`, `grade --repair`, `repair`, `adjust`) chỉ chạy sau khi người dùng chọn lựa chọn đó. Việc người dùng hỏi kiểm tra không có nghĩa là đồng ý sửa.
- **Size gốc (ví dụ M) không bao giờ bị sửa nếu người dùng không nói rõ "sửa cả size gốc"**. Chỉ khi đó mới thêm `--fix-base`. Engine khoá size gốc mặc định: `fix` và `grade --fit` chỉ đề xuất cho size gốc, không áp dụng.
- `fix` không có `--confirm` chỉ in đề xuất, không ghi file. Có thể dùng nó để trình bày đề xuất.
- `grade` mặc định **chỉ cộng bước nhảy**, không làm sạch, không hiệu chỉnh. Nếu báo cáo sau khi nhảy còn lệch, trình bày và hỏi người dùng có muốn `--fit` không.

## Quy tắc bắt buộc

1. **Không bao giờ đo hay tính nhẩm.** Mọi con số về rập đến từ `datpm.py`. Không đọc toạ độ bằng mắt trên ảnh. Sai 2 mm ở một điểm sẽ lặp lại ở mọi size.
2. **Không sửa file gốc của khách hàng.** Mọi đầu ra ghi vào một thư mục riêng (`--out`). File gốc giữ nguyên để đối chiếu.
3. **Xác nhận đơn vị trước tiên.** Đơn vị DXF (mm/cm/inch) và đơn vị bảng thông số (cm/inch). Nếu `inspect` hoặc `spec` báo "CHECK" hay "CONFIRM", **hỏi người dùng**, không đoán. Sai đơn vị làm hỏng toàn bộ kết quả.
4. **Kiểm tra bảng thông số trước khi kiểm tra rập.** Bảng của khách hàng hay có lỗi gõ (bước nhảy đổi dấu, số bị đảo, thiếu size). Báo các lỗi đó trước, vì rập "đúng" theo một thông số sai vẫn là rập sai.
5. **Cách đo phải khớp định nghĩa của khách hàng.** Mỗi POM phải đo đúng như tech pack mô tả: đo thẳng hay theo đường cong, đo nửa hay cả vòng, vị trí cách nách bao nhiêu, có tính cạp/lai không. Nếu định nghĩa không rõ, **hỏi**. Ghi giả định vào trường `note` của POM trong file map, và nêu lại trong báo cáo.
6. **Rập đo trên đường may (sew line), không phải đường cắt.** Thông số là thành phẩm. Nếu DXF không có đường may (layer 14), phải biết đường may (seam allowance) của từng cạnh: hỏi người dùng hoặc đọc từ chú thích. Trường hợp này dùng `line: "cut"` kèm `minus`, hoặc `seam_allowance`.
7. **Co rút (shrinkage) và dung sai.** Rập sản xuất thường đã cộng co rút vải: hỏi % co dọc (warp) và co ngang (weft) nếu khách có giặt/wash. Dung sai của khách là cho áo thành phẩm; rập phải chặt hơn nhiều (mặc định ±0,2–0,3 cm).
8. **Không báo "đạt" khi báo cáo còn FAIL/ERR.** Kết luận lấy từ dòng `Verdict` của báo cáo. Mỗi FAIL phải đi kèm nguyên nhân và đề xuất sửa cụ thể: điểm nào, size nào, dời bao nhiêu, theo hướng nào.
9. **Nhảy size xong luôn kiểm tra lại**: đo lại POM ở mọi size, đi đường may ở mọi size, kiểm tra bộ nhảy (nest). Một bộ rập nhảy size chưa đo lại thì chưa được giao.
10. **Không tin rập gốc.** Rập của khách thường có lỗi: điểm trùng, gai nhọn, vòng tự cắt nhỏ, bấm lệch khỏi đường cắt, và nhất là **size gốc không đúng thông số**. Nếu chỉ cộng bước nhảy vào size gốc sai thì mọi size đều sai theo. `review` phát hiện điều này và đề xuất cách sửa; việc sửa (`fix --confirm`, `grade --fit`, `--repair`, `--fix-base`) chỉ làm khi người dùng đồng ý (xem `references/auto-correction.md`). Luôn trình bày cho người dùng **điểm nào sẽ dời / đã dời, size nào, bao nhiêu**. Dòng `cannot be reached` hoặc FAIL của bước làm sạch phải sửa trong CAD hoặc sửa map; không được bỏ qua.
11. **Không tách size.** Rập xuất ra luôn giữ các size **lồng nhau trên một chi tiết** như bản gốc: file `.dxf` chỉ chứa size gốc, mỗi điểm một số quy tắc, kèm file `.rul` cùng tên (đặt chung thư mục khi mở trong CAD). Mở trong Optitex/Gerber/Lectra ra **một chi tiết cho mỗi rập** với đủ các size. Chỉ thêm `--split-sizes` (ghi thêm `<tên>_tach_size.dxf`, mỗi size một chi tiết riêng) khi người dùng **yêu cầu rõ**. Khi đọc, file `.dxf` có `.rul` cùng tên được dựng lại đủ size (`--no-rul` để bỏ qua).

## Quy trình làm việc

Chi tiết từng bước: `references/workflow.md`. Tóm tắt:

| Bước | Lệnh | Kết quả cần xem |
|---|---|---|
| 0. **Xem tổng quát (luôn làm đầu tiên)** | `datpm.py review rap.dxf --spec thongso.xlsx [--map pom_map.json] --out out/review` | `BAO_CAO_KIEM_TRA.md/.xlsx`: gộp bước 1, 2, 3, 5; đề xuất sửa chưa áp dụng; câu hỏi cho người dùng |
| 1. Xem file rập | `datpm.py inspect rap.dxf --out out/inspect` | đơn vị, size, tên mảnh, số lượng, canh sợi, đường may, bấm, cảnh báo |
| 2. Đọc bảng thông số | `datpm.py spec thongso.xlsx --out out/spec` | đơn vị, cột size, dung sai, **lỗi trong bảng** |
| 3. Đánh số điểm | `datpm.py points rap.dxf --piece FRONT --out out/points` | danh sách điểm (idx, TURN/curve, toạ độ theo canh sợi), SVG đánh số |
| 4. Viết map đo POM | tạo `pom_map.json` (mẫu: `templates/`) | mỗi POM = công thức đo trên mảnh rập |
| 5. Kiểm tra | `datpm.py check rap.dxf --spec thongso.xlsx --map pom_map.json --nest --out out/check` | `report.md`, `report.xlsx`, `nest_*.svg` |
| 6. Sửa (chỉ khi người dùng đồng ý) | tự động: `datpm.py fix rap.dxf --spec ... --map ... --base M --out out/fix --confirm` (thêm `--fix-base` chỉ khi người dùng cho sửa size gốc); bằng tay: `datpm.py adjust rap.dxf --map ... --moves sua.json --spec ... --out out/fix` | `fixed.dxf` + `fixed.rul` (size lồng nhau) + bảng điểm đã dời + báo cáo lại |
| 7. Nhảy size | `datpm.py grade rap_goc.dxf --rules grade.json --spec ... --map ... --out out/grade` | cộng bước nhảy, đo lại; `graded.dxf` + `graded.rul` (size lồng nhau), báo cáo. Còn lệch thì hỏi người dùng có muốn `--fit` (và `--repair`) không |
| 8. Giao sản xuất | checklist `references/production-checklist.md` | DXF đúng định dạng nhà máy dùng + báo cáo Excel |

Các lệnh khác:
- `datpm.py repair rap.dxf [--map pom_map.json]`: chỉ làm sạch (điểm trùng, gai, vòng tự cắt nhỏ, bấm lệch, bấm trùng) và ghi `repaired.dxf` + `repaired.rul`, `repair_log.csv`. Có `--map` thì ghi thêm map đã đánh số lại điểm.
- `datpm.py expand base.dxf --rul file.rul`: dựng mọi size từ size gốc + bảng RUL (khi khách gửi kiểu này).
- `datpm.py rules graded.dxf`: rút quy tắc nhảy từ một bộ đã nhảy, và kiểm tra độ đều của bước nhảy.
- `datpm.py export pieces.json --format dxf|svg`: ghi lại DXF hoặc SVG.
- `datpm.py measure ...`: như `check` nhưng bỏ phần kiểm tra mảnh.
- `datpm.py selftest`: chạy bộ test tích hợp.

Lệnh chạy từ thư mục skill: `python scripts/datpm.py ...`. Trên Windows, nếu `python` báo "Python was not found" (lối tắt Microsoft Store), dùng `py scripts/datpm.py ...` hoặc `python3`; kiểm tra trước bằng `py --version`. Thêm `--unit cm|in|mm` để chọn đơn vị báo cáo. Nếu DXF dùng tên layer thay cho số ASTM, thêm `--layer-map map.json` (mẫu: `templates/layer-map.example.json`).

## Viết map đo POM (bước quan trọng nhất)

Map (`pom_map.json`) nói rõ **mỗi POM của áo thành phẩm được đo trên rập như thế nào**. Đặc tả đầy đủ: `references/pom-map-format.md`. Cách đo từng loại POM (áo, quần, váy, áo khoác, dệt kim): `references/pom-measuring.md`.

1. Chạy `points` cho từng mảnh. Hệ trục: **Y theo canh sợi**, X vuông góc. Ghi lại idx của các điểm mốc: đầu vai cổ (SNP/HPS), đầu vai (SP), nách (UA), sườn lai, giữa trước/sau cổ, đỉnh tay, đáy, đầu cạp…
2. Đặt tên điểm trong `points`. Ưu tiên dùng `{"rule": "12"}` nếu DXF có số điểm nhảy `# 12`, vì số này ổn định qua mọi size. Cũng có thể dùng `{"vertex": idx}`, `{"extreme": "top-left"}`, `{"notch": k}`, hoặc điểm phụ: `along` (đi dọc đường viền), `offset` (dịch), `intersect` (giao với đường ngang/dọc), `between` (điểm giữa hai điểm).
3. Viết từng POM bằng các phép đo `terms`:
   - `path`: chiều dài theo đường viền/đường may giữa hai điểm (vòng nách, vòng cổ, đáy, sườn).
   - `dist`: khoảng cách thẳng.
   - `dx`, `dy`: khoảng cách ngang hoặc dọc theo canh sợi.
   - `width`, `height`: bề rộng hoặc chiều cao của mảnh ở một cao độ (1/2 ngực cách nách 2,5 cm, đùi, gối).
   - `perimeter`, `value`, `pom`.

   Mỗi term có `factor` (×2 cho mảnh gập vải hoặc nửa thân, ×0,5 cho thông số nửa vòng của mảnh nguyên), `minus` (trừ ly/đường may/nẹp), và `line` (`"sew"` mặc định nên dùng, hoặc `"cut"`).
4. Khai báo `dir` (warp/weft/none) để tính co rút; `spec` nếu mã POM trong map khác mã trong bảng thông số; `ptol` nếu POM cần dung sai rập riêng.
5. Khai báo `seams` để đi đường may: hai cạnh cùng may với nhau, `ease` (cử động) theo size nếu có, `tol`.
6. Chạy `check` ở size gốc trước. Nếu một POM lệch đều ở mọi size, gần như chắc chắn là **định nghĩa đo sai** (nhầm nửa/cả vòng, quên trừ đường may, sai điểm), không phải rập sai. Sửa map trước, rồi mới kết luận về rập.

## Đọc báo cáo và kết luận

- **OK**: lệch ≤ dung sai rập. **WARN**: lệch vượt dung sai rập nhưng còn trong dung sai khách hàng; nên sửa, vì may sẽ cộng thêm sai số. **FAIL**: vượt dung sai khách hàng, bắt buộc sửa. **ERR**: không đo được (map sai, thiếu điểm hoặc mảnh).
- **Grading increments**: bước nhảy đo trên rập so với bước nhảy của thông số, giữa từng cặp size liền nhau. Lệch ở đây nghĩa là quy tắc nhảy sai, kể cả khi size gốc đúng.
- **Seam walking**: hai cạnh may với nhau phải bằng nhau sau khi trừ cử động đã khai báo. Số bấm phải bằng nhau, vị trí bấm lệch ≤ 1 mm.
- **Pieces, spec, nest**: thiếu tên/size/số lượng/canh sợi, đường viền tự cắt, đường may ra ngoài đường cắt, số bấm khác nhau giữa các size, lỗi bảng thông số, bước nhảy giật.

Khi báo lại cho người dùng, trình bày:
1. Kết luận tổng (đạt hoặc chưa đạt), số POM lỗi theo size.
2. Bảng các POM lỗi: size, đo được, thông số, lệch.
3. Nguyên nhân có thể và đề xuất sửa: điểm, size, dx/dy. Nếu người dùng đồng ý, tạo file moves và chạy `adjust`.
4. Các giả định đã dùng (cách đo, đường may, co rút).
5. Đường dẫn các file đầu ra.

## Nhảy size (grading)

Nguyên tắc, cách phân bổ bước nhảy cho thân, tay, cổ, quần, váy và cách viết quy tắc từ bảng thông số: `references/grading.md`. Định dạng file quy tắc: `references/grade-rules-format.md`.

- Quy tắc viết **theo từng bước nhảy** (giữa hai size liền nhau) bằng biểu thức của các mã POM trong bảng thông số. Ví dụ, điểm nách sườn thân trước: `{"dx": "A/2", "dy": "B - AD"}`, trong đó A là bước nhảy 1/2 ngực, B là bước nhảy dài áo, AD là bước nhảy hạ nách khai báo trong `vars`. Bước nhảy không đều (size break) được tính tự động theo bảng thông số.
- Đặt quy tắc cho **mọi điểm góc (turn point)**. Điểm cong ở giữa được dời tỷ lệ theo chiều dài đường cong. Điểm không đổi vẫn phải khai báo `0, 0`.
- Hệ trục theo canh sợi. Chọn điểm gốc (zero point) giữ đứng yên, ví dụ giữa trước tại lai hoặc ngực, và giữ nhất quán.
- Điểm góc không có quy tắc là **FAIL** trong báo cáo, vì hình dạng góc đó không được kiểm soát.
- `grade` mặc định: cộng bước nhảy theo quy tắc rồi đo lại toàn bộ. **Không sửa size gốc, không hiệu chỉnh.** Khi người dùng đồng ý, thêm: `--repair` (làm sạch size gốc, đánh số lại map); `--fit` (**hiệu chỉnh** các size đã nhảy: dời điểm có quy tắc, chỉ theo trục mà quy tắc nhảy, cho đến khi mọi POM bằng thông số và mọi đường may khớp; size gốc vẫn khoá); `--fix-base` (cho phép sửa cả size gốc).
- Kết quả là `graded.dxf` + `graded.rul`: size gốc, mỗi điểm (và mỗi bấm) một số quy tắc, bảng quy tắc ASTM đọc lại từ hình cuối cùng, nên CAD dựng lại khớp từng điểm (< 0,05 mm) với **các size lồng nhau trên một chi tiết**. Không tách size trừ khi người dùng yêu cầu (`--split-sizes`). Nhảy xong phải đọc báo cáo kiểm tra tự động đi kèm.
- Khi chỉ có một size gốc, máy không phân biệt được lỗi thuộc mảnh nào nếu POM đo trên nhiều mảnh (ví dụ 1/2 ngực = thân trước + thân sau). Khi đó phần sửa được chia giữa các mảnh. Đọc bảng điểm đã dời; nếu biết mảnh nào sai, khoá hoặc tăng độ cứng các điểm còn lại bằng khối `fit` trong map rồi chạy lại.

## Định dạng file

- DXF AAMA/ASTM: layer, chú thích mảnh, điểm nhảy `#`, RUL, khác biệt giữa các hệ CAD: `references/dxf-aama-astm.md`.
- Bảng thông số (đọc Excel/CSV, phân số inch, nửa/cả vòng, dung sai): `references/spec-sheet.md`.
- Dung sai, co rút, đường may: `references/tolerances-shrinkage.md`.
- Đi đường may và cử động tham khảo: `references/seam-walking.md`.
- Làm sạch rập và hiệu chỉnh tự động (cách hoạt động, khối `fit` trong map, đọc bảng điểm đã dời, giới hạn): `references/auto-correction.md`.
- Sự cố thường gặp: `references/troubleshooting.md`. Thuật ngữ Việt–Anh: `references/glossary.md`.

Ví dụ hoàn chỉnh (áo thun 4 size, có DXF, thông số, map và quy tắc nhảy): `examples/basic-tee/`.

## Giới hạn

- **Tên chi tiết được đổi sang tiếng Việt không dấu, viết hoa, viết liền** ngay khi đọc file: 前片 → `THANTRUOC`, 后片 → `THANSAU`, 袖子 → `TAY`, 左前片 → `THANTRUOCTRAI`, `Thân Trước` → `THANTRUOC`. Tên bị lỗi bảng mã (`Ç°Æ¬`) được giải mã lại trước khi dịch. Bảng mã GBK/Big5/Shift-JIS/CP949 được nhận ra kể cả khi header ghi sai `ANSI_1252`. Tên tiếng Anh (FRONT) giữ nguyên. Lệnh in ra bảng đổi tên; dùng tên mới khi viết map (map viết bằng tên gốc tiếng Trung vẫn chạy). Chữ không có trong từ điển được báo `no Vietnamese for …`: thêm vào file `--name-map` (mẫu `templates/piece-names.example.json`) và báo người dùng. `--keep-names` để giữ tên gốc, `--encoding gbk` nếu tên vẫn sai.
- Chỉ đọc DXF dạng ASCII. DXF nhị phân, file gốc của CAD (.MDL, .PDS, .ZPRJ, .VET…) và PDF phải được xuất sang DXF AAMA/ASTM từ phần mềm gốc trước.
- Spline có trọng số (NURBS hữu tỷ) được xấp xỉ như spline thường. Sai số đo của đường cong nhỏ hơn 0,1 mm với file thông thường.
- Đường may tự sinh bằng offset (khi DXF không có layer 14) chỉ đúng khi đường may đều trên cạnh đó.
- Engine không biết tên điểm như "nách" hay "đầu vai". Việc gán điểm mốc trong map do agent và người dùng xác nhận, và là nguồn sai số lớn nhất: luôn kiểm tra ở size gốc.
- Kết quả là rập đã kiểm tra bằng số. Vẫn cần may mẫu (sample, size set) trước khi cắt hàng loạt.
