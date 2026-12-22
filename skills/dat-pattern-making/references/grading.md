# Nhảy size (grading) theo bảng thông số khách hàng

Nhảy size là **phân bổ bước nhảy của thông số thành phẩm cho các điểm góc của rập**, theo hai trục: X ngang canh sợi, Y dọc canh sợi. Có một điểm gốc đứng yên. Mỗi điểm góc dời (dx, dy) cho mỗi bước nhảy; các điểm cong dời theo tỷ lệ giữa hai điểm góc.

`grade` làm việc này **tự động từ bảng thông số**: không cần viết quy tắc. Các phần dưới đây là kiến thức nghề để đọc kết quả, viết map đúng và nhận ra bảng thông số bất thường.

## 1. Các khái niệm

- **Size gốc (base, sample size):** size đã duyệt mẫu, thường ở giữa dãy. Mọi size khác tính từ size gốc.
- **Bước nhảy (increment, grade):** chênh lệch thông số giữa hai size liền nhau, lấy thẳng từ bảng spec (`datpm.py spec` in bảng này).
- **Size break / nhảy giật:** bước nhảy thay đổi trong dãy, ví dụ S→M→L nhảy 4 cm ngực, L→XL→XXL nhảy 5 cm. Quy tắc viết theo biểu thức POM sẽ tự theo đúng từng bước.
- **Điểm gốc (zero point):** điểm không dời. Chọn điểm gốc ảnh hưởng tới cách bộ nhảy chồng lên nhau (nest), **không** ảnh hưởng tới kích thước nếu quy tắc nhất quán.
- **Quy tắc (grade rule):** cặp (dx, dy) cho mỗi bước nhảy, hoặc cộng dồn so với size gốc (cách RUL lưu).

## 2. Chọn hệ trục và điểm gốc

| Mảnh | Điểm gốc thông dụng | Lý do |
|---|---|---|
| Thân áo trước/sau | giao giữa trước/sau với đường ngực (hoặc giữa trước tại lai) | giữ đường giữa thẳng; ngực nhảy ra sườn, chiều dài nhảy lên/xuống |
| Tay áo | giao đường giữa tay với đường bắp tay | đầu tay nhảy lên, cửa tay nhảy xuống, hai bên nhảy đối xứng |
| Cổ áo | giữa sau cổ | chiều dài cổ nhảy về phía đầu cổ |
| Quần trước/sau | giao đường ly chính (crease) với đường ngang đáy | ống, gối nhảy đều hai bên ly; cạp nhảy lên |
| Váy | giữa trước/sau tại đường mông hoặc tại eo | mông, eo nhảy ra sườn |
| Cạp, măng sét, nẹp, bo | một đầu | chỉ nhảy chiều dài |

Trong file quy tắc, chỉ cần cho điểm gốc `dx: 0, dy: 0`. Engine tính mọi thứ trên hệ trục canh sợi của từng mảnh (`frame: grain`).

## 3. Phân bổ bước nhảy: thân áo (nửa thân, gập vải ở CF/CB)

Ký hiệu = bước nhảy của POM trong bảng (Δ). Thông số "1/2 vòng" nên một mảnh nửa thân nhận **Δ(1/2 vòng)/2**.

Điểm gốc tại giữa trước, lai (Y lên trên, X ra sườn):

| Điểm | dx | dy |
|---|---|---|
| CF lai | 0 | 0 |
| Sườn lai | Δ(1/2 lai)/2 | 0 |
| Sườn eo | Δ(1/2 eo)/2 | Δ(dài áo) − Δ(HPS→eo) |
| Nách sườn (UA) | Δ(1/2 ngực)/2 | Δ(dài áo) − Δ(hạ nách) |
| Đầu vai (SP) | Δ(rộng vai)/2 | Δ(dài áo) − Δ(xuôi vai) (thường xuôi vai không đổi, nên = Δ(dài áo)) |
| Đầu vai cổ (SNP) | Δ(rộng cổ)/2 | Δ(dài áo) |
| CF cổ | 0 | Δ(dài áo) − Δ(hạ cổ trước) |
| Bấm nách trước / ngang ngực | Δ(ngang ngực)/2 | theo vị trí |

Nếu điểm gốc tại CF ngực thì dy của các điểm dưới ngực âm: lai dy = −(Δ dài áo − Δ hạ nách); trên ngực dy = Δ hạ nách. Kết quả kích thước như nhau.

