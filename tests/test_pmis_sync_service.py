from unittest.mock import MagicMock, patch

import pytest

from app.clients.pmis_client import PMISClientError
from app.services.pmis_sync_service import (
    PMISSynchronizationError,
    PMISSynchronizationService,
)


def make_internship(internship_id, title=None):
    return {
        "internship_id": internship_id,
        "title": title or f"Internship {internship_id}",
        "company_name": "Test Company",
        "status": "Published",
        "prefered_skills": ["Python"],
        "keywords": ["Backend"],
        "course": "Computer Science",
        "specialization": "Software Engineering",
        "state_name": "Bihar",
        "districtname": "Patna",
        "internship_description": "Build backend applications",
    }


def make_page(items, page, total_items, total_pages):
    return {
        "items": items,
        "page": page,
        "size": 2,
        "totalItems": total_items,
        "totalPages": total_pages,
    }


def test_sync_candidate_fetches_maps_and_upserts():
    client = MagicMock()
    client.get_candidate_info.return_value = {
        "user_id": 1303255,
        "skills": ["Python", "SQL"],
        "current_state": "Bihar",
        "districtname": "Patna",
    }

    session = MagicMock()
    service = PMISSynchronizationService(client)

    with patch(
        "app.services.pmis_sync_service.CandidateRepository.upsert"
    ) as upsert:
        upsert.return_value = MagicMock(
            id=101,
            source_candidate_id="1303255",
        )

        result = service.sync_candidate(
            session,
            user_id=1303255,
        )

    client.get_candidate_info.assert_called_once_with(1303255)
    upsert.assert_called_once()

    mapped = upsert.call_args.kwargs
    assert mapped["source_candidate_id"] == "1303255"
    assert mapped["skills_data"] == ["Python", "SQL"]

    session.flush.assert_called_once()
    assert result == {
        "source_candidate_id": "1303255",
        "candidate_id": 101,
        "status": "synchronized",
    }


def test_sync_internships_fetches_all_pages_before_upserting():
    client = MagicMock()
    client.get_internship_page.side_effect = [
        make_page(
            [
                make_internship(501),
                make_internship(502),
            ],
            page=0,
            total_items=3,
            total_pages=2,
        ),
        make_page(
            [make_internship(503)],
            page=1,
            total_items=3,
            total_pages=2,
        ),
    ]

    session = MagicMock()
    service = PMISSynchronizationService(client)

    with patch(
        "app.services.pmis_sync_service.InternshipRepository.upsert"
    ) as upsert:
        result = service.sync_internships(
            session,
            page_size=2,
        )

    assert client.get_internship_page.call_count == 2
    assert upsert.call_count == 3
    assert session.flush.call_count == 1

    assert result == {
        "status": "synchronized",
        "count": 3,
        "page_size": 2,
        "pages_fetched": 2,
    }


def test_sync_internships_does_not_write_if_later_page_fails():
    client = MagicMock()
    client.get_internship_page.side_effect = [
        make_page(
            [
                make_internship(501),
                make_internship(502),
            ],
            page=0,
            total_items=3,
            total_pages=2,
        ),
        PMISClientError("PMIS request timed out"),
    ]

    session = MagicMock()
    service = PMISSynchronizationService(client)

    with patch(
        "app.services.pmis_sync_service.InternshipRepository.upsert"
    ) as upsert:
        with pytest.raises(PMISClientError):
            service.sync_internships(session, page_size=2)

    upsert.assert_not_called()
    session.flush.assert_not_called()


def test_sync_internships_rejects_duplicate_ids_before_writing():
    client = MagicMock()
    client.get_internship_page.return_value = make_page(
        [
            make_internship(501),
            make_internship(501, title="Duplicate"),
        ],
        page=0,
        total_items=2,
        total_pages=1,
    )

    session = MagicMock()
    service = PMISSynchronizationService(client)

    with patch(
        "app.services.pmis_sync_service.InternshipRepository.upsert"
    ) as upsert:
        with pytest.raises(
            PMISSynchronizationError,
            match="duplicate internship identifiers",
        ):
            service.sync_internships(session, page_size=2)

    upsert.assert_not_called()
    session.flush.assert_not_called()


def test_sync_internships_rejects_inconsistent_page_metadata():
    client = MagicMock()
    client.get_internship_page.side_effect = [
        make_page(
            [
                make_internship(501),
                make_internship(502),
            ],
            page=0,
            total_items=3,
            total_pages=2,
        ),
        make_page(
            [make_internship(503)],
            page=1,
            total_items=4,
            total_pages=2,
        ),
    ]

    session = MagicMock()
    service = PMISSynchronizationService(client)

    with patch(
        "app.services.pmis_sync_service.InternshipRepository.upsert"
    ) as upsert:
        with pytest.raises(
            PMISSynchronizationError,
            match="totalItems changed",
        ):
            service.sync_internships(session, page_size=2)

    upsert.assert_not_called()
    session.flush.assert_not_called()