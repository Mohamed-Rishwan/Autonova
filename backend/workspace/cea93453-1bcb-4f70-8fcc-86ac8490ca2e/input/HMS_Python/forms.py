from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, SelectField, TextAreaField
from wtforms.validators import DataRequired, Email, Length

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class RegisterForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    role = SelectField('Role', choices=[('ADMIN', 'Admin'), ('DOCTOR', 'Doctor'), ('PATIENT', 'Patient')])
    fullname = StringField('Full Name')  # New field for patient
    address = StringField('Address')  # New field for patient
    phone = StringField('Phone Number')  # New field for patient
    submit = SubmitField('Register')

class AddDoctorForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    qualification = StringField('Qualification')
    specialist = StringField('Specialist', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('Add Doctor')

class AddSpecialistForm(FlaskForm):
    name = StringField('Specialist Name', validators=[DataRequired()])
    submit = SubmitField('Add Specialist')

class BookAppointmentForm(FlaskForm):
    doctor = SelectField('Doctor', coerce=int, validators=[DataRequired()])
    date = StringField('Date (YYYY-MM-DD)', validators=[DataRequired()])
    diseases = TextAreaField('Diseases/Symptoms', validators=[DataRequired()])
    submit = SubmitField('Book Appointment')

class UpdateAppointmentForm(FlaskForm):
    status = TextAreaField('Status/Comment', validators=[DataRequired()])
    submit = SubmitField('Update')