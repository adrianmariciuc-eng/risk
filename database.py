import sqlite3
import os
from datetime import datetime
from config import Config

DB_PATH = Config.DATABASE_PATH


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            cod_apel TEXT NOT NULL,
            titlu_apel TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            cod_smis TEXT NOT NULL,
            titlu TEXT NOT NULL,
            solicitant TEXT NOT NULL,
            factor1 INTEGER NOT NULL DEFAULT 0,
            factor1_justificare TEXT DEFAULT '',
            factor2 INTEGER NOT NULL DEFAULT 0,
            factor2_justificare TEXT DEFAULT '',
            factor3 INTEGER NOT NULL DEFAULT 0,
            factor3_justificare TEXT DEFAULT '',
            scor_risc INTEGER NOT NULL DEFAULT 3,
            intocmit_de TEXT DEFAULT '',
            data_intocmirii DATE DEFAULT '',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS contracted_projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            cod_smis TEXT NOT NULL,
            titlu TEXT NOT NULL,
            solicitant TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'user')),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS sampling_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            total_projects INTEGER NOT NULL,
            high_risk_count INTEGER NOT NULL,
            sample_size INTEGER NOT NULL,
            sample_percentage REAL NOT NULL,
            selected_project_ids TEXT NOT NULL,
            random_seed INTEGER NOT NULL,
            tie_info TEXT DEFAULT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );
    ''')
    conn.commit()
    conn.close()


# --- Sessions ---

def create_session(name, cod_apel, titlu_apel):
    conn = get_db()
    cursor = conn.execute(
        'INSERT INTO sessions (name, cod_apel, titlu_apel) VALUES (?, ?, ?)',
        (name, cod_apel, titlu_apel)
    )
    conn.commit()
    session_id = cursor.lastrowid
    conn.close()
    return session_id


def get_sessions():
    conn = get_db()
    sessions = conn.execute(
        'SELECT s.*, COUNT(p.id) as project_count '
        'FROM sessions s LEFT JOIN projects p ON s.id = p.session_id '
        'GROUP BY s.id ORDER BY s.created_at DESC'
    ).fetchall()
    conn.close()
    return sessions


def get_session(session_id):
    conn = get_db()
    session = conn.execute('SELECT * FROM sessions WHERE id = ?', (session_id,)).fetchone()
    conn.close()
    return session


def delete_session(session_id):
    conn = get_db()
    conn.execute('DELETE FROM sessions WHERE id = ?', (session_id,))
    conn.commit()
    conn.close()


# --- Projects ---

def create_project(session_id, cod_smis, titlu, solicitant, factor1, factor1_just,
                   factor2, factor2_just, factor3, factor3_just, intocmit_de, data_intocmirii):
    scor = calculate_score(factor1, factor2, factor3)
    conn = get_db()
    cursor = conn.execute(
        '''INSERT INTO projects (session_id, cod_smis, titlu, solicitant,
           factor1, factor1_justificare, factor2, factor2_justificare,
           factor3, factor3_justificare, scor_risc, intocmit_de, data_intocmirii)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (session_id, cod_smis, titlu, solicitant, factor1, factor1_just,
         factor2, factor2_just, factor3, factor3_just, scor, intocmit_de, data_intocmirii)
    )
    conn.commit()
    project_id = cursor.lastrowid
    conn.close()
    return project_id


def update_project(project_id, cod_smis, titlu, solicitant, factor1, factor1_just,
                   factor2, factor2_just, factor3, factor3_just, intocmit_de, data_intocmirii):
    scor = calculate_score(factor1, factor2, factor3)
    conn = get_db()
    conn.execute(
        '''UPDATE projects SET cod_smis=?, titlu=?, solicitant=?,
           factor1=?, factor1_justificare=?, factor2=?, factor2_justificare=?,
           factor3=?, factor3_justificare=?, scor_risc=?, intocmit_de=?, data_intocmirii=?
           WHERE id=?''',
        (cod_smis, titlu, solicitant, factor1, factor1_just,
         factor2, factor2_just, factor3, factor3_just, scor, intocmit_de, data_intocmirii, project_id)
    )
    conn.commit()
    conn.close()


