# Làm sạch rập và hiệu chỉnh tự động về thông số

Tài liệu cho `datpm.py review`, `datpm.py repair`, `datpm.py fix`, và các tuỳ chọn `--repair`, `--fit`, `--fix-base` của `datpm.py grade`.

## 0. Nguyên tắc: kiểm tra trước, sửa khi được đồng ý

1. `review` chỉ kiểm tra. Nó xuất `BAO_CAO_KIEM_TRA.md/.xlsx` với đề xuất sửa (máy tính thử, **không áp dụng**) và câu hỏi cho người dùng.
2. Người dùng chọn. Khi đó mới chạy `fix ... --confirm`. Không có `--confirm` thì `fix` chỉ in đề xuất, không ghi file.
3. **Size gốc bị khoá mặc định** trong `fix` và `grade --fit`: chỉ đề xuất, không sửa. Chỉ sửa khi người dùng cho phép rõ ràng (`--fix-base`).
4. `grade` mặc định chỉ cộng bước nhảy. `--repair` và `--fit` là tuỳ chọn, dùng khi người dùng đồng ý.
5. File gốc không bao giờ bị ghi đè; kết quả ghi vào thư mục `--out`.

## Vì sao cần

Nhảy size là **cộng bước nhảy vào size gốc**. Nếu size gốc đúng, kết quả đúng. Nhưng rập khách gửi hay có lỗi:

| Lỗi của rập gốc | Hậu quả khi chỉ cộng bước nhảy |
|---|---|
| Size gốc lệch thông số (ngực +0,8 cm, dài −0,5 cm…) | **mọi size** lệch đúng bằng đó |
| Sườn trước/sau không bằng nhau, đầu tay không khớp nách | mọi size đi đường may không khớp |
| Điểm trùng, gai nhọn (đường viền đi ra rồi quay lại), vòng tự cắt nhỏ | đường các size cắt chéo nhau trong bộ nhảy, góc bị gãy |
| Bấm nằm lệch khỏi đường cắt, bấm trùng | số bấm khác nhau giữa các size, bấm trôi |
| Điểm góc không có quy tắc nhảy | góc đó bị nội suy, hình dạng không kiểm soát |
| Tên chi tiết tiếng Trung đọc sai bảng mã (`Ç°Æ¬` thay vì 前片) | tên hỏng trong file xuất |

Engine xử lý theo hai tầng: **làm sạch** (sửa lỗi hình học mà không đổi hình dáng) và **hiệu chỉnh** (dời điểm nhảy cho đến khi đo đúng thông số).

## 1. Làm sạch (`repair`, hoặc `--repair` trong `grade` và `fix`)

Những gì được sửa tự động (dòng `FIXED` trong báo cáo):

- **Điểm trùng** (cách nhau ≤ 0,02 mm). Nếu một trong hai là điểm góc thì giữ điểm góc.
- **Gai nhọn**: góc trong < 2°, tức đường viền đi ra rồi quay lại gần như trùng đường cũ.
- **Vòng tự cắt nhỏ** (diện tích ≤ 25 mm²): cắt bỏ vòng, giữ giao điểm.
- **Bấm lệch** 0,3–5 mm khỏi đường cắt: đưa về đúng đường cắt. **Bấm trùng** (cách nhau < 0,3 mm): bỏ bớt một.
- Điểm trùng và gai trên đường may (layer 14).

Những gì **không** tự sửa (dòng `FAIL`, phải sửa trong CAD rồi xuất lại):

- Vòng tự cắt lớn: đây là lỗi vẽ, máy không đoán được hình đúng.
- Bấm cách đường cắt > 5 mm: sai layer hoặc sai mảnh.
- Thiếu canh sợi: không có hệ trục đo và hướng nhảy.

