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
| Grading `unknown name` | mã POM trong rule không có trong spec | `datpm.py spec` để xem mã; mã có khoảng trắng dùng dạng `P_101` |
| Đường cong size xa bị méo | nội suy tỷ lệ từ size gốc quá xa | thêm điểm có rule ở giữa đường cong |
| Excel không mở `report.xlsx` | (hiếm) | dùng các file `.csv` (UTF-8 BOM) |
| Spec đọc nhầm dòng tiêu đề | có dòng số phía trên | `--header-row N` hoặc `--sizes` |
| Spec `.xls` | Excel 97 | lưu lại thành `.xlsx` |
| Tên chi tiết thành `Ç°Æ¬`, `ºóÆ¬`, `Ðä×Ó` | tên tiếng Trung (前片, 后片, 袖子) mã GBK bị đọc như bảng mã châu Âu | engine tự giải mã lại và đổi sang tiếng Việt không dấu: `THANTRUOC`, `THANSAU`, `TAY`; nếu vẫn sai: `--encoding gbk` |
| `no Vietnamese for 奇 怪` | chữ chưa có trong từ điển tên chi tiết | thêm vào file JSON (mẫu `templates/piece-names.example.json`) rồi chạy với `--name-map file.json`; hoặc `--keep-names` |
| Đường các size cắt chéo nhau trong bộ nhảy, góc bị gãy | rập gốc có điểm trùng, gai, vòng tự cắt; hoặc điểm góc không có quy tắc | `repair` (hoặc `grade` tự làm sạch); cho mọi điểm góc một quy tắc |
| Nhảy size xong mọi size lệch cùng một giá trị | size gốc lệch thông số | `review` để xem đề xuất; khi người dùng đồng ý: `grade --fit --fix-base` hoặc `fix --confirm --fix-base`; báo khách rập gốc sai |
| `map: FRONT.SNP: vertex 15 is now 13` | điểm bị bỏ khi làm sạch | bình thường, map tự đánh số lại; viết map mới theo `repaired.dxf` |
| `cannot be reached` khi hiệu chỉnh | không điểm nào được phép dời làm đổi POM đó, hoặc map đo sai | xem khối `fit`, kiểm tra định nghĩa POM |
| Một điểm dời tới `--max-move` | map đo sai (nửa/cả vòng, sai điểm) hoặc sai đơn vị | sửa map/đơn vị trước, đừng nới `--max-move` |
