# Deployment

Schritt-für-Schritt-Anleitung von einem frischen Pi-OS-Image bis zum
betriebsbereiten mobilen Messgerät.

## Voraussetzungen

- Raspberry Pi 4 oder 5 mit SD-Karte (≥8 GB)
- Pi OS Bookworm oder Trixie (Lite reicht — kein Desktop nötig)
- Einmaliger Internet-Zugang (Heim-WLAN, Tethering, oder Ethernet)
- ADS1115 + Range-Switch laut [`HARDWARE.md`](HARDWARE.md) verkabelt

## 1. Pi OS flashen und initial einrichten

Pi Imager mit "Pi OS Lite" (64-bit) → SSH aktivieren, WLAN-Credentials für
erstes WLAN setzen, User `pi` + Passwort.

Einloggen:

```bash
ssh pi@raspi-ipv-4pt.local
```

System updaten:

```bash
sudo apt update && sudo apt upgrade -y
```

## 2. Repo klonen

```bash
cd ~
git clone https://github.com/<user>/4pt-probe-web.git 4pt
cd 4pt
```

## 3. Setup ausführen

```bash
chmod +x setup.sh
./setup.sh
```

Was passiert:

- apt-Pakete: `python3-full`, `python3-smbus`, `python3-rpi-lgpio`, `i2c-tools`
- venv unter `~/4pt-venv` mit `--system-site-packages`
- `fastapi` + `uvicorn[standard]` via pip ins venv
- I²C wird in `config.txt` aktiviert (falls nicht schon) und auf 400 kHz gesetzt
  (`dtparam=i2c_arm_baudrate=400000`; mit `I2C_BAUDRATE=100000 ./setup.sh` für
  100 kHz). Fehlerhafte I²C-Einträge werden dabei repariert; nur diesen Schritt
  ausführen: `./setup.sh --i2c-only`
- User in Gruppen `gpio` und `i2c` aufgenommen
- Chart.js 4.4.1 nach `static/chart.umd.min.js` heruntergeladen
- `i2cdetect` Sanity-Check für ADS1115

Falls neue Gruppen gesetzt wurden oder I²C neu aktiviert wurde:

```bash
sudo reboot
```

## 4. Manuell testen

```bash
source ~/4pt-venv/bin/activate
cd ~/4pt
python 4pt_web_v4.py
```

In einem anderen Terminal die IP rausfinden:

```bash
hostname -I
```

Im Browser (Laptop/Tablet im selben Netz):

```
http://<pi-ip>:8000
```

Status-Pill oben rechts:

- **🟢 Hardware live** → ADS1115 + GPIO funktionieren
- **🟠 Simulation** → keine Hardware erkannt (oder I²C nicht aktiv)

Unter **Diagnostics → Check I²C / ADC speed** prüfen, ob der Bus mit 400 kHz
läuft.

Wenn alles passt: Strg+C im Pi-Terminal.

## 5. Auto-Start einrichten

```bash
sudo ./install-autostart.sh
```

Was passiert:

- systemd-Unit unter `/etc/systemd/system/4pt-web.service`
- Service wird enabled (Auto-Start beim Boot)
- Service wird gestartet
- IP-Adressen werden ausgegeben

Verifizieren:

```bash
sudo systemctl status 4pt-web
sudo journalctl -u 4pt-web -f
```

Nach `sudo reboot` sollte die Web-UI in ca. 30 Sekunden ohne Login erreichbar
sein.

## 6. Erstkalibrierung

Benötigt: Widerstandskette R1–R2–R3 mit Abgriff an R2 und Widerstände
100 Ω, 1 kΩ, ≈ 1 MΩ (für R2) sowie 100 Ω und 1 kΩ (für R1/R3), mit einem
Präzisions-DMM im Vierleitermodus vermessen (z. B. Keithley 2100). Für die
Validierung zusätzlich 10 kΩ und 100 kΩ.

1. **Diagnostics → Run diagnostics** bei offenem Prüfkopf: Leckströme je Bereich
   ansehen (erwartet ≈ 0).
2. **Calibration → 1 Measure PGA factors** (Spannung 0,05–0,23 V, z. B.
   R1 = R3 = 1 kΩ, R2 = 100 Ω), **Save**.
