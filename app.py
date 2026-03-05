# ============================================================
#  EvidenceVault — Main Flask Application
#  Cybercrime Evidence Blockchain System
# ============================================================

# ------------------- IMPORTS -------------------
from flask import (
    Flask, request, redirect, url_for,
    session, flash, render_template, send_from_directory
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from web3 import Web3
from solcx import set_solc_version, compile_source
import smtplib
from email.mime.text import MIMEText
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import hashlib
import secrets
import os


# ------------------- APP CONFIGURATION -------------------
app = Flask("EvidenceVault")
app.config['SECRET_KEY'] = 'supersecretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///evidence.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Gmail SMTP credentials (use an App Password, not your main password)
app.config['GMAIL_USERNAME'] = 'hannaa1050@gmail.com'
app.config['GMAIL_APP_PASSWORD'] = 'xici jthd fari npxz'


# ------------------- ERROR HANDLERS -------------------
@app.errorhandler(500)
def internal_error(error):
    print(f"Internal Server Error: {error}")
    return "An internal server error occurred. Please try again later.", 500


# ------------------- BLOCKCHAIN SETUP -------------------
set_solc_version('0.8.0')
try:
    w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:7545"))
    w3.eth.default_account = w3.eth.accounts[0]

    with open("EvidenceContract.sol", "r") as f:
        contract_source_code = f.read()

    compiled_sol = compile_source(contract_source_code)
    _, contract_interface = compiled_sol.popitem()
    abi = contract_interface['abi']

    # Update this address after each fresh deployment
    contract_address = "0x0e7389b82B2D7f07e378832DaBC34DD9aFfA9B9f"
    contract = w3.eth.contract(address=contract_address, abi=abi)

except Exception as e:
    print(f"Blockchain connection warning: {e}")
    contract = None  # App continues to work without blockchain


# ------------------- DATABASE -------------------
db = SQLAlchemy(app)


# ------------------- MODELS -------------------
class User(db.Model):
    id       = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50),  unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role     = db.Column(db.String(20),  nullable=False)
    email    = db.Column(db.String(120), unique=True, nullable=True)


