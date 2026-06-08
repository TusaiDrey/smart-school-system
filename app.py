from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session
import sqlite3
import os
import random
import string
from werkzeug.utils import secure_filename
from config import Config
from flask import session
from functools import wraps
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from io import BytesIO
from flask import session, redirect, url_for, flash
import qrcode
from io import BytesIO
import base64
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
from flask import render_template, request, send_file
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from io import BytesIO




def get_grade(score):
    try:
        score = float(score)
    except:
        return "N/A"

    if score >= 75:
        return "Distinction"
    elif score >= 65:
        return "Merit"
    elif score >= 50:
        return "Credit"
    elif score >= 40:
        return "Pass"
    else:
        return "Fail"




def check_subscription_status(school):

    if not school:
        return "invalid"

    if school['approval_status'] == 'rejected':
        return "rejected"

    if school['status'] == 'paused':
        return "paused"

    if school['end_date']:

        if datetime.now() > datetime.fromisoformat(str(school['end_date'])):
            return "expired"

    if school['approval_status'] == 'approved':
        return "active"

    return "pending"

def generate_receipt_qr(payment_id, school_code, status, expiry_date):

    data = f"""
Payment ID: {payment_id}
School Code: {school_code}
Status: {status}
Expiry: {expiry_date}
""".strip()

    qr = qrcode.make(data)

    buffer = BytesIO()
    qr.save(buffer, format="PNG")

    qr_base64 = base64.b64encode(buffer.getvalue()).decode()

    return qr_base64




def login_required(role=None):
    def wrapper(fn):
        @wraps(fn)
        def decorated_view(*args, **kwargs):

            school_code = session.get('school_code')
            user_role = session.get('role')

            if not school_code:
                flash("Session expired. Please login again.")
                return redirect(url_for('home'))

            if role and user_role != role:
                flash("Access denied.")
                return redirect(url_for('home'))

            return fn(*args, **kwargs)

        return decorated_view

    return wrapper

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = "smart_school_secret_key"


# ---------------- DATABASE CONNECTION ---------------- #

def get_db_connection():

    print("DATABASE =", app.config['DATABASE'])
    print("EXISTS =", os.path.exists(app.config['DATABASE']))

    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn

# ---------------- INITIALIZE DATABASE ---------------- #

def init_db():

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_name TEXT,
            school_code TEXT UNIQUE,
            logo TEXT,
            background_image TEXT
        )
    ''')

    # ---------------- SAFE COLUMN UPGRADES (ADDED ONLY) ---------------- #
    try:
        cursor.execute("ALTER TABLE schools ADD COLUMN status TEXT DEFAULT 'active'")
    except:
        pass

    try:
        cursor.execute("ALTER TABLE schools ADD COLUMN payment_method TEXT")
    except:
        pass

    try:
        cursor.execute("ALTER TABLE schools ADD COLUMN payment_reference TEXT")
    except:
        pass

    try:
        cursor.execute("ALTER TABLE schools ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
    except:
        pass
    
    try:
        cursor.execute("ALTER TABLE schools ADD COLUMN approval_status TEXT DEFAULT 'pending'")
    except:
        pass
    
    try:
        cursor.execute(
        "ALTER TABLE schools ADD COLUMN approval_status TEXT DEFAULT 'pending'")
    
    except:
        pass
    
    try:
        cursor.execute(
        "ALTER TABLE schools ADD COLUMN payment_status TEXT DEFAULT 'unpaid'")
    
    except:
        pass

    try:
        cursor.execute(
        "ALTER TABLE schools ADD COLUMN end_date TEXT")
    except:
        pass

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_code TEXT,
            fullname TEXT,
            username TEXT,
            password TEXT,
            role TEXT
        )
    ''')

#--------EVENT NOTIFY--------# 
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_code TEXT,
    title TEXT,
    event_type TEXT,
    message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')


#------------------STUDENT---------------#

    cursor.execute('''
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_code TEXT,
    full_name TEXT,
    student_class TEXT,
    grade TEXT,
    age INTEGER,
    username TEXT,
    password TEXT,
    role TEXT DEFAULT 'student'
)
''')

# ---------------- PAYMENT SETTINGS TABLE ---------------- #

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS payment_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        airtel_number TEXT,
        mtn_number TEXT,
        bank_name TEXT,
        bank_account TEXT,
        three_month_price TEXT,
        full_year_price TEXT
    )
''')

    # ---------------- PAYMENT HISTORY TABLE ---------------- #
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        school_code TEXT,
        method TEXT,
        phone TEXT,
        bank_name TEXT,
        bank_account TEXT,
        plan TEXT,
        amount REAL,
        status TEXT,
        start_date TEXT,
        end_date TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# ---------------- CLASSES TABLE (FIX APPLIED HERE) ---------------- #

    # 🔥 FIX: reset old schema so teacher_id exists

    cursor.execute('''
CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_code TEXT,
    class_name TEXT,
    teacher_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')

