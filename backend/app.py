from functools import wraps
from datetime import datetime, timedelta
import csv
import os
import json

import requests
from celery import Celery
from celery.schedules import crontab
from flask import Flask, request, jsonify, send_file
from redis import Redis
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from flask_mail import Mail, Message
from sqlalchemy import or_
from werkzeug.security import generate_password_hash, check_password_hash

from models.database import db, Trek, Booking, Staff, User

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///trekking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'change-me')
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'change-me-jwt-key')
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'true').lower() == 'true'
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'noreply@trekking.local')

CORS(app, origins=["http://localhost:5173"])

db.init_app(app)
jwt = JWTManager(app)
mail = Mail(app)

redis_client = Redis.from_url(os.environ.get('REDIS_URL', 'redis://localhost:6379/0'), decode_responses=True)

celery = Celery(
    __name__,
    broker=os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0'),
    backend=os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
)
celery.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    beat_schedule={
        'daily-upcoming-trek-reminders': {
            'task': 'app.send_upcoming_trek_reminders',
            'schedule': timedelta(hours=24),
        },
        'monthly-admin-report': {
            'task': 'app.generate_monthly_admin_report',
            'schedule': crontab(minute=0, hour=0, day_of_month=1),
        },
    },
)


def create_default_admin():
    admin_email = os.environ.get('DEFAULT_ADMIN_EMAIL', 'admin@trekking.com')
    admin_password = os.environ.get('DEFAULT_ADMIN_PASSWORD', 'admin123')
    admin_name = os.environ.get('DEFAULT_ADMIN_NAME', 'Admin')

    admin_user = User.query.filter_by(email=admin_email).first()
    if not admin_user:
        admin_user = User(
            name=admin_name,
            email=admin_email,
            password=generate_password_hash(admin_password),
            role='admin'
        )
        db.session.add(admin_user)
        db.session.commit()

    if admin_user.role != 'admin':
        admin_user.role = 'admin'
        db.session.commit()


def seed_data():
    if User.query.count() > 1 or Trek.query.count() > 0 or Staff.query.count() > 0:
        return

    admin = User.query.filter_by(email="admin@trekking.com").first()

    if not admin:
        admin = User(
            name="Admin",
            email="admin@trekking.com",
            password=generate_password_hash("admin123"),
            role="admin"
        )

    db.session.add(admin)
    db.session.commit()

    staff_one = Staff(name='Ravi Sharma', email='ravi@trekking.com', phone_number='9876543210', role='staff')
    staff_two = Staff(name='Neha Verma', email='neha@trekking.com', phone_number='9123456780', role='staff')
    db.session.add_all([staff_one, staff_two])
    db.session.commit()

    user_one = User(name='Aman Singh', email='aman@example.com', password=generate_password_hash('aman123'), role='user')
    user_two = User(name='Priya Rao', email='priya@example.com', password=generate_password_hash('priya123'), role='user')
    db.session.add_all([user_one, user_two])
    db.session.commit()

    trek_one = Trek(
        name='Himalayan Ridge Trek',
        location='Manali',
        difficulty='Hard',
        duration=5,
        description='A scenic ridge trek with alpine views.',
        total_slots=12,
        assigned_staff_id=staff_one.id,
        status='Open',
        start_date=datetime(2026, 8, 10).date(),
        end_date=datetime(2026, 8, 15).date(),
    )
    trek_two = Trek(
        name='Valley Trail Adventure',
        location='Mussoorie',
        difficulty='Easy',
        duration=3,
        description='An easy-going forest and stream trek.',
        total_slots=8,
        assigned_staff_id=staff_two.id,
        status='Open',
        start_date=datetime(2026, 8, 20).date(),
        end_date=datetime(2026, 8, 23).date(),
    )
    trek_three = Trek(
        name='Snowline Expedition',
        location='Gulmarg',
        difficulty='Moderate',
        duration=4,
        description='High-altitude trek with snow patches.',
        total_slots=10,
        assigned_staff_id=staff_one.id,
        status='Approved',
        start_date=datetime(2026, 9, 1).date(),
        end_date=datetime(2026, 9, 5).date(),
    )
    db.session.add_all([trek_one, trek_two, trek_three])
    db.session.commit()

    booking_one = Booking(trek_id=trek_one.id, user_id=user_one.id, booking_date=datetime.now(), status='Booked')
    booking_two = Booking(trek_id=trek_two.id, user_id=user_two.id, booking_date=datetime.now(), status='Completed', completion_date=datetime.now(), completion_details='Completed successfully')
    db.session.add_all([booking_one, booking_two])
    db.session.commit()


with app.app_context():
    db.create_all()
    create_default_admin()
    seed_data()


def get_current_user():
    user_id = get_jwt_identity()
    return User.query.get(user_id)


def cache_json(key, value, ttl_seconds=300):
    try:
        redis_client.setex(key, ttl_seconds, json.dumps(value))
    except Exception:
        pass


def get_cached_json(key):
    try:
        cached = redis_client.get(key)
        return json.loads(cached) if cached else None
    except Exception:
        return None


def invalidate_cache(*keys):
    try:
        for key in keys:
            if key.endswith('*'):
                matching_keys = list(redis_client.scan_iter(match=key))
                if matching_keys:
                    redis_client.delete(*matching_keys)
            else:
                redis_client.delete(key)
    except Exception:
        pass