**Hạ nách (armhole depth)** thường không có trong spec. Dùng `vars` với giá trị theo bộ size chuẩn của khách hoặc nhà máy. Có thể suy từ vòng nách: vòng nách thẳng tăng ΔAH thì hạ nách tăng xấp xỉ ΔAH × 0,8–0,9 khi vai/ngực không đổi nhiều. Sau khi nhảy, **luôn đo lại vòng nách** so với spec.

Thân sau giống thân trước, với hạ cổ sau và ngang lưng thay cho hạ cổ trước và ngang ngực.

Rập nguyên (không gập), có nẹp: điểm gốc ở đường giữa trước; nẹp/đinh dời cùng CF (dx = 0). Các điểm bên kia đối xứng (dx âm).

### Thân có đường princess / chiết ly

- Chia Δ ngực, eo, mông giữa các mảnh theo tỷ lệ bề rộng mảnh (ví dụ mảnh giữa 40%, mảnh sườn 60%), hoặc theo quy ước của khách.
- Ly: thường giữ nguyên độ rộng ly, chỉ dời vị trí; đầu ly dời theo dài/ngực tương ứng.

## 4. Tay áo tra (set-in), một mảnh

Điểm gốc: giữa tay tại đường bắp tay.

| Điểm | dx | dy |
|---|---|---|
| Đỉnh tay (cap top) | 0 | Δ(cao đầu tay) |
| Nách tay phải / trái | ±Δ(1/2 bắp tay) | 0 |
| Cửa tay phải / trái | ±Δ(1/2 cửa tay) | −(Δ dài tay − Δ cao đầu tay) |
| Khuỷu | ±Δ(1/2 khuỷu) | theo vị trí |

Với ví dụ trong `examples/basic-tee`, điểm gốc đặt ở lai giữa nên dy của nách = Δ dài tay − Δ cao đầu tay.

**Kiểm tra bắt buộc:** đường đầu tay − vòng nách = cử động (ease) mong muốn **ở mọi size**. Cử động nên tăng nhẹ hoặc giữ đều theo size. Nếu cử động đổi dấu hoặc nhảy giật, chỉnh `cao đầu tay` (CH) hoặc bắp tay.

Tay hai mang (vest): chia Δ bắp tay cho mang lớn (≈ 60–70%) và mang nhỏ; dài tay chia đều hai đường may.

Raglan / kimono: tay nhận một phần Δ rộng vai và Δ vòng cổ; dài tay đo từ cổ.

## 5. Cổ, nẹp, măng sét, cạp

- **Cổ áo / chân cổ:** chiều dài nhảy theo Δ(vòng cổ)/2 cho nửa cổ (đầu cổ dx = Δ/2, gốc ở CB). Bản cổ thường không đổi. Điểm bấm đầu vai trên cổ dời theo Δ(rộng cổ sau)/2.
- **Măng sét:** chiều dài theo Δ(cửa tay/măng sét), cao không đổi.
- **Cạp quần/váy:** chiều dài theo Δ(vòng cạp) (cạp nguyên) hoặc Δ/2 (nửa cạp). Bấm sườn, bấm CF dời theo tỷ lệ trước/sau.
- **Bo dệt kim:** nhảy theo Δ của đường tra × tỷ lệ bo (ví dụ 0,85).

## 6. Quần

Điểm gốc: đường ly chính × đường ngang đáy. Y lên tới cạp, X sang sườn (+) và sang đáy (−). Tỷ lệ chia Δ giữa hai bên ly là quy ước. Hai tham số thường dùng:

| Điểm (quần trước) | dx | dy |
|---|---|---|
| Sườn cạp | +Δ(1/2 cạp)/2 × p | Δ(đáy trước) |
| CF cạp | −Δ(1/2 cạp)/2 × (1−p) | Δ(đáy trước) |
| Sườn mông | +Δ(1/2 mông)/2 × p | theo vị trí mông |
| Đáy (crotch point) | −Δ(1/2 đùi)/2 × (1−q) | 0 |
| Sườn ngang đáy | +Δ(1/2 đùi)/2 × q | 0 |
| Gối hai bên | ±Δ(1/2 gối)/4 | −Δ(giàng)/2 (gối ở giữa giàng: tuỳ mẫu) |
| Ống hai bên | ±Δ(1/2 ống)/4 | −Δ(giàng) |

