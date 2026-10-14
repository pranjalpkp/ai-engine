# Architecture decisions

## ADR-001: PMIS remains the source of truth

The Python service does not directly query the PMIS production database. Source data is consumed through verified Spring Boot APIs. Official eligibility and vacancy checks remain authoritative in PMIS.

## ADR-002: Hybrid ranking

The initial design combines structured compatibility and semantic similarity with configurable weights. The initial 0.65/0.35 weights are experimental and require offline evaluation.

## ADR-003: Hybrid refresh

Use scheduled batch processing plus targeted refresh jobs. Publish complete snapshots atomically and retain the last valid snapshot during refresh, subject to live checks for critical status and eligibility.

## ADR-004: Unknown is not ineligible

Unknown eligibility must remain explicit. It is not silently converted to eligible or ineligible. Serving policy for unknown eligibility must be agreed with PMIS stakeholders.

## ADR-005: No unsupported education mapping assumptions

Do not infer eligibility from equality between `internship.education_id` and `course_master.qualification_id`. Existing data contains mismatches and special `ANY` course mappings. Confirm semantics through official application rules or APIs.

## ADR-006: Start with minimal infrastructure

Use FastAPI and PostgreSQL. Add a vector extension or separate infrastructure only after measured performance and data requirements justify it.
