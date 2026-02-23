import os
import io
import csv
import math
import json
import zipfile
from functools import wraps
from datetime import date, datetime

from flask import (Flask, render_template, request, redirect, url_for,
                   flash, send_file, send_from_directory, jsonify)
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash

from config import Config
import database as db
import risk_engine
import doc_generator

app = Flask(__name__)
app.config.from_object(Config)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Vă rugăm să vă autentificați pentru a accesa această pagină.'
login_manager.login_message_category = 'warning'

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# --- User model pentru Flask-Login ---

class User(UserMixin):
    def __init__(self, user_row):
        self.id = user_row['id']
        self.username = user_row['username']
        self.role = user_row['role']

    @property
    def is_admin(self):
        return self.role == 'admin'


@login_manager.user_loader
def load_user(user_id):
    user_row = db.get_user_by_id(int(user_id))
    if user_row:
        return User(user_row)
    return None


def admin_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_admin:
            flash('Nu aveți permisiunea de a accesa această pagină.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


@app.before_request
def before_request():
    db.init_db()
    # La prima rulare, creează cont admin implicit dacă nu există utilizatori
    if db.count_users() == 0:
        db.create_user(
            username='admin',
            password_hash=generate_password_hash(Config.ADMIN_DEFAULT_PASSWORD, method='pbkdf2:sha256'),
            role='admin'
        )


# --- Autentificare ---

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user_row = db.get_user_by_username(username)
        if user_row and check_password_hash(user_row['password_hash'], password):
            user = User(user_row)
            login_user(user)
            next_page = request.args.get('next')
            flash(f'Bine ați venit, {user.username}!', 'success')
            return redirect(next_page or url_for('index'))
        flash('Nume de utilizator sau parolă incorectă.', 'danger')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Ați fost deconectat.', 'info')
    return redirect(url_for('login'))


# --- Administrare utilizatori ---

@app.route('/admin/users')
@admin_required
def admin_users():
    users = db.get_all_users()
    return render_template('admin_users.html', users=users)


@app.route('/admin/users/new', methods=['GET', 'POST'])
@admin_required
def admin_user_new():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        role = request.form.get('role', 'user')
        if db.get_user_by_username(username):
            flash('Acest nume de utilizator există deja.', 'danger')
            return render_template('admin_user_form.html', user=None)
        if len(password) < 4:
            flash('Parola trebuie să aibă cel puțin 4 caractere.', 'danger')
            return render_template('admin_user_form.html', user=None)
        db.create_user(username, generate_password_hash(password, method='pbkdf2:sha256'), role)
        flash(f'Utilizatorul "{username}" a fost creat.', 'success')
        return redirect(url_for('admin_users'))
    return render_template('admin_user_form.html', user=None)


@app.route('/admin/users/<int:user_id>/edit', methods=['GET', 'POST'])
@admin_required
def admin_user_edit(user_id):
    user = db.get_user_by_id(user_id)
    if not user:
        flash('Utilizatorul nu a fost găsit.', 'danger')
        return redirect(url_for('admin_users'))
    if request.method == 'POST':
        username = request.form['username'].strip()
        role = request.form.get('role', 'user')
        new_password = request.form.get('password', '').strip()
        existing = db.get_user_by_username(username)
        if existing and existing['id'] != user_id:
            flash('Acest nume de utilizator există deja.', 'danger')
            return render_template('admin_user_form.html', user=user)
        db.update_user(user_id, username, role)
        if new_password:
            if len(new_password) < 4:
                flash('Parola trebuie să aibă cel puțin 4 caractere.', 'danger')
                return render_template('admin_user_form.html', user=user)
            db.update_user_password(user_id, generate_password_hash(new_password, method='pbkdf2:sha256'))
            flash('Parola a fost actualizată.', 'success')
        flash(f'Utilizatorul "{username}" a fost actualizat.', 'success')
        return redirect(url_for('admin_users'))
    return render_template('admin_user_form.html', user=user)


@app.route('/admin/users/<int:user_id>/delete', methods=['POST'])
@admin_required
def admin_user_delete(user_id):
    if current_user.id == user_id:
        flash('Nu vă puteți șterge propriul cont.', 'danger')
        return redirect(url_for('admin_users'))
    db.delete_user(user_id)
    flash('Utilizatorul a fost șters.', 'success')
    return redirect(url_for('admin_users'))


# --- Pagina principală ---

@app.route('/')
@login_required
def index():
    sessions = db.get_sessions()
    return render_template('session_list.html', sessions=sessions)


# --- Sesiuni ---

@app.route('/sessions')
@login_required
def session_list():
    sessions = db.get_sessions()
    return render_template('session_list.html', sessions=sessions)


@app.route('/sessions/new', methods=['GET', 'POST'])
@login_required
def session_new():
    if request.method == 'POST':
        name = request.form['name'].strip()
        cod_apel = request.form['cod_apel'].strip()
        titlu_apel = request.form['titlu_apel'].strip()
        session_id = db.create_session(name, cod_apel, titlu_apel)
        flash('Sesiunea a fost creată cu succes.', 'success')
        return redirect(url_for('session_detail', session_id=session_id))
    return render_template('session_form.html')


@app.route('/sessions/<int:session_id>')
@login_required
def session_detail(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    projects = db.get_projects(session_id)
    sampling_run = db.get_latest_sampling_run(session_id)

    stats = {
        'total': len(projects),
        'high_risk': sum(1 for p in projects if p['scor_risc'] >= 7),
        'low_risk': sum(1 for p in projects if p['scor_risc'] < 7),
        'sample_size': sampling_run['sample_size'] if sampling_run else 0,
        'sample_pct': sampling_run['sample_percentage'] if sampling_run else 0,
    }

    return render_template('dashboard.html', session=session, projects=projects, stats=stats)


@app.route('/sessions/<int:session_id>/delete', methods=['POST'])
@login_required
def session_delete(session_id):
    db.delete_session(session_id)
    flash('Sesiunea a fost ștearsă.', 'success')
    return redirect(url_for('session_list'))


# --- Proiecte ---

@app.route('/sessions/<int:session_id>/projects')
@login_required
def project_list(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))
    projects = db.get_projects(session_id)
    return render_template('project_list.html', session=session, projects=projects)


@app.route('/sessions/<int:session_id>/projects/new', methods=['GET', 'POST'])
@login_required
def project_new(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    if request.method == 'POST':
        project_id = db.create_project(
            session_id=session_id,
            cod_smis=request.form['cod_smis'].strip(),
            titlu=request.form['titlu'].strip(),
            solicitant=request.form['solicitant'].strip(),
            factor1=int(request.form.get('factor1', 0)),
            factor1_just=request.form.get('factor1_justificare', '').strip(),
            factor2=int(request.form.get('factor2', 0)),
            factor2_just=request.form.get('factor2_justificare', '').strip(),
            factor3=int(request.form.get('factor3', 0)),
            factor3_just=request.form.get('factor3_justificare', '').strip(),
            intocmit_de=request.form.get('intocmit_de', '').strip(),
            data_intocmirii=request.form.get('data_intocmirii', str(date.today())),
        )
        flash('Proiectul a fost adăugat cu succes.', 'success')
        return redirect(url_for('session_detail', session_id=session_id))

    contracted = db.get_contracted_projects(session_id)
    return render_template('project_form.html', session=session, project=None,
                           today=str(date.today()), contracted=contracted)


@app.route('/sessions/<int:session_id>/projects/<int:project_id>/edit', methods=['GET', 'POST'])
@login_required
def project_edit(session_id, project_id):
    session = db.get_session(session_id)
    project = db.get_project(project_id)
    if not session or not project:
        flash('Proiectul nu a fost găsit.', 'danger')
        return redirect(url_for('session_detail', session_id=session_id))

    if request.method == 'POST':
        db.update_project(
            project_id=project_id,
            cod_smis=request.form['cod_smis'].strip(),
            titlu=request.form['titlu'].strip(),
            solicitant=request.form['solicitant'].strip(),
            factor1=int(request.form.get('factor1', 0)),
            factor1_just=request.form.get('factor1_justificare', '').strip(),
            factor2=int(request.form.get('factor2', 0)),
            factor2_just=request.form.get('factor2_justificare', '').strip(),
            factor3=int(request.form.get('factor3', 0)),
            factor3_just=request.form.get('factor3_justificare', '').strip(),
            intocmit_de=request.form.get('intocmit_de', '').strip(),
            data_intocmirii=request.form.get('data_intocmirii', str(date.today())),
        )
        flash('Proiectul a fost actualizat.', 'success')
        return redirect(url_for('session_detail', session_id=session_id))

    contracted = db.get_contracted_projects(session_id)
    return render_template('project_form.html', session=session, project=project,
                           today=str(date.today()), contracted=contracted)


@app.route('/sessions/<int:session_id>/projects/<int:project_id>/delete', methods=['POST'])
@login_required
def project_delete(session_id, project_id):
    db.delete_project(project_id)
    flash('Proiectul a fost șters.', 'success')
    return redirect(url_for('session_detail', session_id=session_id))


# --- Download document Word ---

@app.route('/sessions/<int:session_id>/projects/<int:project_id>/download')
@login_required
def project_download(session_id, project_id):
    session = db.get_session(session_id)
    project = db.get_project(project_id)
    if not session or not project:
        flash('Proiectul nu a fost găsit.', 'danger')
        return redirect(url_for('session_detail', session_id=session_id))

    filepath, filename = doc_generator.generate_project_doc(dict(project), dict(session))
    return send_file(filepath, as_attachment=True, download_name=filename)


# --- Download toate documentele (ZIP) ---

@app.route('/sessions/<int:session_id>/download-all')
@login_required
def download_all(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    projects = db.get_projects(session_id)
    if not projects:
        flash('Nu există proiecte de descărcat.', 'warning')
        return redirect(url_for('session_detail', session_id=session_id))

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        for project in projects:
            filepath, filename = doc_generator.generate_project_doc(dict(project), dict(session))
            zf.write(filepath, filename)

    zip_buffer.seek(0)
    zip_name = f"Documente_risc_{session['name'].replace(' ', '_')}.zip"
    return send_file(zip_buffer, as_attachment=True, download_name=zip_name, mimetype='application/zip')


# --- Export CSV ---

@app.route('/sessions/<int:session_id>/export-csv')
@login_required
def export_csv(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    projects = db.get_projects(session_id)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Nr.', 'Cod SMIS', 'Titlu cerere', 'Solicitant',
        'Factor 1 (Activitate terți)', 'Justificare F1',
        'Factor 2 (Punct lucru 2025)', 'Justificare F2',
        'Factor 3 (Suspiciuni locație)', 'Justificare F3',
        'Scor risc', 'Întocmit de', 'Data întocmirii'
    ])

    for i, p in enumerate(projects, 1):
        writer.writerow([
            i, p['cod_smis'], p['titlu'], p['solicitant'],
            'Da' if p['factor1'] else 'Nu', p['factor1_justificare'],
            'Da' if p['factor2'] else 'Nu', p['factor2_justificare'],
            'Da' if p['factor3'] else 'Nu', p['factor3_justificare'],
            p['scor_risc'], p['intocmit_de'], p['data_intocmirii']
        ])

    csv_bytes = output.getvalue().encode('utf-8-sig')
    return send_file(
        io.BytesIO(csv_bytes),
        as_attachment=True,
        download_name=f"Proiecte_{session['name'].replace(' ', '_')}.csv",
        mimetype='text/csv'
    )


# --- Import proiecte contractate ---

@app.route('/sessions/<int:session_id>/import', methods=['GET', 'POST'])
@login_required
def import_projects(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    contracted = db.get_contracted_projects(session_id)

    if request.method == 'POST':
        file = request.files.get('file')
        if not file or file.filename == '':
            flash('Selectați un fișier CSV sau Excel.', 'warning')
            return redirect(url_for('import_projects', session_id=session_id))

        filename = file.filename.lower()
        projects_list = []

        try:
            if filename.endswith('.csv'):
                raw = file.read()
                text = raw.decode('utf-8-sig')
                reader = csv.DictReader(io.StringIO(text))
                for row in reader:
                    # Try common column name variations
                    cod_smis = (row.get('Cod SMIS') or row.get('cod_smis') or
                                row.get('CodSMIS') or row.get('Cod smis') or '').strip()
                    titlu = (row.get('Titlu') or row.get('titlu') or
                             row.get('Titlul cererii de finanțare') or
                             row.get('Titlul cererii de finantare') or '').strip()
                    solicitant = (row.get('Solicitant') or row.get('solicitant') or
                                  row.get('Solicitant de finanțare') or
                                  row.get('Solicitant de finantare') or '').strip()
                    if cod_smis:
                        projects_list.append({
                            'cod_smis': cod_smis,
                            'titlu': titlu,
                            'solicitant': solicitant,
                        })

            elif filename.endswith(('.xlsx', '.xls')):
                try:
                    import openpyxl
                except ImportError:
                    flash('Pentru import Excel instalați: pip install openpyxl', 'danger')
                    return redirect(url_for('import_projects', session_id=session_id))

                wb = openpyxl.load_workbook(file, read_only=True, data_only=True)
                ws = wb.active
                rows = list(ws.iter_rows(values_only=True))
                if not rows:
                    flash('Fișierul Excel este gol.', 'warning')
                    return redirect(url_for('import_projects', session_id=session_id))

                # Find column indices from header row
                header = [str(c).strip() if c else '' for c in rows[0]]
                header_lower = [h.lower() for h in header]

                def find_col(names):
                    for name in names:
                        for i, h in enumerate(header_lower):
                            if name.lower() in h:
                                return i
                    return None

                col_smis = find_col(['cod smis', 'codsmis', 'smis'])
                col_titlu = find_col(['titlu', 'cereri'])
                col_solicitant = find_col(['solicitant', 'beneficiar'])

                if col_smis is None:
                    flash('Nu am găsit coloana "Cod SMIS" în fișierul Excel.', 'danger')
                    return redirect(url_for('import_projects', session_id=session_id))

                for row in rows[1:]:
                    cod_smis = str(row[col_smis]).strip() if col_smis is not None and row[col_smis] else ''
                    titlu = str(row[col_titlu]).strip() if col_titlu is not None and row[col_titlu] else ''
                    solicitant = str(row[col_solicitant]).strip() if col_solicitant is not None and row[col_solicitant] else ''
                    if cod_smis and cod_smis != 'None':
                        projects_list.append({
                            'cod_smis': cod_smis,
                            'titlu': titlu,
                            'solicitant': solicitant,
                        })
                wb.close()
            else:
                flash('Format nesuportat. Folosiți CSV sau Excel (.xlsx).', 'danger')
                return redirect(url_for('import_projects', session_id=session_id))

        except Exception as e:
            flash(f'Eroare la citirea fișierului: {str(e)}', 'danger')
            return redirect(url_for('import_projects', session_id=session_id))

        if not projects_list:
            flash('Nu au fost găsite proiecte valide în fișier.', 'warning')
            return redirect(url_for('import_projects', session_id=session_id))

        count = db.import_contracted_projects(session_id, projects_list)
        flash(f'Au fost importate {count} proiecte contractate.', 'success')
        return redirect(url_for('import_projects', session_id=session_id))

    return render_template('import_projects.html', session=session, contracted=contracted)


# --- Import proiecte din rapoarte Word ---

def extract_project_from_docx(file_stream):
    """Extrage datele unui proiect dintr-un document Word generat anterior."""
    from docx import Document

    doc = Document(file_stream)
    t0 = doc.tables[0]
    t1 = doc.tables[1]

    cod_smis = t0.rows[1].cells[1].text.strip()
    titlu = t0.rows[2].cells[1].text.strip()
    solicitant = t0.rows[3].cells[1].text.strip()

    # Factor 1 (row 1)
    factor1 = 1 if t1.rows[1].cells[1].text.strip() == 'Da' else 0
    factor1_just = t1.rows[1].cells[2].text.strip()

    # Factor 2 (row 2)
    factor2 = 1 if t1.rows[2].cells[1].text.strip() == 'Da' else 0
    factor2_just = t1.rows[2].cells[2].text.strip()

    # Factor 3: row 3 = Da, row 4 = Nu (structură specială)
    if t1.rows[3].cells[1].text.strip() == 'Da':
        factor3 = 1
        factor3_just = t1.rows[3].cells[2].text.strip()
    else:
        factor3 = 0
        factor3_just = t1.rows[4].cells[2].text.strip()

    # Întocmit / Data din paragrafe
    intocmit_de = ''
    data_intocmirii = ''
    for para in doc.paragraphs:
        if 'Întocmit' in para.text:
            parts = para.text.split('/')
            intocmit_de = parts[0].replace('Întocmit:', '').replace('Întocmit :', '').strip()
            if len(parts) >= 2:
                data_intocmirii = parts[1].replace('Data:', '').replace('Data :', '').strip()
            break

    return {
        'cod_smis': cod_smis,
        'titlu': titlu,
        'solicitant': solicitant,
        'factor1': factor1,
        'factor1_justificare': factor1_just,
        'factor2': factor2,
        'factor2_justificare': factor2_just,
        'factor3': factor3,
        'factor3_justificare': factor3_just,
        'intocmit_de': intocmit_de,
        'data_intocmirii': data_intocmirii,
    }


@app.route('/sessions/<int:session_id>/import-from-docs', methods=['GET', 'POST'])
@login_required
def import_from_docs(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    imported = []
    skipped = []
    errors = []

    if request.method == 'POST':
        files = request.files.getlist('files')
        if not files or all(f.filename == '' for f in files):
            flash('Selectați cel puțin un fișier Word (.docx).', 'warning')
            return redirect(url_for('import_from_docs', session_id=session_id))

        # Obține codurile SMIS existente în sesiune pentru verificare duplicate
        existing_projects = db.get_projects(session_id)
        existing_codes = {p['cod_smis'] for p in existing_projects}

        for file in files:
            if file.filename == '' or not file.filename.lower().endswith('.docx'):
                errors.append(f'{file.filename}: format nesuportat (doar .docx)')
                continue

            try:
                data = extract_project_from_docx(io.BytesIO(file.read()))

                if not data['cod_smis']:
                    errors.append(f'{file.filename}: Cod SMIS lipsă în document')
                    continue

                if data['cod_smis'] in existing_codes:
                    skipped.append(data['cod_smis'])
                    continue

                db.create_project(
                    session_id=session_id,
                    cod_smis=data['cod_smis'],
                    titlu=data['titlu'],
                    solicitant=data['solicitant'],
                    factor1=data['factor1'],
                    factor1_just=data['factor1_justificare'],
                    factor2=data['factor2'],
                    factor2_just=data['factor2_justificare'],
                    factor3=data['factor3'],
                    factor3_just=data['factor3_justificare'],
                    intocmit_de=data['intocmit_de'],
                    data_intocmirii=data['data_intocmirii'] or str(date.today()),
                )
                imported.append(data['cod_smis'])
                existing_codes.add(data['cod_smis'])

            except Exception as e:
                errors.append(f'{file.filename}: {str(e)}')

        # Mesaje rezumat
        if imported:
            flash(f'Importate cu succes: {len(imported)} proiecte ({", ".join(imported)})', 'success')
        if skipped:
            flash(f'Ignorate (duplicate): {len(skipped)} proiecte ({", ".join(skipped)})', 'warning')
        if errors:
            flash(f'Erori: {"; ".join(errors)}', 'danger')

        if not imported and not skipped and not errors:
            flash('Nu au fost găsite fișiere .docx valide.', 'warning')

        return redirect(url_for('import_from_docs', session_id=session_id))

    projects = db.get_projects(session_id)
    return render_template('import_from_docs.html', session=session, projects=projects)


@app.route('/api/sessions/<int:session_id>/contracted-projects')
@login_required
def api_contracted_projects(session_id):
    """API endpoint for dropdown autocomplete."""
    contracted = db.get_contracted_projects(session_id)
    return jsonify([{
        'cod_smis': p['cod_smis'],
        'titlu': p['titlu'],
        'solicitant': p['solicitant'],
    } for p in contracted])


# --- Eșantionare ---

@app.route('/sessions/<int:session_id>/sampling', methods=['GET', 'POST'])
@login_required
def sampling(session_id):
    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    projects = db.get_projects(session_id)
    projects_list = [dict(p) for p in projects]
    total_projects = len(projects_list)
    min_sample = math.ceil(0.15 * total_projects) if total_projects > 0 else 0
    high_risk_count = sum(1 for p in projects_list if p['scor_risc'] >= 7)

    if request.method == 'POST' and total_projects > 0:
        sample, high_risk, random_selected, tie_info, seed = risk_engine.generate_sample(projects_list)
        sample_ids = [p['id'] for p in sample]
        sample_pct = (len(sample) / total_projects) * 100

        db.save_sampling_run(
            session_id=session_id,
            total_projects=total_projects,
            high_risk_count=len(high_risk),
            sample_size=len(sample),
            sample_percentage=sample_pct,
            selected_project_ids=sample_ids,
            random_seed=seed,
            tie_info=tie_info
        )
        msg = f'Eșantion generat: {len(sample)} proiecte ({sample_pct:.1f}%)'
        if tie_info:
            msg += f' — Egalitate la scor {tie_info["scor"]}: {tie_info["selected_count"]} din {tie_info["total_in_group"]} selectate aleator'
        flash(msg, 'success')
        return redirect(url_for('sampling', session_id=session_id))

    sampling_run = db.get_latest_sampling_run(session_id)

    sample_projects = []
    non_sample_projects = []
    tie_info = None
    if sampling_run:
        selected_ids = set(sampling_run['selected_project_ids'])
        tie_info = sampling_run.get('tie_info')
        for p in projects_list:
            if p['id'] in selected_ids:
                sample_projects.append(p)
            else:
                non_sample_projects.append(p)
        sample_projects.sort(key=lambda x: x['scor_risc'], reverse=True)

    return render_template('sampling.html',
                           session=session,
                           total_projects=total_projects,
                           min_sample=min_sample,
                           high_risk_count=high_risk_count,
                           sampling_run=sampling_run,
                           sample_projects=sample_projects,
                           non_sample_projects=non_sample_projects,
                           tie_info=tie_info)


# --- Export raport eșantionare (Word) ---

@app.route('/sessions/<int:session_id>/export-sample-report')
@login_required
def export_sample_report(session_id):
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT

    session = db.get_session(session_id)
    if not session:
        flash('Sesiunea nu a fost găsită.', 'danger')
        return redirect(url_for('session_list'))

    sampling_run = db.get_latest_sampling_run(session_id)
    if not sampling_run:
        flash('Nu există eșantion generat.', 'warning')
        return redirect(url_for('sampling', session_id=session_id))

    projects = db.get_projects(session_id)
    projects_dict = {p['id']: dict(p) for p in projects}
    tie_info = sampling_run.get('tie_info')

    doc = Document()

    # Stiluri
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(11)

    # Titlu
    title = doc.add_heading('RAPORT EȘANTIONARE', level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_heading('Vizite la fața locului', level=2)
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('Conform Instrucțiunii 28/23.01.2026')
    run.italic = True
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(100, 100, 100)

    doc.add_paragraph()

    # Informații sesiune
    doc.add_heading('1. Informații generale', level=2)
    info_table = doc.add_table(rows=5, cols=2)
    info_table.style = 'Light Grid Accent 1'
    info_data = [
        ('Sesiune', session['name']),
        ('Cod apel', session['cod_apel']),
        ('Titlu apel', session['titlu_apel']),
        ('Data generării', sampling_run['created_at'][:16]),
        ('Seed aleator (reproducibilitate)', str(sampling_run['random_seed'])),
    ]
    for i, (label, value) in enumerate(info_data):
        info_table.rows[i].cells[0].text = label
        info_table.rows[i].cells[1].text = value
        for paragraph in info_table.rows[i].cells[0].paragraphs:
            for run in paragraph.runs:
                run.bold = True

    doc.add_paragraph()

    # Statistici
    doc.add_heading('2. Statistici eșantionare', level=2)
    stats_table = doc.add_table(rows=5, cols=2)
    stats_table.style = 'Light Grid Accent 1'
    min_prag = math.ceil(0.15 * sampling_run['total_projects'])
    stats_data = [
        ('Total proiecte contractate', str(sampling_run['total_projects'])),
        ('Proiecte risc ridicat (≥7) selectate', str(sampling_run['high_risk_count'])),
        ('Prag minim 15%', f'{min_prag} proiecte'),
        ('Dimensiune eșantion final', f'{sampling_run["sample_size"]} proiecte'),
        ('Procent eșantionare', f'{sampling_run["sample_percentage"]:.1f}%'),
    ]
    for i, (label, value) in enumerate(stats_data):
        stats_table.rows[i].cells[0].text = label
        stats_table.rows[i].cells[1].text = value
        for paragraph in stats_table.rows[i].cells[0].paragraphs:
            for run in paragraph.runs:
                run.bold = True

    doc.add_paragraph()

    # Metodologie
    doc.add_heading('3. Metodologia de selecție', level=2)
    doc.add_paragraph(
        'Eșantionarea a fost realizată conform următoarei metodologii:'
    )
    doc.add_paragraph(
        'Etapa 1 — Sortare descrescătoare: Toate proiectele se grupează pe niveluri '
        'de scor (15, 11, 7, 3).',
        style='List Bullet'
    )
    doc.add_paragraph(
        'Etapa 2 — Selecție grup cu grup: Se includ proiectele începând cu scorul cel '
        'mai mare, până se atinge pragul de 15%.',
        style='List Bullet'
    )
    doc.add_paragraph(
        'Etapa 3 — Selecție aleatorie în caz de egalitate: Când un grup cu același scor '
        'nu încape complet (inclusiv scor ≥ 7), selecția se face prin tragere aleatorie '
        'doar între proiectele cu scor egal.',
        style='List Bullet'
    )

    # Info egalitate dacă există
    if tie_info:
        doc.add_paragraph()
        p = doc.add_paragraph()
        run = p.add_run('⚠ Situație de egalitate identificată: ')
        run.bold = True
        p.add_run(
            f'La scorul {tie_info["scor"]}, au existat {tie_info["total_in_group"]} proiecte '
            f'eligibile, din care au fost selectate aleator {tie_info["selected_count"]}.'
        )
        p = doc.add_paragraph()
        p.add_run('Proiecte în grupul de egalitate: ').bold = True
        p.add_run(', '.join(tie_info.get('all_in_group', [])))
        p = doc.add_paragraph()
        p.add_run('Proiecte selectate aleator: ').bold = True
        p.add_run(', '.join(tie_info.get('selected', [])))

    doc.add_paragraph()

    # Tabel proiecte selectate
    doc.add_heading('4. Proiecte selectate în eșantion', level=2)

    selected_ids = sampling_run['selected_project_ids']
    selected_list = [projects_dict[pid] for pid in selected_ids if pid in projects_dict]
    selected_list.sort(key=lambda x: x['scor_risc'], reverse=True)

    if selected_list:
        sample_table = doc.add_table(rows=1, cols=5)
        sample_table.style = 'Light Grid Accent 1'
        headers = ['Nr.', 'Cod SMIS', 'Solicitant', 'Scor risc', 'Motiv selecție']
        for i, h in enumerate(headers):
            sample_table.rows[0].cells[i].text = h
            for paragraph in sample_table.rows[0].cells[i].paragraphs:
                for run in paragraph.runs:
                    run.bold = True

        for idx, p in enumerate(selected_list, 1):
            row = sample_table.add_row()
            if tie_info and p['cod_smis'] in tie_info.get('selected', []):
                motiv = 'Selecție aleatorie (egalitate)'
            else:
                motiv = 'Scor superior'
            row.cells[0].text = str(idx)
            row.cells[1].text = p['cod_smis']
            row.cells[2].text = p['solicitant']
            row.cells[3].text = str(p['scor_risc'])
            row.cells[4].text = motiv

    doc.add_paragraph()

    # Proiecte neselectate
    non_selected = [p for p in projects_dict.values()
                    if p['id'] not in set(selected_ids)]
    non_selected.sort(key=lambda x: x['scor_risc'], reverse=True)

    if non_selected:
        doc.add_heading('5. Proiecte neselectate', level=2)
        ns_table = doc.add_table(rows=1, cols=4)
        ns_table.style = 'Light Grid Accent 1'
        ns_headers = ['Nr.', 'Cod SMIS', 'Solicitant', 'Scor risc']
        for i, h in enumerate(ns_headers):
            ns_table.rows[0].cells[i].text = h
            for paragraph in ns_table.rows[0].cells[i].paragraphs:
                for run in paragraph.runs:
                    run.bold = True

        for idx, p in enumerate(non_selected, 1):
            row = ns_table.add_row()
            row.cells[0].text = str(idx)
            row.cells[1].text = p['cod_smis']
            row.cells[2].text = p['solicitant']
            row.cells[3].text = str(p['scor_risc'])

    # Footer
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('Programul Tranziție Justă 2021-2027')
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(150, 150, 150)

    # Salvare în buffer
    doc_buffer = io.BytesIO()
    doc.save(doc_buffer)
    doc_buffer.seek(0)

    return send_file(
        doc_buffer,
        as_attachment=True,
        download_name=f"Raport_esantionare_{session['name'].replace(' ', '_')}.docx",
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )


if __name__ == '__main__':
    db.init_db()
    doc_generator.ensure_generated_dir()
    app.run(debug=Config.DEBUG, port=5001)