# ---------------- CLASS STUDENTS TABLE ---------------- #

    cursor.execute('''
CREATE TABLE IF NOT EXISTS class_students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_code TEXT,
    class_name TEXT,
    student_id INTEGER,
    subject TEXT,
    teacher_username TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')
    
    # ---------------- AGENTS TABLE ---------------- #

    cursor.execute('''
CREATE TABLE IF NOT EXISTS agents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    full_name TEXT,
    school_code TEXT,
    status TEXT DEFAULT 'active',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')

    # ---------------- RESULTS TABLE ---------------- #

    cursor.execute('''
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_code TEXT,
    class_name TEXT,
    student_id INTEGER,
    subject TEXT,
    score REAL,
    test_name TEXT,
    month TEXT,
    year TEXT,
    teacher_id INTEGER,
    uploaded INTEGER DEFAULT 0,
    approved INTEGER DEFAULT 0,
approved_at TIMESTAMP,
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')
    
    
    conn.commit()
    conn.close()

# ---------------- SCHOOL CODE GENERATOR ---------------- #

def generate_school_code(school_name):

    words = school_name.split()

    prefix = ""

    for word in words[:3]:
        prefix += word[0].upper()

    digits = ''.join(
        random.choices(string.digits, k=4)
    )

    return f"{prefix}-{digits}"



#----------------CHECK EXPIRED SCHOOLS ------------#
def check_expired_schools():

    conn = get_db_connection()

    schools = conn.execute(
        "SELECT id, end_date, approval_status FROM schools"
    ).fetchall()

    for school in schools:

        if school["end_date"]:

            try:
                end_date = datetime.fromisoformat(str(school["end_date"]))

                # IF EXPIRED
                if datetime.now() > end_date:

                    conn.execute(
                        """
                        UPDATE schools
                        SET approval_status='paused'
                        WHERE id=?
                        """,
                        (school["id"],)
                    )

            except Exception as e:
                print("Expiry check error:", e)

    conn.commit()
    conn.close()



 # -------------APPROVAL ROUTE ------------# 

@app.route('/approve-result/<int:result_id>')
@login_required(role='admin')
def approve_result(result_id):

    conn = get_db_connection()

    school_code = session.get('school_code')

    conn.execute(
        '''
        UPDATE results
        SET approved=1,
            approved_at=CURRENT_TIMESTAMP
        WHERE id=? AND school_code=?
        ''',
        (result_id, school_code)
    )

    conn.commit()
    conn.close()

    flash("Result approved successfully!")

    return redirect(request.referrer)



# ----------- ADMIN APPROVED RESULTS ------------# 

@app.route('/approve-results')
@login_required(role='admin')
def approve_results():

    conn = get_db_connection()

    school_code = session.get('school_code')

    results = conn.execute(
        '''
        SELECT
            r.*,
            s.full_name
        FROM results r
        JOIN students s
        ON r.student_id = s.id
        WHERE r.school_code=?
        ORDER BY r.created_at DESC
        ''',
        (school_code,)
    ).fetchall()

    conn.close()

    return render_template(
        'approve_results.html',
        results=results
    )


# ---------------- HOME PAGE ---------------- #

@app.route('/')
def home():

    conn = get_db_connection()

    school = conn.execute(
        'SELECT * FROM schools WHERE school_code = ?',
        ('BFA2024',)
    ).fetchone()

    conn.close()

    if not school:
        school = {
            'school_name': 'Bright Future Academy',
            'school_code': 'BFA2024',
            'logo': 'default-db.png',
            'background_image': 'default-db.png',
            'status': 'active',
            'payment_method': 'N/A',
            'created_at': 'N/A'
        }

    return render_template(
        'login.html',
        school=school
    )

#-----dashboard route -----# 

@app.route('/home-redirect')
def home_redirect():

    role = session.get('role')
    school_code = session.get('school_code')

    # If not logged in
    if not role or not school_code:
        flash("Please login first.")
        return redirect(url_for('home'))

    if role == 'student':
        return redirect(url_for('student_dashboard'))

    elif role == 'teacher':
        return redirect(url_for('teacher_dashboard'))

    elif role == 'admin':
        return redirect(url_for('admin_dashboard'))

    elif role == 'dev':
        return redirect(url_for('dev_dashboard'))

    # fallback safety
    return redirect(url_for('home'))

# ---------------- LOGIN ---------------- #

from datetime import datetime

@app.route('/login', methods=['POST'])
def login():

    school_code = request.form.get('school_code')
    username = request.form.get('username')
    password = request.form.get('password')
    role = request.form.get('role')

    conn = get_db_connection()

    # CHECK SCHOOL FIRST
    school = conn.execute(
        """
        SELECT * FROM schools
        WHERE school_code=?
        """,
        (school_code,)
    ).fetchone()

    if not school:

        conn.close()
        flash("School code not found!")
        return redirect(url_for('home'))

    # ---------------- SUBSCRIPTION CHECK ---------------- #

    # DEFAULT STATUS
    status = school['approval_status']

    # CHECK EXPIRY
    try:
        if school['end_date']:

            end_date = datetime.fromisoformat(str(school['end_date']))

            if datetime.now() > end_date:

                status = "expired"

                # AUTO RESET TO PENDING (forces re-approval after expiry)
                conn.execute(
                    """
                    UPDATE schools
                    SET approval_status='pending'
                    WHERE school_code=?
                    """,
                    (school_code,)
                )
                conn.commit()

    except:
        pass

    # BLOCK LOGIC
    if status != 'approved':

        conn.close()

        if status == 'pending':
            flash("School subscription awaiting approval!")

        elif status == 'paused':
            flash("School subscription paused!")

        elif status == 'rejected':
            flash("School access rejected!")

        elif status == 'expired':
            flash("Subscription expired. Please make a new payment.")

        else:
            flash("School access denied!")

        return redirect(url_for('home'))

    # ---------------- USER LOGIN ---------------- #

    user = conn.execute(
        '''
        SELECT * FROM users
        WHERE school_code=?
        AND username=?
        AND password=?
        AND role=?
        ''',
        (school_code, username, password, role)
    ).fetchone()


    # ===== FIX START =====

    if not user:

        conn.close()

        flash("Incorrect username, password, role or school code.")

        return redirect(url_for('home'))


    # ===== FIX END =====

    session['school_code'] = user['school_code']
    session['role'] = user['role']

    # DEFAULT USER ID (for admin/teacher features)
    session['user_id'] = user['id']

    # 🔥 IMPORTANT FIX: link student account to STUDENTS table
    if role == 'student':

        student = conn.execute(
            '''
            SELECT * FROM students
            WHERE username=? AND school_code=?
            ''',
            (username, school_code)
        ).fetchone()

        if student:
            session['student_id'] = student['id']

    conn.close()

    # REDIRECTS
    if role == 'student':
        return redirect(url_for('student_dashboard'))

    elif role == 'teacher':
        return redirect(url_for('teacher_dashboard'))

    elif role == 'admin':
        return redirect(url_for('admin_dashboard'))

    return redirect(url_for('home'))

# ---------------- LOGOUT ---------------- #

@app.route('/logout')
def logout():

    session.clear()

    flash("Logged out successfully.")

    return redirect(url_for('home'))

# ---------------- FORGOT PASSWORD ---------------- #

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():

    if request.method == 'POST':

        school_code = request.form.get('school_code')
        username = request.form.get('username')
        new_password = request.form.get('new_password')

        conn = get_db_connection()

        user = conn.execute(
            '''
            SELECT * FROM users
            WHERE school_code=? AND username=?
            ''',
            (school_code, username)
        ).fetchone()

        if user:

            conn.execute(
                '''
                UPDATE users
                SET password=?
                WHERE school_code=? AND username=?
                ''',
                (new_password, school_code, username)
            )

            conn.commit()
            conn.close()

            flash("Password updated successfully!")

            return redirect(url_for('home'))

        conn.close()

        flash("User not found!")

        return redirect(url_for('forgot_password'))

    return render_template('forgot_password.html')


#------------------MANAGE CLASS ROUTE ---------------------#

@app.route('/manage-class', methods=['GET', 'POST'])
@login_required(role='teacher')
def manage_class():

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    # ---------------- CREATE CLASS ---------------- #
    if request.method == 'POST':

        class_name = request.form.get('class_name')

        conn.execute('''
            INSERT INTO classes (school_code, class_name, teacher_id)
            VALUES (?, ?, ?)
        ''', (school_code, class_name, teacher_id))

        conn.commit()
        flash("Class created successfully!")

    # ---------------- LOAD ONLY THIS TEACHER CLASSES ---------------- #
    classes = conn.execute('''
        SELECT * FROM classes
        WHERE school_code=? AND teacher_id=?
    ''', (school_code, teacher_id)).fetchall()

    conn.close()

    return render_template('manage_class.html', classes=classes)



#-----------------EDIT CLASS -------------------# 

@app.route('/edit-class/<int:class_id>', methods=['GET', 'POST'])
@login_required(role='teacher')
def edit_class(class_id):

    conn = get_db_connection()
    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    class_data = conn.execute('''
        SELECT * FROM classes
        WHERE id=? AND school_code=? AND teacher_id=?
    ''', (class_id, school_code, teacher_id)).fetchone()

    if not class_data:
        flash("Class not found!")
        return redirect(url_for('manage_class'))

    if request.method == 'POST':

        new_name = request.form.get('class_name')

        conn.execute('''
            UPDATE classes
            SET class_name=?
            WHERE id=? AND teacher_id=?
        ''', (new_name, class_id, teacher_id))

        conn.commit()
        conn.close()

        flash("Class updated successfully!")
        return redirect(url_for('manage_class'))

    conn.close()

    return render_template('edit_class.html', class_data=class_data)


#--------------DELETE VIEW  CLASS ----------------# 
@app.route('/view-class/<int:class_id>')
@login_required(role='teacher')
def view_class(class_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    # get class
    class_data = conn.execute('''
        SELECT * FROM classes
        WHERE id=? AND school_code=? AND teacher_id=?
    ''', (class_id, school_code, teacher_id)).fetchone()

    if not class_data:
        conn.close()
        flash("Class not found!")
        return redirect(url_for('manage_class'))

    # get students in this class
   # get students in this class
    students = conn.execute('''
            SELECT
        class_students.*,
        students.full_name,
        students.student_class,
        students.grade
    FROM class_students

    LEFT JOIN students
    ON class_students.student_id = students.id

    WHERE class_students.class_name=?
    AND class_students.school_code=?
    AND class_students.teacher_username=?
''', (
    class_data['class_name'],
    school_code,
    teacher_id
)).fetchall()

    conn.close()

    return render_template(
        'view_class.html',
        class_data=class_data,
        students=students
    )

#---------------ADD STUDENT TO CLASS --------------# 
@app.route('/add-student-to-class/<int:class_id>', methods=['POST'])
@login_required(role='teacher')
def add_student_to_class(class_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    student_id = request.form.get('student_id')
    subject = request.form.get('subject')

    # get class
    class_data = conn.execute('''
        SELECT * FROM classes
        WHERE id=? AND school_code=? AND teacher_id=?
    ''', (class_id, school_code, teacher_id)).fetchone()

    if not class_data:
        flash("Class not found!")
        return redirect(url_for('manage_class'))

    conn.execute('''
        INSERT INTO class_students
        (school_code, class_name, student_id, subject, teacher_username)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        school_code,
        class_data['class_name'],
        student_id,
        subject,
        teacher_id
    ))

    conn.commit()
    conn.close()

    flash("Student added to class!")

    return redirect(url_for('view_class', class_id=class_id))