def send_notification(recipient, subject, body, channel=None):
    channel = (channel or os.environ.get('DEFAULT_NOTIFICATION_CHANNEL', 'email')).lower()
    if not recipient:
        return None

    if channel == 'email' and app.config.get('MAIL_USERNAME'):
        try:
            msg = Message(subject=subject, sender=app.config['MAIL_DEFAULT_SENDER'], recipients=[recipient])
            msg.body = body
            mail.send(msg)
            return {'channel': 'email', 'status': 'sent'}
        except Exception:
            return {'channel': 'email', 'status': 'failed'}

    if channel in {'gchat', 'slack', 'webhook'}:
        webhook_url = os.environ.get('NOTIFICATION_WEBHOOK_URL') or os.environ.get('GCHAT_WEBHOOK_URL')
        if webhook_url:
            try:
                requests.post(webhook_url, json={'text': body}, timeout=10)
                return {'channel': channel, 'status': 'sent'}
            except Exception:
                return {'channel': channel, 'status': 'failed'}

    if channel == 'sms' and os.environ.get('SMS_WEBHOOK_URL'):
        try:
            requests.post(os.environ['SMS_WEBHOOK_URL'], json={'to': recipient, 'message': body}, timeout=10)
            return {'channel': 'sms', 'status': 'sent'}
        except Exception:
            return {'channel': 'sms', 'status': 'failed'}

    return {'channel': channel, 'status': 'skipped'}


def role_required(*allowed_roles):
    def wrapper(fn):
        @wraps(fn)
        @jwt_required()
        def decorated(*args, **kwargs):
            user = get_current_user()
            if not user or user.role not in allowed_roles:
                return jsonify({"message": "Forbidden"}), 403
            return fn(user, *args, **kwargs)
        return decorated
    return wrapper


def get_dashboard_route(role):
    return {
        "admin": "admin-dashboard",
        "staff": "staff-dashboard",
        "user": "user-dashboard"
    }.get(role, "login")


@celery.task(name='app.send_upcoming_trek_reminders')
def send_upcoming_trek_reminders():
    with app.app_context():
        today = datetime.utcnow().date()
        upcoming_treks = Trek.query.filter(
            Trek.start_date >= today,
            Trek.start_date <= today + timedelta(days=3),
            Trek.status.in_(['Open', 'Approved'])
        ).all()

        sent = 0
        for trek in upcoming_treks:
            bookings = Booking.query.filter_by(trek_id=trek.id).filter(Booking.status != 'Cancelled').all()
            for booking in bookings:
                user = User.query.get(booking.user_id)
                if not user:
                    continue
                subject = f'Reminder: {trek.name} starts soon'
                body = f'Trek {trek.name} at {trek.location} starts on {trek.start_date}. Please be ready.'
                result = send_notification(user.email, subject, body)
                if result and result.get('status') == 'sent':
                    sent += 1
        return {'sent': sent, 'treks': len(upcoming_treks)}


@celery.task(name='app.generate_monthly_admin_report')
def generate_monthly_admin_report():
    with app.app_context():
        today = datetime.utcnow().date()
        current_month_start = today.replace(day=1)
        previous_month_end = current_month_start - timedelta(days=1)
        month_start = previous_month_end.replace(day=1)
        treks = Trek.query.filter(
            Trek.start_date >= month_start,
            Trek.start_date <= previous_month_end
        ).all()
        bookings = Booking.query.filter(
            Booking.booking_date >= datetime.combine(month_start, datetime.min.time()),
            Booking.booking_date < datetime.combine(current_month_start, datetime.min.time())
        ).all()

        completed_bookings = [booking for booking in bookings if booking.status == 'Completed']
        popular_treks = []
        for trek in treks:
            count = Booking.query.filter_by(trek_id=trek.id).filter(Booking.status != 'Cancelled').count()
            popular_treks.append((trek.name, count))
        popular_treks.sort(key=lambda item: item[1], reverse=True)

        report_dir = os.path.join(os.path.dirname(__file__), 'reports')
        os.makedirs(report_dir, exist_ok=True)
        html_path = os.path.join(report_dir, f'monthly_report_{today.strftime("%Y_%m")}.html')
        html = f"""<!doctype html>
        <html><body>
        <h1>Monthly Trekking Activity Report</h1>
        <p>Period: {month_start} to {today}</p>
        <ul>
          <li>Number of treks conducted: {len(treks)}</li>
          <li>Number of participants: {len(completed_bookings)}</li>
          <li>Popular treks: {', '.join([name for name, _ in popular_treks[:3]]) or 'None'}</li>
        </ul>
        </body></html>"""
        with open(html_path, 'w', encoding='utf-8') as report_file:
            report_file.write(html)

        pdf_path = None
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.pdfgen import canvas

            pdf_path = os.path.join(report_dir, f'monthly_report_{today.strftime("%Y_%m")}.pdf')
            pdf = canvas.Canvas(pdf_path, pagesize=letter)
            pdf.setFont('Helvetica-Bold', 14)
            pdf.drawString(50, 780, 'Monthly Trekking Activity Report')
            pdf.setFont('Helvetica', 11)
            pdf.drawString(50, 760, f'Number of treks conducted: {len(treks)}')
            pdf.drawString(50, 744, f'Number of participants: {len(completed_bookings)}')
            pdf.drawString(50, 728, f'Popular treks: {", ".join([name for name, _ in popular_treks[:3]]) or "None"}')
            pdf.save()
        except Exception:
            pdf_path = None

        email_status = 'skipped'
        admin = User.query.filter_by(role='admin').first()
        if admin and app.config.get('MAIL_USERNAME'):
            try:
                message = Message(
                    subject=f'Monthly Trekking Activity Report - {month_start.strftime("%Y-%m")}',
                    sender=app.config['MAIL_DEFAULT_SENDER'],
                    recipients=[admin.email]
                )
                message.html = html
                message.attach(
                    os.path.basename(html_path),
                    'text/html',
                    html.encode('utf-8')
                )
                if pdf_path:
                    with open(pdf_path, 'rb') as report_pdf:
                        message.attach(
                            os.path.basename(pdf_path),
                            'application/pdf',
                            report_pdf.read()
                        )
                mail.send(message)
                email_status = 'sent'
            except Exception:
                email_status = 'failed'

        return {
            'html_path': html_path,
            'pdf_path': pdf_path,
            'participants': len(completed_bookings),
            'email_status': email_status,
            'report_month': month_start.strftime('%Y-%m'),
        }


