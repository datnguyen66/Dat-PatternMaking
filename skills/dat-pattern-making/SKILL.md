---
name: dat-pattern-making
description: Kiểm tra rập sản xuất theo bảng thông số khách hàng và nhảy size (grading) thẳng từ bảng thông số, giữ dáng size gốc. Production pattern QA and spec-driven grading for garment factories. Đọc file rập DXF AAMA/ASTM (Gerber AccuMark, Lectra Modaris, Optitex, CLO3D, Tukatech, Browzwear, Valentina/Seamly2D) kèm RUL, bảng thông số (spec sheet, size chart, POM, tech pack) Excel/CSV, inch phân số hoặc cm; đo từng POM trên rập ở mọi size, so với thông số + dung sai + co rút, đi đường may (seam walking, cử động/ease, bấm/notch), kiểm tra rập trước khi nhảy, nhảy size theo bước nhảy của bảng thông số, đổi tên chi tiết sang tiếng Việt không dấu, xuất MỘT rập làm việc (DXF AAMA + RUL, các size lồng trên một chi tiết) và báo cáo Excel so sánh thông số khách với rập. Dùng khi có: kiểm tra rập, đo rập, nhảy size, grading, DXF, RUL, bảng thông số, thông số thành phẩm, dung sai, co rút, đi đường may, đổi tên chi tiết, rập sản xuất, pattern check, spec check, measurement chart, size set.
---

# Dat-PatternMaking: kiểm tra rập và nhảy size theo thông số khách hàng

Skill cho thợ rập / bộ phận kỹ thuật nhà máy may. Nhận rập (DXF) và bảng thông số của khách, **đo từng POM trên rập ở mọi size và so với thông số**, **kiểm tra rập trước khi nhảy**, **nhảy size thẳng từ bảng thông số mà giữ dáng size gốc**, **đổi tên chi tiết**, rồi giao **một rập** và **một báo cáo Excel** cho sản xuất.

Mọi phép đo và mọi toạ độ đi qua `scripts/datpm.py` (Python 3.9+, chỉ thư viện chuẩn). Trả lời người dùng bằng ngôn ngữ họ dùng (thường là tiếng Việt).

## Các lệnh (chỉ có những lệnh này)

| Việc | Lệnh |
|---|---|
| **Bước đầu tiên**: đọc rập + bảng thông số, đánh số điểm, đo, kiểm tra trước khi nhảy. Không sửa gì | `datpm.py review rap.dxf --spec thongso.xlsx [--map pom_map.json]` |
| Đo rập làm việc, so với thông số | `datpm.py check rap.dxf --spec thongso.xlsx --map pom_map.json` |
| **Nhảy size theo bảng thông số của khách** (tự sửa lỗi vẽ của size gốc trước; có RUL của khách: giữ bước nhảy RUL, chỉ chỉnh size lệch) | `datpm.py grade rap.dxf --spec thongso.xlsx --map pom_map.json [--base M] [--regrade] [--rule-tol 0.05] [--no-fix]` |
| Đặt tên chi tiết / tên size cho file xuất ra (ngay khi nhảy, hoặc sau đó) | `datpm.py grade ... --piece-names "前片#2=前片,前片=LOT TRUOC" --size-names "00=OO"` hoặc `datpm.py rename rap.dxf --piece-names ... --size-names ...` |
| Đổi tên chi tiết sang tiếng Việt không dấu (前片 → THANTRUOC) | `datpm.py rename rap.dxf [--name-map ten.json]` |
| Xem file / đánh số điểm / đọc bảng thông số | `datpm.py inspect rap.dxf`, `datpm.py points rap.dxf [--piece X]`, `datpm.py spec thongso.xlsx` |
| Tự kiểm tra engine | `datpm.py selftest` |

Chạy từ thư mục skill: `python scripts/datpm.py ...`. Trên Windows, nếu `python` báo "Python was not found" (lối tắt Microsoft Store), dùng `py scripts/datpm.py ...`. Chạy lệnh ở tiền cảnh và chờ nó xong; không dùng vòng lặp `until ... sleep`.

