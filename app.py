from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from flask_pymongo import PyMongo
from flask_login import LoginManager, UserMixin, login_user, logout_user, current_user, login_required
from flask_mail import Mail, Message
from flask_bcrypt import Bcrypt
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from bson.objectid import ObjectId
from datetime import datetime

import io
import pandas as pd

app = Flask(__name__)
app.secret_key = 'your-secret-key'  # Replace with a secure key

# MongoDB Configuration
app.config["MONGO_URI"] = "mongodb://localhost:27017/stationary_db"
mongo = PyMongo(app)
users_collection = mongo.db.users

# Flask-Mail Configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'umakuruma1113@gmail.com'  # Replace with your email
app.config['MAIL_PASSWORD'] = 'ggizubbcftzurall'         # Replace with your app password
mail = Mail(app)

# Bcrypt for password hashing
bcrypt = Bcrypt(app)

# Token Serializer
s = URLSafeTimedSerializer(app.secret_key)

# Flask-Login Setup
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

# Context processor to use current_user in templates
@app.context_processor
def inject_user():
    return dict(current_user=current_user)

# Flask-Login User class
class User(UserMixin):
    def __init__(self, user_data):
        self.id = str(user_data['_id'])
        self.username = user_data['username']
        self.email = user_data['email']
        self.role = user_data['role']
        self.department = user_data.get('department', '')

@login_manager.user_loader
def load_user(user_id):
    user = users_collection.find_one({'_id': ObjectId(user_id)})
    return User(user) if user else None

# Home Route
@app.route('/')
def index():
    return redirect(url_for('login'))

# Registration Route
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role'].lower()  # store roles in lowercase
        department = request.form['department']

        if users_collection.find_one({'username': username}):
            flash('Username already exists!', 'danger')
            return redirect(url_for('register'))

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

        users_collection.insert_one({
            'username': username,
            'email': email,
            'password': hashed_password,
            'role': role,
            'department': department
        })

        flash('Registration successful. Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

# Login Route
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user_data = users_collection.find_one({'username': username})

        if user_data and bcrypt.check_password_hash(user_data['password'], password):
            user = User(user_data)
            login_user(user)
            flash('Login successful!', 'success')
            role = user.role.lower()
            if role == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif role == 'storekeeper':
                return redirect(url_for('store_dashboard'))
            elif role == 'department':
                return redirect(url_for('department_dashboard'))
            else:
                flash('Role not recognized.', 'danger')
                return redirect(url_for('login'))
        else:
            flash('Invalid username or password.', 'danger')

    return render_template('login.html')

# Logout Route
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

# Forgot Password
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        user = users_collection.find_one({'email': email})
        if user:
            token = s.dumps(email, salt='password-reset-salt')
            link = url_for('reset_password', token=token, _external=True)
            msg = Message("Password Reset Request", sender=app.config['MAIL_USERNAME'], recipients=[email])
            msg.body = f'Click the link to reset your password: {link}'
            mail.send(msg)
            flash('Password reset link sent to your email.', 'info')
            return redirect(url_for('login'))
        else:
            flash('Email not found.', 'danger')
    return render_template('forgot_password.html')

# Reset Password
@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    try:
        email = s.loads(token, salt='password-reset-salt', max_age=3600)
    except SignatureExpired:
        flash('The reset link has expired.', 'danger')
        return redirect(url_for('forgot_password'))
    except BadSignature:
        flash('Invalid reset link.', 'danger')
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        new_password = request.form['password']
        hashed_password = bcrypt.generate_password_hash(new_password).decode('utf-8')
        users_collection.update_one({'email': email}, {'$set': {'password': hashed_password}})
        flash('Password updated successfully!', 'success')
        return redirect(url_for('login'))

    return render_template('reset_password.html')

# Dashboards
@app.route('/admin_dashboard')
@login_required
def admin_dashboard():
    if current_user.role.lower() != 'admin':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))
    return render_template('admin_dashboard.html')

@app.route('/store_dashboard')
@login_required
def store_dashboard():
    if current_user.role.lower() != 'storekeeper':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))
    return render_template('store_dashboard.html')

@app.route('/department_dashboard')
@login_required
def department_dashboard():
    if current_user.role.lower() != 'department':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))
    return render_template('department_dashboard.html')

@app.route('/list_indents')
@login_required
def list_indents():
    if current_user.role.lower() != 'admin':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    indents = list(mongo.db.indents.find())

    for i in indents:
        i['_id'] = str(i['_id'])
        date_val = i.get('date')

        if isinstance(date_val, datetime):
            i['formatted_date'] = date_val.strftime('%Y-%m-%d %I:%M %p')
        elif isinstance(date_val, str) and date_val.strip():
            i['formatted_date'] = date_val
        else:
            # fallback: use ObjectId timestamp if date not found
            i['formatted_date'] = ObjectId(i['_id']).generation_time.strftime('%Y-%m-%d %I:%M %p')

    return render_template('list_indents.html', indents=indents)


# Indent statistics
@app.route('/indent_stats')
@login_required
def indent_stats():
    all_indents = mongo.db.indents.find()
    
    stats = {}
    for indent in all_indents:
        dept = indent.get('department', 'Unknown')
        quantity = int(indent.get('quantity', 0))
        stats[dept] = stats.get(dept, 0) + quantity

    labels = list(stats.keys())
    values = list(stats.values())

    return render_template('indent_stats.html', labels=labels, values=values)

