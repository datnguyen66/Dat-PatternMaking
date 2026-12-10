# Đo POM trên rập: áo, quần, váy, áo khoác, dệt kim

Thông số khách hàng là **áo thành phẩm đo trên bàn** (flat, lay flat). Rập là **từng mảnh, thường là nửa thân, có đường may**. Mỗi POM phải được dịch thành phép đo trên các mảnh. Bảng dưới là cách dịch thông dụng. **Định nghĩa trong tech pack của khách luôn thắng**: đo cách nách bao nhiêu, đo thẳng hay theo đường cong, nửa hay cả vòng.

Viết tắt: TT = thân trước (FRONT), TS = thân sau (BACK), SNP/HPS = đầu vai cổ, SP = đầu vai, UA = nách sườn, CF/CB = giữa trước/sau. Ví dụ dùng `line: "sew"` (đo trên đường may).

## Nguyên tắc dịch từ áo sang rập

1. **Nửa hay cả vòng.** "1/2 Chest" (chest width) = bề ngang áo trải phẳng = nửa vòng. Rập TT gập vải (nửa TT) + rập TS gập vải (nửa TS) = **một phần tư vòng mỗi mảnh**. Vì vậy 1/2 ngực = rộng nửa TT + rộng nửa TS, không nhân 2. Vòng ngực đầy đủ thì nhân 2.
2. **Mảnh nguyên** (TT có nẹp, không gập): đo từ đường giữa trước, không đo từ mép nẹp. Dùng `minus` bằng phần nẹp/đinh (extension) hoặc đặt điểm CF bằng `offset`.
3. **Ly (dart), xếp ly (pleat), chun (elastic).** Đo vòng eo/cạp trên rập thì phải trừ phần ly: dùng nhiều `path` nối các đoạn giữa các chân ly, hoặc `minus` bằng bề rộng ly. Chun co: thông số "relaxed" là đo chun đã co, "extended" là kéo giãn. Rập là kích thước giãn hoặc vải phẳng, nên phải biết tỷ lệ co chun.
4. **Đo thẳng hay theo đường cong.** "Armhole straight" = `dist` SP→UA. "Armhole curved" (along curve) = `path`. "Front rise" thường đo theo đường cong (`path`) từ đầu cạp giữa trước tới đáy, **có tính hoặc không tính cạp**: phải xem tech pack.
5. **Cạp/lai/bo.** "Body length from HPS" của áo có bo lai = thân + bo (trừ đường may nối). "Outseam" của quần thường tính cả cạp. Cộng thêm term trên mảnh cạp/bo.
6. **Vị trí đo theo khoảng cách.** "2,5 cm (1") dưới nách", "X cm từ HPS", "X cm trên lai": dùng `width` với `at` và `dy`, hoặc điểm `intersect`/`along`. Khoảng cách dọc đo theo canh sợi; nếu tech pack đo dọc theo sườn thì dùng `along`.
7. **Đối xứng.** Tay áo nguyên: 1/2 bắp tay = bề rộng tay ở mức nách × 0,5. Rộng vai (across shoulder) = 2 × khoảng ngang từ CB tới SP trên TS.

## Áo (sơ mi, áo thun, polo, váy liền)

| POM | Cách đo trên rập (terms) | dir |
|---|---|---|
| 1/2 ngực, X cm dưới nách | `width` TT `at: UA, dy: -X` + `width` TS `at: UA, dy: -X` | weft |
| 1/2 eo, X cm từ HPS | `width` TT `at: SNP, dy: -X` + `width` TS (cùng mức), trừ ly nếu có | weft |
| 1/2 lai (sweep) thẳng | `dx` TT CF_HEM→SIDE_HEM + `dx` TS. Lai cong: `path` trên lai | weft |
| Dài áo từ HPS (thân trước) | `dy` TT SNP→CF_HEM (đo thẳng song song CF); nếu spec đo tới lai sườn: `dy` SNP→SIDE_HEM | warp |
| Dài áo giữa sau (CB length) | `dy` TS CB_NECK→CB_HEM (+ chân cổ/bo lai nếu spec tính) | warp |
| Rộng vai (across shoulder) | `dx` TS CB_NECK→SP, `factor: 2` (đo thẳng ngang) | weft |
| Dài vai (shoulder length) | `dist` hoặc `path` TT SNP→SP | weft |
| Ngang ngực (across front) X cm từ HPS | `width` TT `at: SNP, dy: -X`, `factor: 2` (từ nách tới nách) | weft |
| Ngang lưng (across back) | như trên trên TS | weft |
| Vòng nách cong | `path` TT UA→SP (`via` điểm giữa nách) + `path` TS UA→SP | both |
| Vòng nách thẳng | `dist` TT SP→UA (thường đo một bên trên áo) | both |
| Rộng cổ (neck width) đường may tới đường may | `dx` TT CF_NECK→SNP `factor: 2` (hoặc `dist` SNP trái → SNP phải nếu mảnh nguyên) | weft |
| Hạ cổ trước từ HPS | `dy` TT SNP→CF_NECK | warp |
| Hạ cổ sau | `dy` TS SNP→CB_NECK | warp |
| Vòng cổ (neck circumference) | (`path` TT SNP→CF_NECK + `path` TS SNP→CB_NECK) × 2 | both |
| Dài tay từ đỉnh tay | `dy` TAY CAP_TOP→HEM_CENTER (hoặc `path` dọc giữa tay) | warp |
| Dài tay từ CB (raglan, kimono) | `dx` TS CB→SP (hoặc tới cổ raglan) + dài tay | warp |
| 1/2 bắp tay, X cm dưới nách | `width` TAY `at: UA_R, dy: -X`, `factor: 0.5` | weft |
| 1/2 khuỷu (elbow) | `width` TAY ở mức khuỷu `factor: 0.5` | weft |
| 1/2 cửa tay (opening) | `dx` TAY HEM_L→HEM_R `factor: 0.5` (trừ xếp ly/xẻ nếu có) | weft |
| Cao đầu tay (cap height) | `dy` TAY UA_R→CAP_TOP | warp |
| Dài măng sét × cao | `dx`, `dy` trên mảnh măng sét | — |
| Cổ áo: dài chân cổ/lá cổ | `path` đường may cạnh tra cổ; cao giữa sau: `dy` | — |
| Nẹp, túi, xẻ | `dx`/`dy`/`dist` trên mảnh tương ứng; vị trí túi: `dy` từ HPS tới miệng túi (điểm trên internal line → dùng `offset`) | — |

