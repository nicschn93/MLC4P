#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Nicolas Schneider, Jens Meyer; University of Stuttgart, Institute for Photovoltaics (IPV) - Chair for Electrical Energy Storage Systems
#
# install-autostart.sh
# --------------------
# Richtet die 4-Point-Probe Web-UI als systemd-Service ein, sodass sie
# automatisch beim Boot des Pi startet und nach einem Crash neu hochkommt.
#
# Verwendung:
#     chmod +x install-autostart.sh
#     ./install-autostart.sh
#
# Mehrfach ausführbar (idempotent) — bei einem zweiten Aufruf wird die
# Service-Datei einfach überschrieben und neu geladen.

set -euo pipefail

# --------------------------------------------------
# Konfiguration — bei Bedarf anpassen
# --------------------------------------------------
SERVICE_NAME="4pt-web"
APP_USER="${SUDO_USER:-$USER}"
APP_DIR="/home/${APP_USER}/4pt"
VENV_DIR="/home/${APP_USER}/4pt-venv"
SCRIPT_NAME="${SCRIPT_NAME:-4pt_web.py}"
# aktueller und frühere Dateinamen (4pt_web.py, 4pt_web_v2.py bis 4pt_web_v4.py) – für das Beenden alter Instanzen
SCRIPT_PATTERN="4pt_web(_v[0-9]+)?\.py"
PORT=8000

SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

# --------------------------------------------------
# Helfer
# --------------------------------------------------
log()  { printf "\033[1;34m[*]\033[0m %s\n" "$*"; }
ok()   { printf "\033[1;32m[✓]\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m[!]\033[0m %s\n" "$*"; }
err()  { printf "\033[1;31m[✗]\033[0m %s\n" "$*" >&2; }

require_root() {
    if [[ $EUID -ne 0 ]]; then
        err "Bitte mit sudo ausführen: sudo $0"
        exit 1
    fi
}

# --------------------------------------------------
# 1. Root-Check
# --------------------------------------------------
require_root

log "Konfiguration:"
echo "    User:        ${APP_USER}"
echo "    App-Dir:     ${APP_DIR}"
echo "    Venv:        ${VENV_DIR}"
echo "    Skript:      ${SCRIPT_NAME}"
echo "    Service:     ${SERVICE_NAME}.service"
echo "    Port:        ${PORT}"
echo

# --------------------------------------------------
# 2. Sanity Checks
# --------------------------------------------------
log "Prüfe Voraussetzungen…"

if [[ ! -d "${APP_DIR}" ]]; then
    err "App-Verzeichnis nicht gefunden: ${APP_DIR}"
    exit 1
fi
ok "App-Verzeichnis vorhanden"

if [[ ! -f "${APP_DIR}/${SCRIPT_NAME}" ]]; then
    err "Python-Skript nicht gefunden: ${APP_DIR}/${SCRIPT_NAME}"
    exit 1
fi
ok "Python-Skript vorhanden"

if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    err "Venv nicht gefunden oder kaputt: ${VENV_DIR}"
    err "Setup wie folgt nachholen:"
    err "  python3 -m venv --system-site-packages ${VENV_DIR}"
    err "  ${VENV_DIR}/bin/pip install fastapi 'uvicorn[standard]'"
    exit 1
fi
ok "Venv vorhanden"

if [[ ! -f "${APP_DIR}/static/chart.umd.min.js" ]]; then
    warn "Chart.js fehlt in ${APP_DIR}/static/"
    warn "→ Frontend wird ohne Plots laden. Nachträglich runterladen:"
    warn "   wget -O ${APP_DIR}/static/chart.umd.min.js \\"
    warn "     https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"
else
    ok "Chart.js vorhanden"
fi

# Test ob fastapi/uvicorn im venv installiert sind
if ! "${VENV_DIR}/bin/python" -c "import fastapi, uvicorn" 2>/dev/null; then
    err "fastapi/uvicorn fehlen im Venv. Nachholen:"
    err "  ${VENV_DIR}/bin/pip install fastapi 'uvicorn[standard]'"
    exit 1
fi
ok "fastapi + uvicorn im Venv installiert"

echo

