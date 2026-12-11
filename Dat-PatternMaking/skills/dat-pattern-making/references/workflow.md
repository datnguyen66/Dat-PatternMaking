# Quy trình kiểm tra rập và nhảy size

Quy trình chuẩn từ lúc nhận hồ sơ của khách đến lúc giao rập cho sản xuất. Mỗi bước có lệnh, thứ cần xem và lúc phải dừng để hỏi.

## 0. Nhận hồ sơ: hỏi cho đủ trước khi làm

| Cần có | Vì sao | Nếu thiếu |
|---|---|---|
| Rập DXF (AAMA/ASTM, ASCII) | dữ liệu để đo | xin khách xuất lại từ CAD gốc; file .MDL/.PDS/.ZPRJ/PDF không đọc được |
| Rập đủ size hay size gốc + RUL? | quyết định kiểm tra luôn hay nhảy size trước | hỏi |
| Bảng thông số (spec) với **cách đo** (how to measure) | định nghĩa từng POM | xin tech pack trang POM/How-to-measure |
| Đơn vị spec (cm/inch) và DXF | tránh sai ×2,54 hoặc ×10 | hỏi |
| Dung sai từng POM | phân loại OK/WARN/FAIL | dùng `--default-tol` theo thoả thuận và ghi rõ trong báo cáo |
| Co rút vải dọc/ngang (%), có wash/giặt không | rập phải cộng co rút | hỏi phòng thí nghiệm vải / khách; mặc định 0 và ghi rõ |
| Đường may từng cạnh (nếu DXF không có layer 14) | đo thành phẩm | hỏi thợ rập / đọc chú thích |
| Cử động (ease) tay, cạp, cổ | đi đường may | hỏi; tham khảo `seam-walking.md` |
| Hệ CAD của nhà máy | xuất đúng kiểu DXF (nest hay base+RUL) | hỏi |

## Bước nhanh: `review` (luôn chạy đầu tiên)

```bash
python scripts/datpm.py review rap.dxf --spec thongso.xlsx [--map pom_map.json] --out out/review
```

Gộp các bước 1, 2, 3, 5 dưới đây trong một lệnh, **không sửa gì**, xuất `BAO_CAO_KIEM_TRA.md/.xlsx` có đề xuất sửa chưa áp dụng và câu hỏi cho người dùng. Gửi báo cáo, tóm tắt, rồi **dừng lại chờ người dùng chọn**. Chỉ khi họ đồng ý mới chạy `fix --confirm` (và `--fix-base` nếu họ cho sửa size gốc). Các mục dưới đây giải thích chi tiết từng bước.

## 1. Xem file rập

```bash
python scripts/datpm.py inspect rap.dxf --out out/inspect
```

Kiểm tra:
- **Đơn vị**: dòng `DXF unit`. Nếu có chữ "CHECK", tức là đơn vị được đoán từ kích thước mảnh: hỏi người dùng rồi chạy lại với `--units mm|cm|in`. Đối chiếu nhanh: chiều cao mảnh thân áo người lớn thường 60–80 cm.
- **Size**: đủ và đúng thứ tự chưa. Sai thứ tự thì thêm `--sizes XS,S,M,L,XL`. Nếu size nằm trong tên block (`FRONT_M`) mà không có chữ "Size:", `--sizes` cũng giúp tách size ra.
- **Mảnh**: tên, số lượng (Qty), chất liệu, canh sợi (Grain = NO là lỗi), đường may (Sew = 0 thì phải biết đường may), số bấm giống nhau giữa các size.
- **Warnings**: block trùng tên/size, bấm nằm ngoài đường viền, đường viền hở.
- Mở `nest_<mảnh>.svg` (in 1:1, có ô 10 cm) để xem các size chồng nhau đã hợp lý chưa.

Layer đặt bằng tên (CUT, SEAM, GRAIN…) thay cho số ASTM: engine tự đoán. Nếu đoán sai, dùng `--layer-map`.

## 2. Đọc và soát bảng thông số

```bash
python scripts/datpm.py spec thongso.xlsx --out out/spec
```

- Kiểm tra dòng tiêu đề size, đơn vị, cột dung sai. Nếu đọc sai, thêm `--sizes`, `--header-row`, `--sheet`, `--unit`.
- Đọc mục **Issues in the spec**, rồi báo cho người dùng **trước khi kiểm rập**:
  - FAIL "goes up and down": bước nhảy đổi dấu, gần như chắc chắn gõ sai.
  - WARN "increment differs": nhảy giật. Có thể là size break hợp lệ (ví dụ từ XL nhảy lớn hơn) hoặc gõ sai.
  - INFO "tolerance wider than increment": hai size liền nhau chồng dung sai. Không phải lỗi, nhưng nên biết.
- Xem `spec_check.md`: bảng bước nhảy từng size, rất tiện để viết quy tắc nhảy.

## 3. Tìm điểm mốc

```bash
python scripts/datpm.py points rap.dxf --piece FRONT --size M --out out/points
python scripts/datpm.py points rap.dxf --turns-only --out out/points      # chỉ điểm góc, mọi mảnh
```

Danh sách in idx, loại (TURN = điểm góc, curve = điểm cong), toạ độ theo canh sợi (Y = dọc canh sợi), chiều dài cộng dồn, góc, số điểm nhảy. File `points_<mảnh>_<size>.svg` đánh số mọi điểm. Cách nhận điểm:
- Đầu vai cổ (SNP/HPS): điểm góc cao nhất phía cổ. Thân trước gập vải ở bên trái thì thường là `extreme: top-left` gần cổ; xác nhận bằng toạ độ.
- Đầu vai (SP): điểm góc nối vai với nách.
- Nách sườn (UA): điểm góc nối nách với sườn.
- Giữa trước cổ (CF neck): điểm thấp nhất của vòng cổ trên đường gập/giữa trước.
- Đáy (crotch point), đầu cạp sườn, giữa trước cạp… với quần.