Với bộ rập đã nhảy sẵn, một điểm chỉ bị bỏ khi nó hỏng ở **mọi size**. Nhờ vậy các size vẫn có cùng số điểm (nhảy điểm-đối-điểm). Điểm chỉ hỏng ở vài size được báo `WARN`.

Bỏ điểm làm **số thứ tự điểm thay đổi**. Engine tự đánh số lại các điểm `{"vertex": n}` trong map (in ra dòng `map: FRONT.SNP: vertex 15 is now 13`). Lệnh `repair --map` ghi map mới ra `pom_map_repaired.json`. Từ đó, viết map theo số điểm của file **đã làm sạch** (chạy `points` trên `repaired.dxf`).

## 2. Hiệu chỉnh về thông số (`fix --confirm`, và `grade --fit`)

Với **từng size** có POM hoặc đường may vượt dung sai (size nằm trong mọi dung sai được giữ nguyên tuyệt đối):

1. Đo mọi POM có giá trị trong bảng thông số. Giá trị mong muốn = thông số × co rút. Đi mọi đường may khai báo trong map.
2. Tính ảnh hưởng của từng điểm được phép dời lên từng POM và từng đường may (đạo hàm số).
3. Giải bài toán bình phương tối thiểu có giảm chấn (Levenberg–Marquardt) để mọi POM về đúng thông số và mọi đường may khớp. Sai lệch được tính theo tỉ lệ dung sai của từng POM.
4. Đường cong giữa các điểm góc đi theo tỷ lệ, như khi nhảy size. Đường may, bấm và canh sợi đi theo.
5. Lặp cho đến khi mọi POM và đường may lệch ≤ 25 % dung sai (tham số `--fit-goal`), thường sau 1–3 vòng.

Size nào đã đúng thì **không bị đụng tới**.

### Điểm nào được dời

| Trường hợp | Điểm được dời |
|---|---|
| `grade` (có quy tắc nhảy) hoặc `fix --rules g.json` | mọi điểm có quy tắc, **chỉ theo trục mà quy tắc nhảy**: `dx: 0` thì không dời ngang (giữa trước gập vải giữ nguyên trên đường gập), `dy: 0` thì không dời dọc |
| map có khối `fit.move` | đúng các điểm và trục khai báo |
| còn lại | mọi điểm có tên trong map, cả hai trục, trừ trục cắt ngang đường gập (mirror) |

Một điểm định nghĩa không phải là đỉnh của đường viền (`between`, `offset`…) thì không dời được, và được ghi trong phần ghi chú.

### Chọn mảnh nào để sửa

Khi một POM đo trên nhiều mảnh (1/2 ngực = thân trước + thân sau), nhiều cách sửa cho cùng một kết quả. Engine chọn như sau:

- **Bộ rập nhiều size** (`fix` trên rập đã nhảy): so mỗi điểm với vị trí "nhảy đều" suy ra từ các size **đã đúng thông số** bên cạnh. Mảnh nào nhảy giật (lệch > 2 mm so với vị trí nhảy đều) là mảnh bị sửa, mảnh đúng giữ nguyên. Ví dụ đã kiểm: thân trước size L lệch 6 mm ở nách, máy dời thân trước −5,5 mm, thân sau gần như không đổi.
- **Chỉ có size gốc** (`grade` từ một size): không có size nào để so, nên phần sửa được **chia đều** giữa các mảnh cùng ảnh hưởng tới POM đó, với tổng di chuyển nhỏ nhất. Báo cáo ghi rõ điều này. Nếu biết mảnh nào sai, khoá hoặc làm cứng các điểm còn lại rồi chạy lại.

### Khối `fit` trong map (tuỳ chọn)

```json
"fit": {
  "move":   {"FRONT": {"UA": "xy", "SIDE_HEM": "y"}, "SLEEVE": {"CAP_TOP": "y"}},
  "lock":   {"BACK": {"UA": "x"}},
  "weight": {"BACK": {"SP": 10}}
}
```

