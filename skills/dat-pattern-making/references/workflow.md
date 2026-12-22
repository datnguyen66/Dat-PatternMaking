# Quy trình kiểm tra rập và nhảy size

Từ lúc nhận hồ sơ của khách đến lúc giao rập cho sản xuất. Mọi lệnh ghi vào **một thư mục** (`--out`, mặc định `out` cạnh file rập) với **một rập làm việc** `<tên>_DATPM.dxf` + `.rul`. Lệnh sau luôn làm tiếp trên kết quả của lệnh trước.

## 0. Nhận hồ sơ: hỏi cho đủ trước khi làm

| Cần có | Vì sao | Nếu thiếu |
|---|---|---|
| Rập DXF (AAMA/ASTM, ASCII), size gốc hoặc đủ size (+ RUL) | dữ liệu để đo | xin xuất lại từ CAD gốc; .PDS/.MDL/.ZPRJ/PDF không đọc được |
| Bảng thông số với **cách đo** (how to measure) | định nghĩa từng POM | xin trang POM của tech pack |
| Đơn vị bảng thông số (cm/inch) và DXF | tránh sai ×2,54 hoặc ×10 | hỏi |
| Dung sai từng POM | phân loại ĐẠT / trong dung sai / LỆCH | dùng `--default-tol` theo thoả thuận, ghi rõ |
| Co rút vải dọc/ngang (%), có wash không | rập phải cộng co rút | hỏi; mặc định 0 và ghi rõ |
| Đường may từng cạnh (nếu DXF không có layer 14) | đo thành phẩm | hỏi thợ rập |
| Thân cắt gập hay cắt nguyên | nhân 1 hay nhân 2 khi đo vòng | hỏi |
| Cử động (ease) tra tay, cạp, cổ | đi đường may | hỏi; tham khảo `seam-walking.md` |

## 1. `review`: luôn chạy đầu tiên

```bash
python scripts/datpm.py review rap.dxf --spec thongso.xlsx [--map pom_map.json]
```

Không sửa gì. Ghi `out/BAO_CAO_KIEM_TRA.md` + `.xlsx`, `out/hinh/diem/` (số điểm từng chi tiết), `out/hinh/chong_size_*.svg`. Nội dung:
1. Rập: đơn vị DXF (dòng "cần xác nhận" thì hỏi người dùng, chạy lại với `--units mm|cm|in`), size, size gốc, bảng chi tiết (số điểm, điểm góc, bấm, đường may, canh sợi).
2. Bảng thông số: đơn vị, size, lỗi trong bảng (bước nhảy đổi dấu, nhảy giật, thiếu giá trị). Báo người dùng **trước** khi bàn đến rập.
3. Điểm rập để viết map.
4. Kiểm tra trước khi nhảy size (khi có map).
5. So sánh thông số khách với rập (khi có map).

Bảng thông số đọc sai cột hoặc dòng: thêm `--spec-sizes S,M,L`, `--header-row 5`, `--sheet "Spec"`, `--spec-unit in`. Layer DXF đặt bằng tên mà đoán sai: `--layer-map`.

## 2. Viết map đo

Xem `hinh/diem/diem_<chi tiết>.svg`: mỗi điểm có số, điểm góc màu đen, Y theo canh sợi. Hoặc:

```bash
python scripts/datpm.py points rap.dxf --piece THANTRUOC --turns-only
```

Theo `pom-measuring.md` (đo POM nào trên chi tiết nào) và `pom-map-format.md` (cú pháp). Mỗi POM có `desc`, `dir`, `note` ghi giả định. **Khai báo `seams` cho mọi cặp cạnh may với nhau**, vì khi nhảy size, đường may giữ các chi tiết khớp nhau.

Chạy lại `review` kèm `--map`. POM lệch lớn và đều ở mọi size nghĩa là map sai (nửa/cả vòng, thiếu ×2, quên trừ đường may, sai điểm), không phải rập sai.

## 3. Đọc mục "Kiểm tra trước khi nhảy size"

