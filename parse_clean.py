import json
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any


DATA_DIR = Path("data")
CLEAN_FILE = DATA_DIR / "clean_purchases.json"
PARSE_REPORT_FILE = DATA_DIR / "parse_report.json"


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    temp_path.replace(path)
    print(f"Saved {path}")


def money_to_float(value: Any) -> float | None:
    if value is None:
        return None

    if isinstance(value, int | float):
        return float(value)

    text = str(value).strip()
    if not text:
        return None

    text = (
        text
        .replace("$", "")
        .replace(",", "")
        .replace("−", "-")
        .strip()
    )

    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None

    return float(match.group(0))


def clean_description(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    text = re.sub(r"^[#*^]+\s*", "", text)
    text = re.sub(r"\s+", " ", text)
    return text or None


def canonical_item_name(value: Any) -> str | None:
    description = clean_description(value)
    if not description:
        return None

    return description.lower()


def stable_hash(value: Any, length: int = 16) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sha256(encoded).hexdigest()[:length]


def find_receipt_pages(raw_receipt: dict[str, Any]) -> list[dict[str, Any]]:
    activity_details = (
        raw_receipt
        .get("receiptDetailResponse", {})
        .get("data", {})
        .get("activityDetails", {})
    )

    pages: list[dict[str, Any]] = []
    for tab in activity_details.get("tabs", []) or []:
        page = tab.get("page")
        if isinstance(page, dict):
            pages.append(page)

    return pages


def parse_instore_date(page: dict[str, Any]) -> tuple[str | None, str]:
    for block in page.get("details", []) or []:
        if block.get("__typename") != "ReceiptDetailsFooter":
            continue

        transaction_details = block.get("transactionDetails") or ""
        match = re.search(r"\b(\d{2})/(\d{2})/(\d{4})\b", transaction_details)
        if match:
            day, month, year = match.groups()
            return f"{year}-{month}-{day}", "full"

    return None, "missing"


def parse_online_date(page: dict[str, Any]) -> tuple[str | None, str]:
    for card in page.get("cards", []) or []:
        if card.get("__typename") != "OnlineReceiptOrderCard":
            continue

        for item in card.get("orderItems", []) or []:
            if str(item.get("description")).lower() != "date":
                continue

            raw_date = item.get("value")
            if not raw_date:
                continue

            parsed = None
            for date_format in ("%d %B %Y", "%d %b %Y"):
                try:
                    parsed = datetime.strptime(str(raw_date), date_format)
                    break
                except ValueError:
                    pass

            if not parsed:
                continue

            return parsed.date().isoformat(), "full"

    return None, "missing"


def parse_display_date(display_date: Any) -> tuple[str | None, str]:
    if not display_date:
        return None, "missing"

    text = str(display_date).strip()
    match = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3})\b", text)
    if not match:
        return None, "missing"

    # The activity list omits the year, so keep this out of the canonical date.
    return None, "partial"


def receipt_footer(page: dict[str, Any]) -> dict[str, Any]:
    for block in page.get("details", []) or []:
        if block.get("__typename") == "ReceiptDetailsFooter":
            return block

    return {}


def parse_instore_page(page: dict[str, Any]) -> dict[str, Any]:
    parsed: dict[str, Any] = {
        "receipt_type": "instore",
        "store": {},
        "total": None,
        "gst": None,
        "receipt_total": None,
        "savings": None,
        "line_items": [],
        "transaction_barcode": None,
    }

    for block in page.get("details", []) or []:
        typename = block.get("__typename")

        if typename == "ReceiptDetailsHeader":
            store_number = block.get("storeNo")
            parsed["store"] = {
                "name": clean_store_name(block.get("title"), store_number),
                "location": clean_description(block.get("content")),
                "store_number": store_number,
                "division": block.get("division"),
            }

        elif typename == "ReceiptDetailsTotal":
            parsed["total"] = money_to_float(block.get("total"))

        elif typename == "ReceiptDetailsItems":
            parsed["line_items"].extend(
                parse_receipt_line_rows(
                    [
                        {
                            "description": item.get("description"),
                            "amount": item.get("amount"),
                            "section": None,
                            "discounted": item.get("prefixChar") in {"*", "^"},
                        }
                        for item in block.get("items", []) or []
                    ]
                )
            )

        elif typename == "ReceiptDetailsSummary":
            parsed["gst"] = money_to_float((block.get("gst") or {}).get("amount"))
            parsed["receipt_total"] = money_to_float(
                (block.get("receiptTotal") or {}).get("amount")
            )

        elif typename == "ReceiptDetailsSavings":
            parsed["savings"] = money_to_float(block.get("savings"))

        elif typename == "ReceiptDetailsFooter":
            barcode = block.get("barcode") or {}
            parsed["transaction_barcode"] = barcode.get("value")

    return parsed


