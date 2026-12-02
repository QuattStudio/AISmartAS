from flask import Flask, render_template, request, redirect, url_for, send_from_directory
import mysql.connector
from datetime import datetime
import subprocess
import sys

app = Flask(__name__, template_folder='.')

# 1. MySQL Connection Setup (Apna password aur database name dalein)
def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="YOUR_MYSQL_PASSWORD",   # <-- Yahan apna MySQL password likhein
        database="classync_db"            # <-- Yahan apne database ka naam likhein
    )

# Images (logo.jpeg, brand.jpeg) load karne ke liye
@app.route('/<path:filename>')
def serve_static(filename):
    return send_from_directory('.', filename)

# 2. Home Page
@app.route('/')
def home():
    return render_template('homepage.html')

# 3. ATTENDANCE BUTTON -> OpenCV Camera (Known / Unknown Recognition) Chalayega
@app.route('/start-attendance')
def start_attendance():
    # Yahan 'attendance.py' ki jagah apne dost ki OpenCV attendance file ka exact naam likhein
    subprocess.Popen([sys.executable, "attendance.py"])
    return redirect(url_for('home'))

# 4. REGISTRATION FORM -> MySQL mein save karega + Face Capture chalayega
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'GET':
        return render_template('register.html')

    role = request.form.get('role')
    user_id = request.form.get('user_id')
    name = request.form.get('name')
    reg_time = request.form.get('reg_time')

    # Data ko MySQL mein save karein
    db = get_db()
    cursor = db.cursor()
    if role == 'student':
        cursor.execute(
            "INSERT INTO students (student_id, name, registered_at) VALUES (%s, %s, %s)",
            (user_id, name, reg_time)
        )
        db.commit()
        cursor.close()
        db.close()

        # Student ka face capture karke Unknown se Known banane wali script chalayein
        # Yahan 'register_face.py' ki jagah apne dost ki face capture file ka naam likhein
        subprocess.Popen([sys.executable, "register_face.py", user_id, name])
    else:
        cursor.execute(
            "INSERT INTO teachers (teacher_id, name, registered_at) VALUES (%s, %s, %s)",
            (user_id, name, reg_time)
        )
        db.commit()
        cursor.close()
        db.close()

    return redirect(url_for('home'))

# 5. Teacher Dashboard
@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

if __name__ == '__main__':
    print("Classync Server Running! Browser mein kholein: http://127.0.0.1:5000")
    app.run(debug=True)



# app. py
# •In app. py password=your MySQL password 
# • attendance.py ki jagah exact name dalna hai open se bhi recognition file ka
# •register_face.py ki jagah new face capture training file ka exact name dalna hai
# •CMD mein pip install flask mysql-connector-python
# python app.py
# •in browser    https://127.0.0.1:5000