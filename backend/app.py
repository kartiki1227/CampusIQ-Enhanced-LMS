import os
import csv
import io
from datetime import datetime, date
from functools import wraps
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory, g
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

BASE = Path(__file__).resolve().parent
UPLOADS = Path(os.getenv('UPLOAD_FOLDER', str(BASE / 'uploads'))).resolve()
UPLOADS.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv(
    'SECRET_KEY', 'dev-only-change-this-secret'
)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + str(BASE / 'campusiq.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 12 * 1024 * 1024

db = SQLAlchemy(app)

# Allow local development, the production Vercel domain, and preview deployments
# created for this CampusIQ Vercel project. Keep API routes under /api/* only.
CORS(
    app,
    resources={
        r'/api/*': {
            'origins': [
                'http://localhost:5173',
                'http://127.0.0.1:5173',
                'https://campus-iq-enhanced-lms.vercel.app',
                r'https://campus-iq-enhanced-[a-z0-9-]+-kk-b051\.vercel\.app',
                # Older preview domains retained for compatibility.
                'https://campus-iq-6pxdr27ip-kk-b051.vercel.app',
                'https://campus-iq-lms-git-main-kk-b051.vercel.app',
            ],
            'allow_headers': ['Content-Type', 'Authorization'],
            'methods': ['GET', 'POST', 'PATCH', 'PUT', 'DELETE', 'OPTIONS'],
        }
    },
    supports_credentials=True,
)
serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])

ALLOWED_UPLOADS = {
    'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx', 'ppt', 'pptx', 'txt'
}


# ============================================================
# DATABASE MODELS
# ============================================================

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    uid = db.Column(db.String(80), unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(40), nullable=False, default='student')
    department = db.Column(db.String(100), default='')
    year = db.Column(db.String(30), default='')
    timetable_file = db.Column(db.String(255), default='')
    active = db.Column(db.Boolean, default=True)
    approval_status = db.Column(db.String(20), nullable=False, default='approved')
    job_title = db.Column(db.String(100), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def public(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'uid': self.uid,
            'role': self.role,
            'department': self.department,
            'year': self.year,
            'timetable_file': self.timetable_file,
            'approval_status': self.approval_status,
            'job_title': self.job_title
        }


class Faculty(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    designation = db.Column(db.String(180), nullable=False)
    department = db.Column(db.String(120), default='')
    email = db.Column(db.String(180), default='')


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, default='')
    faculty_id = db.Column(db.Integer, db.ForeignKey('faculty.id'))
    faculty = db.relationship('Faculty')


class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'course_id'),
    )


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    class_date = db.Column(db.String(10), nullable=False)
    attended = db.Column(db.Boolean, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    course = db.relationship('Course')

    __table_args__ = (
        db.UniqueConstraint('user_id', 'course_id', 'class_date'),
    )


class Assignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default='')
    due_date = db.Column(db.String(30), default='')
    max_marks = db.Column(db.Integer, default=100)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    course = db.relationship('Course')
    attachment_filename = db.Column(db.String(255), default='')


class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(
        db.Integer, db.ForeignKey('assignment.id'), nullable=False
    )
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    text = db.Column(db.Text, default='')
    filename = db.Column(db.String(255), default='')
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    marks = db.Column(db.Integer)
    feedback = db.Column(db.Text, default='')
    assignment = db.relationship('Assignment')
    user = db.relationship('User')

    __table_args__ = (
        db.UniqueConstraint('assignment_id', 'user_id'),
    )


class Announcement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, nullable=False)
    audience = db.Column(db.String(30), default='all')
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    author = db.relationship('User')
    course = db.relationship('Course')
    attachment_filename = db.Column(db.String(255), default='')


class TimetableEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    weekday = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(10), default='09:00')
    end_time = db.Column(db.String(10), default='10:00')
    room = db.Column(db.String(60), default='TBA')
    course = db.relationship('Course')


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, default='')
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    action = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ============================================================
# AUTHENTICATION AND HELPERS
# ============================================================

ROLES = {
    'professor',
    'assistant_professor',
    'admin_coordinator',
    'announcer',
    'super_admin'
}


def token_for(user):
    return serializer.dumps({'id': user.id})


def current_user():
    header = request.headers.get('Authorization', '')

    if not header.startswith('Bearer '):
        return None

    try:
        data = serializer.loads(header[7:], max_age=60 * 60 * 12)
        return db.session.get(User, data['id'])
    except (BadSignature, SignatureExpired, KeyError):
        return None


def auth(required=True, roles=None):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()

            if not user or not user.active or user.approval_status != 'approved':
                if required:
                    return jsonify({'error': 'Please log in again.'}), 401
                g.user = None
            else:
                g.user = user

                if roles and user.role not in roles:
                    return jsonify({
                        'error': 'You do not have permission to do this.'
                    }), 403

            return fn(*args, **kwargs)

        return wrapper
    return deco


def allowed_file(filename):
    return (
        '.' in filename
        and filename.rsplit('.', 1)[1].lower() in ALLOWED_UPLOADS
    )


