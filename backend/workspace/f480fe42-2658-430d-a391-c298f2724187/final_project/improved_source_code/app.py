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

# ... (existing code)