#---------------DELETE STUDENT FROM CLASS -------#

@app.route('/remove-student-from-class/<int:id>')
@login_required(role='teacher')
def remove_student_from_class(id):

    conn = get_db_connection()

    conn.execute('''
        DELETE FROM class_students
        WHERE id=?
    ''', (id,))

    conn.commit()
    conn.close()

    flash("Student removed from class!")

    return redirect(request.referrer)


#--------------------SEARCH STUDENT IN CLASS---------- # 


@app.route('/search-students')
@login_required(role='teacher')
def search_students():

    conn = get_db_connection()
    school_code = session.get('school_code')

    query = request.args.get('q', '')

    students = conn.execute('''
        SELECT * FROM students
        WHERE school_code=?
        AND full_name LIKE ?
        LIMIT 10
    ''', (school_code, f'%{query}%')).fetchall()

    conn.close()

    return {
         "students": [
        {
            "id": s["id"],
            "name": s["full_name"],
            "grade": s["grade"],
            "class": s["student_class"]
        }
        for s in students
    ]
}

# ---------------- EVENTS ---------------- #

@app.route('/events', methods=['GET', 'POST'])
@login_required()
def view_events():

    conn = get_db_connection()
    school_code = session.get('school_code')

    # ---------------- POST EVENT (ADMIN) ---------------- #
    if request.method == 'POST':

        title = request.form.get('title')
        event_type = request.form.get('event_type')
        message = request.form.get('message')

        conn.execute(
            """
            INSERT INTO events (school_code, title, event_type, message)
            VALUES (?, ?, ?, ?)
            """,
            (school_code, title, event_type, message)
        )

        conn.commit()
        flash("Event posted successfully!")

    # ---------------- GET EVENTS ---------------- #
    events = conn.execute(
        """
        SELECT * FROM events
        WHERE school_code=?
        ORDER BY id DESC
        """,
        (school_code,)
    ).fetchall()

    conn.close()

    return render_template('events.html', events=events)


# ---------------- DELETE EVENT ---------------- #

@app.route('/delete-event/<int:event_id>')
@login_required(role='admin')
def delete_event(event_id):

    conn = get_db_connection()

    school_code = session.get('school_code')

    # DELETE ONLY EVENTS BELONGING TO THIS SCHOOL
    conn.execute(
        """
        DELETE FROM events
        WHERE id=? AND school_code=?
        """,
        (event_id, school_code)
    )

    conn.commit()

    conn.close()

    flash("Event deleted successfully!")

    return redirect(url_for('view_events'))


# ---------------- ADD STUDENT ---------------- #

