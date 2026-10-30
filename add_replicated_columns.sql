-- SQL Migration Script: Add Replicated Columns and Indexes to internship_catalog
-- Run this in PostgreSQL database if you prefer manual SQL execution.

ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS course_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS course VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS specialization_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS specialization VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS education_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS qualification VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS field_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS field VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS sector_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS sector VARCHAR(255);

ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS state_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS state_name VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS district_id INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS district_name VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS city VARCHAR(255);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;

ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS company_photo VARCHAR(500);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS mode_of_internship VARCHAR(100);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS internship_type VARCHAR(100);
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS duration_of_internship INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS no_of_vacancies INTEGER;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS stipend_total DOUBLE PRECISION;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS prefered_skill_ids JSONB DEFAULT '[]'::jsonb;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS perks JSONB DEFAULT '{}'::jsonb;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS phase INTEGER DEFAULT 1;
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS status VARCHAR(50) DEFAULT 'Published';
ALTER TABLE internship_catalog ADD COLUMN IF NOT EXISTS application_end_date TIMESTAMP WITH TIME ZONE;

CREATE INDEX IF NOT EXISTS ix_internship_catalog_course_id ON internship_catalog (course_id);
CREATE INDEX IF NOT EXISTS ix_internship_catalog_field_id ON internship_catalog (field_id);
CREATE INDEX IF NOT EXISTS ix_internship_catalog_sector_id ON internship_catalog (sector_id);
CREATE INDEX IF NOT EXISTS ix_internship_catalog_state_id ON internship_catalog (state_id);
CREATE INDEX IF NOT EXISTS ix_internship_catalog_district_id ON internship_catalog (district_id);
CREATE INDEX IF NOT EXISTS ix_internship_catalog_phase ON internship_catalog (phase);
CREATE INDEX IF NOT EXISTS ix_internship_catalog_status ON internship_catalog (status);
