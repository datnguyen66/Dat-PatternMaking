# Ví dụ: áo thun cơ bản, 4 size

Áo thun gồm thân trước và thân sau gập vải ở giữa, cùng một mảnh tay. Có 4 size S, M, L, XL, size gốc là M. Bước nhảy từ L lên XL lớn hơn các bước còn lại (size break) để thử khả năng xử lý bước nhảy không đều.

| File | Nội dung |
|---|---|
| `tee_graded.dxf` | rập đủ 4 size (mỗi size một block AAMA), có đường may (layer 14), bấm sườn và đỉnh tay, canh sợi, đường gập |
| `tee_base_M.dxf` | chỉ size gốc M, dùng để thử nhảy size |
| `spec.csv` | bảng thông số khách hàng (cm), 10 POM, có dung sai |
| `pom_map.json` | cách đo từng POM trên rập, và 3 cặp đường may (sườn, vai, đầu tay/vòng nách với cử động theo size) |

Đường may: 1 cm, lai 2 cm, đường gập 0. Các file này được sinh bằng `tests/make_example.py`.

Chạy từ thư mục skill:

```bash
python scripts/datpm.py check examples/basic-tee/tee_graded.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/check
python scripts/datpm.py review examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py grade examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py rename examples/basic-tee/tee_base_M.dxf --out out/tee
```

Lệnh `grade` nhảy S, L, XL từ size gốc M theo `spec.csv` và ghi `out/tee/tee_base_M_DATPM.dxf` + `.rul`. `review`, `grade`, `rename` dùng chung thư mục `out/tee`.

Kết quả mong đợi: `Verdict: PASS`. Có một cảnh báo về bảng thông số: vòng nách tăng 1,6 cm ở bước L→XL, khác các bước còn lại. Đó là do size break, không phải lỗi gõ.

Muốn xem engine bắt lỗi thế nào, hãy sửa một ô trong `spec.csv` (ví dụ đổi 1/2 ngực size L từ 54 thành 55) rồi chạy lại `check`.
