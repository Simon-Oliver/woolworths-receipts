import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


DATA_DIR = Path("data")
CLEAN_FILE = DATA_DIR / "clean_purchases.json"
DB_FILE = DATA_DIR / "purchases.db"


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run parse_clean.py before importing to SQLite."
        )

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")

    return data


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def json_text(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def store_key(store: dict[str, Any]) -> str:
    store_number = store.get("store_number")
    if store_number:
        return f"store_number:{store_number}"

    seed = {
        "name": store.get("name"),
        "location": store.get("location"),
        "division": store.get("division"),
    }
    digest = hashlib.sha256(json_text(seed).encode("utf-8")).hexdigest()[:16]
    return f"store_hash:{digest}"


def connect() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS import_runs (
  import_id INTEGER PRIMARY KEY AUTOINCREMENT,
  clean_file_path TEXT NOT NULL,
  clean_file_hash TEXT NOT NULL,
  imported_at TEXT NOT NULL,
  purchase_count INTEGER NOT NULL,
  line_item_count INTEGER NOT NULL,
  source_files_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stores (
  store_id INTEGER PRIMARY KEY AUTOINCREMENT,
  store_key TEXT NOT NULL UNIQUE,
  name TEXT,
  location TEXT,
  store_number TEXT,
  division TEXT
);

CREATE TABLE IF NOT EXISTS purchases (
  purchase_id TEXT PRIMARY KEY,
  activity_id TEXT,
  receipt_source TEXT,
  receipt_type TEXT,
  purchase_date TEXT,
  date_confidence TEXT,
  store_id INTEGER REFERENCES stores(store_id),
  store_name TEXT,
  store_number TEXT,
  total REAL,
  transaction_amount REAL,
  gst REAL,
  savings REAL,
  line_item_count INTEGER,
  order_number TEXT,
  transaction_barcode TEXT,
  source_files_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS line_items (
  line_item_id TEXT PRIMARY KEY,
  purchase_id TEXT NOT NULL REFERENCES purchases(purchase_id) ON DELETE CASCADE,
  line_number INTEGER NOT NULL,
  item_date TEXT,
  store_name TEXT,
  store_number TEXT,
  receipt_source TEXT,
  description TEXT,
  canonical_description TEXT,
  quantity REAL,
  quantity_unit TEXT,
  unit_price REAL,
  line_total REAL,
  section TEXT,
  discounted INTEGER NOT NULL DEFAULT 0,
  raw_description TEXT,
  raw_amount TEXT,
  raw_quantity_line TEXT
);

CREATE INDEX IF NOT EXISTS idx_purchases_date ON purchases(purchase_date);
CREATE INDEX IF NOT EXISTS idx_purchases_store ON purchases(store_id);
CREATE INDEX IF NOT EXISTS idx_purchases_store_name ON purchases(store_name);
CREATE INDEX IF NOT EXISTS idx_line_items_purchase ON line_items(purchase_id);
CREATE INDEX IF NOT EXISTS idx_line_items_canonical ON line_items(canonical_description);
CREATE INDEX IF NOT EXISTS idx_line_items_date ON line_items(item_date);

CREATE VIEW IF NOT EXISTS spend_by_year AS
SELECT
  substr(purchase_date, 1, 4) AS year,
  round(sum(total), 2) AS total_spend,
  count(*) AS purchase_count
FROM purchases
WHERE purchase_date IS NOT NULL
GROUP BY year;

CREATE VIEW IF NOT EXISTS spend_by_month AS
SELECT
  substr(purchase_date, 1, 7) AS month,
  round(sum(total), 2) AS total_spend,
  count(*) AS purchase_count
FROM purchases
WHERE purchase_date IS NOT NULL
GROUP BY month;

CREATE VIEW IF NOT EXISTS spend_by_week AS
SELECT
  strftime('%Y-W%W', purchase_date) AS week,
  round(sum(total), 2) AS total_spend,
  count(*) AS purchase_count
FROM purchases
WHERE purchase_date IS NOT NULL
GROUP BY week;

CREATE VIEW IF NOT EXISTS spend_by_store AS
SELECT
  store_name,
  store_number,
  round(sum(total), 2) AS total_spend,
  count(*) AS purchase_count
FROM purchases
GROUP BY store_name, store_number;

CREATE VIEW IF NOT EXISTS item_spend AS
SELECT
  canonical_description,
  description,
  round(sum(line_total), 2) AS total_spend,
  round(sum(quantity), 3) AS total_quantity,
  count(*) AS purchase_count
FROM line_items
WHERE canonical_description IS NOT NULL
GROUP BY canonical_description, description;

CREATE VIEW IF NOT EXISTS item_price_history AS
SELECT
  canonical_description,
  description,
  item_date,
  store_name,
  quantity,
  quantity_unit,
  unit_price,
  line_total,
  purchase_id
FROM line_items
WHERE canonical_description IS NOT NULL
  AND unit_price IS NOT NULL
ORDER BY canonical_description, item_date;
"""


def create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA_SQL)


def upsert_store(connection: sqlite3.Connection, store: dict[str, Any]) -> int:
    key = store_key(store)

    connection.execute(
        """
        INSERT INTO stores (store_key, name, location, store_number, division)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(store_key) DO UPDATE SET
          name = excluded.name,
          location = excluded.location,
          store_number = excluded.store_number,
          division = excluded.division
        """,
        (
            key,
            store.get("name"),
            store.get("location"),
            store.get("store_number"),
            store.get("division"),
        ),
    )

    row = connection.execute(
        "SELECT store_id FROM stores WHERE store_key = ?",
        (key,),
    ).fetchone()

    if row is None:
        raise RuntimeError(f"Failed to load store after upsert: {key}")

    return int(row["store_id"])


def upsert_purchase(
    connection: sqlite3.Connection,
    purchase: dict[str, Any],
    store_id: int,
) -> None:
    store = purchase.get("store") or {}

    connection.execute(
        """
        INSERT INTO purchases (
          purchase_id,
          activity_id,
          receipt_source,
          receipt_type,
          purchase_date,
          date_confidence,
          store_id,
          store_name,
          store_number,
          total,
          transaction_amount,
          gst,
          savings,
          line_item_count,
          order_number,
          transaction_barcode,
          source_files_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(purchase_id) DO UPDATE SET
          activity_id = excluded.activity_id,
          receipt_source = excluded.receipt_source,
          receipt_type = excluded.receipt_type,
          purchase_date = excluded.purchase_date,
          date_confidence = excluded.date_confidence,
          store_id = excluded.store_id,
          store_name = excluded.store_name,
          store_number = excluded.store_number,
          total = excluded.total,
          transaction_amount = excluded.transaction_amount,
          gst = excluded.gst,
          savings = excluded.savings,
          line_item_count = excluded.line_item_count,
          order_number = excluded.order_number,
          transaction_barcode = excluded.transaction_barcode,
          source_files_json = excluded.source_files_json
        """,
        (
            purchase["purchase_id"],
            purchase.get("activity_id"),
            purchase.get("receipt_source"),
            purchase.get("receipt_type"),
            purchase.get("date"),
            purchase.get("date_confidence"),
            store_id,
            store.get("name"),
            store.get("store_number"),
            purchase.get("total"),
            purchase.get("transaction_amount"),
            purchase.get("gst"),
            purchase.get("savings"),
            purchase.get("line_item_count"),
            purchase.get("order_number"),
            purchase.get("transaction_barcode"),
            json_text(purchase.get("source_files", [])),
        ),
    )


def replace_line_items(
    connection: sqlite3.Connection,
    purchase: dict[str, Any],
) -> int:
    purchase_id = purchase["purchase_id"]
    connection.execute("DELETE FROM line_items WHERE purchase_id = ?", (purchase_id,))

    rows = []
    for item in purchase.get("line_items", []):
        rows.append(
            (
                item["line_item_id"],
                purchase_id,
                item.get("line_number"),
                item.get("date"),
                item.get("store_name"),
                item.get("store_number"),
                item.get("receipt_source"),
                item.get("description"),
                item.get("canonical_description"),
                item.get("quantity"),
                item.get("quantity_unit"),
                item.get("unit_price"),
                item.get("line_total"),
                item.get("section"),
                1 if item.get("discounted") else 0,
                item.get("raw_description"),
                item.get("raw_amount"),
                item.get("raw_quantity_line"),
            )
        )

    connection.executemany(
        """
        INSERT INTO line_items (
          line_item_id,
          purchase_id,
          line_number,
          item_date,
          store_name,
          store_number,
          receipt_source,
          description,
          canonical_description,
          quantity,
          quantity_unit,
          unit_price,
          line_total,
          section,
          discounted,
          raw_description,
          raw_amount,
          raw_quantity_line
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )

    return len(rows)


def import_clean_file(connection: sqlite3.Connection, clean_data: dict[str, Any]) -> dict[str, Any]:
    purchases = clean_data.get("purchases", [])
    if not isinstance(purchases, list):
        raise ValueError("clean_purchases.json must contain a purchases list")

    existing_purchase_ids = {
        row["purchase_id"]
        for row in connection.execute("SELECT purchase_id FROM purchases")
    }

    inserted = 0
    updated = 0
    inserted_line_items = 0

    for purchase in purchases:
        if not isinstance(purchase, dict) or not purchase.get("purchase_id"):
            continue

        if purchase["purchase_id"] in existing_purchase_ids:
            updated += 1
        else:
            inserted += 1

        store_id = upsert_store(connection, purchase.get("store") or {})
        upsert_purchase(connection, purchase, store_id)
        inserted_line_items += replace_line_items(connection, purchase)

    metadata = clean_data.get("metadata") or {}
    source_files = metadata.get("source_files", [])
    connection.execute(
        """
        INSERT INTO import_runs (
          clean_file_path,
          clean_file_hash,
          imported_at,
          purchase_count,
          line_item_count,
          source_files_json
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            str(CLEAN_FILE),
            file_hash(CLEAN_FILE),
            datetime.now().astimezone().isoformat(timespec="seconds"),
            len(purchases),
            inserted_line_items,
            json_text(source_files),
        ),
    )

    return {
        "db_file": str(DB_FILE),
        "clean_file": str(CLEAN_FILE),
        "purchases_seen": len(purchases),
        "purchases_inserted": inserted,
        "purchases_updated": updated,
        "line_items_written": inserted_line_items,
        "stores": connection.execute("SELECT count(*) FROM stores").fetchone()[0],
        "purchase_rows": connection.execute("SELECT count(*) FROM purchases").fetchone()[0],
        "line_item_rows": connection.execute("SELECT count(*) FROM line_items").fetchone()[0],
    }


def main() -> None:
    clean_data = load_json(CLEAN_FILE)

    with connect() as connection:
        create_schema(connection)
        report = import_clean_file(connection, clean_data)

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