| Dòng | Nghĩa | Làm gì |
|---|---|---|
| Móc nhỏ, điểm trùng, vòng tự cắt nhỏ, dấu bấm vẽ trên đường may | nhảy size làm lỗi to ra ở mọi size | `grade` tự sửa trên size gốc trước khi nhảy (báo cáo ghi từng chỗ) |
| LỖI: gai nhọn thật, đường viền tự cắt vòng lớn, dấu bấm giữa chi tiết | không tự sửa được mà không đổi dáng | sửa trong CAD rồi chạy lại |
| LỖI: POM không đo được trên size gốc | map sai | sửa map |
| Cảnh báo: size gốc lệch thông số X | rập gốc của khách sai X | báo người dùng; nhảy size giữ nguyên size gốc, các size khác mang cùng độ lệch đó |
| Cảnh báo: đường may size gốc lệch | hai cạnh may không bằng nhau ở size gốc | xem lại map (cử động) hoặc rập |
| Cảnh báo: chi tiết không có POM / đường may | chi tiết này sẽ không nhảy | thêm POM hoặc đường may nối với chi tiết đã nhảy |
| Ghi chú: POM của khách không có trong map | không đo, không điều khiển khi nhảy | thêm vào map nếu đo được trên rập |

Sau đó **hỏi người dùng có muốn nhảy size không**, và dừng lại chờ.

## 4. `grade`: nhảy size theo bảng thông số

```bash
python scripts/datpm.py grade rap.dxf --spec thongso.xlsx --map pom_map.json [--base M]
```

Chỉ chạy khi người dùng đồng ý. Lệnh:
- dừng nếu kiểm tra trước khi nhảy còn LỖI (`--force` chỉ khi người dùng nói rõ);
- có RUL của khách: **giữ bước nhảy RUL**, size nào lệch thông số mới chỉnh, chỉnh ít quy tắc nhất; bảng "Quy tắc đã chỉnh" chỉ ra quy tắc nào của khách sai (`--regrade` để nhảy lại hoàn toàn theo thông số);
- không có RUL: nhảy mọi size của bảng thông số từ size gốc (hoặc `--grade-sizes S,L,XL`), giữ dáng size gốc;
- ghi rập làm việc `<tên>_DATPM.dxf` + `.rul` (ghi đè nếu đã có; có RUL khách thì chính là file của khách, chỉ đổi số trong RUL), quy tắc chỉ ở điểm cần (góc đường cắt, hai đầu đường nội bộ, lỗ khoan, điểm mà CAD dời tỷ lệ sẽ lệch); điểm cong không có quy tắc;
- **đọc lại chính file đó như CAD dựng các size, so từng điểm mọi size** với rập đã tính (nhật ký ghi "đọc lại khớp từng điểm mọi size, lệch lớn nhất … mm"; không khớp là LỖI), rồi đo mọi size;
- từ chối ghi rập mất nhảy size (chỉ còn size gốc, hoặc mọi size bằng size gốc): `GradingLost`;
- ghi báo cáo có các mục: kiểm tra trước khi nhảy, bảng size × chi tiết (số vòng lặp, góc đổi nhiều nhất, POM chưa đạt), kiểm tra dáng, so sánh thông số.

Chạy lại `grade` sau khi đổi map hoặc bảng thông số: nhảy lại từ size gốc của rập làm việc, vẫn một file.

## 5. `check`: đo lại bất cứ lúc nào

```bash
python scripts/datpm.py check rap.dxf --spec thongso.xlsx --map pom_map.json
```

Đo rập làm việc (đã nhảy, đã đổi tên). Khách gửi rập đủ size hoặc size gốc + `.rul` cùng tên: lệnh tự dựng đủ size từ RUL.

## 6. `rename`: đổi tên chi tiết

```bash
python scripts/datpm.py rename rap.dxf [--name-map ten.json]
```

Đổi tên trong rập làm việc (đã nhảy hoặc chưa), ghi đè cùng file. Map viết bằng tên cũ vẫn chạy.

## 7. Giao sản xuất

- Rập: `out/<tên>_DATPM.dxf` + `out/<tên>_DATPM.rul`, để chung thư mục khi import vào CAD. Mỗi rập là một chi tiết, các size lồng nhau.
- Báo cáo: `out/BAO_CAO_KIEM_TRA.xlsx`, sheet `So sanh thong so` (khách / rập / lệch theo từng size, inch phân số nếu bảng thông số là inch).
- Nhật ký: `out/NHAT_KY.md`. Lần ghi cuối phải có "đọc lại khớp từng điểm mọi size".
- Mở trong CAD thấy khác hình báo cáo (đường nội bộ toả ra, góc kéo dài, chỉ có size gốc): xem `troubleshooting.md`. Không tự sửa file, không xoá nhảy size.
- Checklist: `production-checklist.md`.

Mã thoát: 0 = đạt, 1 = chưa đạt, 2 = lỗi đầu vào (file, đơn vị, map).