@celery.task(name='app.export_user_trek_history')
def export_user_trek_history(user_id):
    with app.app_context():
        user = User.query.get(user_id)
        if not user:
            return {'status': 'failed', 'message': 'User not found'}

        bookings = Booking.query.filter_by(user_id=user.id).order_by(Booking.id.desc()).all()
        export_dir = os.path.join(os.path.dirname(__file__), 'exports')
        os.makedirs(export_dir, exist_ok=True)
        csv_path = os.path.join(export_dir, f'user_{user.id}_history.csv')
        with open(csv_path, 'w', newline='', encoding='utf-8') as handle:
            writer = csv.writer(handle)
            writer.writerow([
                'user_id',
                'trek_name',
                'location',
                'booking_status',
                'start_date',
                'end_date',
                'booking_date',
                'completion_date',
                'completion_details',
            ])
            for booking in bookings:
                trek = Trek.query.get(booking.trek_id)
                writer.writerow([
                    user.id,
                    trek.name if trek else '',
                    trek.location if trek else '',
                    booking.status,
                    trek.start_date.strftime('%Y-%m-%d') if trek and trek.start_date else '',
                    trek.end_date.strftime('%Y-%m-%d') if trek and trek.end_date else '',
                    booking.booking_date.strftime('%Y-%m-%d %H:%M:%S') if booking.booking_date else '',
                    booking.completion_date.strftime('%Y-%m-%d %H:%M:%S') if booking.completion_date else '',
                    booking.completion_details or '',
                ])

        send_notification(user.email, 'Your trek history export is ready', f'Your CSV export is ready at {csv_path}')
        return {'status': 'completed', 'user_id': user.id, 'csv_path': csv_path}


def create_staff_account(name, email, password, phone_number=None):
    if User.query.filter_by(email=email).first() or Staff.query.filter_by(email=email).first():
        return None

    user = User(
        name=name,
        email=email,
        password=generate_password_hash(password),
        phone_number=phone_number,
        role="staff"
    )
    staff = Staff(
        name=name,
        email=email,
        phone_number=phone_number,
        role="staff"
    )
    db.session.add_all([user, staff])
    db.session.commit()
    return user, staff


def serialize_trek(trek):
    booked_slots = sum(
        1 for booking in trek.bookings
        if booking.status in {"Booked", "Completed"}
    )
    return {
        "id": trek.id,
        "name": trek.name,
        "location": trek.location,
        "difficulty": trek.difficulty,
        "duration": trek.duration,
        "description": trek.description,
        "total_slots": trek.total_slots,
        "available_slots": max(trek.total_slots - booked_slots, 0),
        "assigned_staff_id": trek.assigned_staff_id,
        "assigned_staff": trek.assigned_staff.name if trek.assigned_staff else None,
        "status": trek.status,
        "start_date": trek.start_date.strftime("%Y-%m-%d") if trek.start_date else None,
        "end_date": trek.end_date.strftime("%Y-%m-%d") if trek.end_date else None,
    }


def serialize_user(user):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone_number": user.phone_number,
        "role": user.role,
        "blacklist": user.blacklist,
    }


def serialize_staff(staff):
    return {
        "id": staff.id,
        "name": staff.name,
        "email": staff.email,
        "phone_number": staff.phone_number,
        "role": staff.role,
        "blacklist": staff.blacklist,
        "assigned_treks": [trek.name for trek in staff.assigned_treks],
    }


def get_staff_profile(user):
    staff = Staff.query.filter_by(email=user.email).first()
    return staff


def resolve_assigned_staff_id(value):
    if value in (None, ''):
        return None

    try:
        staff_id = int(value)
    except (TypeError, ValueError):
        raise ValueError('Assigned staff ID must be a valid registered staff ID')

    staff = Staff.query.filter_by(id=staff_id, blacklist=False).first()
    if not staff:
        raise ValueError('Assigned staff must be an existing active staff member')
    return staff.id