## Một thư mục, một rập (bắt buộc)

- Mọi đầu ra nằm trong **một thư mục**: `--out`, mặc định là thư mục `out` cạnh file rập. **Không tạo thư mục riêng cho từng lệnh.** Khi gọi lệnh, giữ nguyên `--out` (hoặc không ghi để dùng mặc định).
- Trong đó chỉ có **một rập làm việc**: `<tên rập>_DATPM.dxf` + `<tên rập>_DATPM.rul`. File `.dxf` chứa size gốc, các điểm có số quy tắc; file `.rul` chứa bước nhảy mọi size. **Khi khách gửi size gốc + RUL, rập làm việc chính là file của khách**: DXF giữ nguyên từng byte (chỉ đổi nhãn quy tắc khi phải tách một quy tắc, và tên chi tiết khi `rename`), RUL giữ nguyên tiêu đề, số hiệu quy tắc, cách ghi số, chỉ đổi số của quy tắc cần chỉnh. CAD đọc được file của khách thì đọc được file này. Rập không có RUL thì ghi theo ASTM D6673. Khi mở trong CAD (Optitex, Gerber, Lectra), mỗi rập là **một chi tiết với các size lồng nhau**, như bản gốc. **Không bao giờ tách mỗi size thành một chi tiết riêng.**
- Mọi lệnh đọc **rập làm việc** nếu đã có. `grade` nhảy tiếp trên rập đó, `check` đo rập đó, `rename` đổi tên trên rập đó (kể cả rập đã nhảy), rồi ghi đè lên cùng file. Muốn làm lại từ file gốc: `--new`. Chỉ đọc file gốc mà không bỏ rập làm việc: `--from-source`.
- Thư mục còn có: `BAO_CAO_KIEM_TRA.md` và `.xlsx` (báo cáo của lệnh gần nhất), `NHAT_KY.md` (việc gì làm lúc nào), `hinh/` (hình chồng size, hình đánh số điểm), `datpm_state.json`.
- File rập gốc của khách **không bao giờ bị sửa**.

## Rập xuất ra phải đúng như hình (bắt buộc, không ngoại lệ)

- **Chỉ `datpm.py` được ghi file rập.** Không tự viết script Python khác để xuất, sửa hay "làm sạch" DXF/RUL, không chép tay số vào RUL, không xoá file `.rul`. Tự viết script là cách nhanh nhất làm hỏng rập (mất nhảy size, điểm nhảy lung tung).
- **Không bao giờ "sửa" nhảy size bằng cách bỏ nhảy size.** Rập đã có nhiều size thì rập xuất ra phải có **đủ các size đó**, nhảy đúng. Xuất ra chỉ còn size gốc, hoặc mọi size bằng size gốc, là **làm hỏng rập**, không phải sửa. `datpm.py` từ chối ghi những rập như vậy (`GradingLost`): gặp lỗi này thì báo người dùng, không tìm cách lách.
- Mỗi lần ghi, `datpm.py` **đọc lại file vừa xuất như CAD dựng các size** (DXF + RUL) và so **từng điểm của mọi size** (đường cắt, bấm, đường nội bộ, lỗ khoan, đường may) với hình và số trong báo cáo. Nhật ký ghi "đọc lại khớp từng điểm mọi size, lệch lớn nhất … mm". Không khớp thì báo cáo có dòng LỖI "File xuất ra đọc lại không đúng" và kết luận **CHƯA ĐẠT**: không giao file đó.
- Chỉ **điểm cần** mới có quy tắc nhảy, ghi đúng layer của nó (ASTM D6673: nhãn `# n` đặt tại điểm, trên layer của điểm): **điểm góc** của đường cắt, **hai đầu và góc** của đường nội bộ, lỗ khoan, và điểm nào mà CAD dời tỷ lệ sẽ lệch quá 0,05 mm (`--rule-tol`). Điểm cong, điểm dọc đường thẳng, bấm nằm đúng tỷ lệ, điểm đường may **không có quy tắc**: CAD tự dời chúng tỷ lệ theo chiều dài giữa hai điểm có quy tắc, nên mở trong Modaris/Gerber/Optitex chỉ thấy ô vuông ở góc, không phải ở từng điểm, rập nhẹ. Các điểm nhảy giống hệt nhau dùng **chung một số quy tắc**. **Không bao giờ gắn quy tắc cho mọi điểm** (bản cũ làm vậy: mỗi đường cong vài chục ô vuông, mở rập rất lag).
- Skill **không thêm điểm** vào rập. Điểm chỉ bị bỏ ở bước **sửa rập gốc** (mục dưới): điểm trùng, móc nhỏ, vòng tự cắt nhỏ, những thứ không phải dáng rập. Ngoài các điểm đó, vị trí mọi điểm size gốc giữ nguyên như file của khách.
- **Không bao giờ bỏ chi tiết.** Hai chi tiết trùng tên (lót đặt tên giống thân: 前片 và 前片) đều được giữ, cái thứ hai tên `前片#2`; đặt lại tên bằng `--piece-names`. File xuất ra giữ đủ chữ ghi chú trên rập (压线2", 前腰橡筋19"…), loại điểm góc/cong trên đường may và đường nội bộ như file gốc, và không thêm vạch dấu bấm khi file gốc không có.
- Hình `hinh/chong_size_*.svg` vẽ **từ file đã xuất, đọc lại**, có cả đường nội bộ và lỗ khoan: hình là cái CAD sẽ hiện.

