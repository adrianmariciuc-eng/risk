import os
import shutil
from docx import Document
from docx.shared import Pt
from config import Config

TEMPLATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'Calcul risc apel MICRO_CONTRACTARE.docx')
GENERATED_DIR = Config.GENERATED_DOCS_DIR


def ensure_generated_dir():
    os.makedirs(GENERATED_DIR, exist_ok=True)


def set_cell_text(cell, text):
    """Setează textul unei celule păstrând formatarea existentă."""
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.text = ''
    if cell.paragraphs and cell.paragraphs[0].runs:
        cell.paragraphs[0].runs[0].text = str(text)
    else:
        cell.paragraphs[0].text = str(text)


def generate_project_doc(project, session):
    """
    Generează documentul Word pentru un proiect folosind template-ul existent.

    Template structure:
    - Table 0: Info proiect (6 rows x 2 cols)
      [1,1] = Cod SMIS
      [2,1] = Titlul cererii de finanțare
      [3,1] = Solicitant
      [4,1] = Cod apel (din sesiune)
      [5,1] = Titlu apel (din sesiune)

    - Table 1: Factori de risc (7 rows x 4 cols)
      [1,1] = Factor 1 valoare (Da/Nu)
      [1,2] = Factor 1 justificare
      [1,3] = Factor 1 grad risc (5 sau 1)
      [2,1] = Factor 2 valoare (Da/Nu)
      [2,2] = Factor 2 justificare
      [2,3] = Factor 2 grad risc (5 sau 1)
      [3,1] = Factor 3 Da valoare
      [3,2] = Factor 3 justificare (dacă Da)
      [3,3] = Factor 3 grad risc Da (5)
      [4,1] = Factor 3 Nu valoare
      [4,2] = Factor 3 justificare (dacă Nu)
      [4,3] = Factor 3 grad risc Nu (1)
      [5,3] = Punctaj total

    - Paragraf 8: Întocmit/Data
    """
    ensure_generated_dir()
    doc = Document(TEMPLATE_PATH)

    # --- Table 0: Info proiect ---
    table0 = doc.tables[0]
    set_cell_text(table0.rows[1].cells[1], project['cod_smis'])
    set_cell_text(table0.rows[2].cells[1], project['titlu'])
    set_cell_text(table0.rows[3].cells[1], project['solicitant'])
    set_cell_text(table0.rows[4].cells[1], session['cod_apel'])
    set_cell_text(table0.rows[5].cells[1], session['titlu_apel'])

    # --- Table 1: Factori de risc ---
    table1 = doc.tables[1]

    factor1_val = bool(project['factor1'])
    factor2_val = bool(project['factor2'])
    factor3_val = bool(project['factor3'])

    # Factor 1 (row 1)
    set_cell_text(table1.rows[1].cells[1], 'Da' if factor1_val else 'Nu')
    set_cell_text(table1.rows[1].cells[2], project['factor1_justificare'] or '')
    set_cell_text(table1.rows[1].cells[3], '5' if factor1_val else '1')

    # Factor 2 (row 2)
    set_cell_text(table1.rows[2].cells[1], 'Da' if factor2_val else 'Nu')
    set_cell_text(table1.rows[2].cells[2], project['factor2_justificare'] or '')
    set_cell_text(table1.rows[2].cells[3], '5' if factor2_val else '1')

    # Factor 3 - structură specială: row 3 = Da, row 4 = Nu
    if factor3_val:
        set_cell_text(table1.rows[3].cells[1], 'Da')
        set_cell_text(table1.rows[3].cells[2], project['factor3_justificare'] or '')
        set_cell_text(table1.rows[3].cells[3], '5')
        set_cell_text(table1.rows[4].cells[1], '')
        set_cell_text(table1.rows[4].cells[2], '')
        set_cell_text(table1.rows[4].cells[3], '')
    else:
        set_cell_text(table1.rows[3].cells[1], '')
        set_cell_text(table1.rows[3].cells[2], '')
        set_cell_text(table1.rows[3].cells[3], '')
        set_cell_text(table1.rows[4].cells[1], 'Nu')
        set_cell_text(table1.rows[4].cells[2], project['factor3_justificare'] or '')
        set_cell_text(table1.rows[4].cells[3], '1')

    # Punctaj total (row 5, col 3)
    set_cell_text(table1.rows[5].cells[3], str(project['scor_risc']))

    # --- Paragraf Întocmit/Data ---
    intocmit_text = f"Întocmit: {project['intocmit_de']} / Data: {project['data_intocmirii']}"
    for i, para in enumerate(doc.paragraphs):
        if 'Întocmit' in para.text and '/Data' in para.text:
            for run in para.runs:
                run.text = ''
            if para.runs:
                para.runs[0].text = intocmit_text
            else:
                para.text = intocmit_text
            break

    # Salvare fișier
    filename = f"Calcul_risc_{project['cod_smis'].replace('/', '_')}.docx"
    filepath = os.path.join(GENERATED_DIR, filename)
    doc.save(filepath)

    return filepath, filename