@app.route('/export_excel')
@login_required
def export_excel():
    indents = mongo.db.indents.find()
    
    data = []
    for indent in indents:
        date_val = indent.get('date')
        if isinstance(date_val, datetime):
            formatted_date = date_val.strftime('%Y-%m-%d %I:%M %p')
        elif isinstance(date_val, str) and date_val.strip():
            formatted_date = date_val
        else:
            formatted_date = indent['_id'].generation_time.strftime('%Y-%m-%d %I:%M %p')

        data.append({
            'Department': indent.get('department', ''),
            'Item Name': indent.get('item_name', ''),
            'Quantity': indent.get('quantity', ''),
            'Approved Quantity': indent.get('approved_quantity', ''),  # ✅ new field
            'Purpose': indent.get('purpose', ''),
            'Status': indent.get('status', ''),
            'Requested By': indent.get('requested_by', ''),
            'Date': formatted_date,
        })

    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Indents')
    output.seek(0)

    return send_file(output, download_name="indents.xlsx", as_attachment=True)


@app.route('/approve_store_requests')
@login_required
def approve_store_requests():
    if current_user.role.lower() != 'admin':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    # Get pending indents instead of store requests
    pending_requests = list(mongo.db.indents.find({"status": "Pending"}))
    return render_template('approve_store_requests.html', requests=pending_requests)




@app.route('/store_request_history')
@login_required
def store_request_history():
    # Let all roles view their own requests
    user_role = current_user.role.lower()

    if user_role == 'admin':
        # Admin can see all approved/rejected requests
        store_requests = list(mongo.db.indents.find({"status": {"$in": ["Approved", "Rejected"]}}))
    else:
        # Normal users (departments) see only their own requests
        store_requests = list(mongo.db.indents.find({
            "requested_by": current_user.username,
            "status": {"$in": ["Approved", "Rejected"]}
        }))

    for req in store_requests:
        req['_id'] = str(req['_id'])

    return render_template('store_request_history.html', requests=store_requests)

@app.route('/raise_indent', methods=['GET', 'POST'])
@login_required
def raise_indent():
    if current_user.role.lower() != 'department':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    if request.method == 'POST':
        item_name = request.form['item_name']
        quantity = request.form['quantity']
        purpose = request.form['purpose']

        mongo.db.indents.insert_one({
            'department': current_user.department,
            'item_name': item_name,
            'quantity': quantity,
            'purpose': purpose,
            'status': 'Pending',
            'requested_by': current_user.username,
            'date': datetime.utcnow()   # ✅ store current UTC date/time
        })

        flash('Indent submitted successfully!', 'success')
        return redirect(url_for('department_dashboard'))

    return render_template('raise_indent.html')

@app.route('/view_my_indents')
@login_required
def view_my_indents():
    if current_user.role.lower() != 'department':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    # Get all indents raised by this department user
    user_indents = list(mongo.db.indents.find({'requested_by': current_user.username}))

    return render_template('view_my_indents.html', indents=user_indents)
@app.route('/store_indents')
@login_required
def store_indents():
    if current_user.role.lower() != 'storekeeper':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    indents = mongo.db.indents.find()
    return render_template('store_indents.html', indents=indents)

from bson.objectid import ObjectId  # ensure it's imported at the top (you already have it)


@app.route('/update_indent_status/<req_id>', methods=['POST'])
@login_required
def update_indent_status(req_id):
    if current_user.role.lower() != 'admin':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    action = request.form.get('action')   # "Approved" or "Rejected"
    approved_qty = request.form.get('approved_quantity')

    indent = mongo.db.indents.find_one({'_id': ObjectId(req_id)})
    if not indent:
        flash('Indent not found.', 'danger')
        return redirect(url_for('approve_store_requests'))

    update_data = {'status': action}

    if action == "Approved":
        try:
            approved_qty = int(approved_qty)
            requested_qty = int(indent.get('quantity', 0))

            if approved_qty <= 0 or approved_qty > requested_qty:
                flash('Invalid approved quantity.', 'danger')
                return redirect(url_for('approve_store_requests'))

            update_data['approved_quantity'] = approved_qty
        except ValueError:
            flash('Invalid quantity entered.', 'danger')
            return redirect(url_for('approve_store_requests'))
    else:
        update_data['approved_quantity'] = 0

    mongo.db.indents.update_one({'_id': ObjectId(req_id)}, {'$set': update_data})
    flash(f'Indent {action.lower()} successfully.', 'success')
    return redirect(url_for('approve_store_requests'))
@app.route('/mark_collected/<indent_id>', methods=['POST'])
@login_required
def mark_collected(indent_id):
    if current_user.role.lower() != 'storekeeper':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    try:
        mongo.db.indents.update_one(
            {"_id": ObjectId(indent_id)},
            {"$set": {"collected": True}}
        )
        flash("Item marked as collected successfully!", "success")
    except Exception as e:
        flash(f"Error marking as collected: {e}", "danger")

    return redirect(url_for('store_indents'))


if __name__ == '__main__':
    app.run(debug=True)