@app.route('/add-student', methods=['GET', 'POST'])
@login_required(role='teacher')
def add_student():

    conn = get_db_connection()

    school_code = session.get('school_code')

    if request.method == 'POST':

        full_name = request.form.get('full_name')
        student_class = request.form.get('student_class')
        grade = request.form.get('grade')
        age = request.form.get('age')

        # FLEXIBLE CLASS/GRADE STORAGE
        student_class = student_class.strip().lower()
        grade = grade.strip().lower()

        # AUTO USERNAME + PASSWORD
        username = full_name.strip().replace(" ", "").lower()

        password = "1234"

        conn.execute(
            """
            INSERT INTO students (
                school_code,
                full_name,
                student_class,
                grade,
                age,
                username,
                password
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                school_code,
                full_name,
                student_class,
                grade,
                age,
                username,
                password
            )
        )

        # ALSO ADD TO USERS TABLE FOR LOGIN
        conn.execute(
            """
            INSERT INTO users (
                school_code,
                username,
                password,
                role
            )
            VALUES (?, ?, ?, 'student')
            """,
            (
                school_code,
                username,
                password
            )
        )

        conn.commit()

        flash("Student added successfully!")

        return redirect(url_for('add_student'))

    conn.close()

    return render_template(
        'add_student.html',
        school_code=school_code
    )



# ---------------- VIEW STUDENTS ---------------- #

@app.route('/view-students')
@login_required(role='teacher')
def view_students():

    conn = get_db_connection()

    school_code = session.get('school_code')

    search = request.args.get('search', '').strip()

    if search:

        students = conn.execute(
            """
            SELECT *
            FROM students
            WHERE school_code=?
            AND (
                LOWER(full_name) LIKE ?
                OR LOWER(student_class) LIKE ?
                OR LOWER(grade) LIKE ?
            )
            ORDER BY grade, student_class
            """,
            (
                school_code,
                f"%{search.lower()}%",
                f"%{search.lower()}%",
                f"%{search.lower()}%"
            )
        ).fetchall()

    else:

        students = conn.execute(
            """
            SELECT *
            FROM students
            WHERE school_code=?
            ORDER BY grade, student_class
            """,
            (school_code,)
        ).fetchall()

    conn.close()

    return render_template(
        'view_students.html',
        students=students,
        search=search
    )


# ---------------- SEARCH STUDENTS IN A CLASS (FOR RESULTS) ---------------- #

@app.route('/search-class-students/<int:class_id>')
@login_required(role='teacher')
def search_class_students(class_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    query = request.args.get('q', '')

    students = conn.execute('''
        SELECT 
            cs.student_id,
            s.full_name,
            s.student_class,
            s.grade,
            cs.subject
        FROM class_students cs
        JOIN students s ON cs.student_id = s.id
        WHERE cs.school_code = ?
        AND cs.class_name = (
            SELECT class_name FROM classes
            WHERE id = ? AND school_code = ? AND teacher_id = ?
        )
        AND s.full_name LIKE ?
        GROUP BY cs.student_id, cs.subject
        LIMIT 10
    ''', (
        school_code,
        class_id,
        school_code,
        teacher_id,
        f'%{query}%'
    )).fetchall()

    conn.close()

    return {
        "students": [
            {
                "id": s["student_id"],
                "name": s["full_name"],
                "class": s["student_class"],
                "grade": s["grade"],
                "subject": s["subject"]
            }
            for s in students
        ]
    }


# -----------------SAVE RESULTS AND RECORD ----------------# 

@app.route('/results/<int:class_id>', methods=['GET', 'POST'])
@login_required(role='teacher')
def results(class_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    student_search = request.args.get('student', '').strip()

    # GET CLASS
    class_data = conn.execute('''
        SELECT * FROM classes
        WHERE id=? AND school_code=? AND teacher_id=?
    ''', (class_id, school_code, teacher_id)).fetchone()

    if not class_data:
        conn.close()
        flash("Class not found")
        return redirect(url_for('manage_class'))

    # ---------------- SAVE RESULT ---------------- #
    if request.method == 'POST':

        student_id = request.form['student_id']
        test_name = request.form['test_name']
        score = request.form['score']
        month = request.form['month']
        year = request.form['year']
        subject = request.form.get('subject')  # ✅ FIX: take from form

        # convert types safely
        student_id = int(student_id) if student_id else 0
        score = float(score) if score else 0

        # fallback safety
        if not subject or subject.strip() == "":
            subject = "Unknown"

        # OPTIONAL CHECK (do NOT overwrite subject)
        check = conn.execute('''
            SELECT subject
            FROM class_students
            WHERE student_id=? AND class_name=? AND school_code=?
            AND subject=?
            LIMIT 1
        ''', (
            student_id,
            class_data['class_name'],
            school_code,
            subject
        )).fetchone()

        if not check:
            flash("Warning: Subject mismatch detected, saving anyway.")

        # insert result safely
        conn.execute('''
    INSERT INTO results (
        school_code,
        class_name,
        student_id,
        subject,
        score,
        test_name,
        month,
        year,
        teacher_id,
        uploaded,
        approved,
        approved_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, CURRENT_TIMESTAMP)
''', (
    school_code,
    class_data['class_name'],
    student_id,
    subject,
    score,
    test_name,
    month,
    year,
    teacher_id
))

        conn.commit()
        flash("Result saved successfully!")

    # ---------------- LOAD STUDENTS ---------------- #
    students = conn.execute('''
        SELECT 
            cs.student_id,
            s.full_name,
            s.student_class,
            s.grade,
            cs.subject
        FROM class_students cs
        JOIN students s ON cs.student_id = s.id
        WHERE cs.school_code=? AND cs.class_name=?
    ''', (school_code, class_data['class_name'])).fetchall()

    # ---------------- LOAD RESULTS ---------------- #
    if student_search:
        results_data = conn.execute('''
            SELECT 
                r.*,
                s.full_name,
                s.student_class
            FROM results r
            JOIN students s ON r.student_id = s.id
            WHERE r.school_code=?
            AND r.class_name=?
            AND r.teacher_id=?
            AND LOWER(s.full_name) LIKE ?
            ORDER BY r.created_at DESC
        ''', (
            school_code,
            class_data['class_name'],
            teacher_id,
            f"%{student_search.lower()}%"
        )).fetchall()

    else:
        results_data = conn.execute('''
            SELECT 
                r.*,
                s.full_name,
                s.student_class
            FROM results r
            JOIN students s ON r.student_id = s.id
            WHERE r.school_code=?
            AND r.class_name=?
            AND r.teacher_id=?
            ORDER BY r.id DESC
        ''', (
            school_code,
            class_data['class_name'],
            teacher_id
        )).fetchall()

    conn.close()

    return render_template(
        "results.html",
        class_data=class_data,
        students=students,
        results=results_data
    )


    # ---------------- LOAD CLASS STUDENTS ---------------- #
    students = conn.execute('''
        SELECT 
            cs.student_id,
            s.full_name,
            s.student_class,
            s.grade,
            cs.subject
        FROM class_students cs
        JOIN students s ON cs.student_id = s.id
        WHERE cs.school_code=? AND cs.class_name=?
    ''', (school_code, class_data['class_name'])).fetchall()

   # ---------------- LOAD RESULTS (WITH SEARCH FILTER) ---------------- #

    if student_search:
        results_data = conn.execute('''
        SELECT 
            r.*,
            s.full_name,
            s.student_class
        FROM results r
        JOIN students s ON r.student_id = s.id
        WHERE r.school_code=?
        AND r.class_name=?
        AND r.teacher_id=?
        AND LOWER(s.full_name) LIKE ?
        ORDER BY r.created_at DESC
    ''', (
        school_code,
        class_data['class_name'],
        teacher_id,
        f"%{student_search.lower()}%"
    )).fetchall()

    else:
        results_data = conn.execute('''
        SELECT 
            r.*,
            s.full_name,
            s.student_class
        FROM results r
        JOIN students s ON r.student_id = s.id
        WHERE r.school_code=?
        AND r.class_name=?
        AND r.teacher_id=?
        ORDER BY r.id DESC
    ''', (
        school_code,
        class_data['class_name'],
        teacher_id
    )).fetchall()

    conn.close()

    return render_template(
        "results.html",
        class_data=class_data,
        students=students,
        results=results_data
    )   


# ---------------- EDIT RESULT ---------------- #
@app.route('/edit-result/<int:result_id>', methods=['GET', 'POST'])
@login_required(role='teacher')
def edit_result(result_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')
    
    result = conn.execute('''
    SELECT r.*, c.id AS class_id
    FROM results r
    JOIN classes c ON r.class_name = c.class_name
    WHERE r.id=? AND r.school_code=? AND r.teacher_id=?
''', (result_id, school_code, teacher_id)).fetchone()

    if not result:
        flash("Result not found")
        return redirect(request.referrer or url_for('manage_class'))

    # UPDATE RESULT
    if request.method == 'POST':

        score = request.form['score']
        test_name = request.form['test_name']
        month = request.form['month']
        year = request.form['year']

        conn.execute('''
            UPDATE results
            SET score=?, test_name=?, month=?, year=?
            WHERE id=? AND teacher_id=? AND school_code=?
        ''', (score, test_name, month, year, result_id, teacher_id, school_code))

        conn.commit()
        conn.close()

        flash("Result updated successfully!")
        return redirect(url_for('results', class_id=result['class_id']))

    conn.close()

    return render_template('edit_result.html', result=result)


# ---------------- DELETE RESULT ---------------- #
@app.route('/delete-result/<int:result_id>')
@login_required(role='teacher')
def delete_result(result_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    teacher_id = session.get('user_id')

    # ensure teacher only deletes their own result
    conn.execute('''
        DELETE FROM results
        WHERE id=? AND school_code=? AND teacher_id=?
    ''', (result_id, school_code, teacher_id))

    conn.commit()
    conn.close()

    flash("Result deleted successfully!")
    return redirect(request.referrer or url_for('manage_class'))



# ---------------- DELETE STUDENT ---------------- #

@app.route('/delete-student/<int:student_id>')
@login_required(role='teacher')
def delete_student(student_id):

    conn = get_db_connection()

    student = conn.execute(
        """
        SELECT * FROM students
        WHERE id=?
        """,
        (student_id,)
    ).fetchone()

    if student:

        # remove login account
        conn.execute(
            """
            DELETE FROM users
            WHERE username=?
            AND role='student'
            """,
            (student['username'],)
        )

        # remove student record
        conn.execute(
            """
            DELETE FROM students
            WHERE id=?
            """,
            (student_id,)
        )

        conn.commit()

    conn.close()

    flash("Student deleted successfully!")

    return redirect(url_for('view_students'))


#------------GENERATE REPORT FORM----------# 

@app.route('/generate-report/<int:student_id>', methods=['GET', 'POST'])
@login_required(role='student')
def generate_report(student_id):

    conn = get_db_connection()
    school_code = session.get('school_code')

    # ---------------- SCHOOL FIX ADDED ---------------- #
    school = conn.execute("""
        SELECT * FROM schools
        WHERE school_code=?
    """, (school_code,)).fetchone()
    # -------------------------------------------------- #

    student = conn.execute("""
        SELECT * FROM students
        WHERE id=? AND school_code=?
    """, (student_id, school_code)).fetchone()

    # ================= GRADE FUNCTION ================= #
    def get_grade(score):
        try:
            score = float(score)
        except:
            return "N/A"

        if score >= 75:
            return "Distinction"
        elif score >= 65:
            return "Merit"
        elif score >= 50:
            return "Credit"
        elif score >= 40:
            return "Pass"
        else:
            return "Fail"
    # =================================================== #

    if request.method == 'POST':

        from_month = request.form.get('from_month')
        to_month = request.form.get('to_month')
        year = request.form.get('year')

        print("FROM MONTH:", from_month)
        print("TO MONTH:", to_month)
        print("YEAR:", year)

        # ---------------- MONTH FIX ---------------- #

        month_order = {
            "January": 1,
            "February": 2,
            "March": 3,
            "April": 4,
            "May": 5,
            "June": 6,
            "July": 7,
            "August": 8,
            "September": 9,
            "October": 10,
            "November": 11,
            "December": 12
        }

        # Get all approved results for the year first
        all_results = conn.execute("""
            SELECT *
            FROM results
            WHERE student_id=?
            AND school_code=?
            AND approved=1
            AND year=?
            ORDER BY subject
        """, (
            student_id,
            school_code,
            year
        )).fetchall()

        print("TOTAL RAW RESULTS:", len(all_results))

        # Convert selected months safely
        from_month_clean = str(from_month).strip().capitalize()
        to_month_clean = str(to_month).strip().capitalize()

        from_num = month_order.get(from_month_clean, 1)
        to_num = month_order.get(to_month_clean, 12)

        # Ensure correct order even if user selects wrong direction
        if from_num > to_num:
            from_num, to_num = to_num, from_num

        # Filter results by month range
        results = []

        for row in all_results:
            row_month = str(row["month"]).strip().capitalize()

            if row_month in month_order:
                month_num = month_order[row_month]

                if from_num <= month_num <= to_num:

                    row = dict(row)  # convert sqlite row to editable dict

                    # ---------------- ADD GRADE HERE ---------------- #
                    row["grade"] = get_grade(row["score"])
                    # ------------------------------------------------ #

                    results.append(row)

        print("FINAL FILTERED RESULTS:", len(results))

        # -------------------------------------------- #

        conn.close()

        return render_template(
            "report_preview.html",
            student=student,
            school=school,
            results=results,
            from_month=from_month,
            to_month=to_month,
            year=year
        )

    conn.close()

    return render_template("generate_report.html", student=student)




# ----------REPORT -------#
@app.route('/report-form')
@login_required(role='student')
def report_form():

    conn = get_db_connection()

    school_code = session.get('school_code')
    student_id = session.get('student_id')

    student = conn.execute("""
        SELECT * FROM students
        WHERE id=? AND school_code=?
    """, (student_id, school_code)).fetchone()

    conn.close()

    return render_template("report_form.html", student=student)



#----Download report pdf ------------# 
@app.route('/download-report/<int:student_id>', methods=['POST'])
def download_report(student_id):

    from io import BytesIO
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from flask import make_response
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors

    conn = get_db_connection()
    school_code = session.get('school_code')

    student = conn.execute("""
        SELECT * FROM students
        WHERE id=? AND school_code=?
    """, (student_id, school_code)).fetchone()

    school = conn.execute("""
        SELECT * FROM schools
        WHERE school_code=?
    """, (school_code,)).fetchone()

    from_month = request.form.get('from_month')
    to_month = request.form.get('to_month')
    year = request.form.get('year')

    month_order = {
        "January": 1, "February": 2, "March": 3, "April": 4,
        "May": 5, "June": 6, "July": 7, "August": 8,
        "September": 9, "October": 10, "November": 11, "December": 12
    }

    def get_grade(score):
        try:
            score = float(score)
        except:
            return "N/A"

        if score >= 75:
            return "Distinction"
        elif score >= 65:
            return "Merit"
        elif score >= 50:
            return "Credit"
        elif score >= 40:
            return "Pass"
        else:
            return "Fail"

    all_results = conn.execute("""
        SELECT *
        FROM results
        WHERE student_id=?
        AND school_code=?
        AND approved=1
        AND year=?
    """, (student_id, school_code, year)).fetchall()

    from_num = month_order.get(from_month, 1)
    to_num = month_order.get(to_month, 12)

    results = []

    for r in all_results:
        m = str(r["month"]).strip().capitalize()

        if m in month_order and from_num <= month_order[m] <= to_num:
            results.append(r)

    # ================= PDF ================= #

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    y = height - 60

    # -------- LOGO -------- #
    try:
        logo_path = "static/images/default-db.png"
        pdf.drawImage(logo_path, 40, y-40, width=70, height=70, mask='auto')
    except:
        pass

    # -------- HEADER -------- #
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(130, y, school["school_name"] if school else "SCHOOL REPORT")

    y -= 20

    pdf.setFont("Helvetica", 10)
    pdf.drawString(130, y, f"Code: {school['school_code'] if school else 'N/A'}")

    y -= 30

    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "STUDENT ACADEMIC REPORT")

    y -= 25

    pdf.setFont("Helvetica", 10)
    pdf.drawString(40, y, f"Name: {student['full_name']}")
    y -= 15
    pdf.drawString(40, y, f"Class: {student['student_class']} | Grade: {student['grade']}")
    y -= 15
    pdf.drawString(40, y, f"Period: {from_month} - {to_month} {year}")

    y -= 30

    # ================= TABLE FIX (PROFESSIONAL LOOK) ================= #

    data = []

    # Header row
    data.append(["Subject", "Test", "Score (%)", "Grade", "Month"])

    # Data rows
    for r in results:
        data.append([
            str(r["subject"]),
            str(r["test_name"]),
            f"{r['score']}%",
            get_grade(r["score"]),
            str(r["month"])
        ])

    table = Table(data, colWidths=[100, 120, 80, 80, 80])

    style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2c3e50")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),

        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 11),

        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 1), (-1, -1), 9),

        ("BOTTOMPADDING", (0, 0), (-1, 0), 10),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
    ])

    table.setStyle(style)

    table.wrapOn(pdf, width, height)
    table.drawOn(pdf, 40, y - (20 * len(data)))

    # -------- FOOTER -------- #
    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawString(180, 30, "Generated by Smart School System")

    pdf.save()

    buffer.seek(0)

    response = make_response(buffer.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=report_{student_id}.pdf'

    return response

# ---------------- VIEW STUDENT ---------------- #

@app.route('/view-student/<int:student_id>')
@login_required(role='teacher')
def view_student(student_id):

    conn = get_db_connection()

    student = conn.execute(
        """
        SELECT *
        FROM students
        WHERE id=?
        """,
        (student_id,)
    ).fetchone()

    conn.close()

    return render_template(
        'view_student.html',
        student=student
    )


# ---------------- EDIT STUDENT ---------------- #

@app.route('/edit-student/<int:student_id>', methods=['GET', 'POST'])
@login_required(role='teacher')
def edit_student(student_id):

    conn = get_db_connection()

    student = conn.execute(
        """
        SELECT *
        FROM students
        WHERE id=?
        """,
        (student_id,)
    ).fetchone()

    if not student:

        conn.close()

        flash("Student not found!")

        return redirect(url_for('view_students'))

    if request.method == 'POST':

        full_name = request.form.get('full_name')
        student_class = request.form.get('student_class')
        grade = request.form.get('grade')
        age = request.form.get('age')

        conn.execute(
            """
            UPDATE students
            SET
                full_name=?,
                student_class=?,
                grade=?,
                age=?
            WHERE id=?
            """,
            (
                full_name,
                student_class,
                grade,
                age,
                student_id
            )
        )

        conn.commit()

        conn.close()

        flash("Student updated successfully!")

        return redirect(
            url_for(
                'view_student',
                student_id=student_id
            )
        )

    conn.close()

    return render_template(
        'edit_student.html',
        student=student
    )



#------------AGENT REGISTER ROUTE -------------# 

from werkzeug.security import generate_password_hash

@app.route("/register-agent", methods=["GET", "POST"])
def register_agent():

    if request.method == "POST":

        username = request.form.get("username")
        password = request.form.get("password")

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        conn.execute("""
            INSERT INTO agents (username, password, role, status)
            VALUES (?, ?, 'agent', 'active')
        """, (username, hashed_password))

        conn.commit()
        conn.close()

        flash("Agent registered successfully!")

        return redirect("/developer-dashboard")

    return render_template("register_agent.html")


#----------------- STUDENT RESULT ROUTE ------------# 
@app.route('/student-results')
@login_required(role='student')
def student_results():

    conn = get_db_connection()

    school_code = session.get('school_code')

    # 🔥 IMPORTANT FIX HERE
    student_id = session.get('student_id')

    results = []

    if student_id:

        results = conn.execute('''
            SELECT *
            FROM results
            WHERE school_code=?
            AND student_id=?
            ORDER BY created_at DESC
        ''', (school_code, student_id)).fetchall()

    conn.close()

    return render_template('student_results.html', results=results)


#----------LESSON PLAN GENERATOR ------------#
def split_text(text, length=95):
    return [text[i:i+length] for i in range(0, len(text), length)]

from flask import render_template, request, send_file
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from io import BytesIO

@app.route("/lesson-plan", methods=["GET", "POST"])
def lesson_plan():
    if request.method == "POST":

        teacher_name = request.form.get("teacher_name")
        class_name = request.form.get("class_name")
        grade = request.form.get("grade")
        subject = request.form.get("subject")
        month = request.form.get("month")

        weeks_count = int(request.form.get("weeks"))

        weeks = []
        for i in range(1, weeks_count + 1):
            weeks.append(request.form.get(f"week_{i}") or "")

        buffer = BytesIO()

        doc = SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            rightMargin=30,
            leftMargin=30,
            topMargin=30,
            bottomMargin=30
        )

        styles = getSampleStyleSheet()

        normal = ParagraphStyle(
            "normal",
            parent=styles["Normal"],
            fontSize=9,
            leading=12
        )

        title_style = ParagraphStyle(
            "title",
            parent=styles["Title"],
            alignment=1
        )

        story = []

        # ================= TITLE =================
        story.append(Paragraph("TEACHER'S LESSON PLAN", title_style))
        story.append(Spacer(1, 10))

        # ================= TEACHER INFO =================
        story.append(Paragraph(
            f"<b>Teacher Name:</b> {teacher_name} | "
            f"<b>Grade:</b> {grade} | "
            f"<b>Class:</b> {class_name} | "
            f"<b>Subject:</b> {subject} | "
            f"<b>Month:</b> {month}",
            normal
        ))

        story.append(Spacer(1, 12))

        # ================= TABLE DATA (WITH WRAPPING FIX) =================
        data = [[
            "Week",
            "Topic",
            "Teacher Activity",
            "Student Activity"
        ]]

        for i, topic in enumerate(weeks, start=1):

            data.append([
                Paragraph(f"Week {i}", normal),
                Paragraph(topic, normal),

                Paragraph(
                    "Teacher explains concepts clearly, demonstrates examples, guides learners step by step and checks understanding.",
                    normal
                ),

                Paragraph(
                    "Learners listen attentively, participate in discussions, practice tasks and respond to questions.",
                    normal
                )
            ])

        table = Table(data, colWidths=[70, 200, 250, 250])

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 10),

            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),

            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.whitesmoke, colors.lightgrey]),
        ]))

        story.append(table)
        story.append(Spacer(1, 15))

        # ================= DETAILS =================
        story.append(Paragraph("<b>Methodology:</b> Learner-centered teaching using discussion, demonstration, group work and questioning.", normal))
        story.append(Spacer(1, 8))

        story.append(Paragraph("<b>Expected Outcomes:</b> Learners understand and apply concepts in real-life contexts.", normal))
        story.append(Spacer(1, 8))

        story.append(Paragraph("<b>Homework:</b> Exercises based on weekly topics.", normal))
        story.append(Spacer(1, 8))

        story.append(Paragraph("<b>Test / Assessment:</b> Short quizzes and oral questioning.", normal))

        story.append(Spacer(1, 25))

        # ================= SIGNATURE (NO LINES, CLEAN TABLE ONLY) =================
        sig = Table([
            ["Teacher Signature", "Headmaster Signature"],
            ["____________________", "____________________"]
        ], colWidths=[300, 300])

        sig.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
        ]))

        story.append(sig)

        story.append(Spacer(1, 20))

        # ================= FOOTER =================
        story.append(Paragraph(
            "Generated by Smart School System",
            ParagraphStyle(
                "footer",
                parent=styles["Normal"],
                alignment=1,
                fontSize=9,
                textColor=colors.grey
            )
        ))

        doc.build(story)
        buffer.seek(0)

        return send_file(buffer, as_attachment=True,
                         download_name="lesson_plan.pdf")

    return render_template("lesson_plan.html")


# ---------------- USER DASHBOARDS ---------------- #

@app.route('/student-dashboard')
@login_required(role='student')
def student_dashboard():

    conn = get_db_connection()

    school_code = session.get('school_code')
    student_id = session.get('user_id')

    events = conn.execute("""
        SELECT * FROM events
        WHERE school_code=?
        ORDER BY id DESC
        LIMIT 10
    """, (school_code,)).fetchall()

    # ADD THIS 👇 academic progress
    results = conn.execute("""
        SELECT *
        FROM results
        WHERE school_code=?
        AND student_id=?
        ORDER BY created_at DESC
    """, (school_code, student_id)).fetchall()

    conn.close()

    return render_template(
        'student_dashboard.html',
        school_code=school_code,
        events=events,
        results=results
    )


@app.route('/teacher-dashboard')
@login_required(role='teacher')
def teacher_dashboard():

    conn = get_db_connection()

    school_code = session.get('school_code')

    # EVENTS (from admin)
    events = conn.execute(
        """
        SELECT * FROM events
        WHERE school_code=?
        ORDER BY id DESC
        LIMIT 5
        """,
        (school_code,)
    ).fetchall()

    conn.close()

    return render_template(
        'teacher_dashboard.html',
        school_code=school_code,
        events=events
    )

@app.route('/admin-dashboard')
@login_required(role='admin')
def admin_dashboard():

    conn = get_db_connection()

    school_code = session.get('school_code')

    # GET LATEST EVENTS
    events = conn.execute(
        """
        SELECT * FROM events
        WHERE school_code=?
        ORDER BY id DESC
        LIMIT 5
        """,
        (school_code,)
    ).fetchall()

    conn.close()

    return render_template(
        'admin_dashboard.html',
        school_code=school_code,
        events=events
    )
# ---------------- DEVELOPER LOGIN ---------------- #

@app.route('/dev-login', methods=['GET', 'POST'])
def dev_login():

    if request.method == 'POST':

        username = request.form.get('username')
        password = request.form.get('password')

        if username == "devadmin" and password == "2002secure":
            return redirect(url_for('dev_dashboard'))

        flash("Invalid developer credentials")

        return redirect(url_for('dev_login'))

    return render_template('dev_login.html')


# ---------------- DEVELOPER DASHBOARD ---------------- #

@app.route('/dev-dashboard')
def dev_dashboard():

    try:

        conn = get_db_connection()

        schools = conn.execute(
            'SELECT * FROM schools'
        ).fetchall()

        conn.close()

        return render_template(
            'dev_dashboard.html',
            schools=schools
        )

    except Exception as e:

        return f"""
        <h1>Developer Dashboard Error</h1>
        <p>{e}</p>
        """


# ---------------- REGISTER SCHOOL ---------------- #

@app.route('/register-school', methods=['GET', 'POST'])
def register_school():

    if request.method == 'POST':

        school_name = request.form.get('school_name')
        payment_method = request.form.get('payment_method')
        payment_reference = request.form.get('payment_reference')
        logo_file = request.files.get('logo')

        school_code = generate_school_code(school_name)

        conn = get_db_connection()

        while True:

            exists = conn.execute(
                '''
                SELECT * FROM schools
                WHERE school_code=?
                ''',
                (school_code,)
            ).fetchone()

            if not exists:
                break

            school_code = generate_school_code(school_name)

        logo_filename = "default-db.png"

        if logo_file and logo_file.filename != "":

            filename = secure_filename(logo_file.filename)

            logo_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)

            logo_file.save(logo_path)

            logo_filename = filename

        # ---------------- INSERT (ADDED NEW FIELDS ONLY) ---------------- #
        conn.execute(
            '''
             INSERT INTO schools
             (
    school_name,
    school_code,
    logo,
    background_image,
    status,
    payment_method,
    payment_reference,
    approval_status,
    payment_status
)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
           (
    school_name,
    school_code,
    logo_filename,
    logo_filename,
    'active',
    payment_method,
    payment_reference,
    'pending',
    'unpaid'
)
        )

        conn.commit()
        conn.close()

        flash(f"School Registered Successfully! Code: {school_code}")

        return redirect(url_for('dev_dashboard'))

    return render_template('register_school.html')


# ---------------- REGISTER ADMIN ---------------- #

@app.route('/register-admin', methods=['GET', 'POST'])
def register_admin():

    conn = get_db_connection()

    if request.method == 'POST':

        school_code = request.form.get('school_code')
        school_name = request.form.get('school_name')
        username = request.form.get('username')
        password = request.form.get('password')

        # CHECK IF SCHOOL EXISTS
        school = conn.execute(
            '''
            SELECT * FROM schools
            WHERE school_code=?
            ''',
            (school_code,)
        ).fetchone()

        if not school:

            conn.close()

            flash("Invalid School Code!")

            return redirect(url_for('register_admin'))

        # CHECK IF USERNAME EXISTS
        existing_user = conn.execute(
            '''
            SELECT * FROM users
            WHERE username=?
            ''',
            (username,)
        ).fetchone()

        if existing_user:

            conn.close()

            flash("Username already exists!")

            return redirect(url_for('register_admin'))

        # REGISTER ADMIN
        conn.execute(
            '''
            INSERT INTO users
            (
                school_code,
                fullname,
                username,
                password,
                role
            )
            VALUES (?, ?, ?, ?, ?)
            ''',
            (
                school_code,
                school_name,
                username,
                password,
                'admin'
            )
        )

        conn.commit()
        conn.close()

        flash("Admin registered successfully!")

        return redirect(url_for('dev_dashboard'))

    conn.close()

    return render_template('register_admin.html')


# ---------------- ADD TEACHER ---------------- #

@app.route('/add-teacher/<school_code>', methods=['GET', 'POST'])
def add_teacher(school_code):

    conn = get_db_connection()

    if request.method == 'POST':

        school_code = request.form.get('school_code')
        fullname = request.form.get('fullname')
        username = request.form.get('username')
        password = request.form.get('password')

        # CHECK IF USERNAME EXISTS
        existing = conn.execute(
            """
            SELECT * FROM users
            WHERE username=? AND school_code=?
            """,
            (username, school_code)
        ).fetchone()

        if existing:

            conn.close()

            flash("Teacher username already exists!")

            return redirect(
                url_for(
                    'add_teacher',
                    school_code=school_code
                )
            )

        # INSERT TEACHER
        conn.execute(
            """
            INSERT INTO users
            (
                school_code,
                fullname,
                username,
                password,
                role
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                school_code,
                fullname,
                username,
                password,
                'teacher'
            )
        )

        conn.commit()
        conn.close()

        flash("Teacher added successfully!")

        return redirect(
            url_for(
                'view_teachers',
                school_code=school_code
            )
        )

    conn.close()

    return render_template(
        'add_teacher.html',
        school_code=school_code
    )


