from functools import wraps
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import csv
import html
import json
import os
import uuid

import requests
from celery import Celery
from celery.schedules import crontab
from dotenv import load_dotenv
from flask import Flask, request, jsonify, send_file
from redis import Redis
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from flask_mail import Mail, Message
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash, check_password_hash

from models.database import db, Trek, Booking, Staff, User, BackgroundJob

load_dotenv()

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///trekking.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'iitmadrasbsprojecttttttttt')
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'iitmadrasbsprojecttttttttt')

# MailHog is the local default. Override these values when using a real SMTP provider.
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', '127.0.0.1')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 1025))
app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'false').lower() == 'true'
app.config['MAIL_USE_SSL'] = os.environ.get('MAIL_USE_SSL', 'false').lower() == 'true'
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME') or None
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD') or None
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'noreply@trekking.local')
app.config['MAIL_SUPPRESS_SEND'] = os.environ.get('MAIL_SUPPRESS_SEND', 'false').lower() == 'true'

CORS(app, origins=os.environ.get('CORS_ORIGINS', 'http://localhost:5173').split(','))

db.init_app(app)
jwt = JWTManager(app)
mail = Mail(app)

REDIS_URL = os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379/0')
redis_client = Redis.from_url(REDIS_URL, decode_responses=True)

