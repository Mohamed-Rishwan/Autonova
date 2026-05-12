from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from forms import LoginForm, RegisterForm, AddDoctorForm, AddSpecialistForm, BookAppointmentForm, UpdateAppointmentForm
from models import db, User, Doctor, Patient, Appointment, Specialist

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key'  # Change this in production!
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///R:\\final year project\\Projects\\HMS_Python\\instance\\hospital.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create DB tables if not exist
with app.app_context():
    db.create_all()

@app.route('/')
def home():
    if current_user.is_authenticated:
        if current_user.role == 'ADMIN':
            return redirect(url_for('admin_dashboard'))
        elif current_user.role == 'DOCTOR':
            return redirect(url_for('doctor_dashboard'))
        elif current_user.role == 'PATIENT':
            return redirect(url_for('patient_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            return redirect(url_for('home'))
        flash('Invalid email or password', 'danger')
    return render_template('login.html', form=form)

@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        hashed_password = generate_password_hash(form.password.data)
        role = form.role.data
        if role == 'ADMIN':
            user = User(email=form.email.data, password=hashed_password, role=role)
        elif role == 'DOCTOR':
            user = Doctor(name=form.fullname.data or form.email.data.split('@')[0], qualification='MBBS', specialist='General', email=form.email.data, password=hashed_password, role=role)
        elif role == 'PATIENT':
            user = Patient(fullname=form.fullname.data or form.email.data.split('@')[0], address=form.address.data or 'Default Address', phone=form.phone.data or '1234567890', email=form.email.data, password=hashed_password, role=role)
        db.session.add(user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# Admin Routes
@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'ADMIN':
        return redirect(url_for('home'))
    doctors = Doctor.query.all()
    patients = Patient.query.all()
    appointments = Appointment.query.all()
    return render_template('admin_dashboard.html', doctors=doctors, patients=patients, appointments=appointments)

@app.route('/admin/add_doctor', methods=['GET', 'POST'])
@login_required
def add_doctor():
    if current_user.role != 'ADMIN':
        return redirect(url_for('home'))
    form = AddDoctorForm()
    if form.validate_on_submit():
        doctor = Doctor(name=form.name.data, qualification=form.qualification.data,
                        specialist=form.specialist.data, email=form.email.data,
                        password=generate_password_hash(form.password.data), role='DOCTOR')
        db.session.add(doctor)
        db.session.commit()
        flash('Doctor added!', 'success')
        return redirect(url_for('admin_dashboard'))
    return render_template('admin_add_doctor.html', form=form)

@app.route('/admin/add_specialist', methods=['GET', 'POST'])
@login_required
def add_specialist():
    if current_user.role != 'ADMIN':
        return redirect(url_for('home'))
    form = AddSpecialistForm()
    if form.validate_on_submit():
        specialist = Specialist(name=form.name.data)
        db.session.add(specialist)
        db.session.commit()
        flash('Specialist added!', 'success')
        return redirect(url_for('admin_dashboard'))
    return render_template('admin_add_specialist.html', form=form)

# Doctor Routes
@app.route('/doctor/dashboard')
@login_required
def doctor_dashboard():
    if current_user.role != 'DOCTOR':
        return redirect(url_for('home'))
    appointments = Appointment.query.filter_by(doctor_id=current_user.id).all()
    return render_template('doctor_dashboard.html', appointments=appointments)

@app.route('/doctor/update_appointment/<int:id>', methods=['GET', 'POST'])
@login_required
def update_appointment(id):
    if current_user.role != 'DOCTOR':
        return redirect(url_for('home'))
    appointment = Appointment.query.get_or_404(id)
    if appointment.doctor_id != current_user.id:
        flash('Not authorized', 'danger')
        return redirect(url_for('doctor_dashboard'))
    form = UpdateAppointmentForm(obj=appointment)
    if form.validate_on_submit():
        appointment.status = form.status.data
        db.session.commit()
        flash('Appointment updated!', 'success')
        return redirect(url_for('doctor_dashboard'))
    return render_template('doctor_update_appointment.html', form=form, appointment=appointment)

# Patient Routes
@app.route('/patient/dashboard')
@login_required
def patient_dashboard():
    if current_user.role != 'PATIENT':
        return redirect(url_for('home'))
    appointments = Appointment.query.filter_by(patient_id=current_user.id).all()
    return render_template('patient_dashboard.html', appointments=appointments)

@app.route('/patient/book_appointment', methods=['GET', 'POST'])
@login_required
def book_appointment():
    if current_user.role != 'PATIENT':
        return redirect(url_for('home'))
    form = BookAppointmentForm()
    form.doctor.choices = [(d.id, f"{d.name} ({d.specialist})") for d in Doctor.query.all()]
    if form.validate_on_submit():
        appointment = Appointment(patient_id=current_user.id, doctor_id=form.doctor.data,
                                  date=form.date.data, diseases=form.diseases.data, status='Pending')
        db.session.add(appointment)
        db.session.commit()
        flash('Appointment booked!', 'success')
        return redirect(url_for('patient_dashboard'))
    return render_template('patient_book_appointment.html', form=form)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)