import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from queries import FIRST_PAGE_QUERY, NEXT_PAGE_QUERY, RECEIPT_DETAILS_QUERY


GRAPHQL_URL = "https://apigee-prod.api-wr.com/wx/v1/bff/graphql"
OUTPUT_DIR = Path("data")

MAX_CONCURRENT_RECEIPT_REQUESTS = 2
REQUEST_START_DELAY_SECONDS = 0.35
REQUEST_TIMEOUT_SECONDS = 30
MAX_RETRIES = 2


class RequestPacer:
    def __init__(self, delay_seconds: float):
        self.delay_seconds = delay_seconds
        self._lock = asyncio.Lock()
        self._last_started = 0.0

    async def wait(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            wait_for = self.delay_seconds - (now - self._last_started)

            if wait_for > 0:
                await asyncio.sleep(wait_for)

            self._last_started = loop.time()


class EverydayRewardsClient:
    def __init__(self, access_token: str, client_id: str):
        self.headers = {
            "accept": "application/json, text/plain, */*",
            "api-version": "2",
            "authorization": f"Bearer {access_token}",
            "client_id": client_id,
            "content-type": "application/json;charset=UTF-8",
            "origin": "https://www.everyday.com.au",
            "referer": "https://www.everyday.com.au/",
        }

    async def post_graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None

        for attempt in range(MAX_RETRIES + 1):
            try:
                return await asyncio.to_thread(
                    self._post_graphql_sync,
                    query,
                    variables,
                )
            except (requests.RequestException, RuntimeError) as exc:
                last_error = exc

                if attempt >= MAX_RETRIES:
                    break

                await asyncio.sleep(0.75 * (2 ** attempt))

        raise RuntimeError(str(last_error))

    def _post_graphql_sync(
        self,
        query: str,
        variables: dict[str, Any],
    ) -> dict[str, Any]:
        response = requests.post(
            GRAPHQL_URL,
            headers=self.headers,
            json={
                "query": query,
                "variables": variables,
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError(
                f"Non-JSON response status={response.status_code} "
                f"body={response.text[:500]}"
            ) from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"HTTP {response.status_code}: {json.dumps(data)[:1000]}"
            )

        if "errors" in data:
            raise RuntimeError(
                f"GraphQL errors: {json.dumps(data['errors'])[:1000]}"
            )

        return data

    async def fetch_first_activity_page(self) -> dict[str, Any]:
        return await self.post_graphql(
            FIRST_PAGE_QUERY,
            {
                "featureFlags": {
                    "isGiftingStoreEnabled": True,
                }
            },
        )

    async def fetch_next_activity_page(self, page_token: str) -> dict[str, Any]:
        return await self.post_graphql(
            NEXT_PAGE_QUERY,
            {
                "pageToken": page_token,
                "featureFlags": {
                    "isGiftingStoreEnabled": True,
                },
            },
        )

    async def fetch_receipt_details(self, activity_details_id: str) -> dict[str, Any]:
        return await self.post_graphql(
            RECEIPT_DETAILS_QUERY,
            {
                "id": activity_details_id,
                "featureFlags": {
                    "isGiftingStoreEnabled": True,
                },
            },
        )


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    temp_path.replace(path)
    print(f"Saved {path}")


def get_next_page_token(page: dict[str, Any]) -> str | None:
    activity_home = page.get("data", {}).get("activityHome")
    if isinstance(activity_home, dict):
        return (
            activity_home
            .get("results", {})
            .get("nextPageToken")
        )

    activity_home_next_page = page.get("data", {}).get("activityHomeNextPage")
    if isinstance(activity_home_next_page, dict):
        return activity_home_next_page.get("nextPageToken")

    return None


def get_activity_sections(page: dict[str, Any]) -> list[dict[str, Any]]:
    activity_home = page.get("data", {}).get("activityHome")
    if isinstance(activity_home, dict):
        return (
            activity_home
            .get("results", {})
            .get("sections", [])
        )

    activity_home_next_page = page.get("data", {}).get("activityHomeNextPage")
    if isinstance(activity_home_next_page, dict):
        return activity_home_next_page.get("sections", [])

    return []


def extract_activity_items(activity_pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    for page in activity_pages:
        for section in get_activity_sections(page):
            for item in section.get("sectionItems", []):
                if item.get("__typename") == "RewardsActivityItem":
                    items.append(item)

    return items


def extract_receipt_activity_items(
    activity_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    receipt_items: list[dict[str, Any]] = []
    seen_activity_details_ids: set[str] = set()

    for item in activity_items:
        activity_details_id = item.get("activityDetailsId")

        if not item.get("receipt") or not activity_details_id:
            continue

        if activity_details_id in seen_activity_details_ids:
            continue

        seen_activity_details_ids.add(activity_details_id)
        receipt_items.append(item)

    return receipt_items


async def fetch_all_activity_pages(
    client: EverydayRewardsClient,
    pacer: RequestPacer,
) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []

    print("Fetching activity page 1...")
    await pacer.wait()
    page = await client.fetch_first_activity_page()
    pages.append(page)

    page_count = 1
    next_page_token = get_next_page_token(page)

    while next_page_token:
        page_count += 1
        print(f"Fetching activity page {page_count}...")
        await pacer.wait()
        page = await client.fetch_next_activity_page(next_page_token)
        pages.append(page)
        next_page_token = get_next_page_token(page)

    print(f"Fetched {len(pages)} activity pages.")
    return pages


async def fetch_all_receipt_details(
    client: EverydayRewardsClient,
    receipt_activity_items: list[dict[str, Any]],
    pacer: RequestPacer,
) -> list[dict[str, Any]]:
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_RECEIPT_REQUESTS)
    total = len(receipt_activity_items)

    async def fetch_one(index: int, item: dict[str, Any]) -> dict[str, Any]:
        activity_details_id = item["activityDetailsId"]
        receipt = item.get("receipt", {})

        async with semaphore:
            await pacer.wait()
            print(
                f"Fetching receipt {index}/{total} "
                f"date={item.get('displayDate')} "
                f"receiptSource={receipt.get('receiptSource')}"
            )

            try:
                detail_response = await client.fetch_receipt_details(activity_details_id)
            except Exception as exc:
                print(f"Failed to fetch receipt {activity_details_id}: {exc}")
                detail_response = {
                    "error": str(exc),
                }

            return {
                "activityDetailsId": activity_details_id,
                "activityItem": item,
                "receiptDetailResponse": detail_response,
            }

    tasks = [
        asyncio.create_task(fetch_one(index, item))
        for index, item in enumerate(receipt_activity_items, start=1)
    ]

    if not tasks:
        return []

    receipts = await asyncio.gather(*tasks)
    print(f"Fetched {len(receipts)} receipt detail responses.")
    return receipts


async def async_main() -> None:
    load_dotenv()

    access_token = os.getenv("EVERYDAY_ACCESS_TOKEN")
    client_id = os.getenv("CLIENT_ID")

    if not access_token:
        raise RuntimeError(
            "Missing EVERYDAY_ACCESS_TOKEN environment variable. "
            "Add it to .env or export it before running this script."
        )

    if not client_id:
        raise RuntimeError(
            "Missing CLIENT_ID environment variable. "
            "Add it to .env or export it before running this script."
        )

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_activity_file = OUTPUT_DIR / f"raw_activity_pages_{run_id}.json"
    raw_receipts_file = OUTPUT_DIR / f"raw_receipt_details_{run_id}.json"

    client = EverydayRewardsClient(access_token, client_id)
    pacer = RequestPacer(REQUEST_START_DELAY_SECONDS)

    raw_activity_pages = await fetch_all_activity_pages(client, pacer)
    save_json(raw_activity_file, raw_activity_pages)

    activity_items = extract_activity_items(raw_activity_pages)
    receipt_activity_items = extract_receipt_activity_items(activity_items)

    print(f"Found {len(activity_items)} high-level activity items.")
    print(f"Found {len(receipt_activity_items)} unique activity items with receipts.")

    raw_receipt_details = await fetch_all_receipt_details(
        client,
        receipt_activity_items,
        pacer,
    )
    save_json(raw_receipts_file, raw_receipt_details)

    print()
    print("Done.")
    print(
        json.dumps(
            {
                "run_id": run_id,
                "activity_pages": len(raw_activity_pages),
                "activity_items": len(activity_items),
                "receipt_detail_records": len(raw_receipt_details),
                "activity_file": str(raw_activity_file),
                "receipt_file": str(raw_receipts_file),
            },
            indent=2,
        )
    )


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
