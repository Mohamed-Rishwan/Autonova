# GENERATED_FILE: tests/test_generated.py
import pytest
from app import app, db
from models import User, Doctor, Patient, Appointment, Specialist
from forms import LoginForm, RegisterForm, AddDoctorForm, AddSpecialistForm, BookAppointmentForm, UpdateAppointmentForm
from flask_login import login_user, logout_user, current_user

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///test.db'
    db.create_all()
    yield app.test_client()
    db.session.remove()
    db.drop_all()

def test_home_route(client):
    response = client.get('/')
    assert response.status_code == 302

def test_login_route(client):
    response = client.get('/login')
    assert response.status_code == 200

def test_register_route(client):
    response = client.get('/register')
    assert response.status_code == 200

def test_logout_route(client):
    with client:
        client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
        response = client.get('/logout')
        assert response.status_code == 302

def test_admin_dashboard_route(client):
    with client:
        client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
        response = client.get('/admin/dashboard')
        assert response.status_code == 200

def test_add_doctor_route(client):
    with client:
        client.post('/login', data={'email': 'test@example.com', 'password': 'password'})
        response = client.get('/admin/add_doctor')
        assert response.status_code == 200

def test_login_form(client):
    form = LoginForm(email='test@example.com', password='password')
    assert form.validate_on_submit() == True

def test_register_form(client):
    form = RegisterForm(email='test@example.com', password='password', role='ADMIN')
    assert form.validate_on_submit() == True

def test_add_doctor_form(client):
    form = AddDoctorForm(name='Test Doctor', qualification='MBBS', specialist='General', email='test@example.com', password='password')
    assert form.validate_on_submit() == True

def test_add_specialist_form(client):
    form = AddSpecialistForm(name='Test Specialist')
    assert form.validate_on_submit() == True

def test_book_appointment_form(client):
    form = BookAppointmentForm(doctor=1, date='2024-01-01', diseases='Test diseases')
    assert form.validate_on_submit() == True

def test_update_appointment_form(client):
    form = UpdateAppointmentForm(status='Test status')
    assert form.validate_on_submit() == True

def test_user_model(client):
    user = User(email='test@example.com', password='password', role='ADMIN')
    db.session.add(user)
    db.session.commit()
    assert user.email == 'test@example.com'

def test_doctor_model(client):
    doctor = Doctor(name='Test Doctor', qualification='MBBS', specialist='General', email='test@example.com', password='password', role='DOCTOR')
    db.session.add(doctor)
    db.session.commit()
    assert doctor.name == 'Test Doctor'

def test_patient_model(client):
    patient = Patient(fullname='Test Patient', address='Test address', phone='1234567890', email='test@example.com', password='password', role='PATIENT')
    db.session.add(patient)
    db.session.commit()
    assert patient.fullname == 'Test Patient'

def test_appointment_model(client):
    appointment = Appointment(patient_id=1, doctor_id=1, date='2024-01-01', diseases='Test diseases')
    db.session.add(appointment)
    db.session.commit()
    assert appointment.date == '2024-01-01'

def test_specialist_model(client):
    specialist = Specialist(name='Test Specialist')
    db.session.add(specialist)
    db.session.commit()
    assert specialist.name == 'Test Specialist'

def test_login_user(client):
    with client:
        user = User(email='test@example.com', password='password', role='ADMIN')
        db.session.add(user)
        db.session.commit()
        login_user(user)
        assert current_user.email == 'test@example.com'

def test_logout_user(client):
    with client:
        user = User(email='test@example.com', password='password', role='ADMIN')
        db.session.add(user)
        db.session.commit()
        login_user(user)
        logout_user()
        assert current_user.is_authenticated == False

@pytest.mark.parametrize("email, password, role, expected", [
    ('test@example.com', 'password', 'ADMIN', True),
    ('test@example.com', 'wrong_password', 'ADMIN', False),
    ('wrong_email@example.com', 'password', 'ADMIN', False),
    ('test@example.com', 'password', 'DOCTOR', True),
    ('test@example.com', 'password', 'PATIENT', True),
])
def test_login_form_validation(client, email, password, role, expected):
    form = LoginForm(email=email, password=password)
    user = User(email=email, password='password', role=role)
    db.session.add(user)
    db.session.commit()
    assert form.validate_on_submit() == expected

@pytest.mark.parametrize("email, password, role, expected", [
    ('test@example.com', 'password', 'ADMIN', True),
    ('test@example.com', 'short', 'ADMIN', False),
    ('test@example.com', 'password', 'DOCTOR', True),
    ('test@example.com', 'password', 'PATIENT', True),
])
def test_register_form_validation(client, email, password, role, expected):
    form = RegisterForm(email=email, password=password, role=role)
    assert form.validate_on_submit() == expected

@pytest.mark.parametrize("name, qualification, specialist, email, password, expected", [
    ('Test Doctor', 'MBBS', 'General', 'test@example.com', 'password', True),
    ('Test Doctor', '', 'General', 'test@example.com', 'password', False),
    ('Test Doctor', 'MBBS', '', 'test@example.com', 'password', False),
    ('Test Doctor', 'MBBS', 'General', 'test@example.com', 'short', False),
])
def test_add_doctor_form_validation(client, name, qualification, specialist, email, password, expected):
    form = AddDoctorForm(name=name, qualification=qualification, specialist=specialist, email=email, password=password)
    assert form.validate_on_submit() == expected

@pytest.mark.parametrize("name, expected", [
    ('Test Specialist', True),
    ('', False),
])
def test_add_specialist_form_validation(client, name, expected):
    form = AddSpecialistForm(name=name)
    assert form.validate_on_submit() == expected

@pytest.mark.parametrize("doctor, date, diseases, expected", [
    (1, '2024-01-01', 'Test diseases', True),
    (0, '2024-01-01', 'Test diseases', False),
    (1, '', 'Test diseases', False),
    (1, '2024-01-01', '', False),
])
def test_book_appointment_form_validation(client, doctor, date, diseases, expected):
    form = BookAppointmentForm(doctor=doctor, date=date, diseases=diseases)
    assert form.validate_on_submit() == expected

@pytest.mark.parametrize("status, expected", [
    ('Test status', True),
    ('', False),
])
def test_update_appointment_form_validation(client, status, expected):
    form = UpdateAppointmentForm(status=status)
    assert form.validate_on_submit() == expected