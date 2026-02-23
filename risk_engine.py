import math
import random
import time
from collections import defaultdict


def calculate_risk_score(factor1, factor2, factor3):
    """Calculează scorul de risc pe baza celor 3 factori. Da=5, Nu=1."""
    return (5 if factor1 else 1) + (5 if factor2 else 1) + (5 if factor3 else 1)


def generate_sample(projects, seed=None):
    """
    Generează eșantionul de minimum 15% conform Instrucțiunii 28/23.01.2026.

    Logica:
    1. Se grupează TOATE proiectele pe niveluri de scor (descrescător: 15, 11, 7, 3).
    2. Se adaugă grup cu grup până se atinge pragul de 15%.
    3. În caz de EGALITATE (un grup nu încape complet),
       selecția se face ALEATOR doar între proiectele cu același scor.
    4. Selecția aleatorie se aplică inclusiv proiectelor cu scor ≥ 7.

    Returnează: (sample, high_risk, random_selected, tie_info, seed)
        - sample: lista completă a proiectelor selectate
        - high_risk: proiectele cu scor >= 7 care au fost selectate
        - random_selected: proiectele selectate aleator din grupul cu scor egal
        - tie_info: dict cu informații despre egalitate (scor, total, selectate)
        - seed: seed-ul aleator folosit
    """
    if not projects:
        return [], [], [], None, seed or 0

    if seed is None:
        seed = int(time.time())
    rng = random.Random(seed)

    min_sample_size = math.ceil(0.15 * len(projects))

    # Grupare TOATE proiectele pe niveluri de scor (descrescător)
    score_groups = defaultdict(list)
    for p in projects:
        score_groups[p['scor_risc']].append(p)

    sorted_scores = sorted(score_groups.keys(), reverse=True)

    sample = []
    random_selected = []
    tie_info = None
    needed = min_sample_size

    for score in sorted_scores:
        group = score_groups[score]

        if needed <= 0:
            break

        if len(group) <= needed:
            # Toate proiectele din acest grup intră — nu e nevoie de tragere la sorți
            sample.extend(group)
            needed -= len(group)
        else:
            # EGALITATE: Mai multe proiecte cu același scor decât locuri disponibile
            # Selecție aleatorie doar din acest grup
            rng.shuffle(group)
            chosen = group[:needed]
            sample.extend(chosen)
            random_selected.extend(chosen)
            tie_info = {
                'scor': score,
                'total_in_group': len(group),
                'selected_count': needed,
                'all_in_group': [p['cod_smis'] for p in group],
                'selected': [p['cod_smis'] for p in chosen],
            }
            needed = 0

    high_risk = [p for p in sample if p['scor_risc'] >= 7]

    return sample, high_risk, random_selected, tie_info, seed


def get_risk_level(score):
    """Returnează nivelul de risc și culoarea asociată."""
    if score >= 11:
        return 'Foarte ridicat', 'danger'
    elif score >= 7:
        return 'Ridicat', 'warning'
    elif score >= 5:
        return 'Mediu', 'info'
    else:
        return 'Scăzut', 'success'
