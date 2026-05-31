# Woolies Receipts

This repo contains local scripts for Woolworths Everyday Rewards receipt data.

Use it to answer questions such as:

- total spend by year, month, or week
- spend by store
- purchase frequency by product
- how prices changed for a product over time

## Data Flow

```text
download_raw.py
  -> data/raw_activity_pages_<run_id>.json
  -> data/raw_receipt_details_<run_id>.json

parse_clean.py
  -> data/clean_purchases.json
  -> data/parse_report.json

import_sqlite.py
  -> data/purchases.db
```

Keep raw API snapshots as JSON files. Run the parser to create a clean JSON file. Import the clean file into SQLite when you want SQL queries.

## Setup

Create a `.env` file with the API credentials used by `download_raw.py`:

```text
EVERYDAY_ACCESS_TOKEN=...
CLIENT_ID=...
```

Install the Python dependencies:

```bash
pip install requests python-dotenv
```

## Usage

Download raw receipt snapshots:

```bash
python download_raw.py
```

Parse raw snapshots into clean purchase data:

```bash
python parse_clean.py
```

Import the clean data into SQLite:

```bash
python import_sqlite.py
```

Open the database with the SQLite CLI:

```bash
sqlite3 data/purchases.db
```

## Useful Queries

Total spend:

```sql
select round(sum(total), 2) as total_spend
from purchases;
```

Monthly spend:

```sql
select *
from spend_by_month
order by month;
```

Spend by store:

```sql
select *
from spend_by_store
order by total_spend desc;
```

Product spend:

```sql
select canonical_description, total_spend, purchase_count
from item_spend
where canonical_description like '%milk%'
order by total_spend desc;
```

Product price history:

```sql
select item_date, store_name, quantity, quantity_unit, unit_price, line_total
from item_price_history
where canonical_description = 'woolworths lite milk pdm 3l'
order by item_date;
```

## Files

- `download_raw.py`: downloads raw API responses
- `parse_clean.py`: converts raw receipt data into clean purchase JSON
- `import_sqlite.py`: imports clean JSON into SQLite
- `queries.py`: GraphQL query strings used by the downloader

Git ignores `.env`, `data/`, local databases, and virtualenv files.
