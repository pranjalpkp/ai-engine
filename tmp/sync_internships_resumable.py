import json
import time
from pathlib import Path

from sqlalchemy import func, select

from app.clients.pmis_client import PMISClient, PMISClientError
from app.db.session import get_session_factory
from app.models.internship import Internship
from app.repositories.internship_repository import InternshipRepository
from app.services.pmis_mapper import map_internship_response


PAGE_SIZE = 100
CHECKPOINT = Path("tmp/internship_sync_checkpoint.json")
MAX_RETRIES = 4


def fetch_page(client, page):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return client.get_internship_page(
                page=page,
                size=PAGE_SIZE,
                search=None,
            )
        except PMISClientError:
            if attempt == MAX_RETRIES:
                raise
            delay = min(2 ** attempt, 15)
            print(
                f"Page {page} failed; retry {attempt}/{MAX_RETRIES} "
                f"in {delay}s",
                flush=True,
            )
            time.sleep(delay)


def save_checkpoint(next_page, total_pages, total_items):
    temporary = CHECKPOINT.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({
            "next_page": next_page,
            "total_pages": total_pages,
            "total_items": total_items,
            "page_size": PAGE_SIZE,
        }, indent=2)
    )
    temporary.replace(CHECKPOINT)


def main():
    CHECKPOINT.parent.mkdir(parents=True, exist_ok=True)

    if CHECKPOINT.exists():
        state = json.loads(CHECKPOINT.read_text())
        if state["page_size"] != PAGE_SIZE:
            raise RuntimeError("Checkpoint page size mismatch")
        start_page = state["next_page"]
        expected_pages = state["total_pages"]
        expected_items = state["total_items"]
        print(f"Resuming at page {start_page}", flush=True)
    else:
        start_page = 0
        expected_pages = None
        expected_items = None

    SessionFactory = get_session_factory()

    with PMISClient() as client:
        first_page = fetch_page(client, start_page)

        if expected_pages is None:
            expected_pages = first_page.get("totalPages")
            expected_items = first_page.get("totalItems")

        if (
            not isinstance(expected_pages, int)
            or not isinstance(expected_items, int)
            or expected_pages < 0
            or expected_items < 0
        ):
            raise RuntimeError("Invalid PMIS pagination metadata")

        if first_page.get("page") != start_page:
            raise RuntimeError("Unexpected PMIS page number")

        if (
            first_page.get("totalPages") != expected_pages
            or first_page.get("totalItems") != expected_items
        ):
            raise RuntimeError("PMIS catalogue changed; checkpoint is stale")

        max_pages = 2  # Test mode: process at most 2 pages per run
        end_page = min(start_page + max_pages, expected_pages)
        for page_number in range(start_page, end_page):
            response = (
                first_page if page_number == start_page
                else fetch_page(client, page_number)
            )

            if (
                response.get("page") != page_number
                or response.get("totalPages") != expected_pages
                or response.get("totalItems") != expected_items
                or not isinstance(response.get("items"), list)
            ):
                raise RuntimeError(
                    f"Inconsistent PMIS metadata on page {page_number}"
                )

            mapped = [
                map_internship_response(item)
                for item in response["items"]
            ]
            ids = [item["source_internship_id"] for item in mapped]

            if len(ids) != len(set(ids)):
                raise RuntimeError(
                    f"Duplicate internship IDs on page {page_number}"
                )

            with SessionFactory() as session:
                try:
                    for item in mapped:
                        InternshipRepository.upsert(session, **item)
                    session.commit()
                except Exception:
                    session.rollback()
                    raise

            save_checkpoint(
                page_number + 1,
                expected_pages,
                expected_items,
            )

            if page_number % 10 == 0 or page_number + 1 == expected_pages:
                with SessionFactory() as session:
                    count = session.scalar(
                        select(func.count()).select_from(Internship)
                    )
                print(
                    f"Page {page_number + 1}/{expected_pages}; "
                    f"page records={len(mapped)}; DB total={count}",
                    flush=True,
                )

    with SessionFactory() as session:
        final_count = session.scalar(
            select(func.count()).select_from(Internship)
        )
    
    print("Expected source records:", expected_items)
    print("Final database records:", final_count)
    print("Next page:", end_page, "of", expected_pages)

    if end_page < expected_pages:
        print(
            f"TEST/CHUNK COMPLETE: pages {start_page}–{end_page - 1} "
            "committed. Checkpoint retained.",
            flush=True,
        )
        return

    if final_count != expected_items:
        raise RuntimeError(
            "Final count mismatch; inspect source IDs and checkpoint "
            "before continuing"
        )

    CHECKPOINT.unlink(missing_ok=True)
    print("SYNCHRONIZATION COMPLETE", flush=True)



if __name__ == "__main__":
    main()