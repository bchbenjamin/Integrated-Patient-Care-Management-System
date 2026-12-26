CREATE TABLE IF NOT EXISTS prescriptions (
 id INT AUTO_INCREMENT PRIMARY KEY, patient_id INT NOT NULL, doctor_id INT NOT NULL,
 medicine_name VARCHAR(255) NOT NULL, dosage VARCHAR(100), frequency VARCHAR(100),
 duration_days INT, schedule_type ENUM('fixed_times','interval') NOT NULL DEFAULT 'fixed_times',
 dose_times JSON NULL, interval_hours INT NULL, start_date DATE NULL, end_date DATE NULL,
 notes TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 INDEX idx_prescriptions_patient (patient_id, created_at),
 FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
 FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS medication_logs (
 id INT AUTO_INCREMENT PRIMARY KEY, prescription_id INT NOT NULL,
 date_taken DATE NOT NULL, time_taken TIME NOT NULL,
 UNIQUE KEY uq_medication_log_day (prescription_id, date_taken),
 FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE
);
