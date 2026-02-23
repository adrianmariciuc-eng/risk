# Deployment - Calcul Risc & Esantionare

## Informații server

| Parametru | Valoare |
|-----------|---------|
| **IP Server** | `46.225.176.232` |
| **Domeniu** | `risk.vestplanninglab.work` |
| **DNS** | Cloudflare, A record, proxy gri (DNS only) |
| **Port intern** | 8000 (Gunicorn) |
| **Port public** | 80 (Nginx) / 443 (HTTPS) |

## Deployment rapid (recomandat)

### 1. Conectare SSH la server
```bash
ssh root@46.225.176.232
```

### 2. Copiere proiect pe server
De pe mașina locală:
```bash
scp -r "/Users/adrianmariciuc/Desktop/Aplicatii AI/Risk assesment/" root@46.225.176.232:/tmp/risk-app/
```

### 3. Rulare script deployment
Pe server:
```bash
cd /tmp/risk-app
sudo bash deploy.sh
```

Scriptul face automat:
- Creează utilizator de sistem `riskapp`
- Instalează Python virtualenv + dependențe
- Generează SECRET_KEY aleator
- Configurează serviciu systemd (auto-start la boot)
- Instalează și configurează Nginx

### 4. Schimbare parolă admin
```bash
sudo nano /opt/risk-assessment/.env
# Modificați linia: ADMIN_DEFAULT_PASSWORD=parola-voastra-nouă
sudo systemctl restart risk-assessment
```

### 5. Activare HTTPS (recomandat)
```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d risk.vestplanninglab.work
```

### 6. Cloudflare (opțional)
Dupa activarea HTTPS:
- Activați proxy-ul (portocaliu) pe record-ul DNS
- Setați SSL mode = **Full (Strict)**

## Acces aplicație

- **URL**: https://risk.vestplanninglab.work
- **Login implicit**: `admin` / `admin` (schimbați imediat!)
- **Admin panel**: https://risk.vestplanninglab.work/admin/users

## Comenzi utile

```bash
# Stare serviciu
sudo systemctl status risk-assessment

# Restart
sudo systemctl restart risk-assessment

# Logs în timp real
sudo journalctl -u risk-assessment -f

# Editare configurare
sudo nano /opt/risk-assessment/.env

# Backup baza de date
sudo cp /opt/risk-assessment/risk_assessment.db /backup/risk_$(date +%Y%m%d).db

# Update aplicație (după modificări cod)
cd /tmp/risk-app  # directorul cu codul nou
sudo cp -r *.py templates/ static/ /opt/risk-assessment/
sudo chown -R riskapp:riskapp /opt/risk-assessment/
sudo systemctl restart risk-assessment
```

## Deployment cu Docker (alternativ)

```bash
# Pe server, în directorul proiectului:
cp .env.example .env
nano .env  # editați valorile

docker-compose up -d --build
```

Aplicația va rula pe portul 8000. Configurați Nginx separat.

## Structura pe server

```
/opt/risk-assessment/
├── app.py                    # Aplicația Flask
├── database.py               # Baza de date SQLite
├── risk_engine.py             # Motor calcul risc
├── doc_generator.py           # Generator documente Word
├── config.py                  # Configurare (citește .env)
├── .env                       # Variabile de mediu (SECRET!)
├── requirements.txt           # Dependențe Python
├── risk_assessment.db         # Baza de date SQLite
├── generated_docs/            # Documente Word generate
├── templates/                 # Template-uri HTML
├── static/                    # CSS
├── venv/                      # Python virtualenv
└── Calcul risc apel *.docx    # Template document Word
```
