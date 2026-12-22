# Sự cố thường gặp

| Triệu chứng | Nguyên nhân hay gặp | Cách xử lý |
|---|---|---|
| `binary DXF is not supported` | DXF nhị phân | xuất lại DXF ASCII từ CAD |
| Không có mảnh nào / mảnh tên `PIECE1…` | layer đường cắt không phải `1`, không có block, không có chữ "Piece Name" | `inspect` xem danh sách layer; viết `--layer-map` (ví dụ `{"CUT": 1, "SEW": 14}`) |
| Mảnh bé xíu / khổng lồ | sai đơn vị | `--units mm|cm|in`; đối chiếu chiều cao thân |
| `DXF unit ... CHECK` | file không ghi đơn vị | hỏi người dùng, rồi `--units` |
| Tất cả size đều là `BASE` | block không có chữ "Size:" | `--sizes S,M,L` (lấy size từ đuôi tên block) hoặc xin file có Size |
| `piece X size Y appears 2 times` | hai block cùng tên và size (mảnh trái/phải, vỏ/lót trùng tên) | đổi tên trong CAD, hoặc tách bằng `aliases` + `*` |
| Bấm `off the boundary` | bấm đặt trên đường may chứ không phải đường cắt, hoặc khe bấm vẽ thành đường | thường vô hại với việc đo; kiểm tra trong CAD |
| `no closed sew line and no seam_allowance` | không có layer 14 | khai báo `seam_allowance`, hoặc đo `line: "cut"` với `minus` |
| POM lệch đều ở mọi size ≈ 2 × đường may | đo trên đường cắt thay vì đường may | `line: "sew"` hoặc `minus` |
| POM lệch ≈ gấp đôi hoặc một nửa | nhầm nửa/cả vòng, thiếu `factor` | xem lại định nghĩa POM |
| POM lệch đúng % co rút | rập đã/chưa cộng co rút mà khai báo ngược lại | sửa `shrinkage` |
| `point ... is not filled in yet` | mẫu map còn `null` | chạy `points`, điền idx |
| `vertex count differs from base, point matched by position` | các size có số điểm khác nhau (vẽ tay từng size, hoặc CAD thêm điểm) | dùng `rule` hoặc `extreme`, kiểm tra điểm trên SVG từng size |
| `notch count differs` | thiếu/thừa bấm ở một size | sửa trong CAD |
| Đi đường may lệch nhỏ (< 0,5 mm) ở mọi size | đường cong được xấp xỉ khác nhau ở hai mảnh | bình thường; đặt `tol` 0,1 cm |
| Mở rập trong Modaris/Gerber thấy **ô vuông ở mọi điểm**, đường thẳng cũng vài chục dấu, rập lag | rập do bản cũ (≤ 2.3) ghi: quy tắc ở mọi điểm | chạy lại `grade ... --new` bằng bản 3.0: chỉ điểm góc có quy tắc. Rập vẽ riêng từng size (không có RUL) thì thêm `--rule-tol 0.3` |
| Góc nách / góc cổ đổi vài độ ở size xa | đường cong nhảy tỷ lệ giữa hai góc (như CAD) | engine tự thêm một điểm nhảy giữa đường cong khi góc đổi > 2,5°; vẫn còn thì đặt tên một điểm giữa đường cong trong map |
| Excel không mở `BAO_CAO_KIEM_TRA.xlsx` | (hiếm) | dùng `BAO_CAO_KIEM_TRA.md` |
| Spec đọc nhầm dòng tiêu đề | có dòng số phía trên | `--header-row N` hoặc `--sizes` |
| Spec `.xls` | Excel 97 | lưu lại thành `.xlsx` |
| Tên chi tiết thành `Ç°Æ¬`, `ºóÆ¬`, `Ðä×Ó` | tên tiếng Trung (前片, 后片, 袖子) mã GBK bị đọc như bảng mã châu Âu | `grade` tự giải mã lại và ghi tên tiếng Việt không dấu vào file xuất ra: `THAN TRUOC`, `THAN SAU`, `TAY`; nếu vẫn sai: `--encoding gbk` |
| `no Vietnamese for 奇 怪` | chữ chưa có trong từ điển tên chi tiết | thêm vào file JSON (mẫu `templates/piece-names.example.json`) rồi `rename --name-map file.json` |
| `grade` dừng, báo "CHƯA NHẢY SIZE" | kiểm tra trước khi nhảy còn LỖI (gai, tự cắt, POM không đo được) | sửa rập trong CAD hoặc sửa map; `--force` chỉ khi người dùng đồng ý |
| Mở trong CAD: đường nội bộ toả ra lung tung, góc bị kéo dài, khác hình báo cáo | Điểm đường nội bộ / bấm / đường may không có quy tắc riêng, hoặc hai nhãn quy tắc khác số chồng tại một chỗ, nên CAD tự đoán hoặc gắn nhầm. Hoặc rập do script khác (không phải `datpm.py`) ghi ra | Chạy lại `grade` bằng skill (bản ≥ 2.1.0 đặt quy tắc ở mọi điểm, điểm trùng chỗ chung một số quy tắc, đọc lại kiểm tra từng điểm). Xem nhật ký: phải có "đọc lại khớp từng điểm mọi size". Kiểm tra cách import (dưới). **Không bao giờ xoá nhảy size để "sửa" dáng** |
| Optitex tích "Don't build Sizes" thì rập đẹp, bỏ tích thì méo; sang Lectra mỗi size thành một chi tiết rời | Tích ô đó thì Optitex **không nhảy size**: mỗi size là một chi tiết riêng chồng lên nhau (ô Rules trống), nên trông đẹp nhưng không phải rập đã nhảy, và Lectra thấy 6 × 8 chi tiết rời. Bỏ tích mà méo là CAD hiểu sai bảng quy tắc: thường là rập làm việc còn ở định dạng của skill (`GRADE RULE TABLE: DATPM`, bản cũ) trong khi khách gửi DXF + RUL, hoặc lẫn đơn vị METRIC mm/cm (số quy tắc trong CAD gấp 10 lần) | Luôn bỏ tích. Chạy lại `grade` bằng bản ≥ 2.2.0: tự làm lại từ file khách và ghi theo đúng định dạng, đơn vị RUL của khách; không có RUL thì ghi inch. So số quy tắc trong CAD với mục "Đối chiếu sau khi import vào CAD" của báo cáo |
| Các size không lồng đều: chi tiết xoay quanh một góc, cạnh chụm lại, khác rập nhảy của khách | Nhảy theo thông số mà chi tiết ít POM (lót, đáp…) chỉ được kéo bằng đường may, hoặc rập làm từ bản cũ | Bản ≥ 2.3.0 giữ hướng từng cạnh (lồng song song), báo LỖI khi cạnh xoay > 5°. Khách có RUL thì để mặc định (giữ RUL khách), đừng dùng `--regrade`. Thêm POM hoặc đường may cho chi tiết lót để nó có thông số mà nhảy |
| Rập xuất ra chỉ còn size gốc, mất nhảy size | Rập bị ghi bằng cách bỏ quy tắc / bỏ file `.rul` (thường do tự viết script) | Đây là làm hỏng rập. Chạy lại `grade` (`--new` để bắt đầu từ file khách). `datpm.py` từ chối ghi rập mất size (`GradingLost`) |
| Mở trong Optitex/Gerber chỉ thấy size gốc | CAD chưa đọc file `.rul` (khác tên, khác thư mục, hoặc định dạng RUL mà CAD không đọc) | để `.dxf` và `.rul` cùng tên, cùng thư mục; khi import chọn AAMA/ASTM kèm RUL. Rập khách có RUL thì skill ghi đúng định dạng của khách; rập không có RUL thì ghi ASTM D6673: gửi một file DXF + RUL mẫu mà CAD đọc được để đối chiếu |
| `grade` chỉnh nhiều quy tắc RUL nhỏ dưới 0,5 mm | đường may (nách/đầu tay) lệch nhẹ vì RUL chỉ có quy tắc ở điểm góc | bình thường; muốn giữ nguyên hẳn thì nới `tol` của đường may đó hoặc `"grade": false` |
| Mọi size lệch cùng một giá trị sau khi nhảy | size gốc lệch thông số; engine giữ nguyên size gốc | báo khách rập gốc sai; sửa size gốc trong CAD rồi nhảy lại |
| Chi tiết không đổi khi nhảy | chi tiết không có POM và không có đường may nối với chi tiết đã nhảy | thêm POM hoặc `seams` vào map |
| "chưa đạt" ở size xa (2XL, 3XL) | bảng thông số nhảy không đều, hoặc POM chồng chéo mâu thuẫn | xem bước nhảy trong bảng thông số; đặt `"grade": false` cho POM tham khảo |
| Góc đổi > 8° (LỖI dáng) | POM kéo một điểm góc ngược chiều nhau, hoặc thiếu điểm góc giữa đường cong dài | xem map; đánh dấu thêm điểm có tên ở giữa đường cong |
| `rập khác đã có trong thư mục này` | `out` đang làm việc với một rập khác | `--out thu_muc_khac`, hoặc `--new` để bắt đầu lại |
| Mở trong Modaris/Optitex: một số size **mọc ra chi tiết nhỏ / vòng lồi lõm** ở đỉnh ly, đường cong gãy | Rập gốc có móc nhỏ (đường quay lại < 0,6 mm), điểm trùng, vòng tự cắt nhỏ; nhảy size làm chúng to ra. Hoặc file xuất ra mất loại điểm góc/cong trên đường ly, đường may (bản ≤ 3.0), CAD vuốt cong qua các khúc gấp | Chạy lại `grade --new` bằng bản ≥ 3.1.0: tự sửa rập gốc trước khi nhảy (mục "Sửa rập gốc trước khi nhảy size" trong báo cáo) và giữ loại điểm như rập gốc |
| Chi tiết lót biến mất, rập ra thiếu chi tiết | Lót và thân trùng tên block (前片 / 前片); bản ≤ 3.0 chỉ giữ một | Bản ≥ 3.1.0 giữ cả hai, cái thứ hai tên `前片#2`. Bản 4.0 tự đặt `THAN TRUOC` / `LOT TRUOC` (xem hình để xác nhận); đặt lại bằng `--piece-names "前片#2=THAN TRUOC,前片=LOT TRUOC"` |
| Dấu bấm hiện bên trong chi tiết, cách mép đúng bằng đường may | Bấm vẽ trên đường may | Có dấu bấm tương ứng ở đường cắt: đó là dấu điểm may (ly), giữ nguyên. Không có: `grade` tự dời ra đường cắt |
| Cần size `OO` thay cho `00`, hoặc tên chi tiết khác trong file xuất ra | | `--size-names "00=OO"`, `--piece-names "..."` (cho `grade` hoặc `rename`) |
| Váy xếp ly / cạp chun nhảy ra đường ly toả hình quạt lộn xộn, chạy rất lâu | Chi tiết nhiều điểm, mỗi điểm nhảy riêng | Map: `"method": {"FRONT": "affine"}` (cả chi tiết nở đều), chi tiết hình quạt thêm `"polar": {"FRONT": ["HEM_R", "WAIST_R", "HEM_L", "WAIST_L"]}` |
| `check` ra số đo khác `grade` trên cùng rập (lệch đều vài phân) | Bản ≤ 3.1 đánh số lại điểm của map sau khi sửa rập gốc nhưng không lưu: `check` đo bằng số điểm cũ | Bản ≥ 4.0 lưu `out/pom_map_DATPM.json` và mọi lệnh đọc rập làm việc dùng map đó |
| Bảng đo: dòng chữ nhỏ trống hoặc có `(?)` | Ô đó chưa dịch / máy ghép từ từ điển | Mở `out/ban_dich.json`, dịch các dòng `""`, đọc lại các khoá trong `_can_kiem` rồi xoá danh sách đó, chạy lại `check` |
| Bảng đo: một vị trí đo đỏ ở mọi cỡ, lệch bằng nhau | Cỡ gốc của khách lệch thông số, hoặc map đo sai cách đo | Nhảy cỡ không sửa cỡ gốc. Xem lại định nghĩa đo trong map; đúng rồi thì báo khách / sửa cỡ gốc trong CAD |
| Không có file PDF | Chưa cài `fpdf2` hoặc máy không có font Arial/DejaVu | `pip install fpdf2`; Excel vẫn được ghi |
