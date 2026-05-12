# GENERATED_FILE: tests/test_generated.py
import pytest
from app import app, db
from models import User, Doctor, Patient, Appointment, Specialist
from forms import LoginForm, RegisterForm, AddDoctorForm, AddSpecialistForm, BookAppointmentForm, UpdateAppointmentForm
import datetime

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///test.db'
    db.create_all()
    yield app.test_client()
    db.session.remove()
    db.drop_all()

def test_home_page(client):
    response = client.get('/')
    assert response.status_code == 302

def test_login_page(client):
    response = client.get('/login')
    assert response.status_code == 200

def test_register_page(client):
    response = client.get('/register')
    assert response.status_code == 200

def test_login(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    form = LoginForm(email='test@example.com', password='password')
    response = client.post('/login', data=form.data)
    assert response.status_code == 302

def test_register(client):
    form = RegisterForm(email='test@example.com', password='password', role='ADMIN')
    response = client.post('/register', data=form.data)
    assert response.status_code == 302

def test_add_doctor(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = AddDoctorForm(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password')
    response = client.post('/admin/add_doctor', data=form.data)
    assert response.status_code == 302

def test_add_specialist(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = AddSpecialistForm(name='Test Specialist')
    response = client.post('/admin/add_specialist', data=form.data)
    assert response.status_code == 302

def test_book_appointment(client):
    user = Patient(email='test@example.com', password='password', role='PATIENT', fullname='Test Patient', address='Test Address', phone='1234567890')
    db.session.add(user)
    db.session.commit()
    doctor = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password', role='DOCTOR')
    db.session.add(doctor)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = BookAppointmentForm(doctor=1, date='2024-01-01', diseases='Test Diseases')
    response = client.post('/patient/book_appointment', data=form.data)
    assert response.status_code == 302

def test_update_appointment(client):
    user = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password', role='DOCTOR')
    db.session.add(user)
    db.session.commit()
    patient = Patient(email='test@example.com', password='password', role='PATIENT', fullname='Test Patient', address='Test Address', phone='1234567890')
    db.session.add(patient)
    db.session.commit()
    appointment = Appointment(patient_id=1, doctor_id=1, date='2024-01-01', diseases='Test Diseases', status='Pending')
    db.session.add(appointment)
    db.session.commit()
    client.post('/login', data={'email': 'doctor@example.com', 'password': 'password'})
    form = UpdateAppointmentForm(status='Test Status')
    response = client.post('/doctor/update_appointment/1', data=form.data)
    assert response.status_code == 302

def test_login_invalid_email(client):
    form = LoginForm(email='invalid@example.com', password='password')
    response = client.post('/login', data=form.data)
    assert response.status_code == 200

def test_login_invalid_password(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    form = LoginForm(email='test@example.com', password='invalid')
    response = client.post('/login', data=form.data)
    assert response.status_code == 200

def test_register_invalid_email(client):
    form = RegisterForm(email='invalid', password='password', role='ADMIN')
    response = client.post('/register', data=form.data)
    assert response.status_code == 200

def test_register_invalid_password(client):
    form = RegisterForm(email='test@example.com', password='short', role='ADMIN')
    response = client.post('/register', data=form.data)
    assert response.status_code == 200

def test_add_doctor_invalid_name(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = AddDoctorForm(name='', qualification='MBBS', specialist='General', email='doctor@example.com', password='password')
    response = client.post('/admin/add_doctor', data=form.data)
    assert response.status_code == 200

def test_add_specialist_invalid_name(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = AddSpecialistForm(name='')
    response = client.post('/admin/add_specialist', data=form.data)
    assert response.status_code == 200

def test_book_appointment_invalid_date(client):
    user = Patient(email='test@example.com', password='password', role='PATIENT', fullname='Test Patient', address='Test Address', phone='1234567890')
    db.session.add(user)
    db.session.commit()
    doctor = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password', role='DOCTOR')
    db.session.add(doctor)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = BookAppointmentForm(doctor=1, date='invalid', diseases='Test Diseases')
    response = client.post('/patient/book_appointment', data=form.data)
    assert response.status_code == 200

def test_update_appointment_invalid_status(client):
    user = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password', role='DOCTOR')
    db.session.add(user)
    db.session.commit()
    patient = Patient(email='test@example.com', password='password', role='PATIENT', fullname='Test Patient', address='Test Address', phone='1234567890')
    db.session.add(patient)
    db.session.commit()
    appointment = Appointment(patient_id=1, doctor_id=1, date='2024-01-01', diseases='Test Diseases', status='Pending')
    db.session.add(appointment)
    db.session.commit()
    client.post('/login', data={'email': 'doctor@example.com', 'password': 'password'})
    form = UpdateAppointmentForm(status='')
    response = client.post('/doctor/update_appointment/1', data=form.data)
    assert response.status_code == 200

@pytest.mark.parametrize("email, password, role, expected_status", [
    ('test@example.com', 'password', 'ADMIN', 302),
    ('test@example.com', 'password', 'DOCTOR', 302),
    ('test@example.com', 'password', 'PATIENT', 302),
    ('invalid', 'password', 'ADMIN', 200),
    ('test@example.com', 'short', 'ADMIN', 200),
    ('test@example.com', 'password', 'INVALID', 200),
])
def test_register_validation(client, email, password, role, expected_status):
    form = RegisterForm(email=email, password=password, role=role)
    response = client.post('/register', data=form.data)
    assert response.status_code == expected_status

@pytest.mark.parametrize("name, qualification, specialist, email, password, expected_status", [
    ('Test Doctor', 'MBBS', 'General', 'doctor@example.com', 'password', 302),
    ('', 'MBBS', 'General', 'doctor@example.com', 'password', 200),
    ('Test Doctor', '', 'General', 'doctor@example.com', 'password', 200),
    ('Test Doctor', 'MBBS', '', 'doctor@example.com', 'password', 200),
    ('Test Doctor', 'MBBS', 'General', 'invalid', 'password', 200),
    ('Test Doctor', 'MBBS', 'General', 'doctor@example.com', 'short', 200),
])
def test_add_doctor_validation(client, name, qualification, specialist, email, password, expected_status):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = AddDoctorForm(name=name, qualification=qualification, specialist=specialist, email=email, password=password)
    response = client.post('/admin/add_doctor', data=form.data)
    assert response.status_code == expected_status

@pytest.mark.parametrize("name, expected_status", [
    ('Test Specialist', 302),
    ('', 200),
])
def test_add_specialist_validation(client, name, expected_status):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = AddSpecialistForm(name=name)
    response = client.post('/admin/add_specialist', data=form.data)
    assert response.status_code == expected_status

@pytest.mark.parametrize("doctor, date, diseases, expected_status", [
    (1, '2024-01-01', 'Test Diseases', 302),
    (1, 'invalid', 'Test Diseases', 200),
    (1, '2024-01-01', '', 200),
])
def test_book_appointment_validation(client, doctor, date, diseases, expected_status):
    user = Patient(email='test@example.com', password='password', role='PATIENT', fullname='Test Patient', address='Test Address', phone='1234567890')
    db.session.add(user)
    db.session.commit()
    doctor_obj = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password', role='DOCTOR')
    db.session.add(doctor_obj)
    db.session.commit()
    client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
    form = BookAppointmentForm(doctor=doctor, date=date, diseases=diseases)
    response = client.post('/patient/book_appointment', data=form.data)
    assert response.status_code == expected_status

@pytest.mark.parametrize("status, expected_status", [
    ('Test Status', 302),
    ('', 200),
])
def test_update_appointment_validation(client, status, expected_status):
    user = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='doctor@example.com', password='password', role='DOCTOR')
    db.session.add(user)
    db.session.commit()
    patient = Patient(email='test@example.com', password='password', role='PATIENT', fullname='Test Patient', address='Test Address', phone='1234567890')
    db.session.add(patient)
    db.session.commit()
    appointment = Appointment(patient_id=1, doctor_id=1, date='2024-01-01', diseases='Test Diseases', status='Pending')
    db.session.add(appointment)
    db.session.commit()
    client.post('/login', data={'email': 'doctor@example.com', 'password': 'password'})
    form = UpdateAppointmentForm(status=status)
    response = client.post('/doctor/update_appointment/1', data=form.data)
    assert response.status_code == expected_status