- **Định dạng file xuất ra:**
  - Khách gửi DXF + RUL: rập xuất ra **là file của khách** (DXF giữ nguyên, RUL giữ tiêu đề, đơn vị, cách ghi số, chỉ đổi số cần chỉnh). CAD đọc được file khách thì dựng size file này y như vậy. Nếu rập làm việc trong `out` đang là định dạng của skill (`GRADE RULE TABLE: DATPM`, do bản cũ để lại), lệnh tự **làm lại từ file của khách** (giữ tên đã đổi), không làm tiếp trên file cũ. Phải ghi theo định dạng của skill (`--regrade`, hoặc không ghi kiểu khách được) thì vẫn dùng **đơn vị và cách ghi RUL của khách**.
  - Khách không gửi RUL: ghi theo ASTM, **mặc định inch** (`--out-units mm` nếu cần). "METRIC" mỗi CAD hiểu một kiểu (mm hay cm), nên các size bị nhảy xa gấp 10 lần; inch thì CAD nào cũng hiểu giống nhau.
- Báo cáo có mục **"Đối chiếu sau khi import vào CAD"**: số chi tiết phải thấy, và với mỗi chi tiết, số quy tắc của điểm dời nhiều nhất ở từng size. Bảng quy tắc trong CAD phải ra đúng các số đó.

**Import vào CAD (nói cho người dùng):**
- `.dxf` và `.rul` cùng tên, cùng thư mục.
- Optitex: File > Import, định dạng **AAMA**, **BỎ TÍCH "Don't build Sizes"**. Tích ô này thì Optitex **không nhảy size**: mỗi size thành một chi tiết riêng, chồng lên nhau ở cùng chỗ (nhìn như lồng size, nhưng ô Rules trống, và sang Lectra thành 6 chi tiết × 8 size rời nhau). Đó không phải rập đã nhảy, không giao sản xuất.
- Đúng là: mỗi chi tiết là **một** chi tiết có đủ size, bảng quy tắc có số, số khớp mục "Đối chiếu sau khi import vào CAD".

**Người dùng nói "mở rập thấy ô vuông ở mọi điểm / rập lag":** rập đó do bản cũ ghi (quy tắc ở mọi điểm). Chạy lại `grade` với `--new` từ file gốc của khách; bản này chỉ gắn quy tắc ở góc. Rập nhiều size vẽ riêng từng size (không có RUL) mà vẫn nhiều điểm quy tắc: thêm `--rule-tol 0.3`. Không tự viết script xoá nhãn quy tắc.