#--------- view teachers ----------------# 

@app.route('/teachers/<school_code>')
def view_teachers(school_code):

    conn = get_db_connection()

    teachers = conn.execute(
        """
        SELECT * FROM users
        WHERE school_code=? AND role='teacher'
        """,
        (school_code,)
    ).fetchall()

    conn.close()

    return render_template('teachers.html', teachers=teachers, school_code=school_code)


#---------------Edit teacher--------------------#

@app.route('/edit-teacher/<int:teacher_id>', methods=['GET', 'POST'])
def edit_teacher(teacher_id):

    conn = get_db_connection()

    teacher = conn.execute(
        "SELECT * FROM users WHERE id=? AND role='teacher'",
        (teacher_id,)
    ).fetchone()

    if request.method == 'POST':

        fullname = request.form.get('fullname')
        username = request.form.get('username')

        conn.execute(
            """
            UPDATE users
            SET fullname=?, username=?
            WHERE id=? AND role='teacher'
            """,
            (fullname, username, teacher_id)
        )

        conn.commit()
        conn.close()
        
        flash("Teacher updated successfully!")
        return redirect(url_for(
    'view_teachers',
    school_code=teacher['school_code']
))

    conn.close()
    return render_template('edit_teacher.html', teacher=teacher)


#--------------Delete Teacher ---------------# 

