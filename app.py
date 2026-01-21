from flask import Flask, request, redirect, url_for, session, jsonify, render_template
import mysql.connector
import cv2
import numpy as np
from datetime import datetime
import logging
import base64
import os
from config import MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB, SECRET_KEY
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = SECRET_KEY

logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s in %(module)s: %(message)s')



from functools import wraps

def get_db():
    return mysql.connector.connect(host=MYSQL_HOST, user=MYSQL_USER, password=MYSQL_PASSWORD, database=MYSQL_DB)


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT role FROM users WHERE id=%s", (session["user_id"],))
        user = cur.fetchone()
        cur.close()
        db.close()
        
        if not user or user.get("role") != "admin":
            return render_template("login.html", error="Access restricted to Admins only"), 403
            
        return f(*args, **kwargs)
    return decorated_function


def send_alert(user_id, type, message):
    try:
        db = get_db()
        cur = db.cursor()
        cur.execute("INSERT INTO notifications (user_id, type, message) VALUES (%s, %s, %s)", (user_id, type, message))
        db.commit()
        cur.close()
        db.close()
        logging.info(f"ALERT SENT [{type}]: {message}")
    except Exception as e:
        logging.error(f"Failed to send alert: {e}")


@app.context_processor
def inject_user():
    user_details = None
    if "user_id" in session:
        try:
            db = get_db()
            cur = db.cursor(dictionary=True)
            cur.execute("SELECT name, email, role, phone, department, joining_date, profile_pic FROM users WHERE id=%s", (session.get("user_id"),))
            user_details = cur.fetchone()
            cur.close()
            db.close()
        except:
            pass
    return dict(user_details=user_details)


@app.route("/")
def home():
    if "user_id" in session:
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT role FROM users WHERE id=%s", (session.get("user_id"),))
        user = cur.fetchone()
        cur.close()
        db.close()
        
        if user and user.get("role") == "admin":
            return redirect(url_for("admin_dashboard"))
        else:
            return redirect(url_for("employee_dashboard"))
            
    return render_template("index.html")


@app.route("/admin_dashboard")
@admin_required
def admin_dashboard():
    return render_dashboard(is_admin=True)


@app.route("/employee_dashboard")
def employee_dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_dashboard(is_admin=False)


