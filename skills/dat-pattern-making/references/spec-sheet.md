# Bảng thông số khách hàng: đọc, chuẩn hoá, soát lỗi

## Dạng thường gặp

| POM / Code | Description | Tol (-) | Tol (+) | XS | S | M | L | XL |
|---|---|---|---|---|---|---|---|---|
| A | 1/2 Chest 1" below armhole | 1/2 | 1/2 | 18 1/2 | 19 1/2 | 20 1/2 | 21 1/2 | 23 |
| B | Body length from HPS | 1/2 | 1/2 | 25 | 25 1/2 | 26 | 26 1/2 | 27 |

Biến thể: dung sai một cột (`+/-`, `±1/2`, `1`); cột "Grade" hoặc "Inc"; cột "How to measure"; dòng tiêu đề nhóm (BODY, SLEEVE); đơn vị ghi ở tiêu đề ("Measurements in inches"); nhiều sheet (mỗi sheet một giai đoạn: proto, fit, size set, PP); ô gộp.

## Engine đọc như thế nào

`datpm.py spec file.xlsx|.csv|.tsv|.json`:
- **Dòng size**: dòng *đầu tiên* có ≥ 2 nhãn size (XS…5XL, 2XL, số 0–60, 2T, 6M, 32R, W30L32, 75B…) và ≥ 60% số nhãn nhiều nhất. Nếu sai, dùng `--sizes S,M,L` hoặc `--header-row N`.
- **Cột vai trò** (theo tiêu đề, Anh/Việt): mã (`Code`, `POM`, `No`, `Mã`, `STT`), mô tả (`Description`, `Vị trí đo`), dung sai (`Tol`, `Dung sai`, `+/-`, `Tol (-)`, `Tol (+)`), ghi chú (`How to measure`, `Note`), bước nhảy (`Grade`, bỏ qua). Có hai cột chữ mà không có cột mã thì cột có giá trị ngắn hơn là mã.
- **Số**: `12 1/2`, `12-1/2`, `12½`, `3/8`, `12,5` (dấu phẩy thập phân), `12.5"`, `12.5 cm`. Ô trống, `-`, `N/A`, `x` = không có.
- **Dung sai**: `1/2`, `+/-1/2`, `±1`, `+1/-0.5`, hoặc hai cột riêng. Lưu thành (âm, dương).
- **Đơn vị**: tìm "inch", `"`, "(in)", "cm", "mm" trong 12 dòng đầu; có phân số thì là inch. Không xác định được thì giả định cm và **báo phải xác nhận**. Dùng `--unit` để chỉ định.
- **.xls (Excel 97-2003)**: không đọc được bằng thư viện chuẩn. Lưu lại thành .xlsx hoặc .csv.
- Nhiều sheet: `--sheet "Size Set"` hoặc số thứ tự.

Kết quả `spec.json` sửa tay được (ví dụ đổi mã, thêm dung sai) rồi dùng lại: `--spec spec.json`.

## Soát lỗi bảng thông số (spec check)

| Kiểm tra | Mức | Ý nghĩa |
|---|---|---|
| Bước nhảy đổi dấu (tăng rồi giảm) | FAIL | gần như chắc chắn gõ sai (đảo số, nhầm cột) |
| Bước nhảy khác thường so với trung vị | WARN | size break hợp lệ hoặc gõ sai: hỏi khách |
| Thiếu giá trị ở vài size | WARN | không kiểm/nhảy được size đó |
| Không có dung sai | INFO | dùng `--default-tol` |
| Dung sai rộng hơn bước nhảy | INFO | hai size liền nhau chồng dung sai |
| Mã trùng | WARN | đổi mã để phân biệt |

Ngoài ra, agent nên tự soát bằng kiến thức nghề:
- **Tương quan:** 1/2 ngực ≥ 1/2 eo với áo ôm; ngang ngực < 1/2 ngực; dài tay sơ mi nam theo size cổ…
- **Nửa / cả vòng:** "Chest" 100 với size M nữ là vòng đầy đủ; "Chest" 50 là nửa vòng. Mô tả và độ lớn phải khớp.
- **Bước nhảy so với tham khảo** (`grading.md` §10): rộng vai nhảy bằng ngực là bất thường.
- **Thông số giai đoạn nào:** proto, fit, PP. Dùng đúng sheet và đúng phiên bản (ngày sửa).

## Thông số thành phẩm ↔ rập

Giá trị rập dự kiến = thông số thành phẩm × co rút (xem `tolerances-shrinkage.md`). Engine tính tự động theo `shrinkage` và `dir` trong map. Đơn vị spec và đơn vị rập được quy đổi trong engine; báo cáo dùng `--unit` (mặc định là đơn vị spec).
