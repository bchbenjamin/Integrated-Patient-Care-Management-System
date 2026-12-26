ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS schedule_type VARCHAR(16) NOT NULL DEFAULT 'fixed_times' CHECK (schedule_type IN ('fixed_times','interval'));
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS dose_times JSONB NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS interval_hours INTEGER NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS start_date DATE NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS end_date DATE NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS notes TEXT NULL;
