#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Nicolas Schneider, Jens Meyer; University of Stuttgart, Institute for Photovoltaics (IPV) - Chair for Electrical Energy Storage Systems
#
# setup.sh
# --------
# One-shot Setup für die 4-Point Probe Web UI auf einem Raspberry Pi.
# Installiert apt-Pakete, legt ein Python-venv an, installiert die
# Python-Dependencies und lädt Chart.js für die Offline-Nutzung.
#
# Voraussetzungen:
#   - Internetverbindung (einmalig, danach läuft alles offline)
#   - Raspberry Pi mit Pi OS Bookworm oder Trixie (Pi 4 / Pi 5 getestet)
#
# Verwendung:
#   chmod +x setup.sh
#   ./setup.sh                                   # komplettes Setup
#   ./setup.sh --i2c-only                        # nur I²C-Konfiguration prüfen/reparieren
#   I2C_BAUDRATE=100000 ./setup.sh --i2c-only    # I²C mit 100 kHz statt 400 kHz
#
# Die I²C-Konfiguration in config.txt wird dabei bereinigt: genau ein Eintrag
# dtparam=i2c_arm=on (+ Takt), kaputte Einträge (z. B. doppelte Kommas) werden
# ersetzt und ein Software-I²C (dtoverlay=i2c-gpio) auf GPIO2/3 auskommentiert.
# Vorher wird eine Sicherung config.txt.bak-<Datum> angelegt.

set -euo pipefail

# --------------------------------------------------
# Konfiguration
# --------------------------------------------------
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${VENV_DIR:-${HOME}/4pt-venv}"
CHARTJS_VERSION="${CHARTJS_VERSION:-4.4.1}"   # getestete Version, nicht ohne Test ändern
CHARTJS_URL="https://cdn.jsdelivr.net/npm/chart.js@${CHARTJS_VERSION}/dist/chart.umd.min.js"
APP_SCRIPT="${APP_SCRIPT:-4pt_web_v4.py}"
# I²C-Takt: 400 kHz (ADS1115 Fast Mode) für mehr Wandlungen pro Messfenster;
# 0 = kein Eintrag (Standardtakt 100 kHz)
I2C_BAUDRATE="${I2C_BAUDRATE:-400000}"
REBOOT_NEEDED=0
I2C_ONLY=0
for arg in "$@"; do
    case "${arg}" in
        --i2c-only) I2C_ONLY=1 ;;
        -h|--help)  sed -n '2,22p' "$0"; exit 0 ;;
        *)          printf "Unbekannte Option: %s (siehe --help)\n" "${arg}" >&2; exit 1 ;;
    esac
done
if ! [[ "${I2C_BAUDRATE}" =~ ^[0-9]+$ ]]; then
    printf "I2C_BAUDRATE muss eine Zahl in Hz sein (z. B. 100000 oder 400000)\n" >&2
    exit 1
fi

# --------------------------------------------------
# Helfer
# --------------------------------------------------
log()  { printf "\033[1;34m[*]\033[0m %s\n" "$*"; }
ok()   { printf "\033[1;32m[✓]\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m[!]\033[0m %s\n" "$*"; }
err()  { printf "\033[1;31m[✗]\033[0m %s\n" "$*" >&2; }

# --------------------------------------------------
# 1. Sanity checks
# --------------------------------------------------
if [[ $EUID -eq 0 ]]; then
    err "Bitte NICHT als root ausführen. Das Skript ruft sudo selbst auf, wenn nötig."
    exit 1
fi

if [[ ! -f "${REPO_DIR}/${APP_SCRIPT}" ]]; then
    err "${APP_SCRIPT} nicht im Skript-Verzeichnis gefunden: ${REPO_DIR}"
    exit 1
fi

if ! command -v sudo >/dev/null 2>&1; then
    err "sudo nicht installiert. Bitte 'apt install sudo' als root."
    exit 1
fi