def serialize_booking(booking):
    trek = Trek.query.get(booking.trek_id)
    user = User.query.get(booking.user_id)
    return {
        "id": booking.id,
        "trek_id": booking.trek_id,
        "trek_name": trek.name if trek else None,
        "user_id": booking.user_id,
        "user_name": user.name if user else None,
        "booking_date": booking.booking_date.strftime("%Y-%m-%d %H:%M:%S") if booking.booking_date else None,
        "status": booking.status,
        "completion_date": booking.completion_date.strftime("%Y-%m-%d %H:%M:%S") if booking.completion_date else None,
        "completion_details": booking.completion_details,
    }


@app.route("/api")
def hello_world():
    return "print"



@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return jsonify({"message": "Email and password are required"}), 400

    if User.query.filter_by(email=email).first() or Staff.query.filter_by(email=email).first():
        return jsonify({"message": "Email already exists"}), 400

    new_user = User(
        name=data.get("username", "Trekker"),
        email=email,
        password=generate_password_hash(password),
        phone_number=data.get("phone_number"),
        role="user"
    )

    db.session.add(new_user)
    db.session.commit()
    return jsonify({"message": "User created successfully"}), 201


@app.route("/api/staff", methods=["POST"])
@role_required("admin")
def create_staff(current_user):
    data = request.get_json() or {}
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not name or not email or not password:
        return jsonify({"message": "Name, email, and password are required"}), 400

    created = create_staff_account(name, email, password, data.get("phone_number"))
    if not created:
        return jsonify({"message": "Staff with this email already exists"}), 400

    user, staff = created
    return jsonify({
        "message": "Staff created successfully",
        "staff": {"id": staff.id, "name": staff.name, "email": staff.email, "role": user.role}
    }), 201


@app.route("/api/profile", methods=["GET"])
@jwt_required()
def profile():
    user = get_current_user()
    if not user:
        return jsonify({"message": "User not found"}), 404

    return jsonify({
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "phone_number": user.phone_number,
        "blacklist": user.blacklist,
    })


@app.route("/api/profile", methods=["PUT"])
@jwt_required()
def update_profile():
    user = get_current_user()
    if not user:
        return jsonify({"message": "User not found"}), 404

    data = request.get_json() or {}
    requested_email = data.get("email", user.email)
    existing_user = User.query.filter(User.email == requested_email, User.id != user.id).first()
    if existing_user:
        return jsonify({"message": "Email already exists"}), 400
    user.name = data.get("name", user.name)
    user.email = requested_email
    user.phone_number = data.get("phone_number", user.phone_number)
    db.session.commit()
    return jsonify({"message": "Profile updated successfully", "user": serialize_user(user)})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required"}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"success": False, "message": "User not found"}), 401

    if not check_password_hash(user.password, password):
        return jsonify({"success": False, "message": "Incorrect password"}), 401

    if user.blacklist:
        return jsonify({"success": False, "message": "This account is deactivated"}), 403

    if user.role not in {"admin", "staff", "user"}:
        return jsonify({"success": False, "message": "Unauthorized role"}), 403

    access_token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify({
        "success": True,
        "message": "Login successful",
        "token": access_token,
        "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role},
        "redirect_to": get_dashboard_route(user.role)
    }), 200


@app.route("/api/treks", methods=["GET"])
def get_treks():
    difficulty = request.args.get("difficulty", "").strip()
    location = request.args.get("location", "").strip()
    duration = request.args.get("duration", "").strip()
    cache_key = f"treks:{difficulty}:{location}:{duration}"

    cached = get_cached_json(cache_key)
    if cached is not None:
        return jsonify(cached)

    query = Trek.query.filter(Trek.status.in_(["Open", "Approved"]))
    if difficulty:
        query = query.filter(Trek.difficulty.ilike(f"%{difficulty}%"))
    if location:
        query = query.filter(Trek.location.ilike(f"%{location}%"))
    if duration and duration.isdigit():
        query = query.filter(Trek.duration <= int(duration))

    treks = query.all()
    payload = [serialize_trek(trek) for trek in treks]
    cache_json(cache_key, payload, ttl_seconds=180)
    return jsonify(payload)


@app.route("/api/user/dashboard", methods=["GET"])
@jwt_required()
def user_dashboard():
    user = get_current_user()
    if not user:
        return jsonify({"message": "User not found"}), 404

    bookings = Booking.query.filter_by(user_id=user.id).all()
    booked_treks = [serialize_booking(booking) for booking in bookings]
    available_treks = [
        serialize_trek(trek)
        for trek in Trek.query.filter(Trek.status.in_(["Open", "Approved"])).all()
    ]

    return jsonify({
        "user": serialize_user(user),
        "bookings": booked_treks,
        "available_treks": available_treks,
    })


@app.route("/api/user/bookings", methods=["GET"])
@jwt_required()
def user_bookings():
    user = get_current_user()
    if not user:
        return jsonify({"message": "User not found"}), 404

    bookings = Booking.query.filter_by(user_id=user.id).order_by(Booking.id.desc()).all()
    return jsonify([serialize_booking(booking) for booking in bookings])


@app.route("/api/user/bookings/<int:booking_id>/cancel", methods=["POST"])
@jwt_required()
def cancel_user_booking(booking_id):
    user = get_current_user()
    if not user:
        return jsonify({"message": "User not found"}), 404

    booking = Booking.query.filter_by(id=booking_id, user_id=user.id).first()
    if not booking:
        return jsonify({"message": "Booking not found"}), 404
    if booking.status != "Booked":
        return jsonify({"message": "Only active bookings can be cancelled"}), 400

    booking.status = "Cancelled"
    db.session.commit()
    return jsonify({"message": "Booking cancelled successfully", "booking": serialize_booking(booking)})


