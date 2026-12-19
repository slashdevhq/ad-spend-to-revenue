"""Connect ad spend to closed deals, from a folder of four CSV files.

    python3 example/run.py                     use the made-up demo data
    python3 example/run.py --credit first      credit the first ad instead of the last one
    python3 example/run.py --csv my_folder     use your own files, same names and columns

Runs offline. The data is loaded into memory only. Nothing is saved or sent.
"""
import argparse
import csv
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
DEMO = HERE / "data"
TABLES = ["campaigns", "ad_spend", "leads", "deals"]


class DataError(Exception):
    """A problem in the CSV files that the user can fix."""


def parse_time(text):
    """Read a time like 2026-03-31T14:05:00-05:00 or 2026-03-31T19:05:00Z. The time zone is required."""
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d{3}|\.\d{6})?)?(Z|[+-]\d\d:\d\d)", text):
        raise ValueError("needs a time with a time zone, like 2026-03-31T14:05:00-05:00")
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def load(folder, credit="last"):
    """Read the CSV files into an in-memory SQLite database."""
    db = sqlite3.connect(":memory:")
    try:
        fill(db, folder, credit)
    except Exception:
        db.close()
        raise
    return db


def fill(db, folder, credit):
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
    for table in TABLES:
        load_table(db, table, Path(folder) / f"{table}.csv")
    currencies = [row[0] for row in db.execute("SELECT DISTINCT currency FROM deals ORDER BY 1")]
    if len(currencies) > 1:
        raise DataError(f"deals.csv mixes currencies ({', '.join(currencies)}). Convert them to one first.")
    # The one place that decides which ad gets the credit. Every query reads this view.
    column = {"first": "first_campaign_id", "last": "last_campaign_id"}[credit]
    db.execute(f"""CREATE VIEW credited_leads AS
                   SELECT l.*, c.campaign_id, COALESCE(c.campaign_name, '(no campaign)') AS campaign
                   FROM leads l LEFT JOIN campaigns c ON c.campaign_id = l.{column}""")


def load_table(db, table, path):
    if not path.is_file():
        raise DataError(f"Missing file: {path}")
    columns = [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
    insert = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})"
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    except UnicodeDecodeError:
        raise DataError(f"{path.name} is not UTF-8. Save it again as 'CSV UTF-8'.") from None
    reader = csv.DictReader(lines)
    missing = [c for c in columns if c not in (reader.fieldnames or [])]
    if missing:
        raise DataError(f"{path.name} is missing column(s): {', '.join(missing)}")
    for row in reader:
        values = [(row[c] or "").strip() or None for c in columns]  # blank means unknown
        for column, value in zip(columns, values):
            if column.endswith("_at") and value:
                try:
                    parse_time(value)
                except ValueError as error:
                    raise DataError(f"{path.name} line {reader.line_num}: {column} {value!r}: {error}") from None
        try:
            db.execute(insert, values)
        except sqlite3.IntegrityError as error:
            hint = " (it points to an ID that is not in the other file, such as a campaign that is not in campaigns.csv)" if "FOREIGN KEY" in str(error) else ""
            raise DataError(f"{path.name} line {reader.line_num}: {error}{hint}") from None
    if reader.line_num < 2:
        raise DataError(f"{path.name} has no rows")


def unknown_campaigns(db, credit):
    """Describe leads whose campaign is not in campaigns.csv, or return None."""
    rows = db.execute(f"""SELECT {credit}_campaign_id AS id, COUNT(*) AS leads FROM leads
                          WHERE {credit}_campaign_id NOT IN (SELECT campaign_id FROM campaigns)
                          GROUP BY 1 ORDER BY 2 DESC, 1""").fetchall()
    if not rows:
        return None
    examples = ", ".join(ascii(row["id"][:40]) for row in rows[:5])
    return (f"CHECK THIS: {sum(row['leads'] for row in rows)} leads have a campaign that is not in campaigns.csv. "
            f"They are counted under (no campaign).\nFor example: {examples}")


def run_query(db, path):
    """Return the question, the column names and the rows of one .sql file."""
    sql = path.read_text(encoding="utf-8")
    question = sql.splitlines()[0].lstrip("- ")
    cursor = db.execute(sql)
    return question, [c[0] for c in cursor.description], cursor.fetchall()


def cell(value, column=""):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:,.1f}" if column.endswith(("_pct", "_days")) else f"{value:,.2f}"
    return f"{value:,}" if isinstance(value, int) else value


def format_table(columns, rows):
    lines = [columns] + [[cell(v, c) for v, c in zip(row, columns)] for row in rows]
    widths = [max(len(line[i]) for line in lines) for i in range(len(columns))]
    is_text = [any(isinstance(row[i], str) for row in rows) for i in range(len(columns))]
    lines.insert(1, ["-" * w for w in widths])
    return "\n".join(
        "  ".join(v.ljust(w) if left else v.rjust(w) for v, w, left in zip(line, widths, is_text)).rstrip()
        for line in lines)


def main():
    parser = argparse.ArgumentParser(description="Connect ad spend to closed deals.")
    parser.add_argument("--csv", metavar="FOLDER", default=DEMO, help="folder with your own four CSV files")
    parser.add_argument("--credit", choices=["last", "first"], default="last",
                        help="which ad gets the credit when a lead clicked more than one (default: last)")
    args = parser.parse_args()
    try:
        db = load(args.csv, args.credit)
    except DataError as error:
        sys.exit(f"Could not load the data. {error}")
    if Path(args.csv) == DEMO:
        print("Demo data. Every company, lead and number is made up. These are not benchmarks.")
    print(f"Credit goes to the {args.credit} ad the lead clicked.\n")
    note = unknown_campaigns(db, args.credit)
    if note:
        print(note + "\n")
    for path in sorted((HERE / "queries").glob("*.sql")):
        question, columns, rows = run_query(db, path)
        print(f"{path.stem[:2]}. {question}\n\n{format_table(columns, rows)}\n\n    How it is counted: queries/{path.name}\n")


if __name__ == "__main__":
    main()