def render_dashboard(is_admin):
    db = get_db()
    cur = db.cursor(dictionary=True, buffered=True)
    
    if is_admin:
        # ADMIN VIEW: Global Stats
        
        # 1. Total Employees Present Today
        today_str = datetime.now().strftime("%Y-%m-%d")
        cur.execute("SELECT COUNT(DISTINCT user_id) as count FROM attendance WHERE DATE(timestamp) = %s", (today_str,))
        attendance_count = cur.fetchone()['count']
        
        # 2. Global Pending Leaves
        cur.execute("SELECT COUNT(*) as count FROM leaves WHERE status='pending'")
        pending_leaves = cur.fetchone()['count']
        
        # 3. Chart: Global Daily Attendance (Last 7 Days)
        cur.execute("""
            SELECT DATE(timestamp) as date, COUNT(DISTINCT user_id) as count 
            FROM attendance 
            GROUP BY DATE(timestamp) 
            ORDER BY date DESC LIMIT 7
        """)
        chart_data = cur.fetchall()
        
    else:
        # STUDENT VIEW: Personal Stats
        
        # 1. My Total Present Days
        cur.execute("SELECT COUNT(*) as count FROM attendance WHERE user_id=%s", (session.get("user_id"),))
        res = cur.fetchone()
        attendance_count = res['count'] if res else 0
        
        # 2. My Pending Leaves
        cur.execute("SELECT COUNT(*) as count FROM leaves WHERE user_id=%s AND status='pending'", (session.get("user_id"),))
        res = cur.fetchone()
        pending_leaves = res['count'] if res else 0
        
        # 3. Chart: My Daily Attendance (Last 7 entries)
        cur.execute("""
            SELECT DATE(timestamp) as date, COUNT(*) as count 
            FROM attendance 
            WHERE user_id=%s 
            GROUP BY DATE(timestamp) 
            ORDER BY date DESC LIMIT 7
        """, (session.get("user_id"),))
        chart_data = cur.fetchall()
    
    
    # Personal Stats: Today's Hours & Earnings for Employee View
    today_hours = 0.0
    today_earnings = 0.0
    if not is_admin and "user_id" in session:
        cur.execute("SELECT hourly_rate FROM users WHERE id=%s", (session.get("user_id"),))
        user_rate = cur.fetchone()
        rate = float(user_rate['hourly_rate'] or 20.0)
        
        cur.execute("""
            SELECT status, timestamp FROM attendance 
            WHERE user_id=%s AND DATE(timestamp) = %s 
            ORDER BY timestamp ASC
        """, (session.get("user_id"), today_str))
        today_recs = cur.fetchall()
        
        total_sec = 0
        last_in = None
        for r in today_recs:
            if r['status'] == 'in':
                last_in = r['timestamp']
            elif r['status'] == 'out' and last_in:
                total_sec += (r['timestamp'] - last_in).total_seconds()
                last_in = None
        
        today_hours = round(total_sec / 3600.0, 2)
        today_earnings = round(today_hours * rate, 2)

    # Format chart data for JS
    dates = [str(x['date']) for x in chart_data]
    counts = [x['count'] for x in chart_data]
    
    # Check for face model
    has_face_model = False
    if "user_id" in session:
        if os.path.exists(f"models/user_{session['user_id']}.yml"):
             has_face_model = True

    cur.close()
    db.close()

    return render_template("home.html", 
                         attendance_count=attendance_count, 
                         pending_leaves=pending_leaves,
                         dates=dates,
                         counts=counts,
                         is_admin=is_admin,
                         has_face_model=has_face_model,
                         today_hours=today_hours,
                         today_earnings=today_earnings)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")
        if not (name and email and password):
            return render_template("register.html", error="Missing fields")
        hashed = generate_password_hash(password)
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute("INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)", (name, email, hashed, request.form.get("role", "employee")))
            db.commit()
        except Exception as e:
            logging.exception("Error creating user")
            return render_template("register.html", error=str(e))
        finally:
            cur.close()
            db.close()
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cur.fetchone()
        cur.close()
        db.close()
        if user and check_password_hash(user.get("password", ""), password):
            session["user_id"] = user["id"]
            if user.get("role") == "admin":
                return redirect(url_for("admin_dashboard"))
            else:
                return redirect(url_for("employee_dashboard"))
        return render_template("login.html", error="Invalid credentials")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/attendance", methods=["GET"])
def attendance():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("attendance.html")


