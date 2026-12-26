CREATE TABLE IF NOT EXISTS users (
 id INT AUTO_INCREMENT PRIMARY KEY, email VARCHAR(255) UNIQUE NOT NULL,
 password_hash VARCHAR(255) NOT NULL, role ENUM('admin','doctor','patient') NOT NULL,
 full_name VARCHAR(255) NOT NULL, phone VARCHAR(20), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS specialties (
 id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE, description TEXT, icon TEXT
);
CREATE TABLE IF NOT EXISTS doctors (
 id INT AUTO_INCREMENT PRIMARY KEY, user_id INT UNIQUE NOT NULL, specialty_id INT,
 qualification VARCHAR(255), experience_years INT,
 availability VARCHAR(100) DEFAULT 'Mon-Fri, 9AM to 5PM', bio TEXT,
 FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY (specialty_id) REFERENCES specialties(id)
);
CREATE TABLE IF NOT EXISTS patients (
 id INT AUTO_INCREMENT PRIMARY KEY, user_id INT UNIQUE NOT NULL,
 date_of_birth DATE, gender ENUM('Male','Female','Other'), blood_group VARCHAR(5),
 health_condition TEXT, emergency_contact VARCHAR(20), chat_retention_hours INT DEFAULT 1,
 FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ai_threads (
 id INT AUTO_INCREMENT PRIMARY KEY, thread_id VARCHAR(255) NOT NULL, patient_id INT NOT NULL,
 role ENUM('user','assistant') NOT NULL, message TEXT NOT NULL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, expires_at TIMESTAMP NULL,
 INDEX idx_ai_threads_patient_created (patient_id, created_at),
 FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS appointments (
 id INT AUTO_INCREMENT PRIMARY KEY, patient_id INT NOT NULL, doctor_id INT NOT NULL,
 appointment_date DATE NOT NULL, appointment_time TIME NOT NULL,
 status ENUM('scheduled','completed','cancelled') DEFAULT 'scheduled', reason TEXT, notes TEXT,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 INDEX idx_appointments_doctor_slot (doctor_id, appointment_date, appointment_time, status),
 INDEX idx_appointments_patient_date (patient_id, appointment_date),
 FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
 FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
);