@app.route('/delete-teacher/<int:teacher_id>')
def delete_teacher(teacher_id):

    conn = get_db_connection()

    conn.execute(
        "DELETE FROM users WHERE id=? AND role='teacher'",
        (teacher_id,)
    )

    conn.commit()
    conn.close()

    flash("Teacher deleted successfully!")
    return redirect(request.referrer)

#------ ADD EVENT ADMIN ROUTE------# 

@app.route('/add-event', methods=['GET', 'POST'])
@login_required(role='admin')
def add_event():

    conn = get_db_connection()
    school_code = session.get('school_code')

    if request.method == 'POST':

        title = request.form.get('title')
        event_type = request.form.get('event_type')
        message = request.form.get('message')

        conn.execute(
            """
            INSERT INTO events (school_code, title, event_type, message)
            VALUES (?, ?, ?, ?)
            """,
            (school_code, title, event_type, message)
        )

        conn.commit()
        conn.close()

        flash("Event posted successfully!")
        return redirect(url_for('admin_dashboard'))

    conn.close()

    return render_template('add_event.html')




# ---------------- ADMIN PAYMENT PAGE ---------------- #

@app.route('/admin-payments', methods=['GET', 'POST'])
def admin_payments():

    conn = get_db_connection()

    # load developer payment settings
    settings = conn.execute(
        "SELECT * FROM payment_settings LIMIT 1"
    ).fetchone()


    #linked school code
    school_code = session.get('school_code')

    #payment check 
    school_code = session.get('school_code')
    
    if not school_code:
        
        flash("Session expired. Please login again.")
        return redirect(url_for('home'))

    if request.method == 'POST':

        method = request.form.get('method')
        phone = request.form.get('phone')
        bank_name = request.form.get('bank_name')
        bank_account = request.form.get('bank_account')
        plan = request.form.get('plan')

        # pricing logic
        if plan == "3months":
            amount = settings['three_month_price']
            days = 90
        else:
            amount = settings['full_year_price']
            days = 365

        from datetime import datetime, timedelta

        start_date = datetime.now()
        end_date = start_date + timedelta(days=days)

        conn.execute(
            """
            INSERT INTO payments (
                school_code,
                method,
                phone,
                bank_name,
                bank_account,
                plan,
                amount,
                status,
                start_date,
                end_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                school_code,
                method,
                phone,
                bank_name,
                bank_account,
                plan,
                amount,
                start_date,
                end_date
            )
        )

        conn.commit()

        # Reset school approval status after new payment submission
        conn.execute(
            """
            UPDATE schools
            SET approval_status='pending'
            WHERE school_code=?
            """,
            (school_code,)
        )

        conn.commit()
        # ---------------- END FIX ---------------- #

        flash("Payment submitted successfully!")

        return redirect(url_for('payment_history', school_code=school_code))

    conn.close()

    return render_template(
        'admin_payments.html',
        settings=settings
    )
# ---------------- MANAGE PAYMENTS ---------------- #

@app.route('/manage-payments', methods=['GET', 'POST'])
def manage_payments():

    conn = get_db_connection()

    # SAVE SETTINGS
    if request.method == 'POST':

        airtel_number = request.form.get('airtel_number')
        mtn_number = request.form.get('mtn_number')
        bank_name = request.form.get('bank_name')
        bank_account = request.form.get('bank_account')
        three_month_price = request.form.get('three_month_price')
        full_year_price = request.form.get('full_year_price')

        # CHECK IF SETTINGS EXIST
        existing = conn.execute(
            "SELECT * FROM payment_settings LIMIT 1"
        ).fetchone()

        # UPDATE EXISTING SETTINGS
        if existing:

            conn.execute(
                """
                UPDATE payment_settings
                SET airtel_number=?,
                    mtn_number=?,
                    bank_name=?,
                    bank_account=?,
                    three_month_price=?,
                    full_year_price=?
                WHERE id=?
                """,
                (
                    airtel_number,
                    mtn_number,
                    bank_name,
                    bank_account,
                    three_month_price,
                    full_year_price,
                    existing['id']
                )
            )

        # INSERT NEW SETTINGS
        else:

            conn.execute(
                """
                INSERT INTO payment_settings
                (
                    airtel_number,
                    mtn_number,
                    bank_name,
                    bank_account,
                    three_month_price,
                    full_year_price
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    airtel_number,
                    mtn_number,
                    bank_name,
                    bank_account,
                    three_month_price,
                    full_year_price
                )
            )

        conn.commit()

        flash("Payment settings saved successfully!")
        return redirect(url_for('dev_dashboard'))

    # LOAD SETTINGS
    settings = conn.execute(
        "SELECT * FROM payment_settings LIMIT 1"
    ).fetchone()

    conn.close()

    return render_template(
        'manage_payments.html',
        settings=settings
    )