@app.route("/api/user/bookings", methods=["POST"])
@jwt_required()
def book_trek():
    user = get_current_user()
    if not user:
        return jsonify({"message": "User not found"}), 404

    data = request.get_json() or {}
    trek_id = data.get("trek_id")
    if not trek_id:
        return jsonify({"message": "Trek ID is required"}), 400

    trek = Trek.query.get(trek_id)
    if not trek:
        return jsonify({"message": "Trek not found"}), 404

    if user.blacklist:
        return jsonify({"message": "You are not allowed to book treks"}), 403

    if trek.status.lower() != "open":
        return jsonify({"message": "Booking is only allowed when trek status is Open"}), 400

    active_bookings = Booking.query.filter_by(trek_id=trek.id).filter(Booking.status.in_(["Booked", "Completed"])).count()
    if active_bookings >= trek.total_slots:
        return jsonify({"message": "No slots available for this trek"}), 400

    existing = Booking.query.filter_by(user_id=user.id, trek_id=trek.id).filter(Booking.status.in_(["Booked", "Completed"])).first()
    if existing:
        return jsonify({"message": "You have already booked this trek"}), 400

    booking = Booking(
        trek_id=trek.id,
        user_id=user.id,
        booking_date=datetime.now(),
        status="Booked"
    )
    db.session.add(booking)
    db.session.commit()
    invalidate_cache('treks:*')

    return jsonify({"message": "Trek booked successfully", "booking": serialize_booking(booking)}), 201


@app.route("/api/staff/dashboard", methods=["GET"])
@role_required("staff")
def staff_dashboard(current_user):
    staff = get_staff_profile(current_user)
    if not staff:
        return jsonify({"message": "Staff profile not found"}), 404

    assigned_treks = Trek.query.filter_by(assigned_staff_id=staff.id).all()
    registered_users = []
    for trek in assigned_treks:
        trek_bookings = Booking.query.filter_by(trek_id=trek.id).all()
        for booking in trek_bookings:
            user = User.query.get(booking.user_id)
            if user and user not in registered_users:
                registered_users.append(user)

    return jsonify({
        "staff": serialize_staff(staff),
        "counts": {
            "assigned_treks": len(assigned_treks),
            "registered_trekkers": len(registered_users),
        },
        "treks": [serialize_trek(trek) for trek in assigned_treks],
    })


@app.route("/api/staff/treks", methods=["GET"])
@role_required("staff")
def staff_treks(current_user):
    staff = get_staff_profile(current_user)
    if not staff:
        return jsonify({"message": "Staff profile not found"}), 404

    treks = Trek.query.filter_by(assigned_staff_id=staff.id).all()
    return jsonify([serialize_trek(trek) for trek in treks])


@app.route("/api/staff/treks/<int:trek_id>", methods=["GET"])
@role_required("staff")
def staff_trek_detail(current_user, trek_id):
    staff = get_staff_profile(current_user)
    if not staff:
        return jsonify({"message": "Staff profile not found"}), 404

    trek = Trek.query.filter_by(id=trek_id, assigned_staff_id=staff.id).first()
    if not trek:
        return jsonify({"message": "Trek not found or not assigned to you"}), 404

    bookings = Booking.query.filter_by(trek_id=trek.id).all()
    participants = []
    for booking in bookings:
        user = User.query.get(booking.user_id)
        if user:
            participants.append({
                "booking_id": booking.id,
                "user_id": user.id,
                "name": user.name,
                "email": user.email,
                "status": booking.status,
            })

    return jsonify({"trek": serialize_trek(trek), "participants": participants})


@app.route("/api/staff/treks/<int:trek_id>", methods=["PUT"])
@role_required("staff")
def staff_update_trek(current_user, trek_id):
    staff = get_staff_profile(current_user)
    if not staff:
        return jsonify({"message": "Staff profile not found"}), 404

    trek = Trek.query.filter_by(id=trek_id, assigned_staff_id=staff.id).first()
    if not trek:
        return jsonify({"message": "Trek not found or not assigned to you"}), 404

    data = request.get_json() or {}
    if "total_slots" in data:
        trek.total_slots = int(data["total_slots"])
    if "status" in data:
        allowed_statuses = {"Pending", "Approved", "Open", "Closed", "Ongoing", "Completed"}
        if data["status"] not in allowed_statuses:
            return jsonify({"message": "Invalid trek status"}), 400
        if "total_slots" in data:
            active_bookings = Booking.query.filter_by(trek_id=trek.id).filter(
                Booking.status.in_(["Booked", "Completed"])
            ).count()
            if int(data["total_slots"]) < active_bookings:
                return jsonify({"message": "Available slots cannot be less than current bookings"}), 400
        trek.status = data["status"]
    if "start_date" in data:
        trek.start_date = datetime.strptime(data["start_date"], "%Y-%m-%d").date()
    if "end_date" in data:
        trek.end_date = datetime.strptime(data["end_date"], "%Y-%m-%d").date()

    db.session.commit()
    invalidate_cache('treks:*')
    return jsonify({"message": "Trek updated successfully", "trek": serialize_trek(trek)})