def save_upload(field='file', required=False):
    file = request.files.get(field)

    if not file or not file.filename:
        if required:
            raise ValueError('A timetable file is required.')
        return ''

    if not allowed_file(file.filename):
        raise ValueError(
            'Unsupported file type. Use PDF, image, document, presentation, or TXT.'
        )

    name = (
        f'{datetime.utcnow().strftime("%Y%m%d%H%M%S%f")}_'
        f'{secure_filename(file.filename)}'
    )

    file.save(UPLOADS / name)
    return name


def fail(message, code=400):
    return jsonify({'error': message}), code


def attendance_summary(user_id):
    rows = Attendance.query.filter_by(user_id=user_id).all()
    total = len(rows)
    attended = sum(1 for row in rows if row.attended)
    percentage = round(attended * 100 / total, 1) if total else 0

    return {
        'total': total,
        'attended': attended,
        'missed': total - attended,
        'percentage': percentage,
        'target': 75,
        'label': 'Personal records, not official attendance'
    }


def course_json(course):
    return {
        'id': course.id,
        'code': course.code,
        'name': course.name,
        'description': course.description,
        'faculty': course.faculty.name if course.faculty else 'Not assigned',
        'faculty_id': course.faculty_id
    }


# ============================================================
# HEALTH
# ============================================================

@app.get('/api/files/<path:filename>')
@auth()
def get_uploaded_file(filename):
    safe_name = secure_filename(filename)
    if not safe_name or safe_name != filename or not (UPLOADS / safe_name).is_file():
        return fail('File not found.', 404)
    return send_from_directory(UPLOADS, safe_name, as_attachment=True)


@app.get('/api/health')
def health():
    return jsonify({'status': 'ok', 'app': 'CampusIQ'})


# ============================================================
# AUTHENTICATION ROUTES
# ============================================================

@app.post('/api/auth/register')
def register():
    try:
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        uid = request.form.get('uid', '').strip()
        password = request.form.get('password', '')
        department = request.form.get('department', '').strip()
        year = request.form.get('year', '').strip()

        if not all([name, email, uid, password, department, year]):
            return fail('Please complete every required field.')

        if len(password) < 8:
            return fail('Password must be at least 8 characters.')

        existing = User.query.filter(
            (User.email == email) | (User.uid == uid)
        ).first()

        if existing:
            return fail('This email or UID is already registered.')

        timetable = save_upload('timetable', True)

        user = User(
            name=name,
            email=email,
            uid=uid,
            password_hash=generate_password_hash(password),
            role='student',
            approval_status='approved',
            department=department,
            year=year,
            timetable_file=timetable
        )

        db.session.add(user)
        db.session.flush()

        db.session.add(Notification(
            user_id=user.id,
            title='Welcome to CampusIQ',
            message=(
                'Your account is ready. Ask your coordinator to configure '
                'courses and timetable entries.'
            )
        ))

        db.session.commit()

        return jsonify({
            'message': 'Registration successful.',
            'token': token_for(user),
            'user': user.public()
        }), 201

    except ValueError as error:
        db.session.rollback()
        return fail(str(error))
    except Exception:
        db.session.rollback()
        app.logger.exception('Registration failed')
        return fail(
            'Registration failed. Please check your details and try again.',
            500
        )


@app.post('/api/auth/register-staff')
def register_staff():
    """Create a faculty access request; it cannot log in until approved."""
    data = request.get_json(silent=True) or {}
    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', ''))
    department = str(data.get('department', '')).strip()
    job_title = str(data.get('job_title', '')).strip()
    role = str(data.get('role', 'professor')).strip()
    allowed_staff_roles = {'professor', 'assistant_professor', 'admin_coordinator', 'announcer'}

    if not all([name, email, password, department, job_title]):
        return fail('Please complete every required faculty registration field.')
    if len(password) < 8:
        return fail('Password must be at least 8 characters.')
    if role not in allowed_staff_roles:
        return fail('Choose a valid faculty role.')
    if User.query.filter_by(email=email).first():
        return fail('An account with this email already exists.')

    user = User(
        name=name, email=email,
        password_hash=generate_password_hash(password),
        role=role, department=department, job_title=job_title,
        approval_status='pending', active=True
    )
    db.session.add(user)
    db.session.flush()
    for admin in User.query.filter_by(role='super_admin', active=True).all():
        db.session.add(Notification(
            user_id=admin.id,
            title='Faculty account approval required',
            message=f'{name} ({job_title}, {department}) requested a CampusIQ account. Review it in User Management.'
        ))
    db.session.add(AuditLog(actor_id=None, action=f'Faculty account request submitted for {email}'))
    db.session.commit()
    return jsonify({'message': 'Request submitted. You can sign in after Super Admin approves your account.'}), 201


@app.post('/api/auth/login')
def login():
    data = request.get_json(silent=True) or {}
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    requested = data.get('login_type', '')

    user = User.query.filter_by(email=email).first()

    if (
        not user
        or not check_password_hash(user.password_hash, password)
        or not user.active
    ):
        return fail('Invalid email or password.', 401)

    if user.approval_status == 'pending':
        return fail('Your faculty account is pending Super Admin approval. You will be able to sign in after it is approved.', 403)
    if user.approval_status == 'rejected':
        return fail('Your faculty account request was not approved. Please contact the Super Admin.', 403)

    if requested == 'student' and user.role != 'student':
        return fail('Use Admin Login for this account.', 403)

    if requested == 'admin' and user.role == 'student':
        return fail('Use Student Login for this account.', 403)

    if user.role == 'student' and not user.timetable_file:
        return fail(
            'Please complete timetable setup before continuing.',
            403
        )

    return jsonify({
        'token': token_for(user),
        'user': user.public()
    })


