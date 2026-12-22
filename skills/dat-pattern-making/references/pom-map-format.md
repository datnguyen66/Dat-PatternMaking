# Map đo POM (`pom_map.json`): đặc tả

Map mô tả **cách lấy mỗi POM của áo thành phẩm từ các mảnh rập**. Engine đọc map, tìm điểm trên từng size, đo, cộng/trừ, rồi so với bảng thông số.

Ví dụ đầy đủ: `examples/basic-tee/pom_map.json`. Mẫu để điền: `templates/pom-map-top.template.json`, `templates/pom-map-pants.template.json`.

## Cấu trúc

```json
{
 "unit": "cm",
 "frame": "grain",
 "base_size": "M",
 "pattern_tolerance": 0.2,
 "seam_tolerance": 0.1,
 "seam_allowance": {"default": 1.0, "FRONT": 1.0},
 "shrinkage": {"warp": 3.0, "weft": 2.0, "method": "multiply"},
 "aliases": {"FRONT": "TS-001-FRONT"},
 "points": { "FRONT": { "SNP": {"vertex": 13}, "UA": {"rule": "5"} } },
 "poms": { "A": {"desc": "1/2 chest", "dir": "weft", "terms": [ ... ]} },
 "seams": [ { "name": "Side seam", "a": {...}, "b": {...}, "ease": 0, "tol": 0.1 } ]
}
```

| Khoá | Ý nghĩa | Mặc định |
|---|---|---|
| `unit` | đơn vị của mọi con số trong map (offset, minus, add, ease, tol, toạ độ `near`) | `cm` |
| `frame` | `grain`: trục Y theo canh sợi của mảnh (khuyên dùng); `dxf`: trục của file | `grain` |
| `base_size` | size dùng để xác định điểm bằng `near`/`vertex` khi số điểm khác nhau giữa các size | `Sample Size` của file, hoặc size giữa |
| `pattern_tolerance` | dung sai rập: lệch ≤ giá trị này là OK | 0,3 cm / 1/8" / 3 mm |
| `seam_tolerance` | dung sai đi đường may mặc định | 0,1 cm / 1/16" / 1 mm |
| `seam_allowance` | đường may, chỉ dùng khi mảnh **không có** đường may (layer 14) mà term lại cần `line: "sew"`. Một số, hoặc `{tên mảnh: số, "default": số}` | không có |
| `shrinkage` | co rút %: `warp` (dọc canh sợi), `weft` (ngang). `method`: `multiply` (rập = TP × (1+s)) hoặc `divide` (rập = TP ÷ (1−s)) | 0 |
| `aliases` | tên ngắn trong map → tên mảnh thật trong DXF. Tên thật có thể dùng `*` (ví dụ `"*FRONT*"`) | — |
| `points` | điểm đặt tên, theo từng mảnh | — |
| `poms` | công thức đo từng POM, khoá = mã POM | — |
| `seams` | các cặp cạnh để đi đường may | `[]` |
| `method` | cách nhảy từng chi tiết, `{alias: "affine"}`. `affine`: cả chi tiết nở đều một lần (thẳng theo canh sợi, hoặc hình quạt quanh tâm nếu có `polar`), mọi điểm ly, đường nội bộ đi theo, không điểm nào nhảy riêng. Dùng cho chi tiết nhiều ly / nhiều đường nội bộ (váy xếp ly, cạp chun). Chi tiết không có trong `method` nhảy theo điểm góc | điểm góc |
| `polar` | chi tiết hình quạt (váy xoè, cạp cong): `{alias: [A1, A2, B1, B2]}`, tâm quạt là giao của đường A1A2 và B1B2 (hai cạnh sườn). Chi tiết nở theo bán kính và góc quanh tâm, nên các size lồng như quạt, không bị bẻ | không có |
| `zero` | điểm đứng yên của chi tiết, `{alias: tên điểm}` | đầu dưới đường gập, hoặc tâm |

## Định nghĩa điểm (`points`)

