import mysql.connector
from config import MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB
from werkzeug.security import generate_password_hash

def create_student():
    try:
        db = mysql.connector.connect(host=MYSQL_HOST, user=MYSQL_USER, password=MYSQL_PASSWORD, database=MYSQL_DB)
        cur = db.cursor()
        
        email = "student@example.com"
        password = "student123"
        hashed = generate_password_hash(password)
        name = "John Student"
        role = "student"
        
        # Check if user exists
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        existing = cur.fetchone()
        
        if existing:
            print("Updating existing student user...")
            cur.execute("UPDATE users SET password=%s, role=%s WHERE email=%s", (hashed, role, email))
        else:
            print("Creating new student user...")
            cur.execute("INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)", (name, email, hashed, role))
            
        db.commit()
        print(f"\nSUCCESS! Login with:\nEmail: {email}\nPassword: {password}")
        
        cur.close()
        db.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    create_student()
