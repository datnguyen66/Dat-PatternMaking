# Ghi công và nguồn tham khảo

Mã nguồn của Dat-PatternMaking được viết mới cho dự án này. Không có mã nào được chép từ các dự án dưới đây. Các nguồn sau đã định hướng thiết kế, cung cấp dữ kiện về định dạng, hoặc là tư liệu đối chiếu.

## Cảm hứng và cấu trúc

- **pattern-making-skill**, Adrien Delmas, MIT: https://github.com/adriendelmas/pattern-making-skill
  Đã tham khảo: cấu trúc một skill có engine Python thuần (`SKILL.md` + `scripts/` + `references/` + `examples/`), dạng plugin Claude Code (`.claude-plugin/`), nguyên tắc "agent không tính toán trong đầu, mọi toạ độ qua script", kiểm tra độ dài hai cạnh may với nhau, minh bạch về giới hạn. Dat-PatternMaking chuyển trọng tâm từ *dựng rập* sang *kiểm tra rập và nhảy size theo thông số khách hàng* cho sản xuất.

## Định dạng dữ liệu

- **ASTM D6673-10**, *Standard Practice for Sewn Products Pattern Data Interchange: Data Format* (ASTM International; đã rút năm 2019). Định nghĩa: block mỗi mảnh, layer đánh số, chữ hệ thống, sample size, grade rule value tính theo delta XY.
- **ANSI/AAMA-292**, định dạng DXF của American Apparel Manufacturers Association, được ASTM D6673 tham chiếu.
- **Patro**, Fabrice Salvaire: tài liệu "DXF ASTM File Format" (`doc/sphinx/source/resources/file-format/dxf-astm.rst`), https://github.com/FabriceSalvaire/Patro. Nguồn của bảng 23 layer ASTM và chức năng các loại điểm trong `references/dxf-aama-astm.md`. Chỉ dùng dữ kiện, không dùng mã.
- **DH Patterns and Fit**, *ePattern ASTM Standard* (tài liệu kỹ thuật): cú pháp file .RUL (GRADE RULE TABLE, SAMPLE SIZE, NUMBER OF SIZES, RULE: DELTA), độ chính xác 2 chữ số (metric) và 4 chữ số (English).
- **Minerva Patterns**, "Rule Tables in DXF AAMA Files Explained" và "DXF AAMA vs DXF ASTM": quy tắc nhảy là delta so với size gốc; khác biệt AAMA và ASTM.
- Thảo luận cộng đồng Gerber Technology và Autodesk về cặp DXF + RUL (điểm nhảy là TEXT tại toạ độ điểm, bảng RUL chứa vector dời theo size).
- Thảo luận McNeel (Rhino) và pull request Seamly2D về các trường chữ AAMA (Piece Name, Size, Quantity, Material, Category).
- **AutoCAD DXF Reference** (Autodesk): mã nhóm (group codes) của HEADER, BLOCKS, ENTITIES, POLYLINE/VERTEX, LWPOLYLINE (bulge), SPLINE, TEXT/MTEXT, INSERT, `$INSUNITS`.
- **Office Open XML (ECMA-376)**: cấu trúc .xlsx (workbook, sharedStrings, worksheet, styles) để đọc/ghi Excel bằng thư viện chuẩn.

## Dung sai và đo thông số

- **Proper Cloth**, *Accepted Sewing Tolerances*: mức dung sai cụ thể cho ngực, eo, mông, dài; dung sai cả vòng gấp đôi nửa vòng.
- Hướng dẫn công khai về POM và tech pack (Delogue, Techpacker, Apparel Search, bài viết cho nhà cung cấp trên Alibaba.com): đo ngực dưới nách khi trải phẳng rồi nhân đôi; dung sai dệt kim rộng hơn dệt thoi; mức ±1/2" thông dụng. Các nguồn này không phải tiêu chuẩn và đôi khi trích dẫn lẫn nhau: chỉ dùng làm giá trị tham khảo, có ghi rõ trong tài liệu.

## Kiến thức nghề

Nguyên tắc nhảy size (điểm gốc, phân bổ bước nhảy chu vi cho mảnh nửa thân, tay áo, quần, váy), đi đường may và cử động, co rút vải, checklist rập sản xuất: tổng hợp từ thực hành phổ biến trong ngành may. Đây không phải trích dẫn của một tác giả cụ thể. Các giá trị số trong `references/` được đánh dấu là tham khảo.

## Công cụ kiểm chứng (chỉ dùng khi phát triển, không cần để chạy)

- **ezdxf** (MIT): tạo DXF R2018 để thử bộ đọc, và audit các DXF do engine ghi.
- **openpyxl** (MIT): mở thử các file .xlsx do engine ghi.
