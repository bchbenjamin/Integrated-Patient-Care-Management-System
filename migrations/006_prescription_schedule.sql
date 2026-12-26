ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS schedule_type ENUM('fixed_times','interval') NOT NULL DEFAULT 'fixed_times';
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS dose_times JSON NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS interval_hours INT NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS start_date DATE NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS end_date DATE NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS notes TEXT NULL;
