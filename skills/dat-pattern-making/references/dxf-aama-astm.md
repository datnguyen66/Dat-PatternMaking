# DXF AAMA / ASTM cho rập may: những gì engine đọc và ghi

DXF là định dạng trao đổi của AutoCAD. Ngành may dùng hai quy ước trên nền DXF để trao đổi rập giữa các hệ CAD:
- **AAMA DXF** (American Apparel Manufacturers Association, AAMA-292).
- **ASTM D6673** ("Standard Practice for Sewn Products Pattern Data Interchange: Data Format"). Phiên bản 10 dựa trên DXF R13. Tiêu chuẩn đã bị ASTM rút (withdrawn) năm 2019 nhưng vẫn là định dạng trao đổi phổ biến nhất.

Hai quy ước giống nhau về ý tưởng: **mỗi mảnh rập là một BLOCK**, thông tin tách theo **layer đánh số**. Chúng khác nhau ở vài số layer và cách ghi mã điểm. Engine đọc được cả hai, kể cả file "DXF thường" (không block, layer đặt tên).

## Layer theo ASTM D6673

| Layer | Nội dung | Engine dùng |
|---|---|---|
| 1 | Đường cắt (piece boundary) + chữ thông tin mảnh và mã kiểu | đường viền mảnh, chữ |
| 2 | Điểm góc (turn points) của layer 1, 8, 11, 14 | đánh dấu điểm TURN |
| 3 | Điểm cong (curve points) | — |
| 4 | Bấm (V-notch, slit-notch) | bấm |
| 5 | Đường tham chiếu nhảy size (grade reference) | — |
| 6 | Đường đối xứng / gập vải (mirror line) | đường gập |
| 7 | Canh sợi (grain line) | hệ trục đo |
| 8 | Đường trong (internal lines), không cắt | dời theo khi nhảy size |
| 9 / 10 | Đường tham chiếu sọc / caro | — |
| 11 | Khoét trong (internal cutouts) | dời theo khi nhảy size |
| 12 | (bỏ trống) | — |
| 13 | Lỗ khoan / dấu đục (drill holes) | kiểm tra nằm trong mảnh |
| 14 | Đường may (sew line) | **đo thành phẩm** |
| 15 | Chữ chú thích (annotation) | chú thích |
| 80 / 81 / 82 / 83 | Bấm chữ T / castle / check / U | bấm (ghi loại) |
| 84–87 | Đường kiểm tra chất lượng cho layer 1, 8, 11, 14 | bỏ qua |

Layer 0 không dùng. Theo ASTM, layer phải **đặt bằng số**, không bằng tên. Nhiều CAD vẫn xuất tên (CUT, SEAM…): engine nhận diện tên thông dụng; tên lạ thì dùng `--layer-map`.

Nguồn bảng layer: tài liệu định dạng DXF ASTM của dự án Patro (tóm tắt ASTM D6673-10). Xem `CREDITS.md`.

## Chữ trong block (piece system text)

Mỗi block có các dòng `Khoá: giá trị` (TEXT hoặc MTEXT, thường trên layer 1):

| Khoá | Ý nghĩa | Bắt buộc |
|---|---|---|
| `Piece Name:` | tên mảnh | có (ASTM: chỉ trường này bắt buộc) |
| `Size:` | size của block (bắt buộc trong bộ nhảy size đủ size) | trong bộ nhảy |
| `Quantity:` | số lượng cắt (ví dụ `2` hoặc `1,1` cho một cặp trái–phải) | nên có |
| `Material:` / `Category:` | mã vải / nhóm (vỏ, lót, keo) | nên có |
| `Annotation:` | ghi chú sản xuất | — |
| `Rotation:` / `Fold` / `Flip` / `Tilt` | hướng giác sơ đồ | — |

Chữ mức mã hàng (style system text, thường ở ENTITIES): `Style Name:`, `Sample Size:` (size gốc), `Grade Rule Table:`, `Units: METRIC|ENGLISH`, `Creation Date:`, `Author:`.

Engine đọc các khoá trên, không phân biệt hoa/thường. Chiều dài tên mảnh tối đa khác nhau tuỳ CAD (có nơi 8 ký tự, có nơi 20): giữ tên ngắn, không dấu, không khoảng trắng thừa.

## Điểm nhảy size và file RUL