p, q ≈ 0,5–0,6 (phần ra sườn). Đặt trong `vars`, chỉnh cho khớp nest mẫu của khách nếu có. Quần sau tương tự, đáy sau thường nhận phần lớn hơn của Δ mông. Sau khi nhảy kiểm tra: giàng trước ≈ giàng sau, sườn trước = sau, vòng cạp, đáy trước/sau theo spec.

Ống quần chia hai bên ly bằng Δ/4 mỗi bên, vì nửa ống (thông số 1/2 ống) = ống trước + ống sau, và mỗi ống có hai bên.

## 7. Váy

| Điểm | dx | dy |
|---|---|---|
| CF/CB eo | 0 | 0 (gốc) |
| Sườn eo | Δ(1/2 eo)/2 | 0 |
| Sườn mông | Δ(1/2 mông)/2 | −Δ(hạ mông) |
| Sườn lai | Δ(1/2 lai)/2 | −Δ(dài váy) |
| CF/CB lai | 0 | −Δ(dài váy) |
| Ly | dời ra theo tỷ lệ, độ rộng giữ nguyên | đầu ly −Δ(hạ ly) |

## 8. Engine `grade` nhảy size thế nào

1. **Kiểm tra trước khi nhảy.** Bảng thông số (bước nhảy đổi dấu, nhảy giật, thiếu giá trị), rập (gai nhọn, vòng tự cắt, điểm trùng, thiếu canh sợi, ít điểm góc), map (POM không đo được, đường may size gốc lệch, chi tiết không có POM). Còn LỖI thì dừng.
2. **Điểm điều khiển.** Mọi điểm góc và mọi điểm có tên trong map. Điểm trên cạnh gập chỉ dời dọc theo cạnh gập. Điểm `zero` (mặc định: điểm góc thấp nhất trên cạnh gập) đứng yên.
3. **Mục tiêu cho từng size.** POM = giá trị đo trên size gốc + bước nhảy của bảng thông số (cộng co rút); đường may = chênh lệch size gốc + thay đổi cử động. Size gốc lệch thông số thì độ lệch đó giữ nguyên ở mọi size: engine không sửa size gốc.
4. **Giữ dáng, lồng song song.** Mỗi cạnh giữa hai điểm điều khiển giữ hướng như size gốc (lệch 0,5° tốn bằng một phần tư dung sai POM), nên các size lồng song song như rập nhảy trong CAD, chi tiết không xoay quanh một góc; góc tại mỗi điểm góc giữ như size gốc; phần dời của mỗi chi tiết gần với một phép co giãn đều (affine); bước nhảy giữa các size đều nhau (size sau nối tiếp bước của size trước); dời càng ít càng tốt.
5. **Giải** bằng bình phương tối thiểu (Levenberg–Marquardt), các chi tiết may với nhau giải cùng nhau. Nhảy từ size gốc ra hai phía, từng size một.
6. **Đường cong** giữa hai điểm điều khiển dời **tỷ lệ theo chiều dài** giữa hai điểm đó, đúng như CAD dời điểm không có quy tắc. Nhờ vậy rập xuất ra chỉ cần quy tắc ở điểm điều khiển. Góc nào vẫn đổi quá 2,5° thì engine thêm một điểm nhảy ở chỗ sâu nhất của đường cong cạnh góc đó rồi giải lại (mỗi đường cong tối đa một điểm). Bấm đi theo tỷ lệ trên đường; đường may đi theo các góc tương ứng; đường nội bộ: hai đầu và góc theo đường cắt quanh nó, các điểm giữa dời tỷ lệ dọc đường.
7. **Ghi và đọc lại.** Quy tắc **chỉ ở điểm cần**: điểm góc, hai đầu và góc đường nội bộ, lỗ khoan, và điểm nào mà CAD dời tỷ lệ sẽ lệch quá `--rule-tol` (mặc định 0,05 mm). Điểm cong, điểm dọc đường thẳng, bấm, đường may không có quy tắc. Điểm nhảy giống hệt nhau dùng chung số quy tắc. File vừa ghi được đọc lại như CAD dựng các size và so từng điểm với rập đã tính; không khớp là LỖI.
8. **Kiểm tra sau khi nhảy.** Đo lại rập đã ghi (đọc lại DXF + RUL), đi đường may, so dáng với size gốc.
9. **Không bao giờ bỏ nhảy size.** Rập có nhiều size thì rập xuất ra phải đủ các size đó; ghi ra chỉ còn size gốc hoặc mọi size bằng size gốc bị từ chối (`GradingLost`). Nhảy sai dáng thì sửa bằng `grade`, không bằng cách xoá nhảy size.