**Người dùng nói "mở trong CAD bị méo dáng / nhảy sai":**
1. Hỏi (hoặc xem) ảnh chụp CAD và file: rập khách (`.dxf` + `.rul`), `<tên>_DATPM.dxf` + `.rul`, `NHAT_KY.md`.
2. Kiểm tra cách import trước (như trên). Xem dòng đầu `.rul` xuất ra: khách có RUL mà file ra là `GRADE RULE TABLE: DATPM` thì rập làm việc là của bản cũ: chạy lại `grade` (bản này tự làm lại từ file khách). So số quy tắc trong CAD với mục "Đối chiếu sau khi import vào CAD": gấp 10 hay 25,4 lần là lẫn đơn vị. Size gốc CAD hiện có đúng size gốc trong báo cáo không.
3. Chạy `check` trên rập làm việc: xem dòng đọc lại trong nhật ký, báo cáo dáng, hình chồng size.
4. Nhảy sai thật thì chạy lại `grade` (theo RUL của khách, hoặc `--regrade` khi người dùng muốn nhảy lại toàn bộ theo thông số), rồi đọc lại báo cáo. Không bao giờ xoá nhảy size, không tự sửa file.
5. Báo người dùng chỗ sai là gì (điểm nào, quy tắc nào, size nào) và đã sửa thế nào.

## Sửa rập gốc trước khi nhảy (tự động trong `grade`)

Rập của khách hay xuất từ CAD khác thường có lỗi vẽ **không thấy trên màn hình** nhưng khi nhảy size thì to ra ở **mọi size**: trong Modaris/Optitex thấy vòng lồi lõm, "chi tiết nhỏ mọc ra", đường cong gãy, dấu bấm cắt vào trong chi tiết. `grade` sửa size gốc trước khi nhảy (`scripts/repair.py`) và ghi từng việc vào mục **"Sửa rập gốc trước khi nhảy size"** của báo cáo:

| Lỗi trên rập gốc | Sửa thế nào |
|---|---|
| Điểm trùng (hai điểm cách nhau < 0,05 mm) trên đường cắt, đường may, đường nội bộ | Bỏ một điểm; điểm góc được giữ |
| **Móc nhỏ**: đường đi tới rồi quay lại < 0,6 mm (hay gặp ở đỉnh ly) | Bỏ điểm móc; nếu là điểm góc thì điểm bên cạnh nhận loại điểm góc |
| Đường cắt tự cắt thành một vòng nhỏ (nằm gọn trong 2 mm) | Cắt bỏ vòng tại giao điểm |
| Dấu bấm vẽ trên đường may mà ở đường cắt không có dấu bấm tương ứng | Dời ra đường cắt (CAD và máy cắt bấm ở mép vải) |
| Dấu bấm trên đường may **có** dấu bấm tương ứng ở đường cắt (dấu đánh điểm may ly) | Giữ nguyên: đó là dấu riêng, không phải lỗi |
| Hai dấu bấm cùng một chỗ | Bỏ một |

- Không điểm nào dời quá chính lỗi đó (dưới 0,6 mm); dáng rập giữ nguyên. File gốc của khách không bị sửa. Số điểm trong map được đánh số lại tự động (`map: FRONT.CF_WAIST: điểm 151 thành điểm 143`).
- Lỗi **không tự sửa được** vẫn là LỖI và dừng nhảy size: gai nhọn thật (hai cạnh dài, góc < 8°), vòng tự cắt lớn, dấu bấm nằm giữa chi tiết, thiếu canh sợi. Báo người dùng sửa trong CAD.
- Rập có **RUL của khách** thì không tự bỏ điểm (số điểm phải khớp quy tắc của khách): lỗi được báo để sửa trong CAD.
- `--no-fix` tắt bước này (chỉ khi người dùng yêu cầu).