# --------------------------------------------------
# 3. Service-Datei schreiben
# --------------------------------------------------
log "Schreibe Service-Datei nach ${SERVICE_FILE}…"

cat > "${SERVICE_FILE}" <<EOF
[Unit]
Description=MLC4P 4-Point Probe Web UI (${SCRIPT_NAME})
After=network.target
Wants=network.target

[Service]
Type=simple
User=${APP_USER}
Group=${APP_USER}
WorkingDirectory=${APP_DIR}
ExecStart=${VENV_DIR}/bin/python ${APP_DIR}/${SCRIPT_NAME}

# Auto-Restart wenn Skript crasht
Restart=on-failure
RestartSec=3
# Beim Stoppen nicht 90 s auf offene Browser-Verbindungen (WebSocket) warten
TimeoutStopSec=10

# GPIO/I2C-Zugriff: User pi sollte in den Gruppen gpio,i2c sein
# (Pi-OS Default — sonst: sudo usermod -aG gpio,i2c ${APP_USER})

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=${SERVICE_NAME}

[Install]
WantedBy=multi-user.target
EOF

ok "Service-Datei geschrieben"

# --------------------------------------------------
# 4. systemd reload + enable + start
# --------------------------------------------------
log "Aktiviere Service…"
systemctl daemon-reload
systemctl enable "${SERVICE_NAME}.service" >/dev/null 2>&1

# WICHTIG: alte manuelle Instanzen wegräumen, sonst hält die noch GPIO-Pins
# und der Service crasht beim Start mit "GPIO not allocated".
# Auch Instanzen früherer Versionen (4pt_web_v2.py usw.) beenden, sonst hält sie die GPIO-Pins.
if systemctl is-active --quiet "${SERVICE_NAME}.service"; then
    systemctl stop "${SERVICE_NAME}.service" || true
fi
if pgrep -f "${SCRIPT_PATTERN}" >/dev/null 2>&1; then
    warn "Es laufen noch manuelle Instanzen der Mess-Software — werden beendet…"
    pkill -f "${SCRIPT_PATTERN}" || true
    sleep 2
fi

if systemctl is-active --quiet "${SERVICE_NAME}.service"; then
    log "Service läuft bereits — Neustart für saubere Übernahme der neuen Config…"
    systemctl restart "${SERVICE_NAME}.service"
else
    log "Starte Service…"
    systemctl start "${SERVICE_NAME}.service"
fi

sleep 3  # Längere Wartezeit: Service crasht erst nach ~1s, daher 3s sicher

# --------------------------------------------------
# 5. Status-Check
# --------------------------------------------------
echo
if systemctl is-active --quiet "${SERVICE_NAME}.service"; then
    ok "Service läuft 🎉"
else
    err "Service ist nicht aktiv. Diagnose:"
    systemctl status "${SERVICE_NAME}.service" --no-pager -l || true
    echo
    err "Logs anschauen mit:  sudo journalctl -u ${SERVICE_NAME} -n 50 --no-pager"
    exit 1
fi

# --------------------------------------------------
# 6. Verbindungsinfo ausgeben
# --------------------------------------------------
echo
log "Erreichbare IP-Adressen:"

# Alle nicht-loopback IPv4-Adressen extrahieren
ips=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9]' || true)
if [[ -z "${ips}" ]]; then
    warn "Keine IP gefunden — bist du in einem Netz / Hotspot aktiv?"
else
    while IFS= read -r ip; do
        [[ -z "$ip" ]] && continue
        echo "    → http://${ip}:${PORT}"
    done <<< "${ips}"
fi

echo
ok "Setup fertig. Nützliche Befehle:"
cat <<EOF

    Status:        sudo systemctl status ${SERVICE_NAME}
    Logs (live):   sudo journalctl -u ${SERVICE_NAME} -f
    Logs (letzte): sudo journalctl -u ${SERVICE_NAME} -n 50 --no-pager
    Neustart:      sudo systemctl restart ${SERVICE_NAME}
    Stop:          sudo systemctl stop ${SERVICE_NAME}
    Deaktivieren:  sudo systemctl disable --now ${SERVICE_NAME}

EOF