3. **Calibration → 2 Measure zero (open)** ohne Probe.
4. **Calibration → 3 Range resistors** (R1 = R3 = 100 Ω eintragen): 100-Ω-Bereich
   mit R2 = 100 Ω, 1-kΩ-, 10-kΩ- und 100-kΩ-Bereich mit R2 = 1 kΩ. DMM-Wert von
   R2 eintragen, **Measure**, am Ende **Save**.
5. **Calibration → 4 ADC input load** mit R2 ≈ 1 MΩ, Summe R1 + R2 + R3 eintragen,
   **Measure ADC load** (3–10 s je PGA), **Save**.
6. Kontrolle: Modus **Resistor validation**, R2 und Referenzwert eintragen,
   **Run sweep**, Ergebnisse als ZIP exportieren (auswertbar mit
   `auswertung_validierung_v3.py`).

## 7. Pi-Hotspot für mobiles Messgerät

Damit der Pi unabhängig von einem WLAN funktioniert (im Labor, beim Kunden,
unterwegs), spannt er seinen eigenen Access Point auf:

```bash
sudo nmcli device wifi hotspot \
    ssid "MessPi" \
    password "DEIN_PASSWORT" \
    ifname wlan0

sudo nmcli connection modify Hotspot connection.autoconnect yes
sudo nmcli connection modify Hotspot connection.autoconnect-priority 100
```

Optional: Default-Subnet ändern (falls Konflikt mit anderem Netz):

```bash
sudo nmcli connection modify Hotspot ipv4.addresses 192.168.42.1/24
```

QR-Code für die Hotspot-Anmeldung anzeigen:

```bash
sudo nmcli device wifi show-password
```

Ab jetzt:

1. Pi einschalten
2. ~30 Sek warten
3. Mit Tablet/Laptop ins WLAN **MessPi** verbinden
4. Browser: `http://10.42.0.1:8000` (Default-IP des NetworkManager-Hotspots)
5. Messen

## 8. SD-Karte als Master-Image klonen (optional)

Für mehrere Messgeräte aus dem gleichen Aufbau:

```bash
# Auf dem Laptop (mit SD-Card-Reader):
sudo dd if=/dev/sdX of=4pt-master.img bs=4M status=progress
# Schrumpfen mit PiShrink (optional):
sudo pishrink.sh 4pt-master.img

# Auf neue SD-Karte schreiben:
sudo dd if=4pt-master.img of=/dev/sdY bs=4M status=progress conv=fsync
```

`calibration.json` ist pro Gerät individuell – auf jedem geklonten Gerät neu
kalibrieren.

Nach dem Boot: Hostname ändern (`sudo raspi-config` → System Options →
Hostname) und ggf. SSH-Keys regenerieren:

```bash
sudo rm /etc/ssh/ssh_host_*
sudo dpkg-reconfigure openssh-server
```

## 9. Updates aus dem Repo ziehen

Wenn du am Code arbeitest und auf das Gerät pushen willst:

```bash
cd ~/4pt
git pull
sudo systemctl restart 4pt-web
```

Wenn Dependencies geändert wurden (`requirements.txt`):

```bash
~/4pt-venv/bin/pip install -r requirements.txt
sudo systemctl restart 4pt-web
```

### Umstieg auf Version 4 (`4pt_web_v4.py`)

Von Version 2 oder 3 (I²C ist schon eingerichtet):

```bash
cd ~/4pt                                      # 4pt_web_v4.py und Skripte hierher kopieren
chmod +x setup.sh install-autostart.sh        # nach dem Kopieren von Windows nötig
sudo ./install-autostart.sh                   # Service startet jetzt 4pt_web_v4.py
```

Von Version 1 (`4pt_web.py`) zusätzlich vorher:

```bash
./setup.sh                                    # setzt u. a. den I²C-Takt auf 400 kHz
sudo reboot
```

Danach neu kalibrieren (Abschnitt 6). Die vorhandene `calibration.json` wird
übernommen und beim nächsten Speichern ins neue Format umgeschrieben. Ältere
Programmdateien (`4pt_web_v2.py`, `4pt_web_v3.py`) können im Ordner bleiben; der Service startet
nur die in `install-autostart.sh` eingestellte Version (`SCRIPT_NAME`).
