from typing import Any

from sqlalchemy.orm import Session

from app.clients.pmis_client import PMISClient
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.internship_repository import InternshipRepository
from app.services.pmis_mapper import (
    map_candidate_response,
    map_internship_response,
)


class PMISSynchronizationError(RuntimeError):
    """Raised when PMIS data cannot be synchronized safely."""


class PMISSynchronizationService:
    """Synchronize PMIS source records into the recommendation database.

    The caller owns the SQLAlchemy transaction and must commit or roll back.
    """

    def __init__(self, client: PMISClient) -> None:
        self.client = client

    def sync_candidate(
        self,
        session: Session,
        *,
        user_id: int,
    ) -> dict[str, Any]:
        """Fetch and upsert one candidate from PMIS."""

        response = self.client.get_candidate_info(user_id)

        mapped = map_candidate_response(
            response,
            requested_user_id=user_id,
        )

        candidate = CandidateRepository.upsert(
            session,
            **mapped,
        )

        session.flush()

        return {
            "source_candidate_id": candidate.source_candidate_id,
            "candidate_id": candidate.id,
            "status": "synchronized",
        }

    def sync_internships(
        self,
        session: Session,
        *,
        page_size: int = 100,
        search: str | None = None,
    ) -> dict[str, Any]:
        """Fetch every page before writing any internship records.

        This prevents an incomplete API fetch from being mistaken for a
        complete catalogue synchronization. Records missing from a response
        are not automatically deactivated.
        """

        if not 1 <= page_size <= 100:
            raise ValueError("page_size must be between 1 and 100")

        # Fetch and validate the first page.
        first_page = self.client.get_internship_page(
            page=0,
            size=page_size,
            search=search,
        )

        total_items = self._non_negative_int(
            first_page.get("totalItems"),
            "totalItems",
        )
        total_pages = self._non_negative_int(
            first_page.get("totalPages"),
            "totalPages",
        )

        if first_page.get("page") != 0:
            raise PMISSynchronizationError(
                "PMIS returned an unexpected first-page number"
            )

        if not isinstance(first_page.get("items"), list):
            raise PMISSynchronizationError(
                "PMIS internship response has invalid items"
            )

        if total_items == 0 and total_pages != 0:
            raise PMISSynchronizationError(
                "PMIS returned inconsistent pagination metadata"
            )

        if total_items > 0 and total_pages == 0:
            raise PMISSynchronizationError(
                "PMIS returned inconsistent pagination metadata"
            )

        items = list(first_page["items"])

        # Fetch every remaining page before changing the database.
        for page_number in range(1, total_pages):
            response = self.client.get_internship_page(
                page=page_number,
                size=page_size,
                search=search,
            )

            if response.get("page") != page_number:
                raise PMISSynchronizationError(
                    f"PMIS returned unexpected page {response.get('page')}"
                )

            if response.get("totalItems") != total_items:
                raise PMISSynchronizationError(
                    "PMIS totalItems changed during synchronization"
                )

            if response.get("totalPages") != total_pages:
                raise PMISSynchronizationError(
                    "PMIS totalPages changed during synchronization"
                )

            page_items = response.get("items")

            if not isinstance(page_items, list):
                raise PMISSynchronizationError(
                    f"PMIS returned invalid items for page {page_number}"
                )

            items.extend(page_items)

        # Do not persist a partial catalogue.
        if len(items) != total_items:
            raise PMISSynchronizationError(
                f"Expected {total_items} internships but received "
                f"{len(items)}"
            )

        mapped_items = [
            map_internship_response(item)
            for item in items
        ]

        source_ids = [
            item["source_internship_id"]
            for item in mapped_items
        ]

        if len(source_ids) != len(set(source_ids)):
            raise PMISSynchronizationError(
                "PMIS returned duplicate internship identifiers"
            )

        # All remote data is fetched and mapped before database writes.
        for item in mapped_items:
            InternshipRepository.upsert(session, **item)

        session.flush()

        return {
            "status": "synchronized",
            "count": len(mapped_items),
            "page_size": page_size,
            "pages_fetched": total_pages,
        }

    @staticmethod
    def _non_negative_int(value: Any, field: str) -> int:
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
        ):
            raise PMISSynchronizationError(
                f"PMIS returned invalid {field}"
            )

        return value