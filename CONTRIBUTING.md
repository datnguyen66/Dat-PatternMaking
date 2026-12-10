# Đóng góp

Skill này mạnh lên nhờ file thật từ nhà máy: mỗi hệ CAD xuất DXF hơi khác nhau, mỗi khách có kiểu bảng thông số riêng. Bạn có thể đóng góp mà không cần viết code.

## Nguyên tắc dữ liệu

- **Không đưa file của khách hàng vào repo.** Rập, bảng thông số và tech pack là tài sản của khách. Chỉ đóng góp file **tự tạo** (rập tập, mã hàng nội bộ đã được phép), hoặc mô tả khác biệt bằng lời và một đoạn DXF rút gọn đã xoá tên khách, mã hàng, logo.
- Đóng góp số liệu tham khảo (dung sai, cử động, bước nhảy) phải kèm nguồn: sách, tiêu chuẩn, quy định công khai của nhãn hàng. Nếu là thực hành nhà máy thì ghi rõ "thực hành".

## Các kiểu đóng góp

| Bạn có | Bạn gửi | Ở đâu |
|---|---|---|
| DXF từ một hệ CAD mà engine đọc sai (sai đơn vị, thiếu mảnh, sai size, bấm lệch) | đoạn DXF rút gọn + kết quả `inspect` + đúng ra phải thế nào | issue, nhãn `dxf` |
| Bảng thông số engine đọc sai cột/dòng | file CSV mẫu đã xoá dữ liệu khách, giữ nguyên bố cục | issue, nhãn `spec` |
| Map đo POM cho một loại sản phẩm (sơ mi, jeans, áo khoác, đồ lót…) | `templates/pom-map-<loại>.template.json` | pull request |
| Quy tắc nhảy mẫu cho một loại sản phẩm | `templates/grade-rules-<loại>.template.json` + giải thích trong `references/grading.md` | pull request |
| Số liệu tham khảo (dung sai, cử động) có nguồn | sửa `references/*.md`, thêm nguồn vào `CREDITS.md` | pull request |
| Sửa lỗi / tính năng engine | code + test | pull request |

## Quy tắc cho code

- **Chỉ thư viện chuẩn Python 3.9+** trong `scripts/`. Thư viện ngoài chỉ dùng trong công cụ phát triển, không bắt buộc.
- Mọi đơn vị bên trong engine là **mm**. Quy đổi ở biên (đọc file, báo cáo).
- Mỗi sửa lỗi kèm một test trong `skills/dat-pattern-making/tests/test_datpm.py`. Chạy:
  ```bash
  python skills/dat-pattern-making/scripts/datpm.py selftest
  ```
- Không đổi ý nghĩa các khoá JSON hiện có (map, rules, moves). Thêm khoá mới với giá trị mặc định giữ hành vi cũ.
- Cập nhật tài liệu (`SKILL.md`, `references/`) cùng lúc với code.
- Nếu đổi `tests/make_example.py`, chạy lại nó để cập nhật `examples/basic-tee/`.

## Báo lỗi tốt

1. Lệnh đã chạy (đầy đủ tham số).
2. Kết quả `inspect` / `spec` / `check` (phần liên quan).
3. Kết quả đúng phải là gì, và bạn biết bằng cách nào (đo trong CAD, đo trên áo, bảng của khách).
4. Hệ CAD và phiên bản đã xuất file, tuỳ chọn xuất (AAMA hay ASTM, đủ size hay gốc + RUL, đơn vị).
