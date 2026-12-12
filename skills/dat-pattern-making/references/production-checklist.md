# Checklist trước khi giao rập cho sản xuất

Đánh dấu từng dòng. Dòng nào engine kiểm tự động có ghi **[auto]**: đọc kết quả trong báo cáo. Các dòng còn lại kiểm bằng mắt trên SVG hoặc trong CAD.

## A. Hồ sơ

- [ ] Đúng mã hàng, đúng phiên bản spec (giai đoạn PP/size set, ngày sửa mới nhất).
- [ ] Đơn vị DXF và spec đã xác nhận **[auto, báo cáo ghi rõ]**.
- [ ] Co rút dọc/ngang đã áp dụng theo kết quả test vải của **lô này**.
- [ ] Giả định về cách đo (POM) đã được khách hoặc trưởng phòng xác nhận.

## B. Thông số

- [ ] Mọi POM ở mọi size: OK (không FAIL, không ERR); WARN đã được giải thích hoặc sửa **[auto]**.
- [ ] Bước nhảy rập = bước nhảy spec ở mọi cặp size **[auto]**.
- [ ] Lỗi trong bảng thông số đã được khách trả lời **[auto: liệt kê]**.

## C. Đường may và bấm

- [ ] Đi đường may mọi cặp cạnh ở mọi size **[auto với các cặp đã khai báo]**.
- [ ] Cử động đầu tay/vòng nách hợp lý và đều theo size **[auto]**.
- [ ] Số bấm giống nhau giữa các size và giữa hai cạnh may **[auto]**.
- [ ] Bấm vuông góc với đường cắt, sâu 3–5 mm (không quá đường may), có ở: giữa trước/sau, đầu vai, đỉnh tay, bấm nách trước (1) và sau (2), eo, gối, điểm ráp.
- [ ] Đường may từng cạnh đúng quy định nhà máy **[auto: INFO ở size gốc]**.
- [ ] Góc đường may được "gập" (mitre/góc chéo) đúng để may không bị thiếu vải.

## D. Từng mảnh

- [ ] Có tên mảnh, size, số lượng cắt (và cặp trái/phải), mã vải (vỏ/lót/keo/phối) **[auto]**.
- [ ] Canh sợi có ở mọi mảnh, đủ dài, đúng hướng (thẳng/ngang/chéo) theo tech pack **[auto: có/không, góc]**.
- [ ] Mảnh gập vải: có đường gập (mirror) và chữ "cut on fold", hoặc đã mở đôi theo yêu cầu sơ đồ **[auto: INFO]**.
- [ ] Đường viền không tự cắt, không có điểm trùng, không gai nhọn **[auto]**.
- [ ] Đường may không vượt ra ngoài đường cắt **[auto]**.
- [ ] Lỗ khoan nằm trong mảnh, lùi vào 0,3–1 cm so với điểm cần đánh dấu (đầu ly, vị trí túi) **[auto: nằm trong mảnh]**.
- [ ] Mảnh có vải sọc/caro: đường tham chiếu sọc/caro (layer 9/10) và bấm canh sọc.
- [ ] Mảnh keo/mex nhỏ hơn mảnh vỏ đúng quy định; lót dư đúng quy định.
- [ ] Mảnh phụ đủ: đáp, lót túi, viền, dây, bo, đỉa…

## E. Bộ nhảy size (nest)

- [ ] Đủ mảnh ở mọi size **[auto]**.
- [ ] Các size chồng nhau đều, không giao cắt bất thường **[auto: INFO]**, xem `hinh/chong_size_<chi tiết>.svg`.
- [ ] Không có điểm "đi lùi" khi nhảy **[auto]**.
- [ ] Diện tích tăng theo size **[auto]**.

## F. File giao

- [ ] DXF giữ size lồng nhau: `.dxf` size gốc + `.rul` cùng tên, mở trong CAD ra một chi tiết cho mỗi rập. Không tách size nếu khách không yêu cầu.
- [ ] Đã mở thử trong CAD đích: đơn vị, tên mảnh, số lượng, bấm, canh sợi, đủ size.
- [ ] In thử 1:1 ô 10 cm (SVG hoặc plotter) nếu giao rập giấy.
- [ ] `BAO_CAO_KIEM_TRA.xlsx` + `.md` + `NHAT_KY.md` + danh sách giả định gửi kèm.
- [ ] Lưu trữ: file gốc của khách, file đã sửa, báo cáo, có ngày và phiên bản.