celery = Celery(
    'trekking_management',
    broker=os.environ.get('CELERY_BROKER_URL', REDIS_URL),
    backend=os.environ.get('CELERY_RESULT_BACKEND', REDIS_URL),
)
celery.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone=os.environ.get('APP_TIMEZONE', 'Asia/Kolkata'),
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    result_expires=60 * 60 * 24 * 7,
    beat_schedule={
        'daily-upcoming-trek-reminders': {
            'task': 'app.send_upcoming_trek_reminders',
            'schedule': crontab(minute=0, hour=9),
        },
        'monthly-admin-report': {
            'task': 'app.generate_monthly_admin_report',
            'schedule': crontab(minute=15, hour=9, day_of_month=1),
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



def role_required(*allowed_roles):
    def wrapper(fn):
        @wraps(fn)
        @jwt_required()
        def decorated(*args, **kwargs):
            user = get_current_user()
            if not user or user.blacklist or user.role not in allowed_roles:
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


def _local_now():
    return datetime.now(ZoneInfo(os.environ.get('APP_TIMEZONE', 'Asia/Kolkata')))


def _ensure_background_job(task_id, job_type, user_id=None):
    job = BackgroundJob.query.filter_by(task_id=task_id).first()
    if not job:
        job = BackgroundJob(
            task_id=task_id,
            job_type=job_type,
            user_id=user_id,
            status='queued',
        )
        db.session.add(job)
        db.session.commit()
    return job


def _update_background_job(task_id, status, output_file=None, result=None, error=None):
    job = BackgroundJob.query.filter_by(task_id=task_id).first()
    if not job:
        return
    job.status = status
    if output_file is not None:
        job.output_file = output_file
    if result is not None:
        job.result_json = json.dumps(result, default=str)
    if error is not None:
        job.error = str(error)[:2000]
    if status in {'completed', 'failed'}:
        job.completed_at = datetime.utcnow()
    db.session.commit()


def send_notification(recipient, subject, body, channel=None):
    """Send through the configured channel. MailHog works without SMTP credentials."""
    channel = (channel or os.environ.get('DEFAULT_NOTIFICATION_CHANNEL', 'email')).lower()
    if channel == 'email':
        if not recipient:
            return {'channel': channel, 'status': 'skipped', 'reason': 'No email address'}
        try:
            message = Message(
                subject=subject,
                sender=app.config['MAIL_DEFAULT_SENDER'],
                recipients=[recipient],
                body=body,
            )
            mail.send(message)
            return {'channel': channel, 'status': 'sent'}
        except Exception as exc:
            app.logger.exception('Email notification failed')
            return {'channel': channel, 'status': 'failed', 'reason': str(exc)}

    if channel in {'gchat', 'slack', 'webhook'}:
        webhook_url = (
            os.environ.get('GCHAT_WEBHOOK_URL') if channel == 'gchat'
            else os.environ.get('NOTIFICATION_WEBHOOK_URL') or os.environ.get('GCHAT_WEBHOOK_URL')
        )
        if not webhook_url:
            return {'channel': channel, 'status': 'skipped', 'reason': 'Webhook URL is not configured'}
        try:
            response = requests.post(webhook_url, json={'text': body}, timeout=10)
            response.raise_for_status()
            return {'channel': channel, 'status': 'sent'}
        except Exception as exc:
            app.logger.exception('Webhook notification failed')
            return {'channel': channel, 'status': 'failed', 'reason': str(exc)}

    if channel == 'sms':
        sms_url = os.environ.get('SMS_WEBHOOK_URL')
        if not sms_url or not recipient:
            return {'channel': channel, 'status': 'skipped', 'reason': 'SMS endpoint or recipient is missing'}
        try:
            response = requests.post(sms_url, json={'to': recipient, 'message': body}, timeout=10)
            response.raise_for_status()
            return {'channel': channel, 'status': 'sent'}
        except Exception as exc:
            app.logger.exception('SMS notification failed')
            return {'channel': channel, 'status': 'failed', 'reason': str(exc)}

    return {'channel': channel, 'status': 'skipped', 'reason': 'Unsupported notification channel'}


@celery.task(bind=True, name='app.send_upcoming_trek_reminders')
def send_upcoming_trek_reminders(self):
    """Send one reminder per active booking for a trek starting in the next 3 days."""
    with app.app_context():
        task_id = self.request.id or str(uuid.uuid4())
        _ensure_background_job(task_id, 'trek_reminder')
        _update_background_job(task_id, 'running')
        try:
            today = _local_now().date()
            upcoming_treks = Trek.query.filter(
                Trek.start_date >= today,
                Trek.start_date <= today + timedelta(days=3),
                Trek.status.in_(['Open', 'Approved']),
            ).order_by(Trek.start_date.asc()).all()

            sent = 0
            skipped = 0
            failed = 0
            channel = os.environ.get('DEFAULT_NOTIFICATION_CHANNEL', 'email').lower()
            for trek in upcoming_treks:
                bookings = Booking.query.filter_by(trek_id=trek.id, status='Booked').all()
                for booking in bookings:
                    user = User.query.get(booking.user_id)
                    if not user:
                        continue
                    dedupe_key = f'trek-reminder:{today.isoformat()}:{trek.id}:{booking.id}'
                    claimed_reminder = False
                    try:
                        # Claim the reminder atomically so overlapping workers do not email twice.
                        claimed_reminder = bool(redis_client.set(
                            dedupe_key, 'sending', ex=60 * 60 * 48, nx=True
                        ))
                        if not claimed_reminder:
                            skipped += 1
                            continue
                    except Exception:
                        # If the optional claim is unavailable, still attempt notification.
                        claimed_reminder = False

                    recipient = user.phone_number if channel == 'sms' else user.email
                    subject = f'Reminder: {trek.name} starts soon'
                    days_until = (trek.start_date - today).days
                    day_text = 'today' if days_until == 0 else f'in {days_until} day(s)'
                    body = (
                        f'Hello {user.name},\n\nYour trek "{trek.name}" at {trek.location} '
                        f'starts {day_text} ({trek.start_date:%d %b %Y}). '
                        'Please review your booking and prepare for the trek.\n\nTrekking Management'
                    )
                    result = send_notification(recipient, subject, body, channel=channel)
                    if result and result.get('status') == 'sent':
                        sent += 1
                        if claimed_reminder:
                            try:
                                redis_client.set(dedupe_key, 'sent', ex=60 * 60 * 48)
                            except Exception:
                                pass
                    else:
                        failed += 1
                        if claimed_reminder:
                            # Allow another run to retry a failed notification on the same day.
                            try:
                                redis_client.delete(dedupe_key)
                            except Exception:
                                pass

            summary = {
                'sent': sent,
                'skipped': skipped,
                'failed': failed,
                'treks_checked': len(upcoming_treks),
                'date': today.isoformat(),
            }
            _update_background_job(task_id, 'completed', result=summary)
            return summary
        except Exception as exc:
            db.session.rollback()
            _update_background_job(task_id, 'failed', error=exc)
            raise


def _previous_month_range(today):
    first_of_current_month = today.replace(day=1)
    last_of_previous_month = first_of_current_month - timedelta(days=1)
    first_of_previous_month = last_of_previous_month.replace(day=1)
    return first_of_previous_month, last_of_previous_month


def _write_monthly_report_pdf(pdf_path, month_start, month_end, metrics):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    document = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    elements = [
        Paragraph('Monthly Trekking Activity Report', styles['Title']),
        Paragraph(f'Report period: {month_start:%d %b %Y} – {month_end:%d %b %Y}', styles['Normal']),
        Spacer(1, 18),
    ]
    kpi_table = Table([
        ['Treks conducted', 'Participants'],
        [str(metrics['treks_conducted']), str(metrics['participants'])],
    ], colWidths=[3.1 * inch, 3.1 * inch])
    kpi_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8eef5')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#26364a')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, 1), 18),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#ccd5df')),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#ccd5df')),
    ]))
    elements.extend([kpi_table, Spacer(1, 22), Paragraph('Most popular treks', styles['Heading2'])])
    popular_rows = [['Trek', 'Participants']]
    popular_rows.extend([
        [Paragraph(html.escape(item['name']), styles['BodyText']), str(item['participants'])]
        for item in metrics['popular_treks']
    ] or [['No trek bookings recorded for this period', '0']])
    popular_table = Table(popular_rows, colWidths=[5.3 * inch, 0.9 * inch], repeatRows=1)
    popular_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8eef5')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ALIGN', (1, 1), (1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#ccd5df')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    elements.append(popular_table)
    elements.extend([Spacer(1, 22), Paragraph('Upcoming booked treks', styles['Heading2'])])
    upcoming_rows = [['Trek', 'Start date', 'User', 'Status']]
    upcoming_rows.extend([
        [
            Paragraph(html.escape(item['trek_name']), styles['BodyText']),
            item['start_date'],
            Paragraph(html.escape(item['user_name']), styles['BodyText']),
            item['status'],
        ]
        for item in metrics['upcoming_bookings']
    ] or [['No future bookings recorded', '', '', '']])
    upcoming_table = Table(upcoming_rows, colWidths=[2.5 * inch, 1.2 * inch, 1.7 * inch, 0.9 * inch], repeatRows=1)
    upcoming_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8eef5')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#ccd5df')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(upcoming_table)
    document.build(elements)


