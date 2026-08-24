import pymysql
import os
from dotenv import load_dotenv
from seed import seed_data, get_connection

load_dotenv()

def reset_data(cursor):
    print("Truncating all existing data...")
    # Disable foreign key checks temporarily
    cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
    cursor.execute("TRUNCATE TABLE ai_threads")
    cursor.execute("TRUNCATE TABLE appointments")
    cursor.execute("TRUNCATE TABLE patients")
    cursor.execute("TRUNCATE TABLE doctors")
    cursor.execute("TRUNCATE TABLE specialties")
    cursor.execute("TRUNCATE TABLE users")
    cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
    print("Data truncated.")

if __name__ == "__main__":
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            reset_data(cursor)
            seed_data(cursor)
    finally:
        conn.close()
    print("Reset complete!")