Toạ độ luôn tính trong hệ trục của mảnh: Y theo canh sợi, X vuông góc. Lệnh `datpm.py points` in toạ độ trong đúng hệ này.

| Dạng | Ví dụ | Dùng khi |
|---|---|---|
| `vertex` | `{"vertex": 13}` | idx của đỉnh đường cắt (lấy từ `points`). Các size có cùng số điểm (bộ nhảy từ một rập gốc) dùng chung idx; nếu số điểm khác, engine tìm điểm tương ứng theo vị trí và ghi chú để kiểm tra |
| `rule` | `{"rule": "5"}` | số điểm nhảy `# 5` trong DXF AAMA. **Ổn định nhất** qua các size |
| `notch` | `{"notch": 0}` | bấm thứ k, đếm theo chiều đường viền từ đỉnh 0 |
| `extreme` | `{"extreme": "top-left"}` | đỉnh xa nhất theo hướng: top, bottom, left, right, top-left, top-right, bottom-left, bottom-right |
| `near` | `{"near": [9.0, 70.0]}` | đỉnh gần toạ độ (đơn vị map, hệ canh sợi, size gốc). Thêm `"snap": "outline"` để lấy điểm trên đường viền theo tỷ lệ chiều dài thay vì đỉnh |
| `along` | `{"along": "UA", "toward": "SIDE_HEM", "dist": 2.5}` | đi dọc đường viền từ một điểm, một đoạn `dist`, về phía điểm `toward` |
| `offset` | `{"offset": "UA", "dx": 0, "dy": -2.5}` | điểm tự do lệch khỏi một điểm. Thêm `"snap": true` để kéo về đường viền |
| `intersect` | `{"intersect": "SNP", "axis": "y", "dy": -15, "side": "right"}` | giao của đường ngang (axis y) hoặc dọc (axis x) qua một điểm (đã dịch) với đường viền. `side`: left/right/top/bottom/far |
| `between` | `{"between": ["A", "B"], "t": 0.5}` | điểm trên đoạn thẳng AB |

Điểm chưa điền (`{"vertex": null}`) gây lỗi ERR rõ ràng. Mẫu dùng cách này để nhắc phải điền.

## Phép đo (`terms`)

Giá trị POM = factor_POM × ( Σ factor × (phép đo − minus) + add ). Mọi phép đo tính bằng mm rồi đổi về đơn vị báo cáo.

| op | Tham số | Đo gì |
|---|---|---|
| `path` | `piece, from, to, via?, dir?, line?` | chiều dài dọc đường cắt (`line: "cut"`) hoặc đường may (`"sew"`) từ `from` đến `to`. Chiều đi: `via` (đi qua điểm này, **khuyên dùng**), hoặc `dir`: `forward` (theo thứ tự đỉnh), `backward`, `short` (mặc định, đoạn ngắn hơn), `long` |
| `dist` | `piece, from, to, line?` | khoảng cách thẳng |
| `dx` / `dy` | `piece, from, to, line?` | khoảng cách ngang / dọc theo canh sợi (giá trị tuyệt đối) |
| `width` | `piece, at, dy?, span?, line?` | bề rộng mảnh trên đường ngang qua `at` (dịch `dy`). `span`: `sum` (mặc định, tổng các đoạn), `max`, `outer` (mép ngoài cùng hai bên), `nearest` |
| `height` | `piece, at, dx?, span?, line?` | chiều cao mảnh trên đường dọc |
| `perimeter` | `piece, line?` | chu vi |
| `value` | `value` | hằng số (đơn vị map) |
| `pom` | `code` | giá trị của một POM khác trong map |

Tham số chung: `factor` (mặc định 1), `minus` (đơn vị map, trừ trước khi nhân, ví dụ bề rộng ly hay nẹp).