def parse_online_page(page: dict[str, Any]) -> dict[str, Any]:
    parsed: dict[str, Any] = {
        "receipt_type": "online",
        "store": {
            "name": "Woolworths Online",
            "location": None,
            "store_number": None,
            "division": "ONLINE",
        },
        "total": None,
        "gst": None,
        "receipt_total": None,
        "savings": None,
        "line_items": [],
        "order_number": None,
    }

    for card in page.get("cards", []) or []:
        typename = card.get("__typename")

        if typename == "OnlineReceiptTotalCard":
            parsed["total"] = money_to_float(card.get("total"))

        elif typename == "OnlineReceiptHeaderCard":
            heading = clean_description(card.get("heading"))
            if heading:
                parsed["store"]["name"] = heading

        elif typename == "OnlineReceiptOrderCard":
            for item in card.get("orderItems", []) or []:
                if item.get("description") == "Invoice/Order Number":
                    parsed["order_number"] = item.get("value")

        elif typename == "OnlineReceiptDepartmentCard":
            for department in card.get("departmentBlocks", []) or []:
                department_title = department.get("departmentTitle") or {}
                section = clean_description(
                    department_title.get("description") or department_title.get("value")
                )
                parsed["line_items"].extend(
                    parse_receipt_line_rows(
                        [
                            {
                                "description": item.get("description"),
                                "amount": item.get("value"),
                                "section": section,
                                "discounted": str(item.get("description", "")).startswith("*"),
                            }
                            for item in department.get("departmentItems", []) or []
                            if not item.get("strikethrough")
                        ]
                    )
                )

        elif typename == "OnlineReceiptSummaryCard":
            invoice_total = card.get("invoiceTotal") or {}
            parsed["receipt_total"] = money_to_float(invoice_total.get("invoiceTotalValue"))
            parsed["gst"] = money_to_float(invoice_total.get("gstValue"))

    return parsed


