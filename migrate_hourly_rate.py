import mysql.connector
import config

def migrate():
    try:
        db = mysql.connector.connect(
            host=config.MYSQL_HOST,
            user=config.MYSQL_USER,
            password=config.MYSQL_PASSWORD,
            database=config.MYSQL_DB
        )
        cur = db.cursor()
        
        print("Adding hourly_rate column to users table...")
        try:
            cur.execute("ALTER TABLE users ADD COLUMN hourly_rate DECIMAL(10, 2) DEFAULT 20.00")
            print("Successfully added hourly_rate column.")
        except mysql.connector.Error as err:
            if err.errno == 1060: # Duplicate column name
                print("Column hourly_rate already exists.")
            else:
                raise err
                
        db.commit()
        cur.close()
        db.close()
    except Exception as e:
        print(f"Error during migration: {e}")

if __name__ == "__main__":
    migrate()
