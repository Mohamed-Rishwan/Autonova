import unittest
from yourapplication import app, db
from yourapplication.models import User, Doctor, Patient, Appointment, Specialist

class TestYourApplication(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///test.db'
        self.app = app.test_client()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()

    # Add your test cases here
    def test_user_creation(self):
        user = User(email='test@example.com', password='password', role='ADMIN')
        db.session.add(user)
        db.session.commit()
        self.assertEqual(user.email, 'test@example.com')

    def test_doctor_creation(self):
        doctor = Doctor(name='John Doe', qualification='MBBS', specialist='General', email='john@example.com', password='password', role='DOCTOR')
        db.session.add(doctor)
        db.session.commit()
        self.assertEqual(doctor.name, 'John Doe')

    def test_patient_creation(self):
        patient = Patient(fullname='Jane Doe', address='123 Main St', phone='1234567890', email='jane@example.com', password='password', role='PATIENT')
        db.session.add(patient)
        db.session.commit()
        self.assertEqual(patient.fullname, 'Jane Doe')

    def test_appointment_creation(self):
        patient = Patient(fullname='Jane Doe', address='123 Main St', phone='1234567890', email='jane@example.com', password='password', role='PATIENT')
        doctor = Doctor(name='John Doe', qualification='MBBS', specialist='General', email='john@example.com', password='password', role='DOCTOR')
        db.session.add(patient)
        db.session.add(doctor)
        db.session.commit()
        appointment = Appointment(patient_id=patient.id, doctor_id=doctor.id, date='2022-01-01', diseases='Test disease')
        db.session.add(appointment)
        db.session.commit()
        self.assertEqual(appointment.patient_id, patient.id)

    def test_specialist_creation(self):
        specialist = Specialist(name='Cardiologist')
        db.session.add(specialist)
        db.session.commit()
        self.assertEqual(specialist.name, 'Cardiologist')

if __name__ == '__main__':
    unittest.main()