- Trong DXF, điểm nhảy được đánh dấu bằng **TEXT bắt đầu bằng `#`, đặt đúng toạ độ điểm, trên layer của điểm đó**, ví dụ `# 12` (ASTM D6673, mục Grade Rule Identifier Text). Theo ASTM, điểm không dời vẫn cần một quy tắc tăng trưởng bằng 0.
- Nhãn gắn cho điểm nào: engine đọc như CAD. Nhãn trên layer 1/2/3 → điểm đường cắt gần nhất; layer 4 (và 80–83) → bấm; **layer 8 → điểm đường nội bộ; layer 13 → lỗ khoan; layer 14 → điểm đường may**. Nhãn trên layer khác (0, chữ) → điểm gần nhất của bất kỳ loại nào. Mọi điểm cùng loại trùng chỗ đều nhận nhãn (đường nội bộ vẽ bằng nhiều LINE có đầu mút trùng nhau).
- Điểm đường nội bộ / lỗ khoan / đường may **có quy tắc riêng** dời đúng theo quy tắc đó. Không có quy tắc: điểm đường nội bộ nằm giữa hai điểm có quy tắc của cùng đường thì dời tỷ lệ dọc đường; đường may dời tỷ lệ giữa các điểm có quy tắc của nó; nằm trên điểm đường cắt hoặc bấm thì đi theo điểm đó; còn lại đi theo đường cắt quanh nó (nội suy theo khoảng cách). Khi ghi file, engine luôn đặt quy tắc ở hai đầu đường nội bộ và ở lỗ khoan, nên không còn điểm nào phải để CAD đoán.
- Ghi file (định dạng ASTM): quy tắc **chỉ ở điểm cần**, mỗi nhãn trên layer của điểm: góc đường cắt, hai đầu + góc đường nội bộ, lỗ khoan, góc đường may, và điểm nào mà CAD dời tỷ lệ sẽ lệch quá `--rule-tol` (0,05 mm). Điểm cong và bấm nằm đúng tỷ lệ không có nhãn: CAD dời chúng tỷ lệ theo chiều dài. Gắn nhãn cho mọi điểm làm CAD biến mọi điểm thành điểm nhảy (Modaris hiện ô vuông ở từng điểm, rập nặng, sửa dáng khó). Các điểm **nhảy giống hệt nhau dùng cùng một số quy tắc**: hai nhãn khác số tại một chỗ là nguyên nhân CAD gắn nhầm quy tắc.
- **Đọc lại sau khi ghi**: mỗi lần ghi, file vừa xuất được đọc lại và dựng các size như CAD, rồi so **từng điểm mọi size** với rập đã tính (≤ 0,15 mm). Không khớp → LỖI, rập CHƯA ĐẠT.
- **File .RUL** là bảng quy tắc dạng ASCII:

```
ASTM/D6673/10
UNITS: METRIC
GRADE RULE TABLE: BASIC-TEE
NUMBER OF SIZES: 4
SIZE LIST: S M L XL
SAMPLE SIZE: M
RULE: DELTA 1
0.00,0.00 0.00,0.00 0.00,0.00 0.00,0.00
RULE: DELTA 2
-10.00,0.00 0.00,0.00 10.00,0.00 25.00,0.00
END
```

- Mỗi quy tắc liệt kê (dx, dy) cho từng size theo `SIZE LIST`, **so với size gốc** (size gốc = 0,0). METRIC: mm, 2 chữ số thập phân. ENGLISH: inch, 4 chữ số thập phân.
- Một số hệ CAD xuất quy tắc **theo từng bước** (size → size kế tiếp). Engine cảnh báo khi chênh lệch của size gốc khác 0,0. Nếu nghi ngờ, đo bằng `check` rồi so với bảng thông số.

Hai kiểu giao rập đã nhảy:
1. **Graded nest / all sizes:** mọi size, mỗi size một block có `Size:`. Đọc trực tiếp, không cần RUL. Dễ kiểm tra nhất.
2. **Base + RUL:** size gốc có điểm `# n` + file RUL. Đặt `.rul` cùng tên cạnh `.dxf`: mọi lệnh tự dựng đủ size (hoặc `--rul file.rul`). `grade` ghi rập ra kiểu này; nếu khách gửi kiểu này thì rập xuất ra là chính file của khách (DXF giữ nguyên, RUL giữ tiêu đề, số hiệu và cách ghi số), chỉ đổi số của quy tắc cần chỉnh. Một quy tắc khách dùng chung cho điểm đường cắt và điểm đường nội bộ mà nay phải dời khác nhau thì được tách (số mới, nhãn đổi đúng layer của điểm).

