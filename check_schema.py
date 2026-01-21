import mysql.connector
import config

def check_schema():
    try:
        db = mysql.connector.connect(
            host=config.MYSQL_HOST,
            user=config.MYSQL_USER,
            password=config.MYSQL_PASSWORD,
            database=config.MYSQL_DB
        )
        cur = db.cursor()
        
        with open("schema_output.txt", "w") as f:
            for table in ['users', 'attendance']:
                f.write(f"\n--- {table} ---\n")
                cur.execute(f"DESCRIBE {table}")
                cols = [row[0] for row in cur.fetchall()]
                f.write(", ".join(cols) + "\n")
            
        cur.close()
        db.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_schema()