class InvitationToken(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    token      = db.Column(db.String(100), unique=True, nullable=False)
    email      = db.Column(db.String(120), nullable=False)
    role       = db.Column(db.String(20),  nullable=False)
    expires_at = db.Column(db.DateTime,    nullable=False)
    is_used    = db.Column(db.Boolean,     default=False)


class Evidence(db.Model):
    id             = db.Column(db.Integer, primary_key=True)
    case_id        = db.Column(db.String(100), nullable=False, default='UNASSIGNED')
    filename       = db.Column(db.String(200), nullable=False)
    file_hash      = db.Column(db.String(64),  nullable=False)
    uploaded_by    = db.Column(db.String(50),  nullable=False)
    timestamp      = db.Column(db.DateTime, default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")))
    tx_hash        = db.Column(db.String(100), nullable=True)
    version_number = db.Column(db.Integer, default=1,     nullable=False)
    is_edited      = db.Column(db.Boolean,  default=False, nullable=False)


class ModificationRequest(db.Model):
    """
    Tracks evidence modification requests through a two-stage approval chain:
      pending_supervisor → pending_court → approved / rejected / completed
    """
    id                 = db.Column(db.Integer, primary_key=True)
    evidence_id        = db.Column(db.Integer, db.ForeignKey('evidence.id'), nullable=False)
    requested_by       = db.Column(db.String(50),  nullable=False)
    reason             = db.Column(db.String(100), nullable=False)
    description        = db.Column(db.Text,        nullable=False)
    status             = db.Column(db.String(30),  nullable=False, default='pending_supervisor')
    supervisor_comment = db.Column(db.Text, nullable=True)
    court_comment      = db.Column(db.Text, nullable=True)
    created_at         = db.Column(db.DateTime, default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")))
    evidence           = db.relationship('Evidence', backref='mod_requests')


with app.app_context():
    db.create_all()


# ------------------- HELPERS -------------------
ALLOWED_EXTENSIONS = {
    'pdf', 'txt', 'docx',           # Documents
    'png', 'jpg', 'jpeg',           # Images
    'mp3', 'wav', 'aac', 'm4a', 'ogg',  # Audio
    'mp4', 'mov', 'avi', 'mkv', 'webm'  # Video
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def send_email(to_email, subject, body):
    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From']    = app.config['GMAIL_USERNAME']
    msg['To']      = to_email
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(app.config['GMAIL_USERNAME'], app.config['GMAIL_APP_PASSWORD'])
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print("Email error:", e)
        return False

def generate_file_hash(file_path):
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        while chunk := f.read(4096):
            sha256.update(chunk)
    return sha256.hexdigest()


# ------------------- BLOCKCHAIN HELPERS -------------------
def store_hash_on_blockchain(file_hash, timestamp, uploaded_by):
    """Store evidence hash on chain. Returns receipt or None if unavailable."""
    if not contract:
        return None
    try:
        hash_bytes = Web3.to_bytes(hexstr='0x' + file_hash)
        tx = contract.functions.storeEvidence(hash_bytes, timestamp, uploaded_by).transact(
            {'from': w3.eth.default_account, 'gas': 300000}
        )
        return w3.eth.wait_for_transaction_receipt(tx)
    except Exception as e:
        print("Blockchain store error:", e)
        return None

def verify_hash_on_blockchain(file_hash):
    """Verify evidence hash exists on chain. Returns False if unavailable."""
    if not contract:
        return False
    try:
        hash_bytes = Web3.to_bytes(hexstr='0x' + file_hash)
        return contract.functions.verifyEvidence(hash_bytes).call()
    except Exception as e:
        print("Blockchain verify error:", e)
        return False


# ============================================================
#  ROUTES
# ============================================================

# ------------------- PUBLIC / AUTH -------------------
@app.route('/')
def home():
    """Redirect to appropriate dashboard if logged in, otherwise show splash."""
    if 'username' in session:
        role = session['role']
        if role == 'Investigator': return redirect(url_for('investigator_dashboard'))
        if role == 'Supervisor':   return redirect(url_for('supervisor_dashboard'))
        if role == 'Court':        return redirect(url_for('court_dashboard'))
    return redirect(url_for('splash'))

@app.route('/splash')
def splash():
    if 'username' in session:
        return redirect(url_for('home'))
    return render_template('splash.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role     = request.form.get('role')
        user     = User.query.filter_by(username=username, role=role).first()

        if user and check_password_hash(user.password, password):
            otp = secrets.choice(range(100000, 1000000))
            session['temp_user']   = user.username
            session['temp_role']   = user.role
            session['otp']         = str(otp)
            session['otp_expiry']  = (datetime.now() + timedelta(minutes=5)).timestamp()

            if user.email:
                send_email(user.email, "Evidence Vault OTP",
                           f"Your login OTP is: {otp}. It will expire in 5 minutes.")
                flash(f"OTP sent to {user.email}.", "info")
            else:
                print(f"DEBUG OTP for {username}: {otp}")
                flash("Email not configured. Check terminal for OTP.", "info")

            return redirect(url_for('otp_verify'))
        else:
            flash("Invalid credentials or incorrect role selected.", "error")

    return render_template('login.html')

@app.route('/otp_verify', methods=['GET', 'POST'])
def otp_verify():
    if 'temp_user' not in session or 'otp' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        expiry = session.get('otp_expiry')
        if not expiry or datetime.now().timestamp() > expiry:
            session.pop('otp', None)
            flash("OTP expired. Please login again.", "error")
            return redirect(url_for('login'))

        if request.form.get('otp') == session['otp']:
            session['username'] = session.pop('temp_user')
            session['role']     = session.pop('temp_role')
            session.pop('otp',        None)
            session.pop('otp_expiry', None)
            flash("Login successful!", "info")

            role = session['role']
            if role == 'Investigator': return redirect(url_for('investigator_dashboard'))
            if role == 'Supervisor':   return redirect(url_for('supervisor_dashboard'))
            if role == 'Court':        return redirect(url_for('court_dashboard'))
        else:
            flash("Invalid OTP.", "error")

    return render_template('otp_verify.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for('login'))


# ------------------- USER INVITATIONS & REGISTRATION -------------------
@app.route('/invite_user', methods=['GET', 'POST'])
def invite_user():
    if 'role' not in session or session['role'] != 'Court':
        return redirect(url_for('login'))

    if request.method == 'POST':
        email = request.form.get('email')
        role  = request.form.get('role')

        if role not in ['Investigator', 'Supervisor']:
            flash("Invalid role for invitation.", "error")
            return redirect(url_for('invite_user'))

        token      = secrets.token_urlsafe(32)
        expires_at = datetime.now() + timedelta(hours=24)
        db.session.add(InvitationToken(token=token, email=email, role=role, expires_at=expires_at))
        db.session.commit()

        invite_link = url_for('register', token=token, _external=True)
        body = (f"You have been invited to Evidence Vault as a {role}.\n\n"
                f"Register here (expires in 24 hours):\n{invite_link}")

        if send_email(email, "Invitation to Evidence Vault", body):
            flash(f"Invitation sent to {email}.", "info")
        else:
            flash(f"Email failed. Token created. Link: {invite_link}", "warning")

        return redirect(url_for('invite_user'))

    invitations = InvitationToken.query.order_by(InvitationToken.id.desc()).all()
    return render_template('invite_user.html', invitations=invitations)

@app.route('/register/<token>', methods=['GET', 'POST'])
def register(token):
    invitation = InvitationToken.query.filter_by(token=token).first()

    if not invitation:
        flash("Invalid token.", "error")
        return redirect(url_for('login'))
    if invitation.is_used:
        flash("Token has already been used.", "error")
        return redirect(url_for('login'))
    if datetime.now() > invitation.expires_at:
        flash("Token has expired.", "error")
        return redirect(url_for('login'))

    if request.method == 'POST':
        username = request.form.get('username')
        if User.query.filter_by(username=username).first():
            flash("Username already exists.", "error")
            return render_template('register.html', email=invitation.email, role=invitation.role)

        new_user = User(
            username=username,
            password=generate_password_hash(request.form.get('password')),
            role=invitation.role,
            email=invitation.email
        )
        invitation.is_used = True
        db.session.add(new_user)
        db.session.commit()
        flash("Registration successful. Please login.", "info")
        return redirect(url_for('login'))

    return render_template('register.html', email=invitation.email, role=invitation.role)


# ------------------- FILE ACCESS -------------------
@app.route('/view/<path:filepath>')
def view_file(filepath):
    if 'role' not in session:
        return "Unauthorized", 403
    return send_from_directory(app.config['UPLOAD_FOLDER'], filepath)

@app.route('/download/<path:filepath>')
def download_file(filepath):
    if 'role' not in session or session['role'] != 'Court':
        return "Unauthorized", 403
    filename = os.path.basename(filepath)
    return send_from_directory(app.config['UPLOAD_FOLDER'], filepath,
                               as_attachment=True, download_name=filename)

@app.route('/uploads/<path:filepath>')
def uploaded_file(filepath):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filepath)


# ============================================================
#  INVESTIGATOR ROUTES
# ============================================================

@app.route('/investigator/dashboard')
def investigator_dashboard():
    if 'role' not in session or session['role'] != 'Investigator':
        return redirect(url_for('login'))
    user_files = Evidence.query.filter_by(uploaded_by=session['username']).all()
    return render_template('investigator/dashboard.html', user_files=user_files)

@app.route('/investigator/evidence')
def investigator_evidence():
    if 'role' not in session or session['role'] != 'Investigator':
        return redirect(url_for('login'))
    user_files = Evidence.query.filter_by(uploaded_by=session['username']).all()
    # IDs of evidence that have a pending request (disable "Request Mod" button for those)
    pending_ids = {
        r.evidence_id for r in ModificationRequest.query.filter(
            ModificationRequest.requested_by == session['username'],
            ModificationRequest.status.in_(['pending_supervisor', 'pending_court'])
        ).all()
    }
    return render_template('investigator/evidence.html',
                           user_files=user_files, pending_ids=pending_ids)

@app.route('/investigator/my_requests')
def investigator_my_requests():
    if 'role' not in session or session['role'] != 'Investigator':
        return redirect(url_for('login'))
    reqs = ModificationRequest.query.filter_by(
        requested_by=session['username']
    ).order_by(ModificationRequest.created_at.desc()).all()
    return render_template('investigator/requests.html', requests=reqs)

@app.route('/investigator/request_mod/<int:evidence_id>', methods=['GET', 'POST'])
def investigator_request_mod(evidence_id):
    if 'role' not in session or session['role'] != 'Investigator':
        return redirect(url_for('login'))

    evidence = Evidence.query.get_or_404(evidence_id)
    if evidence.uploaded_by != session['username']:
        flash("You can only request modification of your own evidence.", "error")
        return redirect(url_for('investigator_evidence'))

    # Prevent duplicate active requests for the same file
    existing = ModificationRequest.query.filter(
        ModificationRequest.evidence_id == evidence_id,
        ModificationRequest.requested_by == session['username'],
        ModificationRequest.status.in_(['pending_supervisor', 'pending_court'])
    ).first()
    if existing:
        flash("A modification request for this file is already pending.", "warning")
        return redirect(url_for('investigator_evidence'))

    if request.method == 'POST':
        reason      = request.form.get('reason', '').strip()
        description = request.form.get('description', '').strip()
        if not reason or not description:
            flash("Reason and description are required.", "error")
        else:
            db.session.add(ModificationRequest(
                evidence_id=evidence_id,
                requested_by=session['username'],
                reason=reason,
                description=description,
                status='pending_supervisor'
            ))
            db.session.commit()
            flash("Modification request submitted to Supervisor for review.", "info")
            return redirect(url_for('investigator_evidence'))

    user = User.query.filter_by(username=session['username']).first()
    return render_template('investigator/request_mod.html', evidence=evidence, user=user)

@app.route('/investigator/upload', methods=['GET', 'POST'])
def investigator_upload():
    if 'role' not in session or session['role'] != 'Investigator':
        return redirect(url_for('login'))

    if request.method == 'POST':
        upload_type = request.form.get('upload_type', 'original')

        # --- Shared file validation ---
        file = request.files.get('file')
        if not file or file.filename == '':
            flash("No file selected.", "error")
            return redirect(url_for('investigator_upload'))
        if not allowed_file(file.filename):
            flash("File type not allowed.", "error")
            return redirect(url_for('investigator_upload'))

        if upload_type == 'original':
            case_id = secure_filename(request.form.get('case_id', '').strip())
            if not case_id:
                flash("Case ID is required.", "error")
                return redirect(url_for('investigator_upload'))

            case_folder = os.path.join(app.config['UPLOAD_FOLDER'], case_id)
            os.makedirs(case_folder, exist_ok=True)
            filename = secure_filename(file.filename)
            filepath = os.path.join(case_folder, filename)
            file.save(filepath)

            file_hash = generate_file_hash(filepath)
            timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
            receipt   = store_hash_on_blockchain(file_hash, timestamp, session['username'])
            tx_hash   = receipt.transactionHash.hex() if receipt else "N/A"

            db.session.add(Evidence(
                case_id=case_id, filename=filename, file_hash=file_hash,
                uploaded_by=session['username'],
                timestamp=datetime.now(ZoneInfo("Asia/Kolkata")),
                tx_hash=tx_hash, version_number=1, is_edited=False
            ))
            db.session.commit()

            if receipt:
                flash(f"'{filename}' uploaded to Case '{case_id}' and secured on blockchain!", "info")
            else:
                flash("Blockchain unavailable. File saved locally.", "warning")

        elif upload_type == 'edited':
            evidence_id  = request.form.get('evidence_id')
            approved_req = ModificationRequest.query.filter_by(
                evidence_id=int(evidence_id),
                requested_by=session['username'],
                status='approved'
            ).first() if evidence_id else None

            if not approved_req:
                flash("No approved modification request found for this file.", "error")
                return redirect(url_for('investigator_upload'))

            original = Evidence.query.get(int(evidence_id))
            submitted_name = secure_filename(file.filename)
            if submitted_name != original.filename:
                flash(f"Filename mismatch! Expected '{original.filename}'.", "error")
                return redirect(url_for('investigator_upload'))

            case_folder = os.path.join(app.config['UPLOAD_FOLDER'], original.case_id)
            os.makedirs(case_folder, exist_ok=True)
            filepath = os.path.join(case_folder, submitted_name)
            file.save(filepath)

            file_hash   = generate_file_hash(filepath)
            timestamp   = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
            receipt     = store_hash_on_blockchain(file_hash, timestamp, session['username'])
            tx_hash     = receipt.transactionHash.hex() if receipt else "N/A"
            new_version = original.version_number + 1

            db.session.add(Evidence(
                case_id=original.case_id, filename=submitted_name,
                file_hash=file_hash, uploaded_by=session['username'],
                timestamp=datetime.now(ZoneInfo("Asia/Kolkata")),
                tx_hash=tx_hash, version_number=new_version, is_edited=True
            ))
            approved_req.status = 'completed'
            db.session.commit()
            flash(f"Edited v{new_version} of '{submitted_name}' secured on blockchain!", "info")

        return redirect(url_for('investigator_upload'))

    # GET — collect evidences approved for editing
    approved_evidences = [
        Evidence.query.get(r.evidence_id)
        for r in ModificationRequest.query.filter_by(
            requested_by=session['username'], status='approved'
        ).all()
        if Evidence.query.get(r.evidence_id)
    ]
    return render_template('investigator/upload.html', approved_evidences=approved_evidences)


# ============================================================
#  SUPERVISOR ROUTES
# ============================================================

@app.route('/supervisor/dashboard')
def supervisor_dashboard():
    if 'role' not in session or session['role'] != 'Supervisor':
        return redirect(url_for('login'))
    evidences = _build_supervisor_evidence_list(Evidence.query.all())
    return render_template('supervisor/dashboard.html',
                           evidences=evidences, searched=False,
                           search_results=[], search_query='')

@app.route('/supervisor/mod_requests', methods=['GET', 'POST'])
def supervisor_mod_requests():
    if 'role' not in session or session['role'] != 'Supervisor':
        return redirect(url_for('login'))

    if request.method == 'POST':
        mod_req = ModificationRequest.query.get(request.form.get('req_id'))
        if mod_req and mod_req.status == 'pending_supervisor':
            mod_req.supervisor_comment = request.form.get('comment', '').strip()
            if request.form.get('action') == 'approve':
                mod_req.status = 'pending_court'
                flash("Request approved and forwarded to Court.", "info")
            else:
                mod_req.status = 'rejected'
                flash("Request rejected.", "info")
            db.session.commit()
        return redirect(url_for('supervisor_mod_requests'))

    pending = ModificationRequest.query.filter_by(
        status='pending_supervisor'
    ).order_by(ModificationRequest.created_at.desc()).all()
    return render_template('supervisor/mod_requests.html', requests=pending)


# ============================================================
#  COURT ROUTES
# ============================================================

@app.route('/court/dashboard')
def court_dashboard():
    if 'role' not in session or session['role'] != 'Court':
        return redirect(url_for('login'))

    users         = User.query.all()
    evidence_data = _build_court_evidence_list(Evidence.query.all())
    return render_template('court/dashboard.html',
                           users=users, evidences=evidence_data,
                           searched=False, search_results=[], search_query='')

@app.route('/court/mod_requests', methods=['GET', 'POST'])
def court_mod_requests():
    if 'role' not in session or session['role'] != 'Court':
        return redirect(url_for('login'))

    if request.method == 'POST':
        mod_req = ModificationRequest.query.get(request.form.get('req_id'))
        if mod_req and mod_req.status == 'pending_court':
            mod_req.court_comment = request.form.get('comment', '').strip()
            if request.form.get('action') == 'approve':
                mod_req.status = 'approved'
                flash("Modification approved. Investigator can now upload the edited file.", "info")
            else:
                mod_req.status = 'rejected'
                flash("Modification request rejected.", "info")
            db.session.commit()
        return redirect(url_for('court_mod_requests'))

    pending = ModificationRequest.query.filter_by(
        status='pending_court'
    ).order_by(ModificationRequest.created_at.desc()).all()
    return render_template('court/mod_requests.html', requests=pending)


# ------------------- SHARED SEARCH (Supervisor & Court) -------------------
@app.route('/search_case', methods=['GET', 'POST'])
def search_case():
    if 'role' not in session or session['role'] not in ('Supervisor', 'Court'):
        return redirect(url_for('login'))

    search_query   = (request.form if request.method == 'POST' else request.args).get('case_id', '').strip()
    search_results = []
    searched       = bool(search_query)

    if searched:
        for e in Evidence.query.filter_by(case_id=search_query).all():
            fp = os.path.join(app.config['UPLOAD_FOLDER'], e.case_id, e.filename)
            if os.path.exists(fp):
                ch = generate_file_hash(fp)
                bv = verify_hash_on_blockchain(e.file_hash)
                is_tampered = not (ch == e.file_hash and bv)
            else:
                is_tampered = True
            search_results.append({
                'case_id': e.case_id, 'filename': e.filename,
                'uploaded_by': e.uploaded_by, 'timestamp': e.timestamp,
                'file_hash': e.file_hash,
                'tx_hash': e.tx_hash or 'N/A',
                'is_tampered': is_tampered,
            })

    if session['role'] == 'Supervisor':
        evidences = _build_supervisor_evidence_list(Evidence.query.all())
        return render_template('supervisor/dashboard.html',
                               evidences=evidences, search_results=search_results,
                               search_query=search_query, searched=searched)
    else:
        users         = User.query.all()
        evidence_data = _build_court_evidence_list(Evidence.query.all())
        return render_template('court/dashboard.html',
                               users=users, evidences=evidence_data,
                               search_results=search_results,
                               search_query=search_query, searched=searched)


# ------------------- ADMIN UTILITY -------------------
@app.route('/create_test_users')
def create_test_users():
    """One-time route to seed the initial Court admin account."""
    if User.query.filter_by(username="court1").first():
        return "Court admin user already exists."
    court = User(
        username="court1",
        password=generate_password_hash("1234"),
        role="Court",
        email=app.config.get('GMAIL_USERNAME')
    )
    db.session.add(court)
    db.session.commit()
    return "Court admin user created!"


# ============================================================
#  PRIVATE HELPERS
# ============================================================

def _build_supervisor_evidence_list(evidences):
    """Return a list of dicts suitable for the supervisor dashboard table."""
    result = []
    for e in evidences:
        fp = os.path.join(app.config['UPLOAD_FOLDER'], e.case_id, e.filename)
        if os.path.exists(fp):
            ch = generate_file_hash(fp)
            bv = verify_hash_on_blockchain(e.file_hash)
            is_valid = (ch == e.file_hash) and bv
        else:
            is_valid = False
        result.append({
            'case_id':     e.case_id,
            'filename':    e.filename,
            'uploaded_by': e.uploaded_by,
            'timestamp':   e.timestamp,
            'file_hash':   e.file_hash,
            'is_valid':    is_valid,
        })
    return result

def _build_court_evidence_list(evidences):
    """Return a list of dicts suitable for the court dashboard table."""
    result = []
    for e in evidences:
        fp = os.path.join(app.config['UPLOAD_FOLDER'], e.case_id, e.filename)
        if os.path.exists(fp):
            is_tampered = generate_file_hash(fp) != e.file_hash
        else:
            is_tampered = True
        result.append({
            'case_id':     e.case_id,
            'filename':    e.filename,
            'uploaded_by': e.uploaded_by,
            'timestamp':   e.timestamp,
            'tx_hash':     e.tx_hash or 'N/A',
            'is_tampered': is_tampered,
        })
    return result


# ============================================================
#  RUN
# ============================================================
if __name__ == '__main__':
    app.run(debug=True)
