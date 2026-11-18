from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(50), nullable=False, default='user')
    phone_number = db.Column(db.String(20), nullable=True)
    bookings = db.relationship('Booking', back_populates='user', lazy=True)
    blacklist = db.Column(db.Boolean, nullable=False, default=False)

    def __repr__(self):
        return f'<User {self.name}>'
    
class Trek(db.Model):
    __tablename__ = 'treks'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    location = db.Column(db.String(100), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text, nullable=True)
    total_slots = db.Column(db.Integer, nullable=False)
    assigned_staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=True)
    status = db.Column(db.String(50), nullable=False, default='Pending')
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    bookings = db.relationship(
        'Booking',
        back_populates='trek',
        lazy=True,
        cascade='all, delete-orphan'
    )

    def __repr__(self):
        return f'<Trek {self.name}>'
class Booking(db.Model):
    __tablename__ = 'bookings'
    id = db.Column(db.Integer, primary_key=True)
    trek_id = db.Column(db.Integer, db.ForeignKey('treks.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    booking_date = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(50), nullable=False, default='Booked')
    completion_date = db.Column(db.DateTime, nullable=True)
    completion_details = db.Column(db.Text, nullable=True)

    trek = db.relationship('Trek', back_populates='bookings', lazy=True)
    user = db.relationship('User', back_populates='bookings', lazy=True)

    def __repr__(self):
        return f'<Booking {self.id} for Trek {self.trek_id}>'
class Staff(db.Model):
    __tablename__ = 'staff'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    phone_number = db.Column(db.String(20), nullable=True)
    role = db.Column(db.String(50), nullable=False)
    assigned_treks = db.relationship('Trek', backref='assigned_staff', lazy=True)
    blacklist = db.Column(db.Boolean, nullable=False, default=False)

    def __repr__(self):
        return f'<Staff {self.name}>'

class BackgroundJob(db.Model):
    """Tracks asynchronous jobs and their owner independently of Celery's result backend."""
    __tablename__ = 'background_jobs'

    task_id = db.Column(db.String(64), primary_key=True)
    job_type = db.Column(db.String(40), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    status = db.Column(db.String(20), nullable=False, default='queued', index=True)
    output_file = db.Column(db.Text, nullable=True)
    result_json = db.Column(db.Text, nullable=True)
    error = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship('User', lazy=True)

    def __repr__(self):
        return f'<BackgroundJob {self.task_id} ({self.job_type})>'
