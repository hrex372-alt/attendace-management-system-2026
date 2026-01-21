# Attendance Management System

An intelligent workforce management platform featuring biometric facial recognition, automated payroll calculation, and leave management.

## Features
- **Facial Recognition**: Secure check-in/out using AI-powered face detection.
- **Daily Work Tracking**: Automatic calculation of work duration and daily salary.
- **Monthly Payroll**: Generate net salary based on hourly rate and attendance.
- **Leave Management**: Apply for leaves and track approval status.
- **Admin Dashboard**: Real-time analytics and user management.

## Prerequisites
- Python 3.10+
- MySQL Server

## Installation

1. **Clone or Download** the project files.

2. **Setup Virtual Environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\\Scripts\\activate
   ```

3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Database Configuration**:
   - Create a database in MySQL named `attendance_db`.
   - Update `config.py` with your MySQL credentials:
     ```python
     MYSQL_HOST = "localhost"
     MYSQL_USER = "your_username"
     MYSQL_PASSWORD = "your_password"
     MYSQL_DB = "attendance_db"
     ```

5. **Initialize Database**:
   Run the migration script to create tables and update schema:
   ```bash
   python setup_db_expansion.py
   ```

6. **Create Admin Account**:
   ```bash
   python create_admin.py
   ```

## Running the Application
```bash
python app.py
```
The application will be available at `http://127.0.0.1:5000`.

## Notes
- Ensure your webcam is accessible for facial recognition.
- Face models are stored in the `models/` directory.
- Profile pictures are stored in `static/uploads/profiles/`.
