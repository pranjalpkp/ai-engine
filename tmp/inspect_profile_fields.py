import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import get_session_factory
from app.models import CandidateProfile, Internship

SessionFactory = get_session_factory()

with SessionFactory() as session:
    candidate = (
        session.query(CandidateProfile)
        .filter_by(id=201)
        .one()
    )

    print("\n=== CANDIDATE RANKING FIELDS ===")
    for field in [
        "skills",
        "education_data",
        "preferences",
        "profile_text",
    ]:
        if hasattr(candidate, field):
            value = getattr(candidate, field)
            text = repr(value)
            print(f"{field}: {text[:1000]}")

    print("\n=== SAMPLE INTERNSHIP RANKING FIELDS ===")
    internships = (
        session.query(Internship)
        .filter(Internship.is_active.is_(True))
        .order_by(Internship.id)
        .limit(3)
        .all()
    )

    for internship in internships:
        print(f"\nInternship ID: {internship.source_internship_id}")
        for field in [
            "title",
            "skills",
            "eligibility_data",
            "location_data",
            "description",
            "status",
        ]:
            if hasattr(internship, field):
                value = getattr(internship, field)
                text = repr(value)
                print(f"  {field}: {text[:600]}")