Mảnh nguyên (không gập) có hai bên: đặt tên rõ L/R. Nếu file có điểm nhảy `# n`, dùng `{"rule": "n"}`.

## 4. Viết map đo

Theo `pom-measuring.md` (đo POM nào trên mảnh nào) và `pom-map-format.md` (cú pháp). Mỗi POM phải có `desc`, `dir`, và `note` ghi giả định nếu tech pack không nói rõ.

Thử ở size gốc trước, có thể không cần spec:
```bash
python scripts/datpm.py measure rap.dxf --map pom_map.json --out out/try
```
Đọc giá trị đo, so nhẩm với spec size gốc. Lệch lớn và đều ở mọi size nghĩa là map sai (nửa/cả vòng, thiếu ×2, quên trừ đường may, sai điểm), không phải rập sai.

## 5. Kiểm tra đầy đủ

```bash
python scripts/datpm.py check rap.dxf --spec thongso.xlsx --map pom_map.json --nest --out out/check
```

Đầu ra:
- `report.md`: kết luận, bảng đo theo size, POM cần sửa, bước nhảy lệch, đi đường may, lỗi mảnh/spec/nest.
- `report.xlsx`: các sheet Summary, POM detail, Grading, Seam walk, Issues, tô màu theo trạng thái. Gửi bản này cho khách hoặc sản xuất.
- `measurements.csv`, `grading.csv`, `seams.csv`, `issues.csv`: mở được bằng Excel (UTF-8 BOM).
- `nest_<mảnh>.svg`: các size chồng nhau, điểm mốc tên đỏ trên size gốc.

Exit code 0 = PASS, 1 = NOT READY, 2 = lỗi đầu vào.

Khách gửi size gốc + RUL: `check base.dxf --rul file.rul ...` tự dựng mọi size rồi kiểm tra.

## 6. Phân tích lỗi và sửa

Mỗi POM FAIL/WARN được xử lý như sau:
1. Lỗi ở mọi size với cùng một giá trị lệch → rập gốc sai (hoặc map sai): sửa size gốc rồi nhảy lại.
2. Size gốc đúng, lệch tăng dần theo size → quy tắc nhảy sai: xem bảng `Grading increments`, sửa rule rồi nhảy lại.
3. Lệch chỉ ở một size → lỗi nhập riêng size đó, hoặc size break khác với spec.
4. Lệch nằm trong co rút: kiểm tra `shrinkage` và `dir`.

**Sửa tự động** (nên dùng trước): máy tự dời các điểm của size lỗi cho đến khi mọi POM đúng thông số và mọi đường may khớp. Size đúng giữ nguyên. Mảnh nhảy giật so với các size bên cạnh là mảnh bị sửa. Xem `auto-correction.md`.

```bash
python scripts/datpm.py fix rap.dxf --map pom_map.json --spec thongso.xlsx --out out/fix
```

Trình bày bảng "điểm đã dời" cho người dùng như một danh sách sửa rập. Nếu có dòng `cannot be reached` thì xem lại map hoặc khối `fit`.

**Sửa bằng tay**: đề xuất sửa bằng điểm cụ thể. Ví dụ: "Size L, 1/2 ngực đo 54,6 cm, thông số 54 cm, lệch +0,6. Dời điểm nách sườn thân trước và thân sau vào trong mỗi bên 0,15 cm (vì 1/2 ngực = trước + sau, mỗi mảnh là 1/2 thân, nên 0,6 / 4 = 0,15 cho mỗi điểm nếu chia đều)". Nếu người dùng đồng ý:

```bash
python scripts/datpm.py adjust rap.dxf --map pom_map.json --moves sua.json --spec thongso.xlsx --out out/fix
```

Sau khi sửa phải đi đường may lại: dời nách làm đổi vòng nách và đường sườn.

## 7. Nhảy size

Theo `grading.md`. Viết `grade.json`, rồi:

```bash
python scripts/datpm.py grade rap_M.dxf --rules grade.json --spec thongso.xlsx --map pom_map.json --out out/grade
```

Mặc định `grade` chỉ cộng bước nhảy và đo lại. Nếu báo cáo còn lệch: trình bày, hỏi người dùng có muốn chạy lại với `--fit` (hiệu chỉnh các size đã nhảy, size gốc khoá), `--repair` (làm sạch), `--fix-base` (sửa cả size gốc) không. Nếu size gốc lệch, báo người dùng rằng **rập gốc của khách sai thông số**, kèm bảng điểm đề xuất dời ở size gốc; đây cũng là thông tin cần gửi lại khách.

## 8. Giao cho sản xuất

Theo `production-checklist.md`. Giao:
- DXF: `graded.dxf` + `graded.rul` (size lồng nhau trên một chi tiết). Bản tách size (`--split-sizes`) chỉ khi người dùng yêu cầu.
- `report.xlsx` + `report.md`.
- Danh sách giả định (cách đo, đường may, co rút, cử động) và những điểm còn chờ khách xác nhận.

Mở thử DXF trong CAD của nhà máy trước khi giao lần đầu với một hệ CAD mới: kiểm tra đơn vị, tên mảnh, số lượng, canh sợi, bấm.