# --------------------------------------------------
# I²C-Konfiguration (wird in Abschnitt 4 bzw. mit --i2c-only aufgerufen)
# --------------------------------------------------
CONFIG_TXT="${CONFIG_TXT:-}"          # optional vorgeben, sonst automatisch suchen
if [[ -z "${CONFIG_TXT}" ]]; then
    if [[ -f /boot/firmware/config.txt ]]; then
        CONFIG_TXT="/boot/firmware/config.txt"
    elif [[ -f /boot/config.txt ]]; then
        CONFIG_TXT="/boot/config.txt"
    fi
fi

configure_i2c() {
    if [[ -z "${CONFIG_TXT}" ]]; then
        warn "config.txt nicht gefunden — I²C bitte manuell via raspi-config aktivieren"
        return 0
    fi
    log "Prüfe I²C-Konfiguration in ${CONFIG_TXT}…"
    local tmp backup
    tmp="$(mktemp)"
    # Alle I²C-Einträge entfernen und am Ende genau einen Block schreiben:
    #   [all] / dtparam=i2c_arm=on / dtparam=i2c_arm_baudrate=<Takt>
    # Ein Software-I²C (dtoverlay=i2c-gpio) auf Bus 1 bzw. GPIO2/3 wird auskommentiert,
    # weil es mit dem Hardware-I²C auf denselben Pins kollidiert (ADC nicht erreichbar).
    python3 - "${CONFIG_TXT}" "${I2C_BAUDRATE}" "${tmp}" <<'PY'
import re, sys
src, baud, dst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
lines = open(src, encoding="utf-8", errors="replace").read().splitlines()
MARK = "# I2C fuer MLC4P (setup.sh)"
I2C_KEY = re.compile(r"^(i2c_arm|i2c|i2c_arm_baudrate|i2c_baudrate)(=|$)")
out, notes, own = [], [], False
for ln in lines:
    st = ln.strip()
    if st == MARK:                       # Block eines früheren Laufs entfernen
        if out and out[-1].strip() == "[all]":
            out.pop()
        while out and not out[-1].strip():
            out.pop()
        own = True
        continue
    if st.startswith("dtoverlay=i2c-gpio"):
        opts = [x.strip() for x in st.split(",")[1:]]
        if any(x in ("bus=1", "i2c_gpio_sda=2", "i2c_gpio_scl=3") for x in opts):
            out.append("#" + ln + "   # deaktiviert von setup.sh: Konflikt mit Hardware-I2C auf GPIO2/3")
            notes.append("auskommentiert (Software-I2C auf GPIO2/3): " + st)
            continue
    if st.startswith("dtparam="):
        params = [x.strip() for x in st[len("dtparam="):].split(",")]
        keep = [x for x in params if x and not I2C_KEY.match(x)]
        hit = [x for x in params if x and I2C_KEY.match(x)]
        if hit or "" in params:
            if not own:
                notes.append(("ersetzt: " if hit else "bereinigt: ") + st)
            if keep:
                out.append("dtparam=" + ",".join(keep))
            continue
    own = False
    out.append(ln)
while out and not out[-1].strip():
    out.pop()
if out and out[-1].strip() == "[all]":   # leeres [all] am Ende nicht doppeln
    out.pop()
    while out and not out[-1].strip():
        out.pop()
out += ["", "[all]", MARK, "dtparam=i2c_arm=on"]
if baud > 0:
    out.append(f"dtparam=i2c_arm_baudrate={baud}")
with open(dst, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
for n in notes:
    print("    " + n)
PY
    if cmp -s "${tmp}" "${CONFIG_TXT}"; then
        rm -f "${tmp}"
        ok "I²C-Konfiguration ist korrekt (Takt: $([[ "${I2C_BAUDRATE}" == "0" ]] && echo "Standard 100000" || echo "${I2C_BAUDRATE}") Hz)"
        return 0
    fi
    backup="${CONFIG_TXT}.bak-$(date +%Y%m%d-%H%M%S)"
    sudo cp "${CONFIG_TXT}" "${backup}"
    sudo cp "${tmp}" "${CONFIG_TXT}"
    rm -f "${tmp}"
    ok "I²C-Konfiguration geschrieben (Sicherung: ${backup})"
    diff -u "${backup}" "${CONFIG_TXT}" || true
    warn "REBOOT nötig. Danach prüfen: 'sudo i2cdetect -y 1' muss die Adresse 48 zeigen,"
    warn "in der Web-UI muss oben 'Hardware live' stehen (Diagnostics → Check I²C / ADC speed)."
    REBOOT_NEEDED=1
}

if [[ "${I2C_ONLY}" == "1" ]]; then
    configure_i2c
    if [[ "${REBOOT_NEEDED}" == "1" ]]; then
        echo
        warn "Jetzt neu starten:  sudo reboot"
    fi
    exit 0
fi

# --------------------------------------------------
# 2. Pi-Modell erkennen — bestimmt welches GPIO-Paket wir brauchen
# --------------------------------------------------
PI_MODEL="unknown"
if [[ -f /proc/cpuinfo ]]; then
    PI_MODEL=$(grep "^Model" /proc/cpuinfo | sed -E 's/^Model\s*:\s*//' || echo "unknown")
fi
log "Pi-Modell: ${PI_MODEL}"

# Trixie und Pi 5 brauchen rpi-lgpio (drop-in-Ersatz für RPi.GPIO).
# Auf Bookworm + Pi <5 funktioniert noch das alte python3-rpi.gpio.
GPIO_PKG="python3-rpi-lgpio"
if [[ "${PI_MODEL}" =~ "Pi 5" ]]; then
    GPIO_PKG="python3-rpi-lgpio"
    log "Pi 5 erkannt → verwende rpi-lgpio (libgpiod-basiert)"
elif [[ "${PI_MODEL}" =~ "Pi 4" || "${PI_MODEL}" =~ "Pi 3" || "${PI_MODEL}" =~ "Zero 2" ]]; then
    # rpi-lgpio funktioniert auch hier und ist die zukunftssichere Wahl
    GPIO_PKG="python3-rpi-lgpio"
    log "Pi <5 erkannt → verwende ebenfalls rpi-lgpio (drop-in für RPi.GPIO)"
else
    warn "Unbekanntes Pi-Modell, versuche python3-rpi-lgpio (sollte überall gehen)"
fi

# --------------------------------------------------
# 3. apt-Pakete installieren
# --------------------------------------------------
log "Aktualisiere apt-Index…"
if ! sudo apt update; then
    warn "apt update fehlgeschlagen (kein Internet?) — verwende den vorhandenen Paketstand"
fi

log "Installiere System-Pakete (Python-venv, smbus, GPIO, i2c-tools)…"
APT_PKGS=(
    python3-full
    python3-venv
    python3-pip
    python3-smbus
    "${GPIO_PKG}"
    i2c-tools
    wget
    ca-certificates
)
sudo apt install -y "${APT_PKGS[@]}"
ok "System-Pakete installiert"

# --------------------------------------------------
# 4. I²C konfigurieren (Funktion configure_i2c, siehe oben)
# --------------------------------------------------
configure_i2c

# Stelle sicher dass User in den richtigen Gruppen ist
if ! groups | grep -q "\bgpio\b"; then
    log "Füge ${USER} zur Gruppe 'gpio' hinzu…"
    sudo usermod -aG gpio "${USER}"
    REBOOT_NEEDED=1
fi
if ! groups | grep -q "\bi2c\b"; then
    log "Füge ${USER} zur Gruppe 'i2c' hinzu…"
    sudo usermod -aG i2c "${USER}"
    REBOOT_NEEDED=1
fi

# --------------------------------------------------
# 5. Python venv anlegen
# --------------------------------------------------
if [[ -d "${VENV_DIR}" ]]; then
    log "Venv existiert bereits: ${VENV_DIR}"
else
    log "Lege Venv an: ${VENV_DIR} (mit --system-site-packages für smbus + rpi-lgpio)"
    python3 -m venv --system-site-packages "${VENV_DIR}"
    ok "Venv erstellt"
fi

# --------------------------------------------------
# 6. Python-Dependencies installieren
# --------------------------------------------------
log "Installiere FastAPI + uvicorn ins Venv…"
if "${VENV_DIR}/bin/pip" install --upgrade pip --quiet && \
   "${VENV_DIR}/bin/pip" install -r "${REPO_DIR}/requirements.txt"; then
    ok "Python-Dependencies installiert"
elif "${VENV_DIR}/bin/python" -c "import fastapi, uvicorn" 2>/dev/null; then
    warn "pip fehlgeschlagen (kein Internet?) — die vorhandenen Pakete im Venv werden weiter genutzt"
else
    err "fastapi/uvicorn konnten nicht installiert werden (Internetverbindung nötig)"
    exit 1
fi

# Versionen ausgeben für Transparenz
echo
log "Installierte Versionen:"
"${VENV_DIR}/bin/python" -c "
import fastapi, uvicorn, pydantic
print(f'    fastapi   {fastapi.__version__}')
print(f'    uvicorn   {uvicorn.__version__}')
print(f'    pydantic  {pydantic.VERSION}')
try:
    import RPi.GPIO
    print(f'    RPi.GPIO  {RPi.GPIO.VERSION}  (über System-Site-Packages)')
except Exception as e:
    print(f'    RPi.GPIO  NICHT verfügbar im Venv: {e}')
try:
    import smbus
    print(f'    smbus     vorhanden  (über System-Site-Packages)')
except Exception as e:
    print(f'    smbus     NICHT verfügbar im Venv: {e}')
"
echo

# --------------------------------------------------
# 7. Chart.js für Offline-Nutzung herunterladen
# --------------------------------------------------
CHARTJS_FILE="${REPO_DIR}/static/chart.umd.min.js"
mkdir -p "${REPO_DIR}/static"

if [[ -f "${CHARTJS_FILE}" ]]; then
    ok "Chart.js ist bereits vorhanden ($(du -h "${CHARTJS_FILE}" | cut -f1))"
else
    log "Lade Chart.js ${CHARTJS_VERSION} herunter…"
    if wget -q -O "${CHARTJS_FILE}" "${CHARTJS_URL}"; then
        ok "Chart.js heruntergeladen ($(du -h "${CHARTJS_FILE}" | cut -f1))"
    else
        err "Download fehlgeschlagen — Chart.js manuell herunterladen:"
        err "    wget -O ${CHARTJS_FILE} ${CHARTJS_URL}"
    fi
fi

# --------------------------------------------------
# 8. Hardware-Sanity-Check (best-effort)
# --------------------------------------------------
echo
log "Hardware-Check:"

if command -v i2cdetect >/dev/null 2>&1; then
    if [[ -e /dev/i2c-1 ]]; then
        log "I²C-Bus scannen (sucht ADS1115 @ 0x48)…"
        if sudo i2cdetect -y 1 2>/dev/null | grep -q " 48 "; then
            ok "ADS1115 @ 0x48 gefunden 🎉"
        else
            warn "ADS1115 nicht gefunden auf I²C-1 — Verkabelung prüfen"
            warn "(Falls I²C gerade erst aktiviert wurde, ist nach Reboot erst sichtbar.)"
        fi
    else
        warn "/dev/i2c-1 existiert nicht — I²C-Aktivierung braucht Reboot"
    fi
fi

# --------------------------------------------------
# 9. Abschluss
# --------------------------------------------------
echo
ok "Setup abgeschlossen 🎉"
echo

if [[ "${REBOOT_NEEDED:-0}" == "1" ]]; then
    warn "Ein REBOOT wird empfohlen, damit Gruppenmitgliedschaften / I²C wirksam werden:"
    echo "    sudo reboot"
    echo
fi

cat <<EOF
Nächste Schritte:

    1. App manuell starten zum Testen:
         source ${VENV_DIR}/bin/activate
         python ${REPO_DIR}/${APP_SCRIPT}

    2. Im Browser öffnen:
         http://\$(hostname -I | awk '{print \$1}'):8000

    3. Autostart beim Boot einrichten:
         sudo ${REPO_DIR}/install-autostart.sh

    4. Pi-Hotspot für mobiles Messgerät (siehe README):
         sudo nmcli device wifi hotspot ssid MessPi password "DEIN_PW" ifname wlan0
         sudo nmcli connection modify Hotspot connection.autoconnect yes

    5. Gerät kalibrieren (Web-UI → Calibration), Reihenfolge siehe CHANGELOG.md:
         I²C prüfen → PGA-Abgleich → Bereiche kalibrieren → Nullabgleich

EOF