#payment history route 

@app.route('/payment-history')
@login_required()
def payment_history():

    conn = get_db_connection()

    school_code = session.get('school_code')

    payments = conn.execute(
        """
        SELECT * FROM payments
        WHERE school_code=?
        ORDER BY id DESC
        """,
        (school_code,)
    ).fetchall()

    conn.close()

    # attach QR to each payment
    enriched_payments = []

    for p in payments:

        qr = generate_receipt_qr(
            p['id'],
            p['school_code'],
            p['status'],
            p['end_date']
        )

        enriched_payments.append({
            **p,
            "qr": qr
        })

    return render_template(
        'payment_history.html',
        payments=enriched_payments
    )


# ---------------- DOWNLOAD RECEIPT ---------------- #

@app.route('/download-receipt/<int:payment_id>')
@login_required(role='admin')
def download_receipt(payment_id):

    conn = get_db_connection()

    school_code = session.get('school_code')
    admin_id = session.get('user_id')

    # GET PAYMENT
    payment = conn.execute(
        """
        SELECT * FROM payments
        WHERE id=? AND school_code=?
        """,
        (payment_id, school_code)
    ).fetchone()

    if not payment:

        conn.close()

        flash("Receipt not found")

        return redirect(url_for('payment_history'))

    # GET SCHOOL
    school = conn.execute(
        """
        SELECT * FROM schools
        WHERE school_code=?
        """,
        (school_code,)
    ).fetchone()

    # GET ADMIN
    admin = conn.execute(
        """
        SELECT * FROM users
        WHERE id=?
        """,
        (admin_id,)
    ).fetchone()

    conn.close()

    # PDF BUFFER
    buffer = BytesIO()

    pdf = canvas.Canvas(buffer, pagesize=letter)

    width, height = letter

    # ---------------- TITLE ---------------- #

    pdf.setFont("Helvetica-Bold", 22)
    pdf.drawString(180, 760, "PAYMENT RECEIPT")

    # ---------------- SCHOOL LOGO ---------------- #

    try:
        logo_path = os.path.join(
            app.config['UPLOAD_FOLDER'],
            school['logo']
        )

        if os.path.exists(logo_path):

            logo = ImageReader(logo_path)

            pdf.drawImage(
                logo,
                50,
                680,
                width=80,
                height=80,
                preserveAspectRatio=True
            )

    except:
        pass

    # ---------------- SCHOOL DETAILS ---------------- #

    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(160, 720, school['school_name'])

    pdf.setFont("Helvetica", 12)
    pdf.drawString(160, 695, f"School Code: {school_code}")

    # ---------------- PAYMENT DETAILS ---------------- #

    y = 620

    details = [

        ("Admin Username", admin['username']),
        ("Payment Method", payment['method']),
        ("Subscription Plan", payment['plan']),
        ("Amount Paid", f"K{payment['amount']}"),
        ("Payment Status", payment['status']),
        ("Start Date", str(payment['start_date'])),
        ("End Date", str(payment['end_date'])),
        ("Receipt Number", f"RCPT-{payment['id']}")

    ]

    for label, value in details:

        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(70, y, f"{label}:")

        pdf.setFont("Helvetica", 12)
        pdf.drawString(240, y, str(value))

        y -= 35

    # ---------------- QR CODE (ONLY IF APPROVED) ---------------- #

    if payment['status'] == 'approved':

        import qrcode
        from io import BytesIO as QRBytes
        import base64

        qr_text = f"""
Payment ID: {payment['id']}
School Code: {school_code}
Status: APPROVED
Expiry: {payment['end_date']}
""".strip()

        qr = qrcode.make(qr_text)

        qr_buffer = QRBytes()
        qr.save(qr_buffer, format="PNG")
        qr_buffer.seek(0)

        qr_img = ImageReader(qr_buffer)

        pdf.drawImage(
            qr_img,
            250,
            120,
            width=120,
            height=120
        )

        pdf.setFont("Helvetica", 10)
        pdf.drawString(230, 105, "Verified QR Receipt")

    # ---------------- FOOTER ---------------- #

    pdf.setFont("Helvetica-Oblique", 10)
    pdf.drawString(
        70,
        80,
        "Generated by Smart School Management System"
    )

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"receipt_{payment_id}.pdf",
        mimetype='application/pdf'
    )