**Người dùng nói "nhảy xong có size mọc ra chi tiết nhỏ / vòng lạ / đường cong gãy":** gần như luôn do lỗi vẽ ở rập gốc (móc nhỏ, điểm trùng) hoặc file xuất ra mất loại điểm góc trên đường may/đường ly. Chạy lại `grade --new` bằng bản này: bước sửa rập bỏ móc và điểm trùng, file xuất ra giữ loại điểm góc/cong như rập gốc. Báo cáo ghi lại từng chỗ đã sửa.

## Đặt tên chi tiết và tên size cho file xuất ra

- `--piece-names "前片#2=前片,后片#2=后片,前片=LOT TRUOC,后片=LOT SAU"` và `--size-names "00=OO"` (cho `grade` hoặc `rename`). Viết **tên trong file gốc của khách** bên trái dấu `=`. Các cặp được áp cùng lúc, nên đổi chéo tên (lót và thân) vẫn đúng.
- Bên trong skill vẫn dùng tên gốc (map đo, bảng thông số dùng tên đó); tên mới chỉ có trong file xuất ra, và được nhớ trong thư mục làm việc cho các lần ghi sau. Hai chi tiết cùng một tên mới thì bị từ chối.

## Khi được gọi: chạy `review`, rồi hỏi

1. Chạy `review` với file rập và bảng thông số (và map nếu đã có). Lệnh **không sửa gì**.
2. Chưa có map: báo cáo dừng ở phần đánh số điểm (`hinh/diem/`). Viết map theo các điểm đó (mục "Viết map đo POM" dưới đây). **Hỏi người dùng các cách đo chưa rõ** trước khi viết: đơn vị, nửa vòng hay cả vòng, thân cắt gập hay cắt nguyên, có tính bản cạp/lai không, co rút. Rồi chạy lại `review` kèm `--map`.
3. Gửi người dùng đường dẫn báo cáo, tóm tắt kết luận, các POM lệch, các lỗi ở mục "Kiểm tra trước khi nhảy size", rồi **hỏi có muốn nhảy size không. Dừng lại chờ trả lời.**

## Quy tắc đồng ý

- **Không nhảy size, không đổi tên khi người dùng chưa đồng ý rõ ràng.** Hỏi kiểm tra không có nghĩa là đồng ý sửa.
- **Size gốc không bị sửa dáng.** `grade` chỉ sửa lỗi vẽ của size gốc (mục "Sửa rập gốc trước khi nhảy"), không đổi số đo nào. Nếu size gốc lệch thông số, báo người dùng (rập gốc của khách sai) để họ sửa trong CAD hoặc hỏi khách.
- `grade` **dừng lại** khi kiểm tra trước khi nhảy còn LỖI (gai nhọn, đường viền tự cắt, POM không đo được…), vì nhảy trên rập lỗi sẽ mang lỗi sang mọi size. Chỉ dùng `--force` khi người dùng nói rõ vẫn muốn nhảy.

## Quy tắc nghề (bắt buộc)

1. **Không đo hay tính nhẩm.** Mọi con số về rập đến từ `datpm.py`. Không đọc toạ độ bằng mắt trên ảnh.
2. **Xác nhận đơn vị trước tiên**: đơn vị DXF (mm/cm/inch) và đơn vị bảng thông số. Báo cáo "cần xác nhận" thì hỏi, không đoán.
3. **Kiểm tra bảng thông số trước khi kiểm tra rập.** Bảng của khách hay có lỗi gõ (bước nhảy đổi dấu, số đảo, thiếu size). Báo trước, vì rập đúng một thông số sai vẫn là rập sai.
4. **Cách đo phải khớp định nghĩa của khách.** Không rõ thì hỏi. Ghi giả định vào `note` của POM trong map.
5. **Đo trên đường may, không phải đường cắt.** Thông số là thành phẩm. DXF không có đường may (layer 14) thì phải biết đường may từng cạnh (`seam_allowance` hoặc `line: "cut"` + `minus`).
6. **Co rút và dung sai.** Hỏi % co dọc/ngang nếu có giặt/wash. Dung sai của khách là cho áo thành phẩm; rập phải chặt hơn (mặc định ±0,2–0,3 cm).
7. **Không báo "đạt" khi báo cáo còn LỆCH / LỖI.** Kết luận lấy từ dòng "Kết luận" của báo cáo.
8. **Đơn vị báo cáo theo bảng thông số của khách.** Bảng inch: mọi số trong báo cáo và Excel ghi bằng **phân số inch** (20 1/2, lệch +1/16), không đổi sang số thập phân. Thông số khách ghi đúng như trong bảng. Số đo trên rập làm tròn tới 1/16 inch (`--frac 32` để làm tròn tới 1/32).
9. **Nhảy size xong luôn đọc lại báo cáo**: POM mọi size, bước nhảy, đường may, kiểm tra dáng. Rập nhảy size chưa đo lại thì chưa được giao.