## Quần, short

| POM | Cách đo | dir |
|---|---|---|
| 1/2 cạp (relaxed) | `path` cạp mảnh cạp `factor: 0.5`; hoặc trên thân: `path` cạp TT + cạp TS, **trừ ly** | weft |
| 1/2 mông X cm dưới cạp | `width` QT (quần trước) `at: CF_WAIST, dy: -X` + `width` QS | weft |
| Đáy trước (front rise) | `path` QT CF_WAIST→CROTCH `via` điểm giữa đáy (+ cao cạp nếu spec tính) | warp |
| Đáy sau (back rise) | `path` QS CB_WAIST→CROTCH | warp |
| 1/2 đùi X cm dưới đáy | `width` QT `at: CROTCH, dy: -X` + `width` QS (cùng mức) | weft |
| 1/2 gối, X cm dưới đáy | như đùi, ở mức gối | weft |
| 1/2 ống (leg opening) | `dx` QT HEM_IN→HEM_OUT + `dx` QS | weft |
| Dài giàng (inseam) | `path` QT CROTCH→HEM_IN | warp |
| Dài ngoài (outseam) | `path` QT SIDE_WAIST→HEM_OUT + cao cạp | warp |
| Cao cạp | `dy` mảnh cạp (`factor: 0.5` nếu cạp gập đôi) | warp |
| Miệng túi, đáp túi, baga, khoá | `dist`/`path` trên mảnh tương ứng | — |

Đáy (crotch) và giàng phải đi đường may: giàng trước = giàng sau (sau thường ngắn hơn 0–0,5 cm và được kéo giãn, tuỳ chất liệu); đường sườn trước = sau.

## Váy

| POM | Cách đo |
|---|---|
| 1/2 eo | `path` cạp/eo trước + sau, trừ ly |
| 1/2 mông X cm dưới eo | `width` trước + sau ở mức X |
| 1/2 lai (sweep) | `path` lai trước + sau (váy xoè đo theo đường cong) |
| Dài giữa trước / giữa sau | `dy` CF_WAIST→CF_HEM; `dy` CB |
| Xẻ (slit) | `dy`/`path` trên cạnh xẻ |

## Áo khoác, vest

Như áo, cộng thêm:
- **Ve áo, cổ:** dài ve (break point → điểm nhọn ve) `dist`; rộng ve; dài cổ dưới/cổ trên `path`.
- **Tay hai mang:** bắp tay = mang lớn + mang nhỏ ở mức nách (`width` mỗi mang); dài tay đo theo đường may sau tay hoặc giữa tay. Đi đường may: đường mang trước, mang sau có cử động khuỷu.
- **Lót:** lót thường rộng hơn vỏ (xếp ly giữa sau, dư lai): kiểm tra lót theo thông số riêng hoặc theo "vỏ + chênh lệch" (dùng `pom` + `add`).
- **Keo/mex (interfacing):** mảnh keo nằm trong mảnh vỏ, nhỏ hơn đường may 0,2–0,5 cm: kiểm tra bằng mắt trên SVG chồng hoặc bằng `dist`.

## Dệt kim (knit), đồ lót, đồ bơi

- Thông số thường đo **relaxed** (không kéo giãn). Rập dệt kim thường **nhỏ hơn** thông số khi chất liệu giãn nhiều (negative ease), và có co rút sau giặt rất lớn (3–8% chiều dọc). Khai báo `shrinkage` và hỏi tỷ lệ co dãn rập (stretch reduction) nếu nhà máy áp dụng. Khi đó dùng `add`/`factor` hoặc `shrink` âm cho POM liên quan, và ghi chú rõ.
- Bo (rib) cổ, tay, lai: thường ngắn hơn đường tra 10–25% để ôm. Kiểm tra bằng `seams` với `ease` âm (bo ngắn hơn) theo tỷ lệ khách hoặc nhà máy yêu cầu.

## Mẹo tránh sai

- Thử map trên size gốc: lệch đều và lớn (≈ 2 × đường may, ≈ ×2, ≈ ½) là dấu hiệu map sai.
- POM đo trên áo theo đường nghiêng (shoulder length, armhole straight) dùng `dist`, không dùng `dx`.
- Rập có canh sợi chéo (bias): hệ trục `grain` xoay theo canh sợi, nên `dy` = dọc canh sợi, không phải dọc thân áo. POM đo "dọc thân" trên mảnh chéo thì dùng `dist` giữa hai điểm, hoặc đặt `"frame": "dxf"` nếu file đã đặt thân thẳng đứng.
- Mảnh có nhiều đường may khép kín (mảnh ghép) hay đường gấp nẹp: engine lấy đường may khép kín lớn nhất. Kiểm tra trên SVG.