## 8b. Khách gửi size gốc + RUL

Mặc định `grade` giữ RUL của khách: size đạt thông số giữ nguyên từng con số; size lệch thì chỉnh ít quy tắc nhất cho tới khi mọi POM và đường may đạt. Khi nhiều cách chỉnh cùng đạt, chọn cách làm bước nhảy giống các size khác của khách (size đầu tiên ra khỏi size gốc so với size đối xứng bên kia; các size sau giữ phần chỉnh của size trước, vì quy tắc sai thường sai liên tục). Phần chỉnh dưới 0,1 mm giữ số của khách. Đường nội bộ, lỗ khoan, đường may có quy tắc riêng (vị trí túi, ly, nút) giữ đúng quy tắc của khách; chỉ điểm đứng trên điểm đường cắt đã chỉnh mới đi theo. File xuất ra là file của khách (DXF giữ nguyên, RUL giữ định dạng), CAD đọc file khách thì đọc được file này. `--regrade` bỏ RUL và nhảy lại theo mục 8.

Đọc bảng **Quy tắc đã chỉnh**: một quy tắc dời vài mm ở mọi size lớn (hoặc nhỏ) là quy tắc khách nhập sai. Nhiều quy tắc dời dưới 0,5 mm quanh một đường cong (nách, đầu tay) là để đường may khớp: RUL của khách chỉ có quy tắc ở điểm góc nên đường cong nội suy dài/ngắn hơn một chút.

## 9. Kiểm tra sau khi nhảy (bắt buộc đọc)

1. **POM mọi size**: ĐẠT. POM "chưa đạt" ở size xa: xem bước nhảy trong bảng thông số và xem POM đó có mâu thuẫn với POM khác không (ví dụ dài tay và dài vai + tay cùng điều khiển một điểm).
2. **Bước nhảy rập** = bước nhảy thông số × co rút.
3. **Đi đường may mọi size**: sườn, vai, giàng, đáy, cổ, đầu tay/vòng nách.
4. **Dáng**: cạnh xoay > 2° là cảnh báo, > 5° là LỖI (các size không lồng song song); góc đổi > 3° là cảnh báo, > 8° là LỖI; đường viền tự cắt là LỖI; đường cong xoay > 10° là cảnh báo; điểm "đi lùi" giữa hai size là cảnh báo. Xem `hinh/chong_size_<chi tiết>.svg`: các size phải chồng đều, song song.
5. **Chi tiết không nhảy**: chi tiết không có POM và không có đường may nối với chi tiết đã nhảy thì giữ nguyên size gốc ở mọi size. Thêm POM hoặc `seams` nếu chi tiết đó phải nhảy.
6. Muốn đổi kết quả: sửa map (thêm điểm có tên giữa đường cong dài, khai báo `zero`, đặt `"grade": false` cho POM tham khảo) rồi chạy lại `grade`.

## 10. Tham khảo bước nhảy thông dụng (chỉ để đối chiếu)

Bảng thông số của khách luôn quyết định. Giá trị dưới đây chỉ giúp nhận ra spec bất thường (ví dụ ngực nhảy 4 cm mà vai nhảy 3 cm).

| POM | Nữ (bước ngực 4–5 cm) | Nam (bước ngực 4–6 cm) |
|---|---|---|
| Vòng ngực / eo / mông | 4–5 cm | 4–6 cm |
| Rộng vai | 1–1,5 cm | 1,2–2 cm |
| Rộng cổ | 0,3–0,6 cm | 0,4–0,8 cm |
| Vòng cổ | 1–1,5 cm | 1–1,5 cm (sơ mi: theo size cổ) |
| Dài áo | 0,5–1,5 cm | 1–2 cm |
| Vòng nách (đường cong, cả vòng) | 1–2 cm | 1,5–2,5 cm |
| Bắp tay (cả vòng) | 1–1,5 cm | 1,2–2 cm |
| Dài tay | 0–1 cm | 0,5–1,5 cm |
| Đáy trước / sau | 0,3–0,6 / 0,5–0,8 cm | 0,5–0,8 / 0,6–1 cm |
| Giàng (inseam) | 0–1 cm (thường cố định) | 0–1 cm |

Các khoảng trên là quan sát thông dụng trong nghề, không phải tiêu chuẩn công bố. Khi spec khác hẳn, hỏi khách thay vì sửa spec.
