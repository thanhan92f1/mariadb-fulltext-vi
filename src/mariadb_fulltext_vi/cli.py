"""Command line interface: ``mariadb-ftvi``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict

from . import __version__
from .normalize import fold_diacritics, normalize_tones
from .sql import (
    SERVER_ADVICE,
    Columns,
    build_query,
    schema_sql,
    server_stopword_sql,
    stopword_table_sql,
)
from .text import prepare, shingles


def _text_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("text", nargs="?", help="text to process (default: read stdin)")


def _read_text(value: str | None) -> str:
    return value if value is not None else sys.stdin.read()


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mariadb-ftvi", description="Vietnamese full-text search helpers for MariaDB."
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    tones = sub.add_parser("tones", help="normalise tone-mark placement")
    tones.add_argument("--style", choices=["new", "old"], default="new")
    _text_arg(tones)
    _text_arg(sub.add_parser("fold", help="remove diacritics (đ -> d)"))
    _text_arg(sub.add_parser("shingles", help="print folded syllable bigrams"))
    _text_arg(sub.add_parser("prepare", help="print index columns as JSON lines"))

    stop = sub.add_parser("stopwords-sql", help="SQL for a Vietnamese stopword table")
    stop.add_argument("--database", required=True)
    stop.add_argument("--table", default="vi_stopwords")
    stop.add_argument(
        "--server-default",
        action="store_true",
        help="also emit SET GLOBAL innodb_ft_server_stopword_table",
    )

    schema = sub.add_parser("schema-sql", help="DDL for derived columns + FULLTEXT indexes")
    schema.add_argument("--table", required=True)
    schema.add_argument("--column", default="body", help="source column name")
    schema.add_argument("--stopword-table", help="db_name/table_name")

    sub.add_parser("advice", help="print recommended server settings")

    query = sub.add_parser("query", help="print SQL + params for a user search")
    query.add_argument("--table", required=True)
    query.add_argument("--column", default="body")
    query.add_argument("--accent", choices=["auto", "exact", "fold"], default="auto")
    query.add_argument(
        "--any-order", action="store_true", help="do not require syllables to be adjacent"
    )
    query.add_argument("--limit", type=int, default=20)
    query.add_argument("text")
    return p


def _columns(source: str) -> Columns:
    return Columns(source, f"{source}_norm", f"{source}_fold", f"{source}_shingles")


def run(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    out = sys.stdout
    if args.command == "tones":
        out.write(normalize_tones(_read_text(args.text), args.style) + "\n")
    elif args.command == "fold":
        out.write(fold_diacritics(_read_text(args.text)) + "\n")
    elif args.command == "shingles":
        out.write(" ".join(shingles(_read_text(args.text))) + "\n")
    elif args.command == "prepare":
        source = [args.text] if args.text is not None else sys.stdin.read().splitlines()
        for line in source:
            out.write(json.dumps(asdict(prepare(line)), ensure_ascii=False) + "\n")
    elif args.command == "stopwords-sql":
        out.write(stopword_table_sql(args.database, args.table))
        if args.server_default:
            out.write(server_stopword_sql(args.database, args.table))
    elif args.command == "schema-sql":
        out.write(schema_sql(args.table, _columns(args.column), args.stopword_table))
    elif args.command == "advice":
        out.write(SERVER_ADVICE)
    elif args.command == "query":
        q = build_query(args.text, accent=args.accent, phrase=not args.any_order)
        sql, params = q.to_sql(args.table, _columns(args.column), limit=args.limit)
        out.write(json.dumps({"sql": sql, "params": params}, ensure_ascii=False, indent=2) + "\n")
    return 0


def main() -> None:
    try:
        raise SystemExit(run())
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        raise SystemExit(2) from exc