@app.get('/api/auth/me')
@auth()
def me():
    return jsonify({'user': g.user.public()})


@app.post('/api/auth/logout')
@auth()
def logout():
    return jsonify({
        'message': 'Logged out. Remove the token from this browser.'
    })


# ============================================================
# FACULTY
# ============================================================

@app.get('/api/faculty')
@auth()
def faculty_list():
    query_text = request.args.get('q', '').lower()
    designation = request.args.get('designation', '')

    query = Faculty.query

    if query_text:
        query = query.filter(Faculty.name.ilike(f'%{query_text}%'))

    if designation:
        query = query.filter(Faculty.designation == designation)

    rows = query.order_by(Faculty.name).all()

    return jsonify({
        'faculty': [
            {
                'id': row.id,
                'name': row.name,
                'designation': row.designation,
                'department': row.department or '',
                'email': row.email or ''
            }
            for row in rows
        ],
        'designations': sorted({
            item.designation for item in Faculty.query.all()
        })
    })


@app.post('/api/admin/faculty')
@auth(roles={'super_admin'})
def create_faculty():
    data = request.get_json(silent=True) or {}
    name = str(data.get('name', '')).strip()
    designation = str(data.get('designation', '')).strip()
    department = str(data.get('department', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    create_account = bool(data.get('create_account', False))
    password = str(data.get('password', ''))
    role = str(data.get('role', 'professor')).strip()
    if not name or not designation:
        return fail('Faculty name and designation are required.')
    if create_account:
        if not email or len(password) < 8:
            return fail('For a login account, provide a unique email and a password of at least 8 characters.')
        if role not in {'professor', 'assistant_professor', 'admin_coordinator', 'announcer'}:
            return fail('Choose a valid staff role.')
        if User.query.filter_by(email=email).first():
            return fail('An account with this email already exists.')
    faculty = Faculty(name=name, designation=designation, department=department, email=email)
    db.session.add(faculty)
    if create_account:
        db.session.add(User(
            name=name, email=email,
            password_hash=generate_password_hash(password),
            role=role, department=department, job_title=designation,
            approval_status='approved', active=True
        ))
    db.session.add(AuditLog(actor_id=g.user.id, action=f'Added faculty directory entry: {name}'))
    db.session.commit()
    return jsonify({'message': 'Faculty added to the directory.' + (' Login account created and approved.' if create_account else ''), 'id': faculty.id}), 201


@app.get('/api/admin/approval-requests')
@auth(roles={'super_admin'})
def approval_requests():
    users = User.query.filter_by(approval_status='pending').order_by(User.created_at.asc()).all()
    return jsonify({'requests': [u.public() for u in users]})


@app.patch('/api/admin/users/<int:uid>/approval')
@auth(roles={'super_admin'})
def review_user_approval(uid):
    user = db.session.get(User, uid)
    data = request.get_json(silent=True) or {}
    decision = data.get('decision')
    if not user or user.role == 'student' or user.approval_status != 'pending':
        return fail('Pending faculty request not found.')
    if decision not in {'approve', 'reject'}:
        return fail('Choose approve or reject.')
    user.approval_status = 'approved' if decision == 'approve' else 'rejected'
    if decision == 'approve':
        # Add or sync the directory entry when the request is approved.
        if not Faculty.query.filter_by(name=user.name, email=user.email).first():
            db.session.add(Faculty(name=user.name, designation=user.job_title or user.role.replace('_', ' ').title(), department=user.department or '', email=user.email))
    db.session.add(Notification(
        user_id=user.id,
        title='Faculty account approved' if decision == 'approve' else 'Faculty account request declined',
        message='Your CampusIQ account is now active. You can sign in using your registered credentials.' if decision == 'approve' else 'Your account request was declined. Please contact the Super Admin for details.'
    ))
    db.session.add(AuditLog(actor_id=g.user.id, action=f'{decision.title()} faculty account request for {user.email}'))
    db.session.commit()
    return jsonify({'message': 'Faculty request approved successfully.' if decision == 'approve' else 'Faculty request rejected successfully.', 'user': user.public()})


@app.post('/api/admin/faculty/import')
@auth(roles={'super_admin'})
def import_faculty():
    data = request.get_json(silent=True) or {}
    rows = data.get('faculty', [])
    added = 0

    for row in rows:
        name = str(row.get('name', '')).strip()
        designation = str(row.get('designation', '')).strip()

        if (
            name
            and designation
            and not Faculty.query.filter_by(
                name=name,
                designation=designation
            ).first()
        ):
            db.session.add(Faculty(
                name=name,
                designation=designation
            ))
            added += 1

    db.session.commit()

    db.session.add(AuditLog(
        actor_id=g.user.id,
        action=f'Imported {added} faculty records'
    ))
    db.session.commit()

    return jsonify({'added': added})


# ============================================================
# COURSES
# ============================================================

@app.get('/api/courses')
@auth()
def courses():
    if g.user.role == 'student':
        ids = [
            enrollment.course_id
            for enrollment in Enrollment.query.filter_by(
                user_id=g.user.id
            ).all()
        ]
        rows = Course.query.filter(Course.id.in_(ids)).all() if ids else []
    else:
        rows = Course.query.order_by(Course.code).all()

    return jsonify({
        'courses': [course_json(course) for course in rows]
    })


@app.post('/api/courses')
@auth(roles=ROLES)
def create_course():
    data = request.get_json(silent=True) or {}
    code = data.get('code', '').strip().upper()
    name = data.get('name', '').strip()

    if not code or not name:
        return fail('Course code and name are required.')

    if Course.query.filter_by(code=code).first():
        return fail('Course code already exists.')

    course = Course(
        code=code,
        name=name,
        description=data.get('description', '').strip(),
        faculty_id=data.get('faculty_id')
    )

    db.session.add(course)
    db.session.commit()

    if g.user.role == 'super_admin':
        db.session.add(AuditLog(
            actor_id=g.user.id,
            action=f'Created course {code}'
        ))
        db.session.commit()

    return jsonify({'course': course_json(course)}), 201


@app.post('/api/courses/<int:course_id>/enrollments')
@auth(roles={'super_admin', 'admin_coordinator'})
def enroll(course_id):
    data = request.get_json(silent=True) or {}
    uid = data.get('user_id')

    if not db.session.get(Course, course_id) or not db.session.get(User, uid):
        return fail('Course or student not found.', 404)

    if not Enrollment.query.filter_by(
        course_id=course_id,
        user_id=uid
    ).first():
        db.session.add(Enrollment(
            course_id=course_id,
            user_id=uid
        ))
        db.session.commit()

    return jsonify({'message': 'Student enrolled.'})


# ============================================================
# PERSONAL ATTENDANCE
# ============================================================

@app.get('/api/attendance/personal')
@auth(roles={'student'})
def attendance_list():
    rows = Attendance.query.filter_by(
        user_id=g.user.id
    ).order_by(Attendance.class_date.desc()).all()

    return jsonify({
        'records': [
            {
                'id': row.id,
                'course_id': row.course_id,
                'course': row.course.name,
                'code': row.course.code,
                'class_date': row.class_date,
                'attended': row.attended
            }
            for row in rows
        ],
        'summary': attendance_summary(g.user.id)
    })


@app.get('/api/attendance/personal/summary')
@auth(roles={'student'})
def attendance_summary_route():
    summary = attendance_summary(g.user.id)
    by_course = {}

    for row in Attendance.query.filter_by(user_id=g.user.id).all():
        key = str(row.course_id)

        item = by_course.setdefault(key, {
            'course_id': row.course_id,
            'course': row.course.name,
            'code': row.course.code,
            'total': 0,
            'attended': 0
        })

        item['total'] += 1
        item['attended'] += int(row.attended)

    for item in by_course.values():
        item['missed'] = item['total'] - item['attended']
        item['percentage'] = round(
            item['attended'] * 100 / item['total'], 1
        ) if item['total'] else 0

    return jsonify({
        'summary': summary,
        'subjects': list(by_course.values())
    })


@app.post('/api/attendance/personal')
@auth(roles={'student'})
def attendance_add():
    data = request.get_json(silent=True) or {}
    course_id = data.get('course_id')
    day = str(data.get('class_date', ''))
    attended = data.get('attended')

    try:
        date.fromisoformat(day)
    except ValueError:
        return fail('Choose a valid class date.')

    if not isinstance(attended, bool):
        return fail('Choose YES or NO for attendance.')

    course = db.session.get(Course, course_id)

    if not course:
        return fail('Subject not found.', 404)

    row = Attendance.query.filter_by(
        user_id=g.user.id,
        course_id=course_id,
        class_date=day
    ).first()

    if row:
        row.attended = attended
    else:
        db.session.add(Attendance(
            user_id=g.user.id,
            course_id=course_id,
            class_date=day,
            attended=attended
        ))

    if not Enrollment.query.filter_by(
        user_id=g.user.id,
        course_id=course_id
    ).first():
        db.session.add(Enrollment(
            user_id=g.user.id,
            course_id=course_id
        ))

    db.session.commit()

    return jsonify({
        'message': 'Personal attendance saved.',
        'summary': attendance_summary(g.user.id)
    })


# ============================================================
# ASSIGNMENTS AND SUBMISSIONS
# ============================================================

@app.get('/api/assignments')
@auth()
def assignment_list():
    rows = Assignment.query.order_by(Assignment.due_date).all()
    output = []

    for assignment in rows:
        if (
            g.user.role == 'student'
            and not Enrollment.query.filter_by(
                user_id=g.user.id,
                course_id=assignment.course_id
            ).first()
        ):
            continue

        submission = (
            Submission.query.filter_by(
                assignment_id=assignment.id,
                user_id=g.user.id
            ).first()
            if g.user.role == 'student'
            else None
        )

        output.append({
            'id': assignment.id,
            'course_id': assignment.course_id,
            'course': assignment.course.name,
            'title': assignment.title,
            'description': assignment.description,
            'due_date': assignment.due_date,
            'max_marks': assignment.max_marks,
            'attachment_filename': assignment.attachment_filename or '',
            'attachment_url': f"/files/{assignment.attachment_filename}" if assignment.attachment_filename else '',
            'submitted': bool(submission),
            'submission': (
                {
                    'id': submission.id,
                    'text': submission.text,
                    'filename': submission.filename,
                    'marks': submission.marks,
                    'feedback': submission.feedback
                }
                if submission else None
            )
        })

    return jsonify({'assignments': output})


@app.post('/api/assignments')
@auth(roles=ROLES)
def assignment_create():
    data = request.form if request.content_type and request.content_type.startswith('multipart/form-data') else (request.get_json(silent=True) or {})
    title = data.get('title', '').strip()
    try:
        course_id = int(data.get('course_id'))
    except (TypeError, ValueError):
        return fail('Choose a valid course.')

    course = db.session.get(Course, course_id)

    if not title or not course:
        return fail('A title and valid course are required.')

    try:
        attachment = save_upload('attachment', False)
    except ValueError as error:
        return fail(str(error))

    assignment = Assignment(
        course_id=course_id,
        title=title,
        description=data.get('description', ''),
        due_date=data.get('due_date', ''),
        max_marks=int(data.get('max_marks', 100)),
        created_by=g.user.id,
        attachment_filename=attachment
    )

    db.session.add(assignment)
    db.session.commit()

    return jsonify({
        'message': 'Assignment created.',
        'id': assignment.id
    }), 201


@app.post('/api/assignments/<int:assignment_id>/submit')
@auth(roles={'student'})
def submit_assignment(assignment_id):
    assignment = db.session.get(Assignment, assignment_id)

    if not assignment:
        return fail('Assignment not found.', 404)

    if not Enrollment.query.filter_by(
        user_id=g.user.id,
        course_id=assignment.course_id
    ).first():
        return fail('You are not enrolled in this course.', 403)

    data = request.form
    filename = ''

    try:
        filename = save_upload('file', False)
    except ValueError as error:
        return fail(str(error))

    submission = Submission.query.filter_by(
        assignment_id=assignment.id,
        user_id=g.user.id
    ).first()

    if not submission:
        submission = Submission(
            assignment_id=assignment.id,
            user_id=g.user.id
        )
        db.session.add(submission)

    submission.text = data.get('text', '')
    submission.filename = filename or submission.filename
    submission.submitted_at = datetime.utcnow()

    db.session.commit()

    return jsonify({'message': 'Assignment submitted successfully.'})


@app.get('/api/assignments/<int:assignment_id>/submissions')
@auth(roles=ROLES)
def submissions(assignment_id):
    assignment = db.session.get(Assignment, assignment_id)

    if not assignment:
        return fail('Assignment not found.', 404)

    if (
        g.user.role not in {'super_admin', 'admin_coordinator'}
        and assignment.created_by != g.user.id
    ):
        return fail('Not authorized to view submissions.', 403)

    rows = Submission.query.filter_by(
        assignment_id=assignment_id
    ).all()

    return jsonify({
        'submissions': [
            {
                'id': row.id,
                'student': row.user.name,
                'uid': row.user.uid,
                'text': row.text,
                'filename': row.filename,
                'submitted_at': row.submitted_at.isoformat(),
                'marks': row.marks,
                'feedback': row.feedback
            }
            for row in rows
        ]
    })


@app.patch('/api/submissions/<int:submission_id>/grade')
@auth(roles=ROLES)
def grade(submission_id):
    submission = db.session.get(Submission, submission_id)

    if not submission:
        return fail('Submission not found.', 404)

    if (
        g.user.role not in {'super_admin', 'admin_coordinator'}
        and submission.assignment.created_by != g.user.id
    ):
        return fail('Not authorized to grade this submission.', 403)

    data = request.get_json(silent=True) or {}
    marks = data.get('marks')

    if marks is not None:
        try:
            marks = int(marks)
        except (ValueError, TypeError):
            return fail('Marks must be a number.')

        if not 0 <= marks <= submission.assignment.max_marks:
            return fail('Marks are outside the allowed range.')

    submission.marks = marks
    submission.feedback = data.get('feedback', '')
    db.session.commit()

    return jsonify({'message': 'Grade saved.'})


# ============================================================
# ANNOUNCEMENTS AND NOTIFICATIONS
# ============================================================

@app.get('/api/announcements')
@auth()
def announcement_list():
    rows = Announcement.query.order_by(
        Announcement.created_at.desc()
    ).all()

    output = []

    for announcement in rows:
        if g.user.role == 'student':
            if announcement.audience not in ('all', 'students'):
                if not (
                    announcement.audience == 'course'
                    and Enrollment.query.filter_by(
                        user_id=g.user.id,
                        course_id=announcement.course_id
                    ).first()
                ):
                    continue

        output.append({
            'id': announcement.id,
            'title': announcement.title,
            'message': announcement.message,
            'attachment_filename': announcement.attachment_filename or '',
            'attachment_url': f"/files/{announcement.attachment_filename}" if announcement.attachment_filename else '',
            'audience': announcement.audience,
            'course': (
                announcement.course.name
                if announcement.course else None
            ),
            'author': announcement.author.name,
            'created_at': announcement.created_at.isoformat()
        })

    return jsonify({'announcements': output})


@app.post('/api/announcements')
@auth(roles=ROLES)
def announcement_create():
    data = request.form if request.content_type and request.content_type.startswith('multipart/form-data') else (request.get_json(silent=True) or {})
    title = data.get('title', '').strip()
    message = data.get('message', '').strip()
    audience = data.get('audience', 'all')

    if not title or not message:
        return fail('Title and message are required.')

    if (
        g.user.role == 'announcer'
        and audience not in ('all', 'students', 'faculty')
    ):
        return fail('This role cannot publish to that audience.', 403)

    try:
        attachment = save_upload('attachment', False)
    except ValueError as error:
        return fail(str(error))

    announcement = Announcement(
        title=title,
        message=message,
        audience=audience,
        course_id=data.get('course_id') or None,
        author_id=g.user.id,
        attachment_filename=attachment
    )

    db.session.add(announcement)
    db.session.flush()

    targets = (
        User.query.filter_by(role='student').all()
        if audience in ('all', 'students')
        else []
    )

    for user in targets:
        db.session.add(Notification(
            user_id=user.id,
            title=title,
            message=message
        ))

    db.session.commit()

    return jsonify({'message': 'Announcement published.'}), 201


@app.get('/api/notifications')
@auth()
def notifications():
    rows = Notification.query.filter_by(
        user_id=g.user.id
    ).order_by(Notification.created_at.desc()).limit(50).all()

    return jsonify({
        'notifications': [
            {
                'id': row.id,
                'title': row.title,
                'message': row.message,
                'is_read': row.is_read,
                'created_at': row.created_at.isoformat()
            }
            for row in rows
        ]
    })


@app.patch('/api/notifications/<int:nid>/read')
@auth()
def mark_read(nid):
    notification = db.session.get(Notification, nid)

    if not notification or notification.user_id != g.user.id:
        return fail('Notification not found.', 404)

    notification.is_read = True
    db.session.commit()

    return jsonify({'message': 'Marked as read.'})


# ============================================================
# TIMETABLE
# ============================================================

@app.get('/api/timetable/me')
@auth()
def timetable_me():
    rows = TimetableEntry.query.filter(
        (TimetableEntry.user_id == g.user.id)
        | (TimetableEntry.user_id.is_(None))
    ).all()

    return jsonify({
        'entries': [
            {
                'id': row.id,
                'weekday': row.weekday,
                'start_time': row.start_time,
                'end_time': row.end_time,
                'room': row.room,
                'course': course_json(row.course) if row.course else None
            }
            for row in rows
        ],
        'uploaded_file': g.user.timetable_file
    })


@app.post('/api/timetable/upload')
@auth(roles={'student'})
def timetable_upload():
    try:
        name = save_upload('timetable', True)
    except ValueError as error:
        return fail(str(error))

    g.user.timetable_file = name
    db.session.commit()

    return jsonify({
        'message': 'Timetable uploaded. Add structured timetable entries when available.'
    })


@app.post('/api/admin/timetable')
@auth(roles={'super_admin', 'admin_coordinator'})
def timetable_create():
    data = request.get_json(silent=True) or {}

    course_id = data.get('course_id')
    weekday = data.get('weekday', '')
    start = data.get('start_time', '09:00')
    end = data.get('end_time', '10:00')
    room = data.get('room', 'TBA')
    user_id = data.get('user_id')

    if (
        not db.session.get(Course, course_id)
        or weekday not in [
            'Monday', 'Tuesday', 'Wednesday', 'Thursday',
            'Friday', 'Saturday', 'Sunday'
        ]
    ):
        return fail('Choose a valid course and weekday.')

    conflict = TimetableEntry.query.filter_by(
        weekday=weekday,
        room=room,
        start_time=start
    ).first()

    if conflict:
        return fail('Possible room/time conflict. Choose another slot.')

    entry = TimetableEntry(
        course_id=course_id,
        weekday=weekday,
        start_time=start,
        end_time=end,
        room=room,
        user_id=user_id
    )

    db.session.add(entry)
    db.session.commit()

    return jsonify({'message': 'Timetable entry created.'}), 201


# ============================================================
# STUDENT DASHBOARD
# ============================================================

@app.get('/api/students/me/dashboard')
@auth(roles={'student'})
def dashboard():
    course_ids = [
        enrollment.course_id
        for enrollment in Enrollment.query.filter_by(
            user_id=g.user.id
        ).all()
    ]

    announcements = Announcement.query.order_by(
        Announcement.created_at.desc()
    ).limit(5).all()

    assignments = (
        Assignment.query.filter(
            Assignment.course_id.in_(course_ids)
        ).all()
        if course_ids else []
    )

    pending = []

    for assignment in assignments:
        if not Submission.query.filter_by(
            assignment_id=assignment.id,
            user_id=g.user.id
        ).first():
            pending.append({
                'id': assignment.id,
                'title': assignment.title,
                'course': assignment.course.name,
                'due_date': assignment.due_date
            })

    entries = TimetableEntry.query.filter(
        (TimetableEntry.user_id == g.user.id)
        | (TimetableEntry.user_id.is_(None))
    ).all()

    return jsonify({
        'user': g.user.public(),
        'courses': [
            course_json(course)
            for course in Course.query.filter(
                Course.id.in_(course_ids)
            ).all()
        ] if course_ids else [],
        'attendance': attendance_summary(g.user.id),
        'pending_assignments': pending,
        'announcements': [
            {
                'id': announcement.id,
                'title': announcement.title,
                'message': announcement.message,
                'author': announcement.author.name,
                'created_at': announcement.created_at.isoformat()
            }
            for announcement in announcements
        ],
        'timetable': [
            {
                'weekday': entry.weekday,
                'start_time': entry.start_time,
                'end_time': entry.end_time,
                'room': entry.room,
                'course': (
                    entry.course.name if entry.course else 'Unassigned'
                )
            }
            for entry in entries
        ],
        'notifications_unread': Notification.query.filter_by(
            user_id=g.user.id,
            is_read=False
        ).count()
    })


# ============================================================
# ADMIN DASHBOARD AND USER MANAGEMENT
# ============================================================

@app.get('/api/admin/dashboard')
@auth(roles=ROLES)
def admin_dashboard():
    return jsonify({
        'students': User.query.filter_by(role='student').count(),
        'admins': User.query.filter(User.role != 'student').count(),
        'courses': Course.query.count(),
        'faculty': Faculty.query.count(),
        'assignments': Assignment.query.count(),
        'announcements': Announcement.query.count()
    })


@app.get('/api/admin/users')
@auth(roles={'super_admin'})
def users_list():
    return jsonify({
        'users': [
            user.public()
            for user in User.query.order_by(User.created_at.desc()).all()
        ]
    })


@app.patch('/api/admin/users/<int:uid>/role')
@auth(roles={'super_admin'})
def change_role(uid):
    user = db.session.get(User, uid)
    data = request.get_json(silent=True) or {}
    role = data.get('role')

    if not user or role not in ROLES | {'student'}:
        return fail('User or role not found.')

    if user.id == g.user.id and role != 'super_admin':
        return fail('You cannot remove your own Super Admin role.')

    user.role = role

    db.session.add(AuditLog(
        actor_id=g.user.id,
        action=f'Changed user {uid} role to {role}'
    ))

    db.session.commit()

    return jsonify({'message': 'Role updated.'})


@app.get('/api/admin/audit-logs')
@auth(roles={'super_admin'})
def audit_logs():
    return jsonify({
        'logs': [
            {
                'id': row.id,
                'actor_id': row.actor_id,
                'action': row.action,
                'created_at': row.created_at.isoformat()
            }
            for row in AuditLog.query.order_by(
                AuditLog.created_at.desc()
            ).limit(100).all()
        ]
    })


@app.get('/api/uploads/<path:filename>')
@auth()
def uploaded_file(filename):
    # In a production deployment, additionally check resource ownership.
    return send_from_directory(UPLOADS, filename, as_attachment=True)


# ============================================================
# FACULTY DATA FROM YOUR PROVIDED PDF
# ============================================================

FACULTY = [
    ('B.N CHAUDHARY', 'PRINCIPAL SIR'),
    ('DR SUDHIR DHAGE', 'HOD AND ADMINISTRATIVE DEAN'),
    ('DR KIRAN TALELE', 'ASSOCIATE PROFESSOR / DEAN FOR STUDENT COUNCIL'),
    ('DR PRAMOD BIDE', 'ASSISTANT PROFESSOR'),
    ('MANISH PARAMAR', 'HEAD OF RESEARCH AND INTERNSHIP'),
    ('DR DHANJAY KALBANDE', 'DEAN IQAC'),
    ('DR DAYANAND AMABAVADE', 'DEAN IT INFRASTRUCTURE'),
    ('DR JIGNESH SISODIA', 'ASSOCIATE PROF / VICE DEAN FOR STUDENT COUNCIL'),
    ('RUPALI SAWANT', 'ASSISTANT PROF'),
    ('ABHIJEET SALUNKHE', 'ASSISTANT PROF'),
    ('DR KAILASH DEVADKAR', 'ASSOCIATE PROFESSOR'),
    ('VRUSHALI GAVITRE', 'ASSISTANT PROFESSOR'),
    ('AISHWARYA NALAWADE', 'LECTURER'),
    ('RANJANA SHUKLA', 'ASSISTANT PROFESSOR'),
    ('DR NIDHI SAWANT', 'ASSISTANT PROFESSOR'),
    ('RAJENDRA NALAWADE', 'LAB ASSISTANT'),
    ('NANDKUMAR KINARE', 'LAB ASSISTANT'),
    ('RUPALI BHOSALE', 'LAB ASSISTANT'),
    ('DEPTI PADYAL', 'EXAM CELL'),
    ('ADITI GAIKWAD', 'LIBRARIAN'),
    ('YOGESH PATIL', 'ADMINISTRATION DEPARTMENT')
]


# ============================================================
# DATABASE SEEDING
# ============================================================

def seed():
    db.create_all()
    # Additive SQLite migrations: preserve existing user/course/attendance data.
    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)
    user_columns = {col['name'] for col in inspector.get_columns('user')}
    for column, sql_type, default_sql in [
        ('approval_status', 'VARCHAR(20)', "'approved'"),
        ('job_title', 'VARCHAR(100)', "''")
    ]:
        if column not in user_columns:
            with db.engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE user ADD COLUMN {column} {sql_type} DEFAULT {default_sql}"))
    faculty_columns = {col['name'] for col in inspect(db.engine).get_columns('faculty')}
    for column in ('department', 'email'):
        if column not in faculty_columns:
            with db.engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE faculty ADD COLUMN {column} VARCHAR({'120' if column == 'department' else '180'}) DEFAULT ''"))
    # Add attachment columns to existing SQLite databases without resetting data.
    inspector = inspect(db.engine)
    for table in ('assignment', 'announcement'):
        columns = {col['name'] for col in inspector.get_columns(table)}
        if 'attachment_filename' not in columns:
            with db.engine.begin() as conn:
                conn.execute(text(
                    f"ALTER TABLE {table} ADD COLUMN attachment_filename VARCHAR(255) DEFAULT ''"
                ))

    # Add faculty records without creating duplicates.
    for name, designation in FACULTY:
        if not Faculty.query.filter_by(
            name=name,
            designation=designation
        ).first():
            db.session.add(Faculty(
                name=name,
                designation=designation
            ))

    # Demo accounts.
    if not User.query.filter_by(
        email='superadmin@campusiq.local'
    ).first():
        db.session.add(User(
            name='CampusIQ Super Admin',
            email='superadmin@campusiq.local',
            password_hash=generate_password_hash('CampusIQ@123'),
            role='super_admin',
            department='Administration'
        ))

    if not User.query.filter_by(
        email='professor@campusiq.local'
    ).first():
        db.session.add(User(
            name='Demo Professor',
            email='professor@campusiq.local',
            password_hash=generate_password_hash('Professor@123'),
            role='professor',
            department='Computer Engineering'
        ))

    if not User.query.filter_by(
        email='student@campusiq.local'
    ).first():
        db.session.add(User(
            name='Demo Student',
            email='student@campusiq.local',
            uid='DEMO-001',
            password_hash=generate_password_hash('Student@123'),
            role='student',
            department='Computer Engineering',
            year='Third Year',
            timetable_file='demo-timetable.pdf'
        ))

    db.session.commit()

    # --------------------------------------------------------
    # FIX: Give each course its own faculty member.
    # Also UPDATE existing courses, not only newly created ones.
    # These are sample demo assignments, not official allocations.
    # --------------------------------------------------------

    faculty_assignments = {
        'SE': 'DR PRAMOD BIDE',
        'DC': 'RUPALI SAWANT',
        'CNS': 'ABHIJEET SALUNKHE',
        'TOC': 'DR NIDHI SAWANT',
        'AISC': 'DR KAILASH DEVADKAR'
    }

    demo_courses = [
        (
            'SE',
            'Software Engineering',
            'Software development processes, requirements and design.'
        ),
        (
            'DC',
            'Distributed Computing',
            'Distributed systems, communication and coordination.'
        ),
        (
            'CNS',
            'Cryptography and Network Security',
            'Security principles, cryptographic methods and network protection.'
        ),
        (
            'TOC',
            'Theory of Computation',
            'Automata, formal languages and computability.'
        ),
        (
            'AISC',
            'Artificial Intelligence and Soft Computing',
            'Introductory AI and soft computing concepts.'
        )
    ]

    for code, name, description in demo_courses:
        faculty_name = faculty_assignments[code]

        faculty_member = Faculty.query.filter_by(
            name=faculty_name
        ).first()

        course = Course.query.filter_by(code=code).first()

        if course:
            # Update existing database records.
            course.name = name
            course.description = description
            course.faculty_id = (
                faculty_member.id if faculty_member else None
            )
        else:
            # Create missing course records.
            course = Course(
                code=code,
                name=name,
                description=description,
                faculty_id=faculty_member.id if faculty_member else None
            )
            db.session.add(course)

    db.session.commit()

    # Enroll the demonstration student in the demo courses.
    student = User.query.filter_by(
        email='student@campusiq.local'
    ).first()

    if student:
        for course in Course.query.all():
            if not Enrollment.query.filter_by(
                user_id=student.id,
                course_id=course.id
            ).first():
                db.session.add(Enrollment(
                    user_id=student.id,
                    course_id=course.id
                ))

    # Create the welcome announcement only if none exists.
    if not Announcement.query.first():
        admin = User.query.filter_by(
            email='superadmin@campusiq.local'
        ).first()

        if admin:
            db.session.add(Announcement(
                title='Welcome to CampusIQ',
                message=(
                    'This is demonstration content. Admins can publish '
                    'real notices from the Announcements page.'
                ),
                audience='all',
                author_id=admin.id
            ))

    # Create the demonstration assignment only if none exists.
    if not Assignment.query.first():
        course = Course.query.filter_by(code='SE').first()
        professor = User.query.filter_by(
            email='professor@campusiq.local'
        ).first()

        if course and professor:
            db.session.add(Assignment(
                course_id=course.id,
                title='Software Engineering Case Study',
                description=(
                    'Submit a short case study on a software development '
                    'lifecycle.'
                ),
                due_date='2026-11-15',
                max_marks=20,
                created_by=professor.id
            ))

    db.session.commit()


# Initialize database and seed demo data.
with app.app_context():
    seed()


# ============================================================
# START FLASK SERVER
# ============================================================

if __name__ == '__main__':
    app.run(
        host='127.0.0.1',
        port=5000,
        debug=True
    )