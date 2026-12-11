# File quy tắc nhảy size (`grade.json`): đặc tả

```json
{
 "name": "STYLE-123",
 "unit": "cm",
 "base": "M",
 "sizes": ["XS", "S", "M", "L", "XL", "XXL"],
 "frame": "grain",
 "vars": {
   "AD": [0.5, 0.5, 0.5, 0.75, 0.75],
   "CH": "AD/2"
 },
 "points": { "FRONT": { "SNP": {"vertex": 13} } },
 "pieces": {
   "FRONT": {
     "points": { "SIDE_WAIST": {"vertex": 2} },
     "rules": {
       "CF_HEM":  {"dx": 0, "dy": 0},
       "UA":      {"dx": "A/2", "dy": "B - AD"},
       "SNP":     {"dx": "D/2", "dy": "B"},
       "SIDE_WAIST": {"dx": {"default": "W/2", "L-XL": 1.5}, "dy": "B - WL"}
     }
   }
 }
}
```

| Khoá | Ý nghĩa |
|---|---|
| `unit` | đơn vị của giá trị quy tắc. Bước nhảy POM của spec được đổi về đơn vị này |
| `base` | size gốc, phải có trong file rập (file chỉ có một size thì được coi là size gốc) |
| `sizes` | dãy size theo thứ tự nhỏ → lớn. Mặc định lấy từ spec. Có thể chỉ định bằng `--grade-sizes` |
| `frame` | `grain` (mặc định): dx ngang, dy dọc canh sợi của từng mảnh |
| `vars` | biến dùng trong biểu thức: số, danh sách theo bước, hoặc biểu thức (của POM và biến đứng trước) |
| `points` | định nghĩa điểm (cùng cú pháp với map đo), ghi đè/bổ sung cho `points` của map |
| `pieces.<tên>.rules` | quy tắc cho từng điểm đã đặt tên |

## Giá trị dx/dy

| Dạng | Ý nghĩa |
|---|---|
| `0.5` | 0,5 (đơn vị file) mỗi bước nhảy |
| `"A/2"` | nửa bước nhảy của POM A **ở bước đang tính** |
| `"B - AD"` | bước nhảy B trừ biến AD |
| `[0.5, 0.5, 0.75]` | một giá trị cho mỗi bước (n size → n−1 bước) |
| `{"default": "A/2", "L-XL": 1.5}` | biểu thức mặc định, ghi đè một bước bằng tên `size1-size2` |

Hàm cho phép: `min, max, abs, round, sqrt`. Biến `BREAK` = số thứ tự bước (0 = bước đầu tiên).

## Cách engine tính

1. Với mỗi bước k (size k → size k+1): đọc bước nhảy mọi POM của spec, tính `vars`, rồi tính dx, dy của từng điểm.
2. Cộng dồn từ size gốc: size lớn hơn cộng các bước ở giữa, size nhỏ hơn trừ đi.
3. Điểm có quy tắc (đỉnh hoặc bấm) dời đúng (dx, dy). Các đỉnh khác dời tỷ lệ theo chiều dài đường viền giữa hai điểm có quy tắc liền kề. Bấm không có quy tắc trượt theo tỷ lệ.
4. Đường may: góc đường may đi theo góc đường cắt tương ứng (cạnh song song); điểm cong đi theo tỷ lệ.
5. Đường trong (internal), lỗ khoan (drill): dời theo trung bình có trọng số khoảng cách. Canh sợi tịnh tiến, không xoay.
6. Đổi (dx, dy) từ hệ canh sợi về hệ trục file và ghi ra:
   - `graded.dxf` + `graded.rul` (mặc định, mọi lệnh ghi rập đều vậy: `fixed`, `repaired`, `adjusted`): size gốc, **mỗi đỉnh một số quy tắc** `# n`, bảng RUL ASTM với chênh lệch so với size gốc. Vì mọi đỉnh đều có quy tắc, CAD đọc vào tái tạo đúng từng size, không phụ thuộc cách CAD nội suy, và các size **lồng nhau trên một chi tiết** như rập gốc. Bấm cũng có quy tắc riêng khi mọi size có cùng số bấm. Mảnh có số điểm khác nhau giữa các size không ghi được bằng quy tắc: báo FAIL, sửa trong CAD.
   - `<tên>_tach_size.dxf`: mỗi mảnh × size là một block riêng. **Chỉ ghi khi người dùng yêu cầu** (`--split-sizes`).
   - `grade_report.json`: điểm đã có quy tắc, điểm góc chưa có quy tắc, bước nhảy tính được cho từng điểm.

## Lỗi thường gặp

| Thông báo | Nguyên nhân |
|---|---|
| `unknown name 'X'` | mã POM không có trong spec, hoặc spec đọc sai cột mã. Chạy `datpm.py spec` để xem mã |
| `'X' has no value on this size break` | spec thiếu giá trị ở một size |
| `base size M is not in the size list` | `base` không nằm trong `sizes` |
| `is not a vertex or a notch: rule ignored` | điểm đặt bằng `offset`/`between`; quy tắc phải gắn với đỉnh hoặc bấm |
| `turn points ... have no rule` | điểm góc chưa có quy tắc nên đã được nội suy. Thêm rule (kể cả 0, 0) |