QTY_RE = re.compile(
    r"^Qty\s+(?P<quantity>\d+(?:\.\d+)?)\s+@\s+\$(?P<unit_price>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)

WEIGHT_RE = re.compile(
    r"^(?P<quantity>\d+(?:\.\d+)?)\s+kg\s+NET\s+@\s+\$(?P<unit_price>\d+(?:\.\d+)?)/kg",
    re.IGNORECASE,
)


def clean_store_name(title: Any, store_number: Any) -> str | None:
    name = clean_description(title)
    if not name:
        return None

    if store_number:
        name = re.sub(rf"^{re.escape(str(store_number))}\s+", "", name).strip()

    return name or None


def parse_receipt_line_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    for row in rows:
        raw_description = row.get("description")
        description = clean_description(raw_description)
        amount = money_to_float(row.get("amount"))

        if not description:
            continue

        qty_match = QTY_RE.match(description)
        if qty_match and items:
            previous = items[-1]
            quantity = float(qty_match.group("quantity"))
            unit_price = float(qty_match.group("unit_price"))

            previous["quantity"] = quantity
            previous["unit_price"] = unit_price

            if previous.get("line_total") is None:
                previous["line_total"] = amount

            previous["raw_quantity_line"] = raw_description
            continue

        weight_match = WEIGHT_RE.match(description)
        if weight_match and items:
            previous = items[-1]
            quantity = float(weight_match.group("quantity"))
            unit_price = float(weight_match.group("unit_price"))

            previous["quantity"] = quantity
            previous["unit_price"] = unit_price
            previous["line_total"] = amount
            previous["raw_quantity_line"] = raw_description
            previous["quantity_unit"] = "kg"
            continue

        items.append(
            {
                "description": description,
                "canonical_description": canonical_item_name(description),
                "quantity": 1.0,
                "quantity_unit": "each",
                "unit_price": amount,
                "line_total": amount,
                "section": row.get("section"),
                "discounted": bool(row.get("discounted")),
                "raw_description": raw_description,
                "raw_amount": row.get("amount"),
            }
        )

    return items


def choose_receipt_page(raw_receipt: dict[str, Any]) -> dict[str, Any] | None:
    pages = find_receipt_pages(raw_receipt)

    for page in pages:
        if page.get("__typename") in {"ReceiptDetails", "OnlineReceiptDetails"}:
            return page

    return None


def parse_purchase(raw_receipt: dict[str, Any], source_file: str) -> tuple[dict[str, Any] | None, list[str]]:
    warnings: list[str] = []
    activity_item = raw_receipt.get("activityItem") or {}
    receipt_summary = activity_item.get("receipt") or {}
    transaction = activity_item.get("transaction") or {}
    page = choose_receipt_page(raw_receipt)

    if not page:
        return None, [f"No receipt page for activity {activity_item.get('id')}"]

    page_type = page.get("__typename")
    if page_type == "ReceiptDetails":
        page_data = parse_instore_page(page)
        date, date_confidence = parse_instore_date(page)
    elif page_type == "OnlineReceiptDetails":
        page_data = parse_online_page(page)
        date, date_confidence = parse_online_date(page)
    else:
        return None, [f"Unsupported receipt page type {page_type}"]

    if not date:
        date, date_confidence = parse_display_date(activity_item.get("displayDate"))
        warnings.append(f"Missing full date for activity {activity_item.get('id')}")

    activity_id = activity_item.get("id")
    total = page_data.get("receipt_total") or page_data.get("total")
    store = page_data.get("store") or {}
    receipt_source = receipt_summary.get("receiptSource")
    line_items = page_data.get("line_items") or []

    fallback_key = {
        "date": date,
        "store": store,
        "total": total,
        "items": [
            item.get("canonical_description")
            for item in line_items
        ],
    }
    if page_data.get("order_number"):
        purchase_id = f"online_order:{page_data['order_number']}"
    elif page_data.get("transaction_barcode"):
        purchase_id = f"barcode:{page_data['transaction_barcode']}"
    elif activity_id and re.fullmatch(r"\d+", str(activity_id)):
        purchase_id = f"activity:{activity_id}"
    else:
        purchase_id = f"purchase:{stable_hash(fallback_key)}"

    purchase = {
        "purchase_id": purchase_id,
        "dedupe_key": purchase_id,
        "source_files": [source_file],
        "activity_id": activity_id,
        "receipt_source": receipt_source,
        "receipt_type": page_data.get("receipt_type"),
        "date": date,
        "date_confidence": date_confidence,
        "store": {
            "name": store.get("name") or clean_description(transaction.get("origin")),
            "location": store.get("location"),
            "store_number": store.get("store_number"),
            "division": store.get("division"),
        },
        "total": total,
        "transaction_amount": money_to_float(transaction.get("amountAsDollars")),
        "gst": page_data.get("gst"),
        "savings": page_data.get("savings"),
        "line_item_count": len(line_items),
        "order_number": page_data.get("order_number"),
        "transaction_barcode": page_data.get("transaction_barcode"),
        "line_items": [],
    }

    for index, item in enumerate(line_items, start=1):
        line_item_id = f"{purchase_id}:line:{index}"
        purchase["line_items"].append(
            {
                "line_item_id": line_item_id,
                "purchase_id": purchase_id,
                "line_number": index,
                "date": date,
                "store_name": purchase["store"]["name"],
                "store_number": purchase["store"]["store_number"],
                "receipt_source": receipt_source,
                **item,
            }
        )

    return purchase, warnings


def purchase_quality_score(purchase: dict[str, Any]) -> tuple[int, int, int]:
    return (
        1 if purchase.get("date_confidence") == "full" else 0,
        len(purchase.get("line_items") or []),
        1 if purchase.get("total") is not None else 0,
    )


def load_raw_receipts() -> tuple[list[tuple[dict[str, Any], str]], list[str]]:
    raw_files = sorted(DATA_DIR.glob("raw_receipt_details*.json"))
    raw_receipts: list[tuple[dict[str, Any], str]] = []

    for path in raw_files:
        data = load_json(path, [])
        if not isinstance(data, list):
            continue

        for raw_receipt in data:
            if isinstance(raw_receipt, dict):
                raw_receipts.append((raw_receipt, path.name))

    return raw_receipts, [path.name for path in raw_files]


def existing_purchase_ids(clean_data: dict[str, Any]) -> set[str]:
    return {
        purchase.get("purchase_id")
        for purchase in clean_data.get("purchases", [])
        if purchase.get("purchase_id")
    }


def flatten_line_items(purchases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    line_items: list[dict[str, Any]] = []

    for purchase in purchases:
        line_items.extend(purchase.get("line_items", []))

    return line_items


def parse_raw_purchases() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    raw_receipts, source_files = load_raw_receipts()
    parsed_by_id: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    duplicates_in_raw = 0

    for raw_receipt, source_file in raw_receipts:
        purchase, purchase_warnings = parse_purchase(raw_receipt, source_file)
        warnings.extend(purchase_warnings)

        if not purchase:
            continue

        purchase_id = purchase["purchase_id"]
        existing = parsed_by_id.get(purchase_id)

        if existing:
            duplicates_in_raw += 1
            existing["source_files"] = sorted(
                set(existing.get("source_files", [])) | set(purchase.get("source_files", []))
            )

            if purchase_quality_score(purchase) > purchase_quality_score(existing):
                purchase["source_files"] = existing["source_files"]
                parsed_by_id[purchase_id] = purchase
        else:
            parsed_by_id[purchase_id] = purchase

    report = {
        "raw_files_read": source_files,
        "raw_receipt_records_read": len(raw_receipts),
        "unique_purchases_in_raw": len(parsed_by_id),
        "duplicates_in_raw": duplicates_in_raw,
        "warnings": warnings,
    }
    return parsed_by_id, report


def main() -> None:
    existing_clean = load_json(
        CLEAN_FILE,
        {
            "metadata": {},
            "purchases": [],
            "line_items": [],
        },
    )

    purchases = existing_clean.get("purchases", [])
    if not isinstance(purchases, list):
        purchases = []

    raw_purchases, report = parse_raw_purchases()
    seen_purchase_ids = existing_purchase_ids({"purchases": purchases})

    new_purchases = [
        purchase
        for purchase_id, purchase in sorted(
            raw_purchases.items(),
            key=lambda item: (
                item[1].get("date") or "",
                item[1].get("activity_id") or item[0],
            ),
        )
        if purchase_id not in seen_purchase_ids
    ]

    purchases.extend(new_purchases)
    purchases.sort(
        key=lambda purchase: (
            purchase.get("date") or "",
            purchase.get("activity_id") or purchase.get("purchase_id") or "",
        )
    )

    line_items = flatten_line_items(purchases)
    source_files = sorted(
        {
            source_file
            for purchase in purchases
            for source_file in purchase.get("source_files", [])
        }
    )

    clean_data = {
        "metadata": {
            "schema_version": 1,
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source_files": source_files,
            "purchase_count": len(purchases),
            "line_item_count": len(line_items),
            "total_spend": round(
                sum(
                    purchase["total"]
                    for purchase in purchases
                    if isinstance(purchase.get("total"), int | float)
                ),
                2,
            ),
        },
        "purchases": purchases,
        "line_items": line_items,
    }

    report.update(
        {
            "existing_purchases_before": len(seen_purchase_ids),
            "new_purchases_added": len(new_purchases),
            "purchases_after": len(purchases),
            "line_items_after": len(line_items),
            "clean_file": str(CLEAN_FILE),
        }
    )

    save_json(CLEAN_FILE, clean_data)
    save_json(PARSE_REPORT_FILE, report)

    print()
    print("Done.")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