@celery.task(bind=True, name='app.generate_monthly_admin_report')
def generate_monthly_admin_report(self):
    """Generate the previous month's HTML/PDF activity report and email it to admins."""
    with app.app_context():
        task_id = self.request.id or str(uuid.uuid4())
        _ensure_background_job(task_id, 'monthly_admin_report')
        _update_background_job(task_id, 'running')
        try:
            today = _local_now().date()
            month_start, month_end = _previous_month_range(today)

            # A trek is considered conducted when its status is Completed and its
            # end date falls inside the reporting month.
            conducted_treks = Trek.query.filter(
                Trek.status.ilike('completed'),
                Trek.end_date >= month_start,
                Trek.end_date <= month_end,
            ).order_by(Trek.end_date.asc()).all()
            conducted_ids = [trek.id for trek in conducted_treks]
            completed_bookings = Booking.query.filter(
                Booking.trek_id.in_(conducted_ids),
                Booking.status.ilike('completed'),
            ).all() if conducted_ids else []
            participant_count = len(completed_bookings)

            # Popularity is based on non-cancelled participants for treks whose
            # dates overlap the report period.
            treks_in_period = Trek.query.filter(
                Trek.start_date <= month_end,
                Trek.end_date >= month_start,
            ).all()
            popularity = []
            for trek in treks_in_period:
                participant_count_for_trek = Booking.query.filter(
                    Booking.trek_id == trek.id,
                    Booking.status.in_(['Booked', 'Completed']),
                ).count()
                popularity.append({'name': trek.name, 'participants': participant_count_for_trek})
            popularity.sort(key=lambda item: item['participants'], reverse=True)
            upcoming_bookings = Booking.query.join(Trek).filter(
                Booking.status.ilike('booked'),
                Trek.start_date >= today,
            ).order_by(Trek.start_date.asc(), Booking.id.asc()).all()
            upcoming_booking_rows = [
                {
                    'trek_name': booking.trek.name if booking.trek else '',
                    'start_date': booking.trek.start_date.isoformat() if booking.trek and booking.trek.start_date else '',
                    'user_name': booking.user.name if booking.user else '',
                    'status': booking.status,
                }
                for booking in upcoming_bookings
            ]

            metrics = {
                'treks_conducted': len(conducted_treks),
                'participants': participant_count,
                'popular_treks': popularity[:5],
                'upcoming_bookings': upcoming_booking_rows,
            }
            report_dir = os.path.join(os.path.dirname(__file__), 'reports')
            os.makedirs(report_dir, exist_ok=True)
            month_key = month_start.strftime('%Y_%m')
            html_path = os.path.join(report_dir, f'monthly_report_{month_key}.html')
            pdf_path = os.path.join(report_dir, f'monthly_report_{month_key}.pdf')

            popular_html = ''.join(
                f'<tr><td>{html.escape(item["name"])}</td><td>{item["participants"]}</td></tr>'
                for item in metrics['popular_treks']
            ) or '<tr><td colspan="2">No trek bookings recorded for this period</td></tr>'
            upcoming_html = ''.join(
                f'<tr><td>{html.escape(item["trek_name"])}</td><td>{item["start_date"]}</td>'
                f'<td>{html.escape(item["user_name"])}</td><td>{html.escape(item["status"])}</td></tr>'
                for item in metrics['upcoming_bookings']
            ) or '<tr><td colspan="4">No future bookings recorded</td></tr>'
            html_report = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Monthly Trekking Activity Report</title>
