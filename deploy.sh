#!/bin/bash
# =============================================================================
# Deployment: Risk Assessment App
# Server: 46.225.176.232
# Domeniu: risk.vestplanninglab.work
# DNS: Cloudflare A record (proxy gri / DNS only)
#
# Rulați cu: sudo bash deploy.sh
# =============================================================================

set -e

APP_DIR="/opt/risk-assessment"
APP_USER="riskapp"
VENV_DIR="$APP_DIR/venv"
DOMAIN="risk.vestplanninglab.work"

echo "=== Deployment Risk Assessment App ==="
echo "    Server: 46.225.176.232"
echo "    Domeniu: $DOMAIN"
echo ""

# 1. Creare utilizator de sistem
echo "[1/8] Creare utilizator de sistem..."
useradd -r -s /bin/false $APP_USER 2>/dev/null || echo "  Utilizatorul $APP_USER există deja."

# 2. Creare director aplicație
echo "[2/8] Copiere fișiere aplicație..."
mkdir -p $APP_DIR
cp -r . $APP_DIR/
chown -R $APP_USER:$APP_USER $APP_DIR

# 3. Instalare Python virtualenv + dependențe
echo "[3/8] Instalare dependențe Python..."
apt-get update -qq && apt-get install -y -qq python3-venv python3-pip > /dev/null
sudo -u $APP_USER python3 -m venv $VENV_DIR
sudo -u $APP_USER $VENV_DIR/bin/pip install --quiet -r $APP_DIR/requirements.txt

# 4. Creare directoare de date
echo "[4/8] Creare directoare..."
sudo -u $APP_USER mkdir -p $APP_DIR/generated_docs

# 5. Configurare .env
echo "[5/8] Configurare .env..."
if [ ! -f $APP_DIR/.env ]; then
    cp $APP_DIR/.env.example $APP_DIR/.env
    # Generare SECRET_KEY aleator
    SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
    sed -i "s/generate-a-strong-random-key-here/$SECRET/" $APP_DIR/.env
    sed -i "s|/app/data/risk_assessment.db|$APP_DIR/risk_assessment.db|" $APP_DIR/.env
    sed -i "s|/app/data/generated_docs|$APP_DIR/generated_docs|" $APP_DIR/.env
    chown $APP_USER:$APP_USER $APP_DIR/.env
    chmod 600 $APP_DIR/.env
    echo "  IMPORTANT: Editați $APP_DIR/.env pentru a schimba parola admin!"
else
    echo "  .env există deja, nu se suprascrie."
fi

# 6. Creare serviciu systemd
echo "[6/8] Configurare serviciu systemd..."
cat > /etc/systemd/system/risk-assessment.service << 'EOF'
[Unit]
Description=Risk Assessment - Calcul Risc & Esantionare
After=network.target

[Service]
Type=notify
User=riskapp
Group=riskapp
WorkingDirectory=/opt/risk-assessment
Environment="PATH=/opt/risk-assessment/venv/bin"
EnvironmentFile=/opt/risk-assessment/.env
ExecStart=/opt/risk-assessment/venv/bin/gunicorn --bind 127.0.0.1:8000 --workers 2 --timeout 120 app:app
ExecReload=/bin/kill -s HUP $MAINPID
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable risk-assessment
systemctl restart risk-assessment

# 7. Configurare Nginx
echo "[7/8] Configurare Nginx..."
apt-get install -y -qq nginx > /dev/null
cp $APP_DIR/nginx.conf /etc/nginx/sites-available/risk-assessment
ln -sf /etc/nginx/sites-available/risk-assessment /etc/nginx/sites-enabled/
# Elimină configurarea default dacă există
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

# 8. Verificare
echo "[8/8] Verificare serviciu..."
sleep 2
if systemctl is-active --quiet risk-assessment; then
    echo ""
    echo "=========================================="
    echo "   DEPLOYMENT REUȘIT!"
    echo "=========================================="
    echo ""
    echo "Aplicația rulează pe:"
    echo "  Local:  http://127.0.0.1:8000"
    echo "  Public: http://$DOMAIN"
    echo ""
    echo "Pașii următori:"
    echo "  1. Editați /opt/risk-assessment/.env (schimbați parola admin)"
    echo "  2. Activați HTTPS:"
    echo "     sudo apt install certbot python3-certbot-nginx"
    echo "     sudo certbot --nginx -d $DOMAIN"
    echo "  3. În Cloudflare: activați proxy (portocaliu) + SSL mode = Full (Strict)"
    echo "  4. Accesați https://$DOMAIN și autentificați-vă cu admin / parola din .env"
    echo ""
    echo "Comenzi utile:"
    echo "  sudo systemctl status risk-assessment   — stare serviciu"
    echo "  sudo systemctl restart risk-assessment   — restart"
    echo "  sudo journalctl -u risk-assessment -f    — logs în timp real"
    echo "  sudo nano /opt/risk-assessment/.env      — editare configurare"
else
    echo "EROARE: Serviciul nu a pornit. Verificați cu:"
    echo "  sudo journalctl -u risk-assessment --no-pager"
    exit 1
fi