# ---------------- RUNNING SCHOOLS (UPDATED ONLY) ---------------- #

@app.route('/delete-school/<int:school_id>')
def delete_school(school_id):

    conn = get_db_connection()
    conn.execute('DELETE FROM schools WHERE id=?', (school_id,))
    conn.commit()
    conn.close()

    flash("School deleted successfully!")
    return redirect(url_for('running_schools'))


# ---------------- PAUSE SCHOOL ---------------- #

@app.route('/pause-school/<int:school_id>')
def pause_school(school_id):

    conn = get_db_connection()

    conn.execute(
        """
        UPDATE schools
        SET
            approval_status='paused',
            status='paused'
        WHERE id=?
        """,
        (school_id,)
    )

    conn.commit()
    conn.close()

    flash("School paused successfully!")

    return redirect(url_for('running_schools'))


@app.route('/edit-school/<int:school_id>', methods=['GET', 'POST'])
def edit_school(school_id):

    conn = get_db_connection()

    school = conn.execute(
        'SELECT * FROM schools WHERE id=?',
        (school_id,)
    ).fetchone()

    if request.method == 'POST':

        school_name = request.form.get('school_name')
        payment_method = request.form.get('payment_method')
        logo_file = request.files.get('logo')

        # keep old logo if no new upload
        logo_filename = school['logo']

        if logo_file and logo_file.filename != "":
            filename = secure_filename(logo_file.filename)
            logo_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            logo_file.save(logo_path)
            logo_filename = filename

        conn.execute(
            """
            UPDATE schools
            SET school_name=?,
                payment_method=?,
                logo=?
            WHERE id=?
            """,
            (school_name, payment_method, logo_filename, school_id)
        )

        conn.commit()
        conn.close()

        flash("School updated successfully!")
        return redirect(url_for('running_schools'))

    conn.close()

    return render_template('edit_school.html', school=school)


# 🔥 ONLY THIS PART WAS UPDATED (SEARCH + FILTER ADDED)
@app.route('/running-schools')
def running_schools():

    search = request.args.get('search', '')
    status_filter = request.args.get('status', '')
    approval_filter = request.args.get('approval_status', '')

    conn = get_db_connection()

    query = "SELECT * FROM schools WHERE 1=1"
    params = []

    if search:
        query += " AND school_name LIKE ?"
        params.append(f"%{search}%")

    if status_filter:
        query += " AND status=?"
        params.append(status_filter)

    if approval_filter:
        query += " AND approval_status=?"
        params.append(approval_filter)

    schools = conn.execute(query, params).fetchall()
    conn.close()

    return render_template(
        'running_schools.html',
        schools=schools,
        search=search,
        status_filter=status_filter,
        approval_filter=approval_filter
    )


# ---------------- APPROVE SCHOOL ---------------- #

@app.route('/approve-school/<int:school_id>')
def approve_school(school_id):

    conn = get_db_connection()

    # GET SCHOOL
    school = conn.execute(
        """
        SELECT * FROM schools
        WHERE id=?
        """,
        (school_id,)
    ).fetchone()

    if school:

        school_code = school['school_code']

        # APPROVE SCHOOL
        conn.execute(
            """
            UPDATE schools
            SET
                approval_status='approved',
                payment_status='PAID',
                status='active'
            WHERE id=?
            """,
            (school_id,)
        )

        # APPROVE LATEST PAYMENT RECEIPT
        conn.execute(
            """
            UPDATE payments
            SET status='approved'
            WHERE id = (
                SELECT id FROM payments
                WHERE school_code=?
                ORDER BY id DESC
                LIMIT 1
            )
            """,
            (school_code,)
        )

        # ---------------- SAFE EXPIRY ADDITION ---------------- #
        try:
            from datetime import datetime, timedelta

            new_end = (datetime.now() + timedelta(days=90)).strftime("%Y-%m-%d %H:%M:%S")

            conn.execute(
                """
                UPDATE schools
                SET end_date=?
                WHERE id=?
                """,
                (new_end, school_id)
            )

        except Exception as e:
            print("Expiry update skipped:", e)

        # ---------------- END SAFE FIX ---------------- #

        conn.commit()

    conn.close()

    flash("School approved successfully!")

    return redirect(url_for('running_schools'))


# ---------------- REJECT SCHOOL ---------------- #

@app.route('/reject-school/<int:school_id>')
def reject_school(school_id):

    conn = get_db_connection()

    conn.execute(
        """
        UPDATE schools
        SET
            approval_status='rejected',
            payment_status='UNPAID',
            status='paused'
        WHERE id=?
        """,
        (school_id,)
    )

    conn.commit()
    conn.close()

    flash("School rejected successfully!")

    return redirect(url_for('running_schools'))


#------Stay logged out ----------# 
@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# ---------------- MAIN ---------------- #

if __name__ == '__main__':

    os.makedirs('database', exist_ok=True)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    init_db()

    # ---------------- AUTO EXPIRY SCHEDULER ---------------- #
    scheduler = BackgroundScheduler()
    scheduler.add_job(check_expired_schools, 'interval', minutes=10)
    scheduler.start()
    # ---------------- END SCHEDULER ---------------- #

    app.run(host="0.0.0.0", port=5000, debug=True)