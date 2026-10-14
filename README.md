# PMIS AI Internship Recommendation Engine

Initial implementation scaffold for the private Python recommendation service.

## Current scope

- FastAPI service with health endpoints.
- Versioned request/response schemas for normalized candidate and internship profiles.
- Configurable structured + semantic scoring weights.
- Structured compatibility baseline and optional Sentence Transformers scorer.
- Filters internships that are not in a recognized active/published state.
- Excludes internships explicitly marked ineligible; labels unknown eligibility.
- Deterministic ranking and unit tests.

## Important limitations

1. The recommendation endpoint currently accepts normalized candidate and internship data in the request. It does **not yet** fetch source records from PMIS.
2. The observed PMIS routes need contract/authentication verification before implementing the integration client.
3. Semantic scoring is disabled by default. Without the optional ML dependency and `SEMANTIC_ENABLED=true`, the semantic score is zero; this is a structured baseline, not a complete hybrid deployment.
4. No database persistence, snapshots, refresh workers, service authentication middleware or Spring Boot integration has been implemented yet.
5. `status` normalization and eligibility status are an initial contract. Map actual PMIS statuses only after confirming the source API contract.
6. The current scoring weights and features are experimental and must be evaluated before production.
7. The first scorer uses pairwise embedding calls. Before large batch processing, implement batched embeddings and benchmark CPU/GPU throughput.

## Requirements

- Python 3.12+
- For tests/API baseline: base dependencies
- For semantic scoring: optional `ml` dependencies

## Local setup

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

python -m pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload
```

Open `/docs` for the development API documentation.

Run tests:

```bash
pytest -q
```

Enable semantic scoring:

```bash
pip install -e ".[ml]"
# Set SEMANTIC_ENABLED=true in .env
```

The first run may download the configured model. Review model licensing, hosting and data-processing implications before production use.

## Example request

The endpoint is a development ranking endpoint; its input contract is not a substitute for the PMIS source API contract.

```json
{
  "candidate": {
    "candidate_id": "candidate-123",
    "skills": ["Java", "Spring Boot", "PostgreSQL"],
    "qualification": "Graduation",
    "course": "Computer Science",
    "specializations": ["Software Engineering"],
    "fields": ["Information Technology"],
    "sectors": ["Technology"],
    "preferred_locations": ["Patna"],
    "semantic_text": "Backend software developer interested in APIs and databases"
  },
  "internships": [
    {
      "internship_id": "PMIS-2026-123",
      "title": "Backend Developer Intern",
      "skills": ["Java", "Spring Boot", "SQL"],
      "qualification": "Graduation",
      "course": "Computer Science",
      "specializations": ["Software Engineering"],
      "fields": ["Information Technology"],
      "sectors": ["Technology"],
      "locations": ["Patna"],
      "description": "Develop and maintain backend APIs and database services.",
      "status": "Published",
      "eligibility_status": "unknown"
    }
  ],
  "top_k": 10
}
```

## Next implementation milestones

1. Verify and implement the PMIS API client using real response contracts and authentication.
2. Add PostgreSQL schema, migrations and snapshot repositories.
3. Add source synchronization and data normalization.
4. Add batched embedding generation and efficient retrieval.
5. Add batch/targeted refresh jobs and atomic snapshot publication.
6. Add internal authentication, observability, load tests and Spring Boot integration.