## Nhảy size (`grade`)

### Khách gửi size gốc + RUL: giữ bước nhảy RUL, chỉ chỉnh chỗ sai thông số

Khi rập có file `.rul` (cùng tên cạnh `.dxf`, hoặc `--rul`), `grade` mặc định:
1. Kiểm tra trước khi nhảy như dưới, cộng thêm: RUL thiếu quy tắc, size của bảng thông số không có trong RUL, size nào của RUL lệch bước nhảy thông số (POM nào, bao nhiêu).
2. **Size nào đạt thông số (mọi POM và đường may trong dung sai rập) thì giữ nguyên đúng số của RUL khách.**
3. Size lệch: chỉnh **ít quy tắc nhất**, giữ hướng các cạnh như size đó của khách (chỉnh là dời cạnh song song, không bẻ, không xoay) để mọi POM và đường may về đúng thông số. Khi nhiều cách chỉnh cùng đạt (ví dụ 1/2 ngực đo cả thân trước lẫn thân sau), chọn cách làm bước nhảy của size đó giống cách khách nhảy các size khác. Quy tắc sai ở size này thường sai y như vậy ở size sau. Phần chỉnh dưới 0,1 mm giữ nguyên số của khách.
4. Size có trong bảng thông số mà không có trong RUL: nối tiếp bước nhảy RUL rồi chỉnh theo thông số; file RUL xuất ra có thêm size đó.
5. Đường nội bộ, lỗ khoan, đường may có quy tắc riêng trong file khách (vị trí túi, ly, nút…) **giữ đúng quy tắc của khách**; chỉ điểm nằm trên điểm đường cắt đã chỉnh mới đi theo điểm đó.
6. Báo cáo có bảng **Quy tắc đã chỉnh** (chi tiết, điểm, số quy tắc, size, RUL khách → mới, dời bao nhiêu mm) và sheet `Thay doi RUL`. Đọc bảng này cho người dùng: đó là chỗ RUL của khách sai.

`--regrade`: bỏ bước nhảy RUL của khách, nhảy lại toàn bộ theo thông số (cách bên dưới). Chỉ dùng khi người dùng yêu cầu. File xuất ra theo định dạng của khách khi đọc lại khớp từng điểm, nếu không thì theo ASTM D6673 với quy tắc ở mọi điểm.

### Rập không có RUL: nhảy thẳng từ bảng thông số

Không cần file quy tắc nhảy. Bảng thông số cho biết mỗi POM tăng bao nhiêu từ size này sang size kia; map cho biết POM đo ở đâu trên rập. Engine (`scripts/specgrade.py`):

