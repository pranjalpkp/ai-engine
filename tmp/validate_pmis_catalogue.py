
import json
import time
from collections import Counter
from pathlib import Path

from app.core.config import get_settings
from app.clients.pmis_client import PMISClient, PMISClientError
from app.services.pmis_mapper import (
    map_internship_response,
    PMISMappingError,
)

PAGE_SIZE = 100
CHECKPOINT = Path("pmis_catalogue_validation.json")
settings = get_settings()


def fetch_with_retry(client, page_number):
    for attempt in range(1, 5):
        try:
            return client.get_internship_page(
                page=page_number,
                size=PAGE_SIZE,
            )
        except (PMISClientError, OSError) as exc:
            if attempt == 4:
                raise
            delay = attempt * 2
            print(
                f"Page {page_number} failed: {exc}. "
                f"Retrying in {delay}s",
                flush=True,
            )
            time.sleep(delay)


with PMISClient(settings=settings) as client:
    first = fetch_with_retry(client, 0)
    expected_total = first["totalItems"]
    expected_pages = first["totalPages"]

    if expected_total != 61100 or expected_pages != 611:
        raise SystemExit(
            f"Unexpected metadata: {expected_total} records, "
            f"{expected_pages} pages"
        )

    state = {
        "expected_total": expected_total,
        "expected_pages": expected_pages,
        "next_page": 0,
        "fetched": 0,
        "mapped": 0,
        "ids": [],
        "mapping_errors": [],
        "pagination_errors": [],
    }

    if CHECKPOINT.exists():
        saved = json.loads(CHECKPOINT.read_text())
        if (
            saved.get("expected_total") == expected_total
            and saved.get("expected_pages") == expected_pages
            and 0 <= saved.get("next_page", -1) <= expected_pages
        ):
            state = saved
            print(f"Resuming at page {state['next_page']}")

    for page_number in range(state["next_page"], expected_pages):
        page = (
            first
            if page_number == 0 and state["next_page"] == 0
            else fetch_with_retry(client, page_number)
        )

        if page.get("page") != page_number:
            state["pagination_errors"].append(
                f"Page {page_number}: incorrect page metadata"
            )

        if page.get("totalItems") != expected_total:
            state["pagination_errors"].append(
                f"Page {page_number}: totalItems changed"
            )

        if page.get("totalPages") != expected_pages:
            state["pagination_errors"].append(
                f"Page {page_number}: totalPages changed"
            )

        items = page.get("items", [])
        expected_items = min(
            PAGE_SIZE,
            max(0, expected_total - page_number * PAGE_SIZE),
        )

        if len(items) != expected_items:
            state["pagination_errors"].append(
                f"Page {page_number}: expected {expected_items}, "
                f"received {len(items)}"
            )

        state["fetched"] += len(items)

        for index, item in enumerate(items):
            try:
                record = map_internship_response(item)
                state["ids"].append(record["source_internship_id"])
                state["mapped"] += 1
            except (PMISMappingError, KeyError, TypeError) as exc:
                state["mapping_errors"].append(
                    f"Page {page_number}, item {index}: {exc}"
                )

        state["next_page"] = page_number + 1
        CHECKPOINT.write_text(json.dumps(state))

        if state["next_page"] % 25 == 0 or state["next_page"] == expected_pages:
            print(
                f"Progress: {state['next_page']}/{expected_pages}; "
                f"{state['fetched']}/{expected_total} records",
                flush=True,
            )

ids = state["ids"]
counts = Counter(ids)
duplicates = [key for key, count in counts.items() if count > 1]

passed = (
    state["fetched"] == expected_total
    and state["mapped"] == expected_total
    and len(ids) == expected_total
    and not state["mapping_errors"]
    and not duplicates
    and not state["pagination_errors"]
    and state["next_page"] == expected_pages
)

print("\n--- Validation summary ---")
print("Expected records:", expected_total)
print("Fetched records:", state["fetched"])
print("Successfully mapped:", state["mapped"])
print("Mapping errors:", len(state["mapping_errors"]))
print("Duplicate IDs:", len(duplicates))
print("Pagination inconsistencies:", len(state["pagination_errors"]))

if state["mapping_errors"]:
    print("First mapping errors:", state["mapping_errors"][:5])
if duplicates:
    print("First duplicate IDs:", duplicates[:5])
if state["pagination_errors"]:
    print("First pagination errors:", state["pagination_errors"][:5])

print("\nFULL CATALOGUE VALIDATION:", "PASS" if passed else "FAIL")
print("Checkpoint:", CHECKPOINT)
