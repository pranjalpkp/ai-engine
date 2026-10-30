"""add replicated columns to internship catalog

Revision ID: 3c7d9e1f2a4b
Revises: e820a1ccdcb9
Create Date: 2026-10-26 14:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '3c7d9e1f2a4b'
down_revision: Union[str, Sequence[str], None] = 'e820a1ccdcb9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('internship_catalog', sa.Column('course_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('course', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('specialization_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('specialization', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('education_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('qualification', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('field_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('field', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('sector_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('sector', sa.String(length=255), nullable=True))

    op.add_column('internship_catalog', sa.Column('state_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('state_name', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('district_id', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('district_name', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('city', sa.String(length=255), nullable=True))
    op.add_column('internship_catalog', sa.Column('latitude', sa.Float(), nullable=True))
    op.add_column('internship_catalog', sa.Column('longitude', sa.Float(), nullable=True))

    op.add_column('internship_catalog', sa.Column('company_photo', sa.String(length=500), nullable=True))
    op.add_column('internship_catalog', sa.Column('mode_of_internship', sa.String(length=100), nullable=True))
    op.add_column('internship_catalog', sa.Column('internship_type', sa.String(length=100), nullable=True))
    op.add_column('internship_catalog', sa.Column('duration_of_internship', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('no_of_vacancies', sa.Integer(), nullable=True))
    op.add_column('internship_catalog', sa.Column('stipend_total', sa.Float(), nullable=True))
    op.add_column('internship_catalog', sa.Column('prefered_skill_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='[]'))
    op.add_column('internship_catalog', sa.Column('perks', postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='{}'))
    op.add_column('internship_catalog', sa.Column('phase', sa.Integer(), nullable=True, server_default='1'))
    op.add_column('internship_catalog', sa.Column('status', sa.String(length=50), nullable=True, server_default='Published'))
    op.add_column('internship_catalog', sa.Column('application_end_date', sa.DateTime(timezone=True), nullable=True))

    op.create_index(op.f('ix_internship_catalog_course_id'), 'internship_catalog', ['course_id'], unique=False)
    op.create_index(op.f('ix_internship_catalog_field_id'), 'internship_catalog', ['field_id'], unique=False)
    op.create_index(op.f('ix_internship_catalog_sector_id'), 'internship_catalog', ['sector_id'], unique=False)
    op.create_index(op.f('ix_internship_catalog_state_id'), 'internship_catalog', ['state_id'], unique=False)
    op.create_index(op.f('ix_internship_catalog_district_id'), 'internship_catalog', ['district_id'], unique=False)
    op.create_index(op.f('ix_internship_catalog_phase'), 'internship_catalog', ['phase'], unique=False)
    op.create_index(op.f('ix_internship_catalog_status'), 'internship_catalog', ['status'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_internship_catalog_status'), table_name='internship_catalog')
    op.drop_index(op.f('ix_internship_catalog_phase'), table_name='internship_catalog')
    op.drop_index(op.f('ix_internship_catalog_district_id'), table_name='internship_catalog')
    op.drop_index(op.f('ix_internship_catalog_state_id'), table_name='internship_catalog')
    op.drop_index(op.f('ix_internship_catalog_sector_id'), table_name='internship_catalog')
    op.drop_index(op.f('ix_internship_catalog_field_id'), table_name='internship_catalog')
    op.drop_index(op.f('ix_internship_catalog_course_id'), table_name='internship_catalog')

    op.drop_column('internship_catalog', 'application_end_date')
    op.drop_column('internship_catalog', 'status')
    op.drop_column('internship_catalog', 'phase')
    op.drop_column('internship_catalog', 'perks')
    op.drop_column('internship_catalog', 'prefered_skill_ids')
    op.drop_column('internship_catalog', 'stipend_total')
    op.drop_column('internship_catalog', 'no_of_vacancies')
    op.drop_column('internship_catalog', 'duration_of_internship')
    op.drop_column('internship_catalog', 'internship_type')
    op.drop_column('internship_catalog', 'mode_of_internship')
    op.drop_column('internship_catalog', 'company_photo')
    op.drop_column('internship_catalog', 'longitude')
    op.drop_column('internship_catalog', 'latitude')
    op.drop_column('internship_catalog', 'city')
    op.drop_column('internship_catalog', 'district_name')
    op.drop_column('internship_catalog', 'district_id')
    op.drop_column('internship_catalog', 'state_name')
    op.drop_column('internship_catalog', 'state_id')
    op.drop_column('internship_catalog', 'sector')
    op.drop_column('internship_catalog', 'sector_id')
    op.drop_column('internship_catalog', 'field')
    op.drop_column('internship_catalog', 'field_id')
    op.drop_column('internship_catalog', 'qualification')
    op.drop_column('internship_catalog', 'education_id')
    op.drop_column('internship_catalog', 'specialization')
    op.drop_column('internship_catalog', 'specialization_id')
    op.drop_column('internship_catalog', 'course')
    op.drop_column('internship_catalog', 'course_id')