<style>body{{font-family:Arial,sans-serif;color:#26364a;margin:40px}}.kpis{{display:flex;gap:16px;margin:24px 0}}.kpi{{border:1px solid #d9e1ea;padding:18px;min-width:190px;border-radius:8px}}.value{{font-size:30px;font-weight:bold}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #d9e1ea;padding:10px;text-align:left}}th{{background:#eef2f7}}</style>
</head><body><h1>Monthly Trekking Activity Report</h1>
<p>Reporting period: {month_start:%d %b %Y} to {month_end:%d %b %Y}</p>
<div class="kpis"><div class="kpi">Treks conducted<div class="value">{metrics['treks_conducted']}</div></div>
<div class="kpi">Participants<div class="value">{metrics['participants']}</div></div></div>
<h2>Popular treks</h2><table><thead><tr><th>Trek</th><th>Participants</th></tr></thead><tbody>{popular_html}</tbody></table>
<h2>Upcoming booked treks</h2><table><thead><tr><th>Trek</th><th>Start date</th><th>User</th><th>Status</th></tr></thead><tbody>{upcoming_html}</tbody></table>
</body></html>'''
            with open(html_path, 'w', encoding='utf-8') as report_file:
                report_file.write(html_report)
            _write_monthly_report_pdf(pdf_path, month_start, month_end, metrics)

            email_status = 'skipped'
            admins = User.query.filter_by(role='admin').all()
            admin_emails = [admin.email for admin in admins if admin.email]
            if admin_emails:
                try:
                    message = Message(
                        subject=f'Monthly Trekking Activity Report - {month_start:%Y-%m}',
                        sender=app.config['MAIL_DEFAULT_SENDER'],
                        recipients=admin_emails,
                        body=(
                            f'The trekking activity report for {month_start:%B %Y} is ready. '
                            f'Treks conducted: {metrics["treks_conducted"]}; '
                            f'participants: {metrics["participants"]}. '
                            'The PDF report is attached. Sign in to the admin dashboard to view the HTML report.'
                        ),
                    )
                    message.attach(os.path.basename(html_path), 'text/html', html_report.encode('utf-8'))
                    with open(pdf_path, 'rb') as report_pdf:
                        message.attach(os.path.basename(pdf_path), 'application/pdf', report_pdf.read())
                    mail.send(message)
                    email_status = 'sent'
                except Exception:
                    app.logger.exception('Monthly report email failed')
                    email_status = 'failed'

            result = {
                'report_month': month_start.strftime('%Y-%m'),
                **metrics,
                'email_status': email_status,
            }
            _update_background_job(task_id, 'completed', output_file=pdf_path, result=result)
            return result
        except Exception as exc:
            db.session.rollback()
            _update_background_job(task_id, 'failed', error=exc)
            raise


def _safe_csv_value(value):
    """Reduce spreadsheet formula-injection risk for untrusted text fields."""
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


@celery.task(bind=True, name='app.export_user_trek_history')
def export_user_trek_history(self, user_id):
    """Build a user's CSV history and email a completion notice."""
    with app.app_context():
        task_id = self.request.id or str(uuid.uuid4())
        _ensure_background_job(task_id, 'trek_history_export', user_id=user_id)
        _update_background_job(task_id, 'running')
        try:
            user = User.query.get(user_id)
            if not user:
                raise ValueError('User not found')

            bookings = Booking.query.filter_by(user_id=user.id).order_by(Booking.id.desc()).all()
            export_dir = os.path.join(os.path.dirname(__file__), 'exports')
            os.makedirs(export_dir, exist_ok=True)
            csv_path = os.path.abspath(os.path.join(export_dir, f'user_{user.id}_history_{task_id}.csv'))
            with open(csv_path, 'w', newline='', encoding='utf-8-sig') as handle:
                writer = csv.writer(handle)
                writer.writerow([
                    'booking_id', 'user_id', 'trek_name', 'location', 'booking_status',
                    'booking_timing', 'start_date', 'end_date', 'booking_date',
                    'completion_date', 'completion_details',
                ])
                for booking in bookings:
                    trek = booking.trek
                    is_upcoming = (
                        booking.status.lower() == 'booked'
                        and trek is not None
                        and trek.start_date is not None
                        and trek.start_date >= _local_now().date()
                    )
                    row = [
                        booking.id,
                        user.id,
                        trek.name if trek else '',
                        trek.location if trek else '',
                        booking.status,
                        'Upcoming' if is_upcoming else 'Past',
                        trek.start_date.isoformat() if trek and trek.start_date else '',
                        trek.end_date.isoformat() if trek and trek.end_date else '',
                        booking.booking_date.strftime('%Y-%m-%d %H:%M:%S') if booking.booking_date else '',
                        booking.completion_date.strftime('%Y-%m-%d %H:%M:%S') if booking.completion_date else '',
                        booking.completion_details or '',
                    ]
                    writer.writerow([_safe_csv_value(value) for value in row])

            notification = send_notification(
                user.email,
                'Your trek history export is ready',
                (
                    f'Hello {user.name},\n\nYour trekking history CSV export is ready. '
                    'Sign in to your Trekking Management dashboard and use the Export History button '
                    'to download it.\n\nTrekking Management'
                ),
                channel='email',
            )
            result = {
                'user_id': user.id,
                'exported_rows': len(bookings),
                'email_status': notification.get('status', 'skipped') if notification else 'skipped',
            }
            _update_background_job(task_id, 'completed', output_file=csv_path, result=result)
            return result
        except Exception as exc:
            db.session.rollback()
            _update_background_job(task_id, 'failed', error=exc)
            raise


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
        "trek_start_date": trek.start_date.strftime("%Y-%m-%d") if trek and trek.start_date else None,
        "trek_end_date": trek.end_date.strftime("%Y-%m-%d") if trek and trek.end_date else None,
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
    invalidate_cache('treks:*')
    return jsonify({"message": "Trek updated successfully", "trek": serialize_trek(trek)})


@app.route("/api/admin/treks/<int:trek_id>", methods=["DELETE"])
@role_required("admin")
def delete_trek(current_user, trek_id):
    trek = Trek.query.get(trek_id)
    if not trek:
        return jsonify({"message": "Trek not found"}), 404

    try:
        Booking.query.filter_by(trek_id=trek.id).delete(synchronize_session=False)
        db.session.delete(trek)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"message": "Could not delete trek"}), 500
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
    linked_user = User.query.filter_by(email=staff.email).first()
    if linked_user:
        linked_user.blacklist = staff.blacklist
    db.session.commit()
    return jsonify({"message": "Staff status updated", "staff": serialize_staff(staff)})


@app.route("/api/admin/bookings", methods=["GET"])
@role_required("admin")
def admin_get_bookings(current_user):
    query = request.args.get("q", "").strip()
    base_query = Booking.query

    if query:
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
    upcoming_bookings = Booking.query.join(Trek).filter(
        Booking.status.ilike("booked"),
        Trek.start_date >= _local_now().date(),
    ).order_by(Trek.start_date.asc(), Booking.id.asc()).all()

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
        "upcoming_bookings": [
            {
                "id": booking.id,
                "trek_name": booking.trek.name if booking.trek else None,
                "start_date": booking.trek.start_date.isoformat() if booking.trek and booking.trek.start_date else None,
                "user_name": booking.user.name if booking.user else None,
                "status": booking.status,
            }
            for booking in upcoming_bookings
        ],
    })


def enqueue_background_task(job_type, task_function, args=None, user_id=None):
    task_id = str(uuid.uuid4())
    job = BackgroundJob(
        task_id=task_id,
        job_type=job_type,
        user_id=user_id,
        status='queued',
    )
    db.session.add(job)
    db.session.commit()
    try:
        task_function.apply_async(args=args or [], task_id=task_id)
    except Exception as exc:
        job.status = 'failed'
        job.error = str(exc)[:2000]
        job.completed_at = datetime.utcnow()
        db.session.commit()
        raise
    return task_id


@app.route('/api/admin/reminders', methods=['POST'])
@role_required('admin')
def trigger_reminders(current_user):
    try:
        task_id = enqueue_background_task('trek_reminder', send_upcoming_trek_reminders)
        return jsonify({'message': 'Reminder job queued', 'task_id': task_id}), 202
    except Exception:
        app.logger.exception('Could not queue reminder job')
        return jsonify({'message': 'Could not start reminder job. Check that Redis is running.'}), 503


@app.route('/api/admin/reports/trigger', methods=['POST'])
@role_required('admin')
def trigger_monthly_report(current_user):
    try:
        task_id = enqueue_background_task('monthly_admin_report', generate_monthly_admin_report)
        return jsonify({'message': 'Monthly report job queued', 'task_id': task_id}), 202
    except Exception:
        app.logger.exception('Could not queue monthly report job')
        return jsonify({'message': 'Could not start report job. Check that Redis is running.'}), 503


@app.route('/api/user/export-history', methods=['POST'])
@jwt_required()
def trigger_history_export():
    user = get_current_user()
    if not user:
        return jsonify({'message': 'User not found'}), 404
    try:
        task_id = enqueue_background_task(
            'trek_history_export',
            export_user_trek_history,
            args=[user.id],
            user_id=user.id,
        )
        return jsonify({'message': 'Export job queued. You will receive an email when it is ready.', 'task_id': task_id}), 202
    except Exception:
        app.logger.exception('Could not queue history export')
        return jsonify({'message': 'Could not start export. Check that Redis is running.'}), 503


@app.route('/api/tasks/<task_id>', methods=['GET'])
@jwt_required()
def get_task_status(task_id):
    user = get_current_user()
    if not user:
        return jsonify({'message': 'User not found'}), 404

    job = BackgroundJob.query.filter_by(task_id=task_id).first()
    if not job:
        return jsonify({'message': 'Job not found'}), 404
    if job.user_id is not None and job.user_id != user.id and user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403
    if job.user_id is None and user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    state_map = {
        'queued': 'PENDING',
        'running': 'STARTED',
        'completed': 'SUCCESS',
        'failed': 'FAILURE',
    }
    result = json.loads(job.result_json) if job.result_json else None
    return jsonify({
        'task_id': task_id,
        'job_type': job.job_type,
        'state': state_map.get(job.status, 'PENDING'),
        'status': job.status,
        'result': result,
        'error': job.error if job.status == 'failed' else None,
        'created_at': job.created_at.isoformat() if job.created_at else None,
        'completed_at': job.completed_at.isoformat() if job.completed_at else None,
    })


@app.route('/api/user/export-history/<task_id>/download', methods=['GET'])
@jwt_required()
def download_history_export(task_id):
    user = get_current_user()
    if not user:
        return jsonify({'message': 'User not found'}), 404

    job = BackgroundJob.query.filter_by(
        task_id=task_id,
        job_type='trek_history_export',
        user_id=user.id,
        status='completed',
    ).first()
    if not job:
        return jsonify({'message': 'Export is not ready or does not belong to this account'}), 404

    csv_path = os.path.abspath(job.output_file or '')
    export_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'exports'))
    if not job.output_file or not os.path.isfile(csv_path):
        return jsonify({'message': 'Export file not found'}), 404
    if os.path.commonpath([export_dir, csv_path]) != export_dir:
        return jsonify({'message': 'Invalid export file'}), 400

    return send_file(
        csv_path,
        as_attachment=True,
        download_name='trek-history.csv',
        mimetype='text/csv',
    )


@app.route('/api/admin/reports/monthly/<int:year>/<int:month>/<file_format>', methods=['GET'])
@role_required('admin')
def download_monthly_report(current_user, year, month, file_format):
    if month < 1 or month > 12 or file_format not in {'html', 'pdf'}:
        return jsonify({'message': 'Invalid report period or format'}), 400

    report_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'reports'))
    filename = f'monthly_report_{year}_{month:02d}.{file_format}'
    report_path = os.path.abspath(os.path.join(report_dir, filename))
    if os.path.commonpath([report_dir, report_path]) != report_dir or not os.path.isfile(report_path):
        return jsonify({'message': 'Report not found. Generate the monthly report first.'}), 404

    mimetype = 'application/pdf' if file_format == 'pdf' else 'text/html'
    return send_file(report_path, as_attachment=True, download_name=filename, mimetype=mimetype)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
