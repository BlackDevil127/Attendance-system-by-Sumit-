from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date, timedelta
from sqlalchemy import and_

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///attendance.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    employee_id = db.Column(db.String(20), unique=True, nullable=False)
    department = db.Column(db.String(50))
    position = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Attendance records relationship
    attendance_records = db.relationship('Attendance', backref='employee', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Employee {self.name}>'

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    in_time = db.Column(db.DateTime)
    out_time = db.Column(db.DateTime)
    date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Attendance {self.date} - {self.status}>'

# Initialize database
with app.app_context():
    db.create_all()

@app.route('/')
def index():
    employees = Employee.query.all()
    return render_template('index.html', employees=employees)

@app.route('/add_employee', methods=['GET', 'POST'])
def add_employee():
    if request.method == 'POST':
        name = request.form['name']
        employee_id = request.form['employee_id']
        department = request.form.get('department')
        position = request.form.get('position')
        
        # Check if employee already exists
        if Employee.query.filter_by(employee_id=employee_id).first():
            flash('Employee ID already exists!', 'error')
            return redirect(url_for('add_employee'))
        
        employee = Employee(name=name, employee_id=employee_id, 
                           department=department, position=position)
        db.session.add(employee)
        db.session.commit()
        flash('Employee added successfully!', 'success')
        return redirect(url_for('index'))
    
    return render_template('add_employee.html')

@app.route('/remove_employee/<int:employee_id>')
def remove_employee(employee_id):
    employee = Employee.query.get_or_404(employee_id)
    db.session.delete(employee)
    db.session.commit()
    flash('Employee removed successfully!', 'success')
    return redirect(url_for('index'))

@app.route('/attendance', methods=['GET', 'POST'])
def attendance():
    employees = Employee.query.all()
    
    if request.method == 'POST':
        employee_id = request.form['employee_id']
        action = request.form['action']
        attendance_date = datetime.strptime(request.form['date'], '%Y-%m-%d').date()
        
        # Fix: Use correct filter for attendance record
        record = Attendance.query.filter_by(employee_id=employee_id, date=attendance_date).first()
        
        if action == 'check_in':
            # Check if employee already checked in for today
            if record and record.in_time and not record.out_time:
                flash('Employee is already checked in!', 'error')
                return redirect(url_for('attendance'))
            
            if not record:
                record = Attendance(employee_id=employee_id, date=attendance_date)
            
            record.in_time = datetime.now()
            record.status = 'Present'
            db.session.add(record)
            db.session.commit()
            flash('Check-in successful!', 'success')
        
        elif action == 'check_out':
            if not record:
                record = Attendance(employee_id=employee_id, date=attendance_date)
            
            record.out_time = datetime.now()
            if record.in_time:
                hours = (record.out_time - record.in_time).total_seconds() / 3600
                if hours < 7:
                    record.status = 'Present'
                elif hours < 9:
                    record.status = 'Late'
                else:
                    record.status = 'Half Day'
            else:
                record.status = 'Absent'
            
            db.session.add(record)
            db.session.commit()
            flash('Check-out successful!', 'success')
            
            # Get today's attendance for checking in/out
            today = date.today()
            todays_records = Attendance.query.filter_by(date=today).filter(Attendance.out_time.is_(None)).join(Employee).all()
            
            return render_template('attendance.html', employees=employees, todays_records=todays_records, todays_date=today)
    
    # For GET request
    today = date.today()
    todays_records = Attendance.query.filter_by(date=today).filter(Attendance.out_time.is_(None)).join(Employee).all()
    recent_records = Attendance.query.order_by(Attendance.date.desc()).limit(10).all()
    
    return render_template('attendance.html', employees=employees, todays_records=todays_records, todays_date=today, recent_records=recent_records)

@app.route('/monthly_report/<int:month>/<int:year>')
def monthly_report(month, year):
    start_date = date(year, month, 1)
    if month == 12:
        end_date = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        end_date = date(year, month + 1, 1) - timedelta(days=1)
    
    employees = Employee.query.all()
    monthly_attendance = []
    
    for employee in employees:
        emp_records = Attendance.query.filter(
            and_(
                Attendance.employee_id == employee.id,
                Attendance.date >= start_date,
                Attendance.date <= end_date
            )
        ).order_by(Attendance.date).all()
        
        total_days = (end_date - start_date).days + 1
        present_days = sum(1 for r in emp_records if r.status == 'Present')
        late_days = sum(1 for r in emp_records if r.status == 'Late')
        absent_days = sum(1 for r in emp_records if r.status == 'Absent')
        half_days = sum(1 for r in emp_records if r.status == 'Half Day')
        
        monthly_attendance.append({
            'employee': employee,
            'records': emp_records,
            'total_days': total_days,
            'present_days': present_days,
            'late_days': late_days,
            'absent_days': absent_days,
            'half_days': half_days,
            'attendance_percentage': (present_days / total_days * 100) if total_days > 0 else 0
        })
    
    return render_template('monthly_report.html', 
                         month=month, year=year, 
                         attendance_data=monthly_attendance)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