def get_projects(session_id):
    conn = get_db()
    projects = conn.execute(
        'SELECT * FROM projects WHERE session_id = ? ORDER BY created_at DESC',
        (session_id,)
    ).fetchall()
    conn.close()
    return projects


def get_project(project_id):
    conn = get_db()
    project = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
    conn.close()
    return project


def delete_project(project_id):
    conn = get_db()
    conn.execute('DELETE FROM projects WHERE id = ?', (project_id,))
    conn.commit()
    conn.close()


# --- Sampling ---

def save_sampling_run(session_id, total_projects, high_risk_count, sample_size,
                      sample_percentage, selected_project_ids, random_seed, tie_info=None):
    import json
    conn = get_db()
    cursor = conn.execute(
        '''INSERT INTO sampling_runs (session_id, total_projects, high_risk_count,
           sample_size, sample_percentage, selected_project_ids, random_seed, tie_info)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (session_id, total_projects, high_risk_count, sample_size,
         sample_percentage, json.dumps(selected_project_ids), random_seed,
         json.dumps(tie_info) if tie_info else None)
    )
    conn.commit()
    run_id = cursor.lastrowid
    conn.close()
    return run_id


def get_latest_sampling_run(session_id):
    import json
    conn = get_db()
    run = conn.execute(
        'SELECT * FROM sampling_runs WHERE session_id = ? ORDER BY created_at DESC LIMIT 1',
        (session_id,)
    ).fetchone()
    conn.close()
    if run:
        run = dict(run)
        run['selected_project_ids'] = json.loads(run['selected_project_ids'])
        run['tie_info'] = json.loads(run['tie_info']) if run.get('tie_info') else None
    return run


def calculate_score(factor1, factor2, factor3):
    return (5 if factor1 else 1) + (5 if factor2 else 1) + (5 if factor3 else 1)


# --- Contracted Projects (imported list) ---

def import_contracted_projects(session_id, projects_list):
    """Import a list of dicts with keys: cod_smis, titlu, solicitant."""
    conn = get_db()
    conn.execute('DELETE FROM contracted_projects WHERE session_id = ?', (session_id,))
    for p in projects_list:
        conn.execute(
            'INSERT INTO contracted_projects (session_id, cod_smis, titlu, solicitant) VALUES (?, ?, ?, ?)',
            (session_id, p['cod_smis'], p['titlu'], p['solicitant'])
        )
    conn.commit()
    conn.close()
    return len(projects_list)


def get_contracted_projects(session_id):
    conn = get_db()
    projects = conn.execute(
        'SELECT * FROM contracted_projects WHERE session_id = ? ORDER BY cod_smis',
        (session_id,)
    ).fetchall()
    conn.close()
    return projects


# --- Users ---

def count_users():
    conn = get_db()
    count = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    conn.close()
    return count


def create_user(username, password_hash, role='user'):
    conn = get_db()
    cursor = conn.execute(
        'INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)',
        (username, password_hash, role)
    )
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return user_id


def get_user_by_id(user_id):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    return user


def get_user_by_username(username):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    conn.close()
    return user


def get_all_users():
    conn = get_db()
    users = conn.execute('SELECT * FROM users ORDER BY created_at DESC').fetchall()
    conn.close()
    return users


def update_user(user_id, username, role):
    conn = get_db()
    conn.execute(
        'UPDATE users SET username = ?, role = ? WHERE id = ?',
        (username, role, user_id)
    )
    conn.commit()
    conn.close()


def update_user_password(user_id, password_hash):
    conn = get_db()
    conn.execute(
        'UPDATE users SET password_hash = ? WHERE id = ?',
        (password_hash, user_id)
    )
    conn.commit()
    conn.close()


def delete_user(user_id):
    conn = get_db()
    conn.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