1. **Kiểm tra trước khi nhảy** trên size gốc: bảng thông số (lỗi gõ, bước nhảy lạ), size gốc có trong bảng không, chi tiết (gai nhọn, vòng tự cắt, điểm trùng, đường viền tự cắt, thiếu canh sợi, thiếu điểm góc), map (POM nào không đo được, POM nào của khách chưa có trong map), size gốc so với thông số, đường may của size gốc, **chi tiết nào không có POM hay đường may nào nên sẽ không nhảy**. Có LỖI thì dừng.
2. **Nhảy từng size từ size liền trước**, đi ra ngoài từ size gốc (M → L → XL, M → S → XS). Với mỗi size, máy tìm độ dời của **các điểm góc** (và các điểm có tên trong map) để:
   - mỗi POM thay đổi **đúng bằng bước nhảy của bảng thông số** (giá trị size gốc đo trên rập + bước nhảy);
   - mọi đường may trong map vẫn khớp với cùng cử động như size gốc;
   - **các size lồng song song như rập nhảy trong CAD**: mỗi cạnh (dây cung giữa hai điểm góc) **giữ hướng** như size gốc, chi tiết chỉ nở ra chứ không xoay quanh một góc, không xoè hình quạt;
   - **nhảy như thợ rập trong CAD**: chỉ điểm góc (và điểm có tên trong map) được dời; điểm cong giữa hai góc dời **tỷ lệ theo chiều dài** như CAD dời điểm không có quy tắc, nên rập xuất ra chỉ cần quy tắc ở góc; góc ở mỗi điểm góc giữ như size gốc, các điểm góc của một chi tiết dời đều nhau, điểm trên đường gập chỉ trượt dọc đường gập, bước nhảy của size sau nối tiếp đều bước của size trước.
   - **tự thêm điểm nhảy giữa đường cong khi cần**: góc nào còn đổi quá 2,5° ở một size (ví dụ góc nách khi vòng nách nhảy nhiều), engine lấy điểm sâu nhất của đường cong cạnh góc đó làm điểm nhảy rồi giải lại. Mỗi đường cong nhiều nhất một điểm, chỉ giữ khi góc thật sự tốt hơn; nhật ký ghi `graded curve points added`.
   - Điểm đứng yên (zero point) của mỗi chi tiết: đầu dưới đường gập (ví dụ giữa trước tại lai); chi tiết không gập thì nở đều quanh tâm. Đặt riêng bằng `"zero": {"FRONT": "CF_HEM"}` trong map.
3. **Kiểm tra dáng sau khi nhảy**: cạnh xoay so với size gốc (chế độ RUL: so với size của khách) > 2° là cảnh báo, **> 5° là LỖI "không lồng song song"**; góc ở điểm góc đổi > 3° là cảnh báo, > 8° là LỖI; đường viền tự cắt; đường cong bị xoay; điểm đi lùi giữa các size; POM không đạt được nếu không bẻ dáng.
4. Ghi rập làm việc (quy tắc chỉ ở điểm cần), **đọc lại chính file đó như CAD dựng các size**, so từng điểm với rập đã tính (khớp ≤ 0,15 mm), rồi đo mọi size, so với thông số và xuất báo cáo.

Chi tiết nào không có POM hay đường may nào thì giữ nguyên ở mọi size và bị cảnh báo. Thêm POM hoặc khai báo đường may nối nó với chi tiết đã nhảy (ví dụ cạp may với thân, nẹp may với cổ). Kiến thức phân bổ bước nhảy để đánh giá kết quả: `references/grading.md`.

## Đổi tên chi tiết (`rename`)

Tên được đổi sang tiếng Việt không dấu, viết hoa, viết liền: 前片 → `THANTRUOC`, 后片 → `THANSAU`, 袖子 → `TAY`, 左前片 → `THANTRUOCTRAI`, `Thân Trước` → `THANTRUOC`. Tên lỗi bảng mã (`Ç°Æ¬`) được giải mã lại trước. Lệnh đổi tên **trên rập làm việc** (kể cả rập đã nhảy) và ghi đè cùng file. Map viết bằng tên cũ vẫn chạy. Chữ chưa có trong từ điển được báo `no Vietnamese for …`: thêm vào file `--name-map` (mẫu `templates/piece-names.example.json`). Tên chỉ đổi khi chạy `rename`, không tự đổi khi đọc file.

## Viết map đo POM (bước quan trọng nhất)