@app.route("/api/staff/treks/<int:trek_id>/participants", methods=["GET"])
@role_required("staff")
def staff_participants(current_user, trek_id):
    staff = get_staff_profile(current_user)
    if not staff:
        return jsonify({"message": "Staff profile not found"}), 404

    trek = Trek.query.filter_by(id=trek_id, assigned_staff_id=staff.id).first()
    if not trek:
        return jsonify({"message": "Trek not found or not assigned to you"}), 404

    bookings = Booking.query.filter_by(trek_id=trek.id).all()
    participants = []
    for booking in bookings:
        user = User.query.get(booking.user_id)
        if user:
            participants.append({
                "booking_id": booking.id,
                "user_id": user.id,
                "name": user.name,
                "email": user.email,
                "status": booking.status,
            })

    return jsonify(participants)


@app.route("/api/staff/treks/<int:trek_id>/participants/<int:booking_id>", methods=["PUT"])
@role_required("staff")
def staff_update_participant_status(current_user, trek_id, booking_id):
    staff = get_staff_profile(current_user)
    if not staff:
        return jsonify({"message": "Staff profile not found"}), 404

    trek = Trek.query.filter_by(id=trek_id, assigned_staff_id=staff.id).first()
    if not trek:
        return jsonify({"message": "Trek not found or not assigned to you"}), 404

    booking = Booking.query.filter_by(id=booking_id, trek_id=trek.id).first()
    if not booking:
        return jsonify({"message": "Booking not found"}), 404

    data = request.get_json() or {}
    new_status = data.get("status", booking.status)
    if new_status not in {"Booked", "Cancelled", "Completed"}:
        return jsonify({"message": "Invalid booking status"}), 400

    booking.status = new_status
    if new_status == "Completed":
        booking.completion_date = datetime.now()
        booking.completion_details = data.get("completion_details", "Completed successfully")
    elif new_status == "Cancelled":
        booking.completion_date = None
        booking.completion_details = data.get("completion_details", "Cancelled")

    db.session.commit()
    return jsonify({"message": "Participant status updated", "booking": serialize_booking(booking)})


@app.route("/api/admin/dashboard", methods=["GET"])
@role_required("admin")
def admin_dashboard(current_user):
    treks = Trek.query.all()
    users = User.query.filter_by(role="user").all()
    staff_members = Staff.query.all()
    bookings = Booking.query.all()

    return jsonify({
        "counts": {
            "treks": len(treks),
            "users": len(users),
            "staff": len(staff_members),
            "bookings": len(bookings),
            "pending_treks": sum(1 for trek in treks if trek.status.lower() == "pending"),
            "active_treks": sum(
                1 for trek in treks if trek.status.lower() in {"approved", "open"}
            )
        }
    })


@app.route("/api/admin/treks", methods=["GET"])
@role_required("admin")
def admin_get_treks(current_user):
    query = request.args.get("q", "").strip()
    base_query = Trek.query

    if query:
        like_query = f"%{query}%"
        if query.isdigit():
            base_query = base_query.filter(or_(Trek.id == int(query), Trek.name.ilike(like_query), Trek.location.ilike(like_query)))
        else:
            base_query = base_query.filter(or_(Trek.name.ilike(like_query), Trek.location.ilike(like_query)))

    treks = base_query.order_by(Trek.id.desc()).all()
    return jsonify([serialize_trek(trek) for trek in treks])


@app.route("/api/admin/treks", methods=["POST"])
@role_required("admin")
def create_trek(current_user):
    data = request.get_json() or {}
    if not data.get("name") or not data.get("location") or not data.get("difficulty"):
        return jsonify({"message": "Name, location, and difficulty are required"}), 400

    start_date = data.get("start_date")
    end_date = data.get("end_date")
    if start_date and end_date:
        start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
        end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
    else:
        return jsonify({"message": "Start date and end date are required"}), 400

    status = data.get("status", "Pending")
    if status not in {"Pending", "Approved", "Open", "Closed", "Ongoing", "Completed"}:
        return jsonify({"message": "Invalid trek status"}), 400

    try:
        assigned_staff_id = resolve_assigned_staff_id(data.get("assigned_staff_id"))
        new_trek = Trek(
            name=data["name"],
            location=data["location"],
            difficulty=data["difficulty"],
            duration=int(data.get("duration", 0)),
            description=data.get("description"),
            total_slots=int(data.get("total_slots", 0)),
            assigned_staff_id=assigned_staff_id,
            status=status,
            start_date=start_date,
            end_date=end_date
        )
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    db.session.add(new_trek)
    db.session.commit()
    invalidate_cache('treks:*')
    return jsonify({"message": "Trek created successfully", "trek": serialize_trek(new_trek)}), 201


@app.route("/api/admin/treks/<int:trek_id>", methods=["PUT"])
@role_required("admin")
def update_trek(current_user, trek_id):
    trek = Trek.query.get(trek_id)
    if not trek:
        return jsonify({"message": "Trek not found"}), 404

    data = request.get_json() or {}
    trek.name = data.get("name", trek.name)
    trek.location = data.get("location", trek.location)
    trek.difficulty = data.get("difficulty", trek.difficulty)
    trek.duration = int(data.get("duration", trek.duration))
    trek.description = data.get("description", trek.description)
    trek.total_slots = int(data.get("total_slots", trek.total_slots))
    if "assigned_staff_id" in data:
        try:
            trek.assigned_staff_id = resolve_assigned_staff_id(data["assigned_staff_id"])
        except ValueError as error:
            return jsonify({"message": str(error)}), 400
    status = data.get("status", trek.status)
    if status not in {"Pending", "Approved", "Open", "Closed", "Ongoing", "Completed"}:
        return jsonify({"message": "Invalid trek status"}), 400
    trek.status = status

    if data.get("start_date"):
        trek.start_date = datetime.strptime(data["start_date"], "%Y-%m-%d").date()
    if data.get("end_date"):
        trek.end_date = datetime.strptime(data["end_date"], "%Y-%m-%d").date()

    db.session.commit()
    return jsonify({"message": "Trek updated successfully", "trek": serialize_trek(trek)})


