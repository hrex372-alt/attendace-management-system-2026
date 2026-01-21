import mysql.connector
from config import MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB
import logging

logging.basicConfig(level=logging.INFO)

def get_db():
    return mysql.connector.connect(host=MYSQL_HOST, user=MYSQL_USER, password=MYSQL_PASSWORD, database=MYSQL_DB)

def migrate():
    db = get_db()
    cur = db.cursor()
    
    try:
        # Create Leaves Table
        logging.info("Creating 'leaves' table...")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS leaves (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT,
                start_date DATE,
                end_date DATE,
                reason TEXT,
                status VARCHAR(20) DEFAULT 'pending',
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        
        # Create Payroll Table
        logging.info("Creating 'payroll' table...")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS payroll (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT,
                month VARCHAR(20),
                basic_salary DECIMAL(10, 2),
                bonus DECIMAL(10, 2),
                deductions DECIMAL(10, 2),
                net_salary DECIMAL(10, 2),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # Create Notifications Table
        logging.info("Creating 'notifications' table...")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT,
                type VARCHAR(50),
                message TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        
        # Alter Attendance Table for Location
        logging.info("Checking 'attendance' table schema...")
        cur.execute("DESCRIBE attendance")
        columns = [column[0] for column in cur.fetchall()]
        
        if 'ip_address' not in columns:
            logging.info("Adding 'ip_address' to attendance...")
            cur.execute("ALTER TABLE attendance ADD COLUMN ip_address VARCHAR(45)")
            
        if 'location_lat' not in columns:
            logging.info("Adding 'location_lat' to attendance...")
            cur.execute("ALTER TABLE attendance ADD COLUMN location_lat DECIMAL(10, 8)")
            
        if 'location_long' not in columns:
            logging.info("Adding 'location_long' to attendance...")
            cur.execute("ALTER TABLE attendance ADD COLUMN location_long DECIMAL(11, 8)")

        db.commit()
        logging.info("Migration completed successfully.")
        
    except Exception as e:
        logging.error(f"Migration failed: {e}")
    finally:
        cur.close()
        db.close()

if __name__ == "__main__":
    migrate()