Map (`pom_map.json`) nói **mỗi POM của áo thành phẩm được đo trên rập như thế nào**. Đặc tả: `references/pom-map-format.md`. Cách đo từng loại POM: `references/pom-measuring.md`. Mẫu: `templates/pom-map-top.template.json`, `templates/pom-map-pants.template.json`.

1. Xem `hinh/diem/diem_<chi tiết>.svg` (hoặc chạy `points`). Hệ trục: **Y theo canh sợi**. Ghi lại số điểm của các điểm mốc.
2. Đặt tên điểm: `{"vertex": idx}`, `{"rule": "12"}`, `{"extreme": "top-left"}`, `{"notch": k}`, hoặc điểm phụ `along`, `offset`, `intersect`, `between`.
3. Viết từng POM bằng `terms`: `path` (dọc đường viền), `dist`, `dx`, `dy`, `width`, `height`, `perimeter`, `value`, `pom`. Mỗi term có `factor` (×2 cho mảnh gập vải), `minus`, `line` (`"sew"` mặc định).
4. Khai báo `dir` (warp/weft) để tính co rút; `spec` nếu mã trong map khác mã trong bảng; `ptol` nếu cần dung sai rập riêng.
5. Khai báo `seams` cho **mọi cặp cạnh may với nhau** (sườn, vai, tra tay, tra cổ, tra cạp, giàng, đáy). Khi nhảy size, đường may là thứ giữ các chi tiết khớp nhau.
6. Chạy `review` ở size gốc trước. Một POM lệch đều ở mọi size gần như chắc chắn là **định nghĩa đo sai**, không phải rập sai.

## Đọc báo cáo

- Excel `BAO_CAO_KIEM_TRA.xlsx`:
  - Sheet **So sanh thong so**: mỗi POM một dòng; với mỗi size có 3 cột: thông số khách, đo trên rập, lệch. Cột cuối là kết quả.
  - Sheet **Chi tiet tung size**: mỗi POM × size một dòng, có dung sai và kết quả.
  - Các sheet **Buoc nhay**, **Duong may**, **Truoc nhay size**, **Kiem tra dang**, **Kiem tra**, **Chi tiet rap**.
- Kết quả: **ĐẠT** = lệch ≤ dung sai rập. **Trong dung sai** = vượt dung sai rập nhưng còn trong dung sai khách, nên sửa. **LỆCH** = vượt dung sai khách. **Không đo được** = map sai hoặc thiếu điểm.
- Khi báo lại người dùng: kết luận, các POM lệch (size, khách, rập, lệch), lỗi trước khi nhảy, kết quả kiểm tra dáng, giả định đã dùng, đường dẫn thư mục `out`.

## Tài liệu

- Quy trình chi tiết: `references/workflow.md`. Nhảy size: `references/grading.md`.
- DXF AAMA/ASTM, RUL, khác biệt giữa các hệ CAD: `references/dxf-aama-astm.md`.
- Bảng thông số (phân số inch, nửa/cả vòng, dung sai): `references/spec-sheet.md`. Dung sai, co rút: `references/tolerances-shrinkage.md`. Đi đường may: `references/seam-walking.md`.
- Sự cố thường gặp: `references/troubleshooting.md`. Thuật ngữ: `references/glossary.md`. Checklist giao sản xuất: `references/production-checklist.md`.
- Ví dụ hoàn chỉnh (áo thun 4 size): `examples/basic-tee/`.

## Giới hạn

- Chỉ đọc DXF ASCII. File gốc của CAD (.PDS, .MDL, .ZPRJ…), DXF nhị phân và PDF phải xuất sang DXF AAMA/ASTM trước.
- Engine không biết điểm nào là "nách" hay "đầu vai". Map do agent và người dùng lập và xác nhận, và là nguồn sai số lớn nhất.
- Nhảy size chỉ điều khiển được những gì map đo. POM của khách không có trong map thì không được giữ đúng; chi tiết không có POM hay đường may thì không nhảy.
- Kết quả là rập đã kiểm tra bằng số. Vẫn cần may mẫu (size set) trước khi cắt hàng loạt.
