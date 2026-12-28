> [English](README.md) | **Tiếng Việt**

# mariadb-fulltext-vi

Tìm kiếm toàn văn (full-text) tiếng Việt trên MariaDB (InnoDB `FULLTEXT`)
cho đúng cách: chuẩn hoá Unicode NFC, đặt dấu thanh kiểu cũ/kiểu mới, bỏ dấu
(`đ` → `d`), danh sách từ dừng tiếng Việt tự biên soạn, cột "shingle" ghép hai
âm tiết liền nhau để khớp như cụm từ, cấu hình máy chủ cho âm tiết 1–2 chữ
cái, và bộ dựng truy vấn `MATCH … AGAINST … IN BOOLEAN MODE` an toàn. Viết
bằng Python thuần, không phụ thuộc thư viện ngoài khi chạy.

> Dự án cá nhân độc lập. Không phải sản phẩm chính thức của, và không được
> MariaDB Foundation hay MariaDB plc bảo trợ. MariaDB là nhãn hiệu của
> MariaDB plc / MariaDB Foundation.

## Vì sao cần

| Vấn đề | Chỉ mục `FULLTEXT` thông thường bị gì | Thư viện xử lý thế nào |
|---|---|---|
| Âm tiết ngắn | `innodb_ft_min_token_size` mặc định là 3 nên `Hà`, `đi`, `ở` không bao giờ được đánh chỉ mục | `mariadb-ftvi advice` → đặt bằng 1 |
| Từ dừng có sẵn | danh sách mặc định của InnoDB là tiếng Anh (`a`, `in`, …) — `in ấn` mất chữ `in` | bảng từ dừng riêng, chỉ áp dụng ở chỗ an toàn |
| Từ nhiều âm tiết | mỗi âm tiết là một token riêng; `Hà Nội` khớp cả "nội dung … Hà Giang" | cột `*_shingles` chứa token `ha_noi` |
| Người dùng gõ không dấu | gõ `ha noi` | cột bỏ dấu (`ha noi`), dùng khi truy vấn không có dấu |
| Vị trí dấu thanh | `hòa` và `hoà` khác nhau về byte | đặt dấu thống nhất (kiểu mới hoặc kiểu cũ) |
| Văn bản dạng NFD | chữ từ macOS/bộ gõ bị tách thành chữ + dấu tổ hợp | chuẩn hoá NFC ở mọi bước |

InnoDB không có bộ phân tích n-gram cho tiếng Việt, nên thư viện lưu thêm
các cột dẫn xuất mà ứng dụng điền khi ghi dữ liệu:

| Cột | Ví dụ với `Hòa Bình – Hà Nội` | Dùng khi |
|---|---|---|
| `body_norm` | `hoà bình hà nội` | truy vấn có dấu (phân biệt dấu) |
| `body_fold` | `hoa binh ha noi` | truy vấn không dấu |
| `body_shingles` | `hoa_binh binh_ha ha_noi` | truy vấn nhiều âm tiết (liền kề + xếp hạng) |

InnoDB coi `_` là ký tự của từ, nên `ha_noi` là một token với trọng số IDF
riêng.

## Bắt đầu nhanh

```bash
pip install git+https://github.com/thanhan92f1/mariadb-fulltext-vi@v0.1.0

# 1. Cấu hình máy chủ (cần khởi động lại)
mariadb-ftvi advice

# 2. Bảng từ dừng + cột dẫn xuất + chỉ mục FULLTEXT
mariadb-ftvi stopwords-sql --database search > stopwords.sql
mariadb-ftvi schema-sql --table docs --column body --stopword-table search/vi_stopwords > schema.sql
mariadb -u root -p search < stopwords.sql
mariadb -u root -p search < schema.sql
```

Điền các cột dẫn xuất khi ghi và tìm kiếm bằng tham số ràng buộc:

```python
import pymysql
from mariadb_fulltext_vi import build_query, prepare

conn = pymysql.connect(
    host="127.0.0.1",
    user="app",
    password="...",
    database="search",
    charset="utf8mb4",
    autocommit=True,
)
with conn.cursor() as cur:
    text = "Thủ đô Hà Nội có nhiều hồ đẹp."
    row = prepare(text)
    cur.execute(
        "INSERT INTO docs (body, body_norm, body_fold, body_shingles) VALUES (%s, %s, %s, %s)",
        (text, row.norm, row.fold, row.shingles),
    )
    sql, params = build_query("ha noi").to_sql("docs", select="id, body")
    cur.execute(sql, params)
    print(cur.fetchall())
```

Tuỳ chọn của `build_query`: `accent="auto" | "exact" | "fold"`, `phrase=True`
(các âm tiết phải liền nhau; `False` thì chỉ ưu tiên khi xếp hạng),
`drop_stopwords=True`, `style="new" | "old"`. Các toán tử boolean người dùng
gõ vào (`+ - < > ( ) ~ * " @`) bị loại bỏ, không bao giờ được diễn giải.

## Dòng lệnh

```text
mariadb-ftvi tones [--style new|old] TEXT   đặt dấu thanh chuẩn
mariadb-ftvi fold TEXT                      bỏ dấu
mariadb-ftvi shingles TEXT                  cặp âm tiết đã bỏ dấu
mariadb-ftvi prepare [TEXT]                 JSON từng dòng: norm/fold/shingles (stdin: mỗi dòng một tài liệu)
mariadb-ftvi stopwords-sql --database DB [--table T] [--server-default]
mariadb-ftvi schema-sql --table T [--column C] [--stopword-table DB/T]
mariadb-ftvi advice                         đoạn cấu hình my.cnf
mariadb-ftvi query --table T [--accent ...] [--any-order] TEXT
```

## Cấu hình máy chủ

```ini
[mariadb]
innodb_ft_min_token_size = 1   # mặc định 3 làm mất "hà", "đi", "ở"
ft_min_word_len = 1            # tương đương cho MyISAM/Aria
```

`innodb_ft_min_token_size` không đổi được khi đang chạy: khởi động lại máy
chủ rồi dựng lại các chỉ mục FULLTEXT đã có. Muốn đặt bảng từ dừng mặc định
cho cả máy chủ thì dùng `mariadb-ftvi stopwords-sql --server-default` (đặt
`innodb_ft_server_stopword_table`); còn `schema-sql` đặt
`innodb_ft_user_stopword_table` cho từng chỉ mục — an toàn hơn vì chỉ mục bỏ
dấu *không được* dùng từ dừng (`la` có thể là `là` — từ dừng — hoặc `lá`).

## Từ dừng

Xem [STOPWORDS.md](STOPWORDS.md): khoảng 70 hư từ một âm tiết, biên soạn
riêng cho dự án, giấy phép MIT. Từ phủ định (`không`), đại từ và số từ được
cố ý giữ lại để vẫn tìm được.

## Kiểm thử

* Unit test + doctest: `pip install -e '.[dev]' && pytest`.
* Integration test chạy trong CI với container MariaDB **10.11, 11.4 và
  11.8** khởi động bằng `--innodb-ft-min-token-size=1`; kiểm tra truy vấn có
  dấu và không dấu đều ra đúng dòng, khớp cụm từ loại các âm tiết không liền
  nhau, tìm được văn bản lưu dạng NFD, và không áp dụng từ dừng tiếng Anh có
  sẵn. Chạy cục bộ:

```bash
scripts/start-mariadb.sh 11.4 --innodb-ft-min-token-size=1   # cần Docker
MARIADB_HOST=127.0.0.1 MARIADB_PASSWORD=ci-root-pw pytest -m integration
```

## Giới hạn

* Tách từ theo âm tiết, không dùng từ điển. Shingle hai âm tiết bao phủ từ
  ghép hai âm tiết; cụm dài hơn được khớp bằng các cặp chồng lên nhau.
* Tìm không dấu vốn dĩ mơ hồ (`co` = `có`/`cô`/`cỏ`); hãy gõ có dấu để chính
  xác hơn.
* Cột dẫn xuất do ứng dụng điền (cột sinh tự động của MariaDB không gọi được
  Python).

## Giấy phép

MIT — xem [LICENSE](LICENSE).