`line: "sew"`: điểm được chuyển sang đường may bằng cách tìm đỉnh đường may có hai cạnh song song với hai cạnh của góc cắt, đúng như khi thêm đường may (đúng cả khi đường may từng cạnh khác nhau, ví dụ 0 ở đường gập, 1 cm ở sườn, 2–4 cm ở lai). Nếu mảnh không có layer 14, engine offset đường cắt vào trong theo `seam_allowance`.

### Thuộc tính của một POM

```json
"A": {
  "desc": "1/2 Chest 2.5 cm below armhole",
  "spec": "A",
  "dir": "weft",
  "shrink": null,
  "ptol": null,
  "note": "đo thẳng, từ sườn đến sườn, 2,5 cm dưới nách; nửa thân trước + nửa thân sau",
  "terms": [
    {"op": "width", "piece": "FRONT", "at": "UA", "dy": -2.5, "line": "sew"},
    {"op": "width", "piece": "BACK",  "at": "UA", "dy": -2.5, "line": "sew"}
  ],
  "add": 0,
  "factor": 1
}
```

- `spec`: mã POM trong bảng thông số nếu khác khoá. Ví dụ khoá `CHEST`, spec `"101"`.
- `dir`: `warp` (dọc canh sợi: dài áo, dài tay, đáy), `weft` (ngang: ngực, eo, mông, rộng vai), `both` (trung bình, dùng cho vòng nách, vòng cổ), `none`.
- `shrink`: % co rút riêng cho POM này, thay cho `dir`.
- `ptol`: dung sai rập riêng (đơn vị map).

## Đi đường may (`seams`)

```json
{"name": "Sleeve cap / armhole",
 "a": {"piece": "SLEEVE", "from": "UA_R", "to": "UA_L", "via": "CAP_TOP", "line": "sew"},
 "b": {"terms": [
        {"piece": "FRONT", "from": "UA", "to": "SP", "dir": "forward", "line": "sew"},
        {"piece": "BACK",  "from": "UA", "to": "SP", "dir": "forward", "line": "sew"}]},
 "ease": {"S": 0.8, "M": 1.0, "L": 1.0, "XL": 1.2, "default": 1.0},
 "tol": 0.2,
 "notches": false,
 "notch_tol": 0.1,
 "notch_ease": [0.3, 0.7]}
```

- `a`, `b`: một đoạn (`piece, from, to, via/dir, line`) hoặc nhiều đoạn cộng lại (`terms`).
- Kiểm tra: `a − b − ease` trong khoảng ±`tol`. `ease` là một số hoặc giá trị theo size.
- `notches` (mặc định true): so số bấm và khoảng cách từ đầu đường may tới từng bấm trên hai cạnh; `notch_ease` là phần cử động dự kiến dồn trước mỗi bấm. Với cạnh ghép nhiều đoạn (`terms`), không so bấm: đặt `"notches": false`.

## Nhảy size: điểm đứng yên và POM không điều khiển

```json
"zero": {"FRONT": "CF_HEM", "BACK": "CB_HEM"}
```

- `zero`: điểm đứng yên của từng chi tiết khi nhảy size (thường là điểm gập ở lai hoặc giữa thân). Không khai báo thì engine chọn điểm góc thấp nhất trên cạnh gập. Chỉ ảnh hưởng vị trí của các size khi chồng lên nhau, không ảnh hưởng thông số.
- Trong một POM hoặc seam, `"grade": false` để `grade` không dùng nó làm mục tiêu (vẫn đo và báo cáo). Dùng cho POM tham khảo hoặc POM khách ghi sai.
- Mọi cặp cạnh may với nhau nên có trong `seams`: khi nhảy size, engine giữ chênh lệch của hai cạnh bằng size gốc cộng thay đổi của `ease`.
- Mọi điểm góc (điểm `turn`) và mọi điểm có tên trong map đều là điểm điều khiển, và là điểm có quy tắc trong rập xuất ra. Điểm cong giữa hai điểm điều khiển dời tỷ lệ theo chiều dài (như CAD). Đặt tên một điểm giữa đường cong dài chỉ khi thật cần điều khiển nó: mỗi điểm có tên là thêm một quy tắc.
