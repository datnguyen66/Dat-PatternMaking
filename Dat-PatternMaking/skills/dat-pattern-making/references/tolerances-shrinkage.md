# Dung sai, co rút, đường may

## 1. Hai loại dung sai

| | Dung sai khách hàng (garment tolerance) | Dung sai rập (pattern tolerance) |
|---|---|---|
| Áp dụng cho | áo thành phẩm khi QC đo | rập trước khi cắt |
| Ai đặt | khách (trong spec) | nhà máy / thợ rập (`pattern_tolerance`, `ptol`) |
| Độ lớn | ±0,5–2 cm tuỳ POM | chặt hơn nhiều: ±0,1–0,3 cm |
| Vì sao | may, là, giặt cộng thêm sai số | rập là nguồn chuẩn, không được tiêu hết dung sai của khách |

Trạng thái trong báo cáo: OK (≤ dung sai rập), WARN (vượt dung sai rập, còn trong dung sai khách), FAIL (vượt dung sai khách).

Gợi ý `pattern_tolerance`: ±0,2 cm (≈ 1/16"–1/8") cho POM nhỏ hơn 50 cm, ±0,3 cm cho POM lớn (vòng, dài). POM chi tiết (hạ cổ, măng sét, túi, nẹp) dùng `ptol` 0,1 cm.

## 2. Dung sai khách hàng thông dụng (tham khảo)

Không có tiêu chuẩn chung bắt buộc. Mỗi khách có bảng riêng, và bảng của khách luôn thắng. Các nguồn công khai (xem `CREDITS.md`) cho các mức thường gặp:

| Nhóm POM | Hàng dệt thoi (woven) | Hàng dệt kim (knit) |
|---|---|---|
| Vòng ngực/eo/mông/lai (nửa vòng) | ±1/2" (≈ ±1,3 cm); cao cấp ±1/4–3/8" | rộng hơn woven ~0,5–1 cm |
| Vòng đầy đủ | gấp đôi mức nửa vòng | |
| Dài áo, dài tay, dài quần | ±1/2" (±1–1,3 cm) | ±1/2–3/4" |
| Rộng vai, ngang ngực/lưng | ±1/4–3/8" (±0,6–1 cm) | |
| Cổ, nẹp, măng sét, cạp, túi | ±1/8–1/4" (±0,3–0,6 cm) | |

Vì nửa vòng và cả vòng khác nhau gấp đôi, khi khách ghi dung sai cho "Chest circumference" thì dung sai của "1/2 Chest" là một nửa.

## 3. Co rút (shrinkage)

Rập sản xuất phải **lớn hơn** thông số theo % co của vải (và của keo/mex, giặt, wash, in nhiệt…), để sau khi co thì đúng thông số.

- Co **dọc** (warp, length): theo canh sợi dọc → POM `dir: "warp"` (dài áo, dài tay, đáy, giàng).
- Co **ngang** (weft, width): POM `dir: "weft"` (ngực, eo, mông, vai, cửa tay).
- POM chéo hoặc cong (vòng nách, vòng cổ): `dir: "both"` (trung bình) hoặc `shrink` riêng.

Hai cách tính, khai báo `shrinkage.method`:

| Cách | Công thức | Ví dụ 100 cm, co 5% |
|---|---|---|
| `multiply` (mặc định, thông dụng ở nhà máy) | rập = TP × (1 + s) | 105,0 cm |
| `divide` (chính xác: sau khi co còn đúng TP) | rập = TP ÷ (1 − s) | 105,26 cm |

Hỏi nhà máy hoặc khách dùng cách nào; với co lớn (≥ 5%), chênh lệch giữa hai cách đáng kể.

**Đo co rút**: thử mẫu vải 50 × 50 cm, kẻ ô, giặt/là theo quy trình thật, đo lại: s = (trước − sau) / trước. Lấy riêng dọc và ngang, cho từng lô vải và màu (vải nhuộm khác màu co khác nhau).

Khi kiểm rập **đã cộng co**, khai báo `shrinkage` để engine so đúng. Khi kiểm rập **chưa cộng co** (rập thành phẩm, net pattern), để 0. Hỏi rõ khách giao loại nào.

## 4. Đường may (seam allowance)

Thông số đo trên áo thành phẩm, tức trên đường may. Rập sản xuất có đường cắt = đường may + đường may (seam allowance).
- File có layer 14 (đường may): engine đo trực tiếp trên đó (`line: "sew"`).
- File không có layer 14: hoặc khai báo `seam_allowance` (đều trên mảnh, engine offset vào trong), hoặc đo trên đường cắt với `minus` (đơn vị map) cho từng đầu.

Đường may thông dụng (tham khảo, theo máy và loại đường may): vắt sổ 4 chỉ 0,7–1 cm; may can rẽ 1–1,5 cm; may cuốn (flat-felled) 1–1,5 cm; lai gấp 2,5–4 cm; lai áo thun (coverstitch) 2–2,5 cm; tra cổ 0,6–1 cm; đường gập vải 0. Lệnh `check` in đường may ước tính từng cạnh của size gốc (mục INFO) để soát với quy định của nhà máy.

## 5. Các hao hụt khác (không do engine tính)

- **Hao do may (take-up)**: đường may chần, may cuốn, mí làm ngắn vải 0,1–0,3 cm mỗi đường.
- **Hao do lật vải (turn of cloth)**: cổ, nẹp, ve áo dày: 0,1–0,3 cm.
- **Keo/mex co nhiệt**: 0,5–1,5% ở mảnh ép keo.

Khi có những hao hụt này, khách hoặc nhà máy thường quy định cộng thêm trên rập. Khai báo bằng `add` trong POM, kèm `note`.
