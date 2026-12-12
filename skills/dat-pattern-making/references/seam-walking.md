# Đi đường may (seam walking) và cử động (ease)

Hai cạnh may với nhau phải dài bằng nhau, hoặc chênh nhau đúng phần cử động đã định. Bấm (notch) trên hai cạnh phải trùng nhau. Kiểm tra trên **đường may**, ở **mọi size**.

## Cặp đường may cần đi

| Nhóm | Cặp | Chênh lệch thường gặp (tham khảo) |
|---|---|---|
| Áo | sườn trước ↔ sườn sau | 0 |
| | vai trước ↔ vai sau | 0; hàng dệt thoi có thể vai sau dài hơn 0,3–0,7 cm để ém (back shoulder ease) |
| | vòng nách (trước + sau) ↔ đầu tay | áo thun 0–1 cm; sơ mi 0,5–1,5 cm; áo blouse 1–2,5 cm; vest, áo khoác 2,5–4,5 cm |
| | vòng cổ ↔ chân cổ / bo cổ | chân cổ 0 (±0,2); bo dệt kim ngắn hơn 10–25% (ease âm) |
| | sườn tay trước ↔ sau | 0; tay hai mang có cử động khuỷu ở mang sau 0,5–1 cm |
| | cửa tay ↔ măng sét | theo số ly/xếp; không ly thì 0 |
| | thân ↔ bo lai / đáp / nẹp | 0, hoặc bo ngắn hơn theo tỷ lệ |
| Quần | sườn trước ↔ sau | 0 |
| | giàng trước ↔ giàng sau | 0–0,5 cm (giàng sau ngắn hơn, được kéo giãn) |
| | đáy trước + đáy sau (vòng đáy) | kiểm tra đường đáy liền mạch tại điểm giao giàng |
| | cạp thân ↔ cạp | 0–0,5 cm (thân có thể được ém nhẹ) |
| Váy, đầm | sườn, ráp mảnh, tra eo | 0 |
| Lót | lót ↔ vỏ tại đường tra | theo quy định (xếp ly giữa sau, dư lai) |

Các khoảng trên là thực hành thông dụng, không phải tiêu chuẩn. Cử động thật phụ thuộc vải (dày/mỏng, co giãn) và quy định của khách. Hỏi khi không rõ.

## Khai báo trong map

```json
"seams": [
  {"name": "Side seam", "a": {"piece": "FRONT", "from": "UA", "to": "SIDE_HEM", "line": "sew"},
   "b": {"piece": "BACK", "from": "UA", "to": "SIDE_HEM", "line": "sew"}, "ease": 0, "tol": 0.1},
  {"name": "Armhole / cap", "a": {"piece": "SLEEVE", "from": "UA_R", "to": "UA_L", "via": "CAP_TOP", "line": "sew"},
   "b": {"terms": [{"piece": "FRONT", "from": "UA", "to": "SP", "via": "ARM_MID_F", "line": "sew"},
                   {"piece": "BACK",  "from": "UA", "to": "SP", "via": "ARM_MID_B", "line": "sew"}]},
   "ease": {"XS": 1.0, "S": 1.0, "M": 1.2, "L": 1.2, "XL": 1.4}, "tol": 0.2, "notches": false}
]
```

- Chiều đi trên mỗi cạnh: `via` một điểm ở giữa đoạn (an toàn nhất), hoặc `dir`.
- `ease` theo size khi cử động tăng theo size.
- So bấm (`notches: true`, mặc định): cùng số bấm; khoảng cách từ đầu đường may tới từng bấm bằng nhau trong `notch_tol` (mặc định = max(tol, 1 mm)). Nếu cử động dồn trước bấm, khai báo `notch_ease` (mỗi bấm một giá trị).

## Đọc kết quả

- `Diff after ease` = A − B − ease. OK khi |diff| ≤ tol.
- Lệch ở mọi size như nhau: lỗi ở rập gốc.
- Lệch tăng dần theo size: quy tắc nhảy hai cạnh không khớp (ví dụ sườn trước nhảy dài nhưng sườn sau không).
- Bấm lệch nhưng tổng chiều dài đúng: dời bấm. Engine không dời bấm tự động; ghi đề xuất cho thợ rập hoặc sửa trong CAD.

## Đề xuất sửa

- Hai cạnh chênh d: chia đều mỗi cạnh d/2 nếu cả hai cùng lệch so với thông số; nếu một cạnh đúng thông số thì sửa cạnh kia.
- Sửa chiều dài đường cong (vòng nách, đầu tay) bằng cách dời điểm đầu cạnh (nách, đỉnh tay) theo hướng đo, trong CAD, rồi `check` đo lại cả POM lẫn đường may.
