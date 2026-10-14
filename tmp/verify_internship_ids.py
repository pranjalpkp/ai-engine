from sqlalchemy import select

from app.clients.pmis_client import PMISClient
from app.db.session import get_session_factory
from app.models.internship import Internship


PAGE_SIZE = 100


def main():
    source_ids = set()
    expected_items = None
    expected_pages = None

    with PMISClient() as client:
        for page in range(0, 611):
            response = client.get_internship_page(
                page=page,
                size=PAGE_SIZE,
                search=None,
            )

            if response.get("page") != page:
                raise RuntimeError(f"Unexpected page number: {page}")

            if expected_items is None:
                expected_items = response.get("totalItems")
                expected_pages = response.get("totalPages")

            if (
                response.get("totalItems") != expected_items
                or response.get("totalPages") != expected_pages
            ):
                raise RuntimeError("PMIS pagination metadata changed")

            items = response.get("items")
            if not isinstance(items, list):
                raise RuntimeError(f"Invalid items on page {page}")

            for item in items:
                internship_id = item.get("internship_id")
                if internship_id is None:
                    raise RuntimeError(
                        f"Missing internship_id on page {page}"
                    )

                source_ids.add(str(internship_id))

    if len(source_ids) != expected_items:
        raise RuntimeError(
            f"Source ID count mismatch: {len(source_ids)} "
            f"unique IDs for {expected_items} records"
        )

    SessionFactory = get_session_factory()

    with SessionFactory() as session:
        db_ids = set(
            session.scalars(
                select(Internship.source_internship_id)
            ).all()
        )

    missing_ids = source_ids - db_ids
    unexpected_ids = db_ids - source_ids

    print("Source records:", expected_items)
    print("Unique source IDs:", len(source_ids))
    print("Database IDs:", len(db_ids))
    print("Missing from database:", len(missing_ids))
    print("Unexpected database IDs:", len(unexpected_ids))

    if missing_ids:
        print("Sample missing IDs:", sorted(missing_ids)[:10])

    if unexpected_ids:
        print("Sample unexpected IDs:", sorted(unexpected_ids)[:10])

    print(
        "RECONCILIATION: PASS"
        if not missing_ids and not unexpected_ids
        else "RECONCILIATION: INCOMPLETE"
    )


if __name__ == "__main__":
    main()