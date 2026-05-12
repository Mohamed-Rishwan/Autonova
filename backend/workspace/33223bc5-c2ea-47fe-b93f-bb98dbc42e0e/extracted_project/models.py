from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    role = db.Column(db.String(50), nullable=False)  # ADMIN, DOCTOR, PATIENT

class Doctor(User):
    __tablename__ = 'doctor'
    id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    qualification = db.Column(db.String(100))
    specialist = db.Column(db.String(100))

    def __init__(self, name, qualification, specialist, email, password, role):
        self.name = name
        self.qualification = qualification
        self.specialist = specialist
        self.email = email
        self.password = password
        self.role = role

class Patient(User):
    __tablename__ = 'patient'
    id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    fullname = db.Column(db.String(100))
    address = db.Column(db.String(200))
    phone = db.Column(db.String(20))

    def __init__(self, fullname, address, phone, email, password, role):
        self.fullname = fullname
        self.address = address
        self.phone = phone
        self.email = email
        self.password = password
        self.role = role

class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctor.id'))
    date = db.Column(db.String(50))
    diseases = db.Column(db.String(255))
    status = db.Column(db.String(50), default='Pending')
    patient = db.relationship('Patient', backref='appointments', lazy=True)
    doctor = db.relationship('Doctor', backref='appointments', lazy=True)

class Specialist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)