- `move`: danh sách điểm được dời và trục (`"x"`, `"y"`, `"xy"`). Nếu có khối này thì nó thay cho danh sách mặc định của trường hợp "còn lại".
- `lock`: bỏ trục khỏi điểm, ví dụ thân sau đã duyệt, không cho dời ngang nách.
- `weight`: độ cứng. Mặc định 1; 10 nghĩa là điểm này chỉ dời khi thật cần.
- Trong một POM hoặc một seam: `"fit": false` để không dùng nó làm mục tiêu (POM tham khảo, hoặc đường may cố ý lệch).

### Tham số dòng lệnh

| Tham số | Ý nghĩa | Mặc định |
|---|---|---|
| `--fit-goal 0.25` | dừng khi mọi POM/đường may lệch ≤ tỉ lệ này của dung sai | 0,25 |
| `--max-move 4` | một điểm dời tối đa bao nhiêu cm; vượt thì báo ghi chú (map sai hoặc rập quá xa thông số) | 4 cm |
| `--confirm` | `fix` áp dụng và ghi `fixed.dxf`; không có thì chỉ đề xuất | tắt |
| `--fit` | `grade` hiệu chỉnh các size đã nhảy | tắt |
| `--repair` | làm sạch rập trước | tắt |
| `--fix-base` | cho phép sửa cả size gốc | tắt (size gốc khoá) |
| `--base M` | size gốc (nếu file không ghi Sample Size) | |
| `--no-proposal` | review: bỏ bước tính đề xuất sửa (nhanh) | |
| `--time-limit 120` | review: số giây tối đa cho bước đề xuất (mặc định 120); grade/fix: không giới hạn nếu không ghi | kết quả một phần được ghi rõ |
| `--sizes-only L,XL` | `fix` chỉ sửa các size này | mọi size |

## 3. Đọc kết quả

Báo cáo có mục **Automatic correction (fit to spec)**:

| Cột | Nghĩa |
|---|---|
| Status | `OK` = đạt mục tiêu; `PARTIAL` = có POM/đường may không đạt được với các điểm cho phép dời; `NO MOVABLE POINT`, `NO TARGET` |
| Worst before / after | sai lệch lớn nhất trước và sau khi hiệu chỉnh |
| Bảng điểm đã dời | size, mảnh, tên điểm, số điểm, trục, khoảng dời. **Đây là danh sách sửa rập**; trình bày cho người dùng |

`cannot be reached`: không điểm nào được phép dời làm thay đổi POM đó (khối `fit` quá chặt), hoặc map đo sai chỗ. Đây là FAIL, phải xử lý.

Một điểm dời tới giới hạn `--max-move`: gần như chắc chắn **map đo sai** (nhầm nửa/cả vòng, sai điểm) hoặc nhầm đơn vị, không phải rập sai. Kiểm tra map trước.

## 4. Đảm bảo và giới hạn

- Sau hiệu chỉnh, toàn bộ rập được **đo lại độc lập** (POM, bước nhảy, đường may, mảnh, bộ nhảy). `Verdict: PASS` chỉ khi không còn FAIL/ERR. Kết luận luôn lấy từ lần đo lại này, không lấy từ bộ giải.
- `graded.rul` (và `fixed.rul`) được **đọc lại từ hình đã hiệu chỉnh**: size gốc + RUL dựng lại đúng từng size (sai số < 0,05 mm khi kiểm).
- Máy chỉ đảm bảo những gì có trong map: POM có thông số và đường may đã khai báo. Hình dạng không có POM (độ cong vòng cổ, độ xuôi vai nếu không đo) chỉ được giữ theo tỷ lệ. Map càng đủ POM và đường may thì hiệu chỉnh càng chắc.
- Hiệu chỉnh không thay được việc xem rập: đọc bảng điểm đã dời, mở `nest_<mảnh>.svg` hoặc DXF trong CAD, và may mẫu trước khi cắt hàng loạt.