@app.route("/api/admin/treks/<int:trek_id>", methods=["DELETE"])
@role_required("admin")
def delete_trek(current_user, trek_id):
    trek = Trek.query.get(trek_id)
    if not trek:
        return jsonify({"message": "Trek not found"}), 404

    db.session.delete(trek)
    db.session.commit()
    invalidate_cache('treks:*')
    return jsonify({"message": "Trek removed successfully"})


@app.route("/api/admin/users", methods=["GET"])
@role_required("admin")
def admin_get_users(current_user):
    query = request.args.get("q", "").strip()
    base_query = User.query.filter_by(role="user")

    if query:
        like_query = f"%{query}%"
        if query.isdigit():
            base_query = base_query.filter(or_(User.id == int(query), User.name.ilike(like_query), User.email.ilike(like_query)))
        else:
            base_query = base_query.filter(or_(User.name.ilike(like_query), User.email.ilike(like_query)))

    users = base_query.order_by(User.id.desc()).all()
    return jsonify([serialize_user(user) for user in users])


@app.route("/api/admin/staff", methods=["GET"])
@role_required("admin")
def admin_get_staff(current_user):
    query = request.args.get("q", "").strip()
    base_query = Staff.query

    if query:
        like_query = f"%{query}%"
        if query.isdigit():
            base_query = base_query.filter(or_(Staff.id == int(query), Staff.name.ilike(like_query), Staff.email.ilike(like_query)))
        else:
            base_query = base_query.filter(or_(Staff.name.ilike(like_query), Staff.email.ilike(like_query)))

    staff_members = base_query.order_by(Staff.id.desc()).all()
    return jsonify([serialize_staff(staff) for staff in staff_members])


@app.route("/api/admin/staff", methods=["POST"])
@role_required("admin")
def admin_create_staff(current_user):
    data = request.get_json() or {}
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not name or not email or not password:
        return jsonify({"message": "Name, email, and password are required"}), 400

    created = create_staff_account(name, email, password, data.get("phone_number"))
    if not created:
        return jsonify({"message": "Staff with this email already exists"}), 400

    user, staff = created
    return jsonify({"message": "Staff created successfully", "staff": serialize_staff(staff)})


@app.route("/api/admin/staff/<int:staff_id>", methods=["PUT"])
@role_required("admin")
def admin_update_staff(current_user, staff_id):
    staff = Staff.query.get(staff_id)
    if not staff:
        return jsonify({"message": "Staff not found"}), 404

    data = request.get_json() or {}
    original_email = staff.email
    requested_email = data.get("email", staff.email)
    duplicate_staff = Staff.query.filter(
        Staff.email == requested_email,
        Staff.id != staff.id
    ).first()
    duplicate_user = User.query.filter(
        User.email == requested_email,
        User.email != original_email
    ).first()
    if duplicate_staff or duplicate_user:
        return jsonify({"message": "Email already exists"}), 400

    staff.name = data.get("name", staff.name)
    staff.email = requested_email
    staff.phone_number = data.get("phone_number", staff.phone_number)
    staff.role = data.get("role", staff.role)

    user = User.query.filter_by(email=original_email).first()
    if user:
        user.name = staff.name
        user.email = staff.email
        user.phone_number = staff.phone_number
        if data.get("password"):
            user.password = generate_password_hash(data["password"])
        user.role = "staff"

    db.session.commit()
    return jsonify({"message": "Staff updated successfully", "staff": serialize_staff(staff)})


@app.route("/api/admin/staff/<int:staff_id>", methods=["DELETE"])
@role_required("admin")
def admin_delete_staff(current_user, staff_id):
    staff = Staff.query.get(staff_id)
    if not staff:
        return jsonify({"message": "Staff not found"}), 404

    user = User.query.filter_by(email=staff.email).first()
    if user:
        db.session.delete(user)
    db.session.delete(staff)
    db.session.commit()
    return jsonify({"message": "Staff removed successfully"})


@app.route("/api/admin/users/<int:user_id>/blacklist", methods=["POST"])
@role_required("admin")
def toggle_user_blacklist(current_user, user_id):
    user = User.query.get(user_id)
    if not user:
        return jsonify({"message": "User not found"}), 404

    data = request.get_json() or {}
    user.blacklist = data.get("blacklist", not user.blacklist)
    db.session.commit()
    return jsonify({"message": "User status updated", "user": serialize_user(user)})


@app.route("/api/admin/staff/<int:staff_id>/blacklist", methods=["POST"])
@role_required("admin")
def toggle_staff_blacklist(current_user, staff_id):
    staff = Staff.query.get(staff_id)
    if not staff:
        return jsonify({"message": "Staff not found"}), 404

    data = request.get_json() or {}
    staff.blacklist = data.get("blacklist", not staff.blacklist)
    db.session.commit()
    return jsonify({"message": "Staff status updated", "staff": serialize_staff(staff)})