Nguồn: ASTM D6673-10 (đã rút năm 2019, các CAD vẫn dùng), tài liệu định dạng DXF-ASTM của Patro, hướng dẫn import của Optitex (RUL cùng tên cùng thư mục, bỏ chọn "Don't build Sizes", đường may có thể vào thành đường nội bộ).

## Đơn vị của file xuất ra

- Khách gửi RUL: file xuất ra dùng **đúng đơn vị và cách ghi RUL của khách** (kể cả khi phải ghi theo định dạng của skill).
- Không có RUL của khách: mặc định **ENGLISH (inch, 5 chữ số thập phân, sai số < 0,001 mm)**. `UNITS: METRIC` không chắc chắn giữa các CAD (ASTM dùng mm, một số hệ CAD hiểu là cm), lẫn đơn vị làm các size nhảy xa gấp 10 lần. `--out-units mm` để ghi mm.
- Sau khi import, so bảng quy tắc của CAD với mục "Đối chiếu sau khi import vào CAD" trong báo cáo.

## Đơn vị

Thứ tự engine xác định đơn vị:
1. `--units` do người dùng chỉ định.
2. Chữ `Units: METRIC` (mm) / `ENGLISH` (inch) trong file.
3. Biến header `$INSUNITS`: 1 = inch, 4 = mm, 5 = cm.
4. Đoán theo kích thước mảnh. Kết quả kèm chữ "CHECK": phải xác nhận với người dùng.

AutoCAD và nhiều phần mềm không ghi đơn vị; DXF chỉ có con số. Nhầm inch/cm cho sai số 2,54 lần, nhầm mm/cm cho sai số 10 lần: luôn đối chiếu với một kích thước biết trước (chiều dài thân áo, ô 10 cm).

## Thực thể DXF được đọc

POLYLINE/VERTEX (kể cả cung bulge), LWPOLYLINE (kể cả bulge), LINE (tự nối các đoạn liền nhau thành đường viền), ARC, CIRCLE (lỗ khoan), POINT, TEXT, MTEXT (bỏ mã định dạng), SPLINE (theo điểm điều khiển, hoặc đường cong qua các điểm fit), INSERT (block; tỷ lệ khác 1 được áp dụng và cảnh báo), ATTRIB. Không đọc DXF nhị phân. Không đọc ELLIPSE, HATCH, 3D.

File không có block: mỗi đường viền khép kín trên layer đường cắt là một mảnh; các thực thể khác gán cho mảnh chứa chúng.

## Ghi chú khi xuất DXF từ các hệ CAD

Tên lệnh thay đổi theo phiên bản; đây là gợi ý để hỏi đúng người, đúng tuỳ chọn:
- **Gerber AccuMark:** xuất AAMA hoặc ASTM; chọn xuất mọi size hoặc size gốc + bảng quy tắc. Đơn vị theo vùng làm việc (storage area).
- **Lectra Modaris:** xuất DXF AAMA/ASTM. Chú ý tên layer và chữ chú thích có thể khác chuẩn; dùng `--layer-map` nếu cần.
- **Optitex, Tukatech, Browzwear, CLO3D:** đều có xuất DXF-AAMA/ASTM. CLO3D xuất đường may và đường cắt; kiểm tra có layer 14 không.
- **Valentina / Seamly2D:** có xuất DXF AAMA/ASTM (mảnh, đường may, bấm, chữ cắt).
- **AutoCAD / Illustrator:** DXF thường, không chuẩn AAMA: cần layer map, chữ tên mảnh và size, đơn vị chỉ định bằng `--units`.

Engine ghi DXF R12 ASCII theo cấu trúc AAMA (block, layer số, chữ `Piece Name/Size/Quantity/Material`, bấm trên layer 4 kèm khe 4 mm, canh sợi layer 7, đường may layer 14, điểm góc layer 2, điểm cong layer 3). File đã được đọc lại bằng thư viện ezdxf, không có lỗi kiểm tra. **Lần đầu giao cho một hệ CAD mới, mở thử để xác nhận** đơn vị, tên mảnh, số lượng, bấm.
