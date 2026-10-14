import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func
from app.db.session import get_session_factory
from app.models import CandidateProfile, Internship

SessionFactory = get_session_factory()

with SessionFactory() as session:
    candidate = (
        session.query(CandidateProfile)
        .filter_by(id=201)
        .one_or_none()
    )

    print("\n=== CANDIDATE ===")
    if candidate is None:
        print("Candidate with internal ID 201 was not found.")
    else:
        print("Internal ID:", candidate.id)
        print("Source candidate ID:", candidate.source_candidate_id)

    print("\n=== INTERNSHIP COUNTS ===")
    print("Total:", session.query(func.count(Internship.id)).scalar())
    print(
        "Active:",
        session.query(func.count(Internship.id))
        .filter(Internship.is_active.is_(True))
        .scalar(),
    )

    print("\n=== SAMPLE ACTIVE INTERNSHIPS ===")
    records = (
        session.query(Internship)
        .filter(Internship.is_active.is_(True))
        .order_by(Internship.id)
        .limit(5)
        .all()
    )

    for item in records:
        print({
            "internal_id": item.id,
            "source_internship_id": item.source_internship_id,
            "is_active": item.is_active,
        })
