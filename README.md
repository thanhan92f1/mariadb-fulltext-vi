> **English** | [Tiếng Việt](README.vi.md)

# mariadb-fulltext-vi

Vietnamese full-text search on MariaDB (InnoDB `FULLTEXT`), done properly:
Unicode NFC, old/new tone-mark placement, diacritic folding (`đ` → `d`), a
curated Vietnamese stopword list, syllable-bigram "shingles" for phrase-like
matching, server settings for 1–2 letter syllables, and a safe
`MATCH … AGAINST … IN BOOLEAN MODE` query builder. Pure Python, no runtime
dependencies.

> An independent personal project. Not an official product of, and not
> endorsed by, the MariaDB Foundation or MariaDB plc. MariaDB is a trademark
> of MariaDB plc / MariaDB Foundation.

## Why this is needed

| Problem | What goes wrong with a plain `FULLTEXT` index | What this library does |
|---|---|---|
| Short syllables | `innodb_ft_min_token_size` defaults to 3, so `Hà`, `đi`, `ở` are never indexed | `mariadb-ftvi advice` → set it to 1 |
| Built-in stopwords | InnoDB's default list is English (`a`, `in`, …) — `in ấn` loses `in` | own stopword table, applied only where safe |
| Multi-syllable words | each syllable is a separate token; `Hà Nội` also matches "nội dung … Hà Giang" | a `*_shingles` column with `ha_noi` tokens |
| No diacritics typed | users type `ha noi` | a folded column (`ha noi`) searched when the query has no diacritics |
| Tone placement | `hòa` ≠ `hoà` byte-wise | canonical tone placement (new or old style) |
| NFD input | macOS/IME text splits into letter + combining mark | NFC everywhere |

MariaDB has no n-gram parser for InnoDB, so the library stores derived
columns that your application fills when it writes a row:

| Column | Example for `Hòa Bình – Hà Nội` | Searched when |
|---|---|---|
| `body_norm` | `hoà bình hà nội` | query contains diacritics (accent-sensitive) |
| `body_fold` | `hoa binh ha noi` | query has no diacritics |
| `body_shingles` | `hoa_binh binh_ha ha_noi` | multi-syllable queries (adjacency + ranking) |

InnoDB treats `_` as a word character, so `ha_noi` is one token with its own
IDF weight.

## Quick start

```bash
pip install git+https://github.com/thanhan92f1/mariadb-fulltext-vi@v0.1.0

# 1. Server settings (restart required)
mariadb-ftvi advice

# 2. Stopword table + derived columns + FULLTEXT indexes
mariadb-ftvi stopwords-sql --database search > stopwords.sql
mariadb-ftvi schema-sql --table docs --column body --stopword-table search/vi_stopwords > schema.sql
mariadb -u root -p search < stopwords.sql
mariadb -u root -p search < schema.sql
```

Fill the derived columns when writing, and search with bind parameters:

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

`build_query` options: `accent="auto" | "exact" | "fold"`, `phrase=True`
(syllables must be adjacent; `False` only boosts adjacent ones),
`drop_stopwords=True`, `style="new" | "old"`. Boolean-mode operators typed by
users (`+ - < > ( ) ~ * " @`) are stripped, never interpreted.

## CLI

```text
mariadb-ftvi tones [--style new|old] TEXT   canonical tone placement
mariadb-ftvi fold TEXT                      remove diacritics
mariadb-ftvi shingles TEXT                  folded syllable bigrams
mariadb-ftvi prepare [TEXT]                 JSON lines with norm/fold/shingles (stdin: one doc per line)
mariadb-ftvi stopwords-sql --database DB [--table T] [--server-default]
mariadb-ftvi schema-sql --table T [--column C] [--stopword-table DB/T]
mariadb-ftvi advice                         my.cnf snippet
mariadb-ftvi query --table T [--accent ...] [--any-order] TEXT
```

## Server settings

```ini
[mariadb]
innodb_ft_min_token_size = 1   # default 3 drops "hà", "đi", "ở"
ft_min_word_len = 1            # MyISAM/Aria equivalent
```

`innodb_ft_min_token_size` is read-only at runtime: restart the server, then
rebuild existing FULLTEXT indexes. For a server-wide stopword default use
`mariadb-ftvi stopwords-sql --server-default` (sets
`innodb_ft_server_stopword_table`); `schema-sql` instead sets
`innodb_ft_user_stopword_table` per index, which is safer because the folded
index must *not* use stopwords (`la` could be `là` (stopword) or `lá` (leaf)).

## Stopwords

See [STOPWORDS.md](STOPWORDS.md): about 70 single-syllable function words,
written for this project, MIT licensed. Negation (`không`), pronouns and
numerals are intentionally kept searchable.

## Tests

* Unit tests + doctests: `pip install -e '.[dev]' && pytest`.
* Integration tests run in CI against MariaDB **10.11, 11.4 and 11.8**
  containers started with `--innodb-ft-min-token-size=1`; they check that
  queries with and without diacritics find the expected rows, that phrase
  matching excludes non-adjacent syllables, that NFD-stored text is found and
  that English built-in stopwords are not applied. Locally:

```bash
scripts/start-mariadb.sh 11.4 --innodb-ft-min-token-size=1   # needs Docker
MARIADB_HOST=127.0.0.1 MARIADB_PASSWORD=ci-root-pw pytest -m integration
```

## Limitations

* Word segmentation is syllable-based; no dictionary segmentation. Bigram
  shingles cover two-syllable words and phrases; longer phrases are matched
  as overlapping bigrams.
* Folded search is ambiguous by nature (`co` = `có`/`cô`/`cỏ`); type
  diacritics for precision.
* Derived columns are filled by the application (MariaDB generated columns
  cannot call Python).

## License

MIT — see [LICENSE](LICENSE).