@app.route("/api/admin/bookings", methods=["GET"])
@role_required("admin")
def admin_get_bookings(current_user):
    query = request.args.get("q", "").strip()
    base_query = Booking.query

    if query:
        like_query = f"%{query}%"
        if query.isdigit():
            base_query = base_query.filter(or_(Booking.id == int(query), Booking.trek_id == int(query), Booking.user_id == int(query)))

    bookings = base_query.order_by(Booking.id.desc()).all()
    return jsonify([serialize_booking(booking) for booking in bookings])


@app.route("/api/public/analytics", methods=["GET"])
def public_analytics():
    treks = Trek.query.all()
    bookings = Booking.query.all()
    popular_treks = []
    for trek in treks:
        count = Booking.query.filter_by(trek_id=trek.id).filter(Booking.status != 'Cancelled').count()
        popular_treks.append({'name': trek.name, 'participants': count})
    popular_treks.sort(key=lambda item: item['participants'], reverse=True)

    monthly_trends = []
    for month in ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']:
        count = sum(1 for booking in bookings if booking.booking_date and booking.booking_date.strftime('%b') == month)
        monthly_trends.append({'month': month, 'participants': count})

    return jsonify({
        'popular_treks': popular_treks[:4],
        'monthly_trends': monthly_trends,
        'total_treks': len(treks),
        'total_bookings': len(bookings),
    })


@app.route("/api/admin/reports", methods=["GET"])
@role_required("admin")
def admin_reports(current_user):
    treks = Trek.query.all()
    staff_members = Staff.query.all()
    bookings = Booking.query.all()
    pending = sum(1 for trek in treks if trek.status.lower() == "pending")
    active = sum(1 for trek in treks if trek.status.lower() in {"approved", "open"})
    completed = sum(1 for trek in treks if trek.status.lower() == "completed")
    popular_treks = []
    for trek in treks:
        participants = Booking.query.filter_by(trek_id=trek.id).filter(
            Booking.status != 'Cancelled'
        ).count()
        popular_treks.append({
            "name": trek.name,
            "participants": participants,
        })
    popular_treks.sort(key=lambda item: item["participants"], reverse=True)

    monthly_trends = []
    for month in range(1, 13):
        participants = sum(
            1 for booking in bookings
            if booking.booking_date and booking.booking_date.month == month
        )
        monthly_trends.append({
            "month": datetime(2000, month, 1).strftime("%b"),
            "participants": participants,
        })

    return jsonify({
        "status_summary": {
            "pending": pending,
            "active": active,
            "completed": completed,
        },
        "staff_load": [
            {"id": staff.id, "name": staff.name, "assigned_treks": len(staff.assigned_treks)}
            for staff in staff_members
        ],
        "booking_status": {
            "total": len(bookings),
            "booked": sum(1 for booking in bookings if booking.status.lower() == "booked"),
            "cancelled": sum(1 for booking in bookings if booking.status.lower() == "cancelled"),
            "completed": sum(1 for booking in bookings if booking.status.lower() == "completed")
        },
        "popular_treks": popular_treks[:4],
        "monthly_trends": monthly_trends,
    })


@app.route("/api/admin/reminders", methods=["POST"])
@role_required("admin")
def trigger_reminders(current_user):
    task = send_upcoming_trek_reminders.delay()
    return jsonify({'message': 'Reminder job started', 'task_id': task.id})


@app.route("/api/admin/reports/trigger", methods=["POST"])
@role_required("admin")
def trigger_monthly_report(current_user):
    task = generate_monthly_admin_report.delay()
    return jsonify({'message': 'Monthly report job started', 'task_id': task.id})


@app.route("/api/user/export-history", methods=["POST"])
@jwt_required()
def trigger_history_export():
    user = get_current_user()
    if not user:
        return jsonify({'message': 'User not found'}), 404

    task = export_user_trek_history.delay(user.id)
    return jsonify({'message': 'Export job started', 'task_id': task.id})


@app.route("/api/tasks/<task_id>", methods=["GET"])
@jwt_required()
def get_task_status(task_id):
    from celery.result import AsyncResult
    result = AsyncResult(task_id, app=celery)
    return jsonify({
        'task_id': task_id,
        'state': result.state,
        'result': result.result if result.ready() else None,
    })


@app.route("/api/user/export-history/<task_id>/download", methods=["GET"])
@jwt_required()
def download_history_export(task_id):
    user = get_current_user()
    if not user:
        return jsonify({'message': 'User not found'}), 404

    from celery.result import AsyncResult
    result = AsyncResult(task_id, app=celery)
    if not result.successful():
        return jsonify({'message': 'Export is not ready'}), 409

    export_result = result.result or {}
    if export_result.get('user_id') != user.id:
        return jsonify({'message': 'Forbidden'}), 403

    csv_path = export_result.get('csv_path')
    export_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'exports'))
    if not csv_path or not os.path.isfile(csv_path):
        return jsonify({'message': 'Export file not found'}), 404
    if os.path.commonpath([export_dir, os.path.abspath(csv_path)]) != export_dir:
        return jsonify({'message': 'Invalid export file'}), 400

    return send_file(csv_path, as_attachment=True, download_name='trek-history.csv')


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
