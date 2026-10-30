
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for recommendation database models."""


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()

    if not settings.database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. "
            "Set it in the environment or .env file."
        )

    return create_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_recycle=settings.database_pool_recycle_seconds,
        pool_pre_ping=True,
    )


@lru_cache
def get_session_factory():
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


def get_db():
    """FastAPI dependency that provides one database session."""
    session = get_session_factory()()

    try:
        yield session
    finally:
        session.close()


def check_database_connection() -> bool:
    """Check connectivity without modifying database records."""
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))

    return True


def ensure_internship_columns() -> None:
    """Automatically ensure all replicated columns and indexes exist in PostgreSQL."""
    ddl_statements = [
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS course_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS course VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS specialization_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS specialization VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS education_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS qualification VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS field_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS field VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS sector_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS sector VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS state_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS state_name VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS district_id INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS district_name VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS city VARCHAR(255)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS company_photo VARCHAR(500)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS mode_of_internship VARCHAR(100)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS internship_type VARCHAR(100)",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS duration_of_internship INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS no_of_vacancies INTEGER",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS stipend_total DOUBLE PRECISION",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS prefered_skill_ids JSONB DEFAULT '[]'::jsonb",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS perks JSONB DEFAULT '{}'::jsonb",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS phase INTEGER DEFAULT 1",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS status VARCHAR(50) DEFAULT 'Published'",
        "ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS application_end_date TIMESTAMP WITH TIME ZONE",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_course_id ON internship_catalog (course_id)",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_field_id ON internship_catalog (field_id)",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_sector_id ON internship_catalog (sector_id)",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_state_id ON internship_catalog (state_id)",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_district_id ON internship_catalog (district_id)",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_phase ON internship_catalog (phase)",
        "CREATE INDEX IF NOT EXISTS ix_internship_catalog_status ON internship_catalog (status)",
    ]

    try:
        engine = get_engine()
        with engine.begin() as conn:
            for stmt in ddl_statements:
                conn.execute(text(stmt))
    except Exception:
        # Silently skip if table is not created yet (e.g. before initial migration)
        pass