@app.route("/mark_attendance", methods=["POST"])
def mark_attendance():
    if "user_id" not in session:
        return jsonify({"message": "Not logged in"}), 401
    try:
        user_id = session.get("user_id")
        if 'image' not in request.files:
            return jsonify({"message": "No image"}), 400
        nparr = np.frombuffer(request.files['image'].read(), np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return jsonify({"message": "Bad image"}), 400
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, 1.1, 3)
        if len(faces) == 0:
            logging.warning(f"Attendance: No face detected for user {user_id}")
            return jsonify({"message": "No face"}), 400
            
        # Biometric Verification
        model_path = f"models/user_{user_id}.yml"
        if os.path.exists(model_path):
            recognizer = cv2.face.LBPHFaceRecognizer_create()
            recognizer.read(model_path)
            (x, y, w, h) = faces[0]
            roi_gray = gray[y:y+h, x:x+w]
            label, confidence = recognizer.predict(roi_gray)
            if label != user_id or confidence > 85:
                return jsonify({"message": "Face verification failed! Identity mismatch."}), 403
        else:
            return jsonify({"message": "Face not registered! Please register first."}), 403

        db = get_db()
        cur = db.cursor(dictionary=True)
        
        # Smart toggle: check if user is in or out
        cur.execute("""
            SELECT status FROM attendance 
            WHERE user_id=%s AND DATE(timestamp) = CURDATE() 
            ORDER BY timestamp DESC LIMIT 1
        """, (user_id,))
        last_rec = cur.fetchone()
        
        new_status = "in"
        if last_rec and last_rec['status'] == 'in':
            new_status = "out"
            
        ip = request.remote_addr
        lat = request.form.get('lat')
        long = request.form.get('long')
        
        cur.execute("""
            INSERT INTO attendance (user_id, timestamp, status, ip_address, location_lat, location_long) 
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (user_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), new_status, ip, lat, long))
        db.commit()
        cur.close()
        db.close()
        
        msg = f"Check-{new_status.capitalize()} successful"
        send_alert(user_id, "SMS", msg)
        
        return jsonify({"message": msg}), 200
    except Exception as e:
        logging.exception("Error marking attendance")
        return jsonify({"message": str(e)}), 500



@app.route("/register_face", methods=["GET", "POST"])
def register_face():
    if "user_id" not in session:
        return redirect(url_for("login"))
    
    # Check if admin is registering for someone else
    target_user_id = request.args.get("user_id", type=int)
    is_admin_action = False
    
    if target_user_id and target_user_id != session.get("user_id"):
        # Verify if current user is admin
        db_auth = get_db()
        cur_auth = db_auth.cursor(dictionary=True)
        cur_auth.execute("SELECT role FROM users WHERE id=%s", (session.get("user_id"),))
        current_user = cur_auth.fetchone()
        cur_auth.close()
        db_auth.close()
        if not current_user or current_user.get("role") != "admin":
             return "Forbidden", 403
        is_admin_action = True
    else:
        target_user_id = session.get("user_id")

    # Restrict users (non-admins) if already registered
    if not is_admin_action and os.path.exists(f"models/user_{target_user_id}.yml"):
        if request.method == "POST":
             return jsonify({"success": False, "message": "Face already registered. You cannot register again."})
        else:
             return redirect(url_for("employee_dashboard"))
        
    if request.method == "POST":
        try:
            data = request.json
            images = data.get("images", [])
            if not images:
                return jsonify({"success": False, "message": "No images received"})
                
            faces = []
            ids = []
            face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
            
            for img_data in images:
                header, encoded = img_data.split(",", 1)
                nparr = np.frombuffer(base64.b64decode(encoded), np.uint8)
                img = cv2.imdecode(nparr, cv2.IMREAD_GRAYSCALE)
                
                # Use more sensitive detection
                detected_faces = face_cascade.detectMultiScale(img, 1.1, 3)
                for (x, y, w, h) in detected_faces:
                    faces.append(img[y:y+h, x:x+w])
                    ids.append(target_user_id)
            
            if len(faces) > 0:
                recognizer = cv2.face.LBPHFaceRecognizer_create()
                recognizer.train(faces, np.array(ids))
                model_path = f"models/user_{target_user_id}.yml"
                recognizer.write(model_path)
                return jsonify({"success": True, "message": "Face model trained and saved successfully!"})
            else:
                return jsonify({"success": False, "message": "No faces detected in frames. Try again."})
                
        except Exception as e:
            logging.exception("Error training face")
            return jsonify({"success": False, "message": str(e)})
            
    # Fetch target user name for professional UI
    db_name = get_db()
    cur_name = db_name.cursor(dictionary=True)
    cur_name.execute("SELECT name FROM users WHERE id=%s", (target_user_id,))
    target_user = cur_name.fetchone()
    cur_name.close()
    db_name.close()
    target_name = target_user['name'] if target_user else "New User"

    return render_template("register_face.html", target_user_id=target_user_id, target_name=target_name)



@app.route("/manage_users")
@admin_required
def manage_users():
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM users ORDER BY id DESC")
    users = cur.fetchall()
    cur.close()
    db.close()
    return render_template("manage_users.html", users=users)


@app.route("/edit_user/<int:user_id>", methods=["GET", "POST"])
@admin_required
def edit_user(user_id):
    db = get_db()
    
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        role = request.form.get("role")
        password = request.form.get("password")
        hourly_rate = request.form.get("hourly_rate", 20.0)
        phone = request.form.get("phone") or None
        department = request.form.get("department") or None
        joining_date = request.form.get("joining_date") or None
        
        # Profile Picture Handling
        profile_pic_file = request.files.get("profile_pic")
        
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT profile_pic FROM users WHERE id=%s", (user_id,))
        profile_pic_name = cur.fetchone()['profile_pic']

        if profile_pic_file and profile_pic_file.filename != '':
            ext = profile_pic_file.filename.split('.')[-1]
            profile_pic_name = f"user_{user_id}_{int(datetime.now().timestamp())}.{ext}"
            profile_pic_file.save(os.path.join("static/uploads/profiles", profile_pic_name))

        try:
            if password:
                hashed = generate_password_hash(password)
                cur.execute("UPDATE users SET name=%s, email=%s, role=%s, password=%s, hourly_rate=%s, phone=%s, department=%s, joining_date=%s, profile_pic=%s WHERE id=%s", 
                           (name, email, role, hashed, hourly_rate, phone, department, joining_date, profile_pic_name, user_id))
            else:
                cur.execute("UPDATE users SET name=%s, email=%s, role=%s, hourly_rate=%s, phone=%s, department=%s, joining_date=%s, profile_pic=%s WHERE id=%s", 
                           (name, email, role, hourly_rate, phone, department, joining_date, profile_pic_name, user_id))
            db.commit()
            cur.close()
            db.close()
            # Redirect to manage_users after successful edit for better UX
            return redirect(url_for("manage_users"))
        except Exception as e:
            cur.close()
            db.close()
            # Fetch user again to re-render form with error
            # Ideally passing error via flash, but using template var for consistency
            return render_template("edit_user.html", user={"id": user_id, "name": name, "email": email, "role": role}, error=str(e))

    # GET request
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM users WHERE id=%s", (user_id,))
    user = cur.fetchone()
    cur.close()
    db.close()
    
    if not user:
        return "User not found", 404
        
    return render_template("edit_user.html", user=user)


@app.route("/delete_user/<int:user_id>")
@admin_required
def delete_user(user_id):
    db = get_db()
    cur = db.cursor()
    try:
        # Cascade delete (Manual for safety or if DB doesn't support)
        cur.execute("DELETE FROM attendance WHERE user_id=%s", (user_id,))
        cur.execute("DELETE FROM payroll WHERE user_id=%s", (user_id,))
        cur.execute("DELETE FROM leaves WHERE user_id=%s", (user_id,))
        cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
        
        # Cleanup face model
        model_path = f"models/user_{user_id}.yml"
        if os.path.exists(model_path):
            os.remove(model_path)
            
        db.commit()
    except Exception as e:
        db.rollback()
        logging.error(f"Failed to delete user {user_id}: {e}")
    finally:
        cur.close()
        db.close()
    return redirect(url_for("manage_users"))


@app.route("/add_user", methods=["GET", "POST"])
@admin_required
def add_user():
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role")
        phone = request.form.get("phone") or None
        department = request.form.get("department") or None
        joining_date = request.form.get("joining_date") or None
        hourly_rate = request.form.get("hourly_rate", 20.0)
        
        if not (name and email and password and role):
             return render_template("add_user.html", error="All fields are required")
             
        db = get_db()
        cur = db.cursor()
        
        # Check if email exists
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        if cur.fetchone():
            cur.close()
            db.close()
            return render_template("add_user.html", error="Email already exists")
            
        hashed = generate_password_hash(password)
        
        # Handle profile picture upload
        profile_pic_file = request.files.get("profile_pic")
        profile_pic_name = "default_profile.png"
        
        try:
            # First insert to get the ID for the filename (or just use timestamp)
            # Actually, let's just use timestamp like in edit_user
            if profile_pic_file and profile_pic_file.filename != '':
                ext = profile_pic_file.filename.split('.')[-1]
                profile_pic_name = f"user_new_{int(datetime.now().timestamp())}.{ext}"
                profile_pic_file.save(os.path.join("static/uploads/profiles", profile_pic_name))

            cur.execute("INSERT INTO users (name, email, password, role, hourly_rate, phone, department, joining_date, profile_pic) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", 
                       (name, email, hashed, role, hourly_rate, phone, department, joining_date, profile_pic_name))
            db.commit()
            return redirect(url_for("manage_users"))
        except Exception as e:
            return render_template("add_user.html", error=str(e))
        finally:
            cur.close()
            db.close()
            
    return render_template("add_user.html")


@app.route("/view_attendance")
def view_attendance():
    if "user_id" not in session:
        return redirect(url_for("login"))
    db = get_db()
    cur = db.cursor(dictionary=True)
    # Check admin
    cur.execute("SELECT role FROM users WHERE id=%s", (session.get("user_id"),))
    user = cur.fetchone()
    is_admin = user and user.get("role") == "admin"
    
    records = []
    if is_admin:
        cur.execute("""
            SELECT attendance.*, users.name, users.hourly_rate 
            FROM attendance 
            JOIN users ON attendance.user_id = users.id 
            ORDER BY attendance.timestamp DESC
        """)
    else:
        cur.execute("""
            SELECT attendance.*, users.hourly_rate 
            FROM attendance 
            JOIN users ON attendance.user_id = users.id
            WHERE attendance.user_id=%s 
            ORDER BY attendance.timestamp DESC
        """, (session.get("user_id"),))
    
    raw_records = cur.fetchall()
    
    # Process records to group by user and day
    processed = []
    # For simplicity in the UI, we'll keep the list but add duration/salary if it's an 'out' record
    # A more robust way is grouped by day, but let's try to keep the history feel
    
    # helper to find last 'in'
    last_ins = {} # key: user_id
    
    # Sort asc to calculate durations correctly
    sorted_recs = sorted(raw_records, key=lambda x: x['timestamp'])
    
    for r in sorted_recs:
        r['duration_hrs'] = None
        r['daily_salary'] = None
        uid = r['user_id']
        
        if r['status'] == 'in':
            last_ins[uid] = r['timestamp']
        elif r['status'] == 'out' and uid in last_ins:
            duration = r['timestamp'] - last_ins[uid]
            hrs = duration.total_seconds() / 3600.0
            r['duration_hrs'] = round(hrs, 2)
            r['daily_salary'] = round(hrs * float(r['hourly_rate'] or 20.0), 2)
            del last_ins[uid]
            
    # Reverse back for newest first
    processed = sorted_recs[::-1]
    
    cur.close()
    db.close()
    return render_template("view_attendance.html", records=processed, is_admin=is_admin)


@app.route("/leaves")
def leaves():
    if "user_id" not in session:
        return redirect(url_for("login"))
    db = get_db()
    cur = db.cursor(dictionary=True)
    # Fetch user's leaves
    cur.execute("SELECT * FROM leaves WHERE user_id=%s ORDER BY start_date DESC", (session.get("user_id"),))
    my_leaves = cur.fetchall()
    
    # Fetch all leaves if admin (simple role check for now, can be improved)
    all_leaves = []
    # Check if user is admin - simplistic check for demo
    cur.execute("SELECT role FROM users WHERE id=%s", (session.get("user_id"),))
    user = cur.fetchone()
    is_admin = user and user.get("role") == "admin"
    
    if is_admin:
        cur.execute("SELECT leaves.*, users.name FROM leaves JOIN users ON leaves.user_id = users.id ORDER BY start_date DESC")
        all_leaves = cur.fetchall()
        
    cur.close()
    db.close()
    return render_template("leave.html", my_leaves=my_leaves, all_leaves=all_leaves, is_admin=is_admin)


@app.route("/apply_leave", methods=["POST"])
def apply_leave():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    start_date = request.form.get("start_date")
    end_date = request.form.get("end_date")
    reason = request.form.get("reason")
    
    if start_date and end_date and reason:
        db = get_db()
        cur = db.cursor()
        cur.execute("INSERT INTO leaves (user_id, start_date, end_date, reason) VALUES (%s, %s, %s, %s)", 
                   (session.get("user_id"), start_date, end_date, reason))
        db.commit()
        cur.close()
        db.close()
        
        send_alert(session.get("user_id"), "EMAIL", f"Leave applied from {start_date} to {end_date}")
        
    return redirect(url_for("leaves"))


@app.route("/update_leave/<int:leave_id>/<status>")
@admin_required
def update_leave(leave_id, status):
    # Verify admin here normally
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE leaves SET status=%s WHERE id=%s", (status, leave_id))
    db.commit()
    cur.close()
    db.close()
    return redirect(url_for("leaves"))


@app.route("/payroll")
def payroll():
    if "user_id" not in session:
        return redirect(url_for("login"))
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Check if admin
    cur.execute("SELECT role FROM users WHERE id=%s", (session.get("user_id"),))
    user = cur.fetchone()
    is_admin = user and user.get("role") == "admin"
    
    payroll_records = []
    if is_admin:
        cur.execute("SELECT payroll.*, users.name FROM payroll JOIN users ON payroll.user_id = users.id")
        payroll_records = cur.fetchall()
    else:
        cur.execute("SELECT * FROM payroll WHERE user_id=%s", (session.get("user_id"),))
        payroll_records = cur.fetchall()
        
    cur.close()
    db.close()
    return render_template("payroll.html", records=payroll_records, is_admin=is_admin)


@app.route("/generate_payroll", methods=["POST"])
@admin_required
def generate_payroll():
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Get all employees
    cur.execute("SELECT id, name, hourly_rate FROM users WHERE role != 'admin'")
    employees = cur.fetchall()
    
    month_name = datetime.now().strftime("%B %Y")
    month_num = datetime.now().month
    year_num = datetime.now().year
    
    for emp in employees:
        # Check if already generated for this month
        cur.execute("SELECT id FROM payroll WHERE user_id=%s AND month=%s", (emp['id'], month_name))
        if cur.fetchone():
            continue
            
        # Get attendance for calculations
        cur.execute("""
            SELECT status, timestamp FROM attendance 
            WHERE user_id=%s AND MONTH(timestamp)=%s AND YEAR(timestamp)=%s 
            ORDER BY timestamp ASC
        """, (emp['id'], month_num, year_num))
        records = cur.fetchall()
        
        total_seconds = 0
        current_in = None
        
        for rec in records:
            if rec['status'] == 'in':
                current_in = rec['timestamp']
            elif rec['status'] == 'out' and current_in:
                duration = rec['timestamp'] - current_in
                total_seconds += duration.total_seconds()
                current_in = None
        
        total_hours = total_seconds / 3600.0
        basic_salary = total_hours * float(emp['hourly_rate'] or 20.0)
        
        # Round to 2 decimals
        basic_salary = round(basic_salary, 2)
        bonus = 0
        deductions = 0
        net = basic_salary + bonus - deductions
        
        cur.execute("""
            INSERT INTO payroll (user_id, month, basic_salary, bonus, deductions, net_salary, total_hours)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (emp['id'], month_name, basic_salary, bonus, deductions, net, total_hours))
            
    db.commit()
    cur.close()
    db.close()
    return redirect(url_for("payroll"))


@app.route("/edit_payroll/<int:payroll_id>", methods=["GET", "POST"])
@admin_required
def edit_payroll(payroll_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    if request.method == "POST":
        basic_salary = float(request.form.get("basic_salary", 0))
        bonus = float(request.form.get("bonus", 0))
        deductions = float(request.form.get("deductions", 0))
        net_salary = basic_salary + bonus - deductions
        
        cur.execute("""
            UPDATE payroll 
            SET basic_salary=%s, bonus=%s, deductions=%s, net_salary=%s 
            WHERE id=%s
        """, (basic_salary, bonus, deductions, net_salary, payroll_id))
        db.commit()
        cur.close()
        db.close()
        return redirect(url_for("payroll"))
        
    cur.execute("SELECT payroll.*, users.name FROM payroll JOIN users ON payroll.user_id = users.id WHERE payroll.id=%s", (payroll_id,))
    record = cur.fetchone()
    cur.close()
    db.close()
    
    if not record:
        return "Payroll record not found", 404
        
    return render_template("edit_payroll.html", record=record)


if __name__ == "__main__":
    app.run(debug=True)

