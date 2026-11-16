# MLC4P – 4-Point Probe Web UI (Version 4)

Browser-basierte Mess-Oberfläche für das MLC4P-Vierpunktmessgerät auf
Raspberry-Pi-Basis. Live-Plot, Auto-Range, Serienmessung mit Statistik,
Geometriekorrektur, Kalibrierung, Widerstandsvalidierung, CSV-Export — alles
über ein Web-Frontend, ohne Display am Pi.

Programm: `4pt_web_v4.py` (Version 4, wird oben in der Oberfläche angezeigt).
Änderungen gegenüber Version 1–3 siehe [`CHANGELOG.md`](CHANGELOG.md).

Konzipiert für **mobile Messgeräte**: der Pi spannt einen eigenen WLAN-Hotspot
auf, Tablet/Laptop verbinden sich und steuern die Messung im Browser.

## Features

- Live-Messung mit Dual-Axis-Plot (Widerstand + Leitfähigkeit) und σ-Band
- Mittelung über ganze Netzperioden (20–500 ms je Kanal), Offsetkorrektur bei
  abgeschaltetem Strom, Unsicherheit je Messpunkt
- Auto-Range über vier Shunt-Widerstände (100 Ω / 1 k / 10 k / 100 k) nach dem
  gemessenen Kreiswiderstand; eine Serie bleibt in einem Bereich
- Auto-PGA für den ADS1115 mit Abgleich der sechs Verstärkungsstufen
- Prüfkopfauswahl (MLC4P s = 2,5 mm, GP Solar 4-TEST s = 1,5 mm, frei) mit
  Rand- (Smits: Kreis, Rechteck) und Dickenkorrektur; Probenprofile
- Serienmessung mit Mittelwert, σ, CI₉₅ (t-Verteilung), Min/Max
- Validierungsmodus für die Widerstandskette R1–R2–R3: Vergleich mit
  Referenzwert (Keithley-2100-Spezifikation hinterlegt), Bereichs-Sweep,
  Ergebnistabelle, ZIP-Export für `auswertung_validierung_v3.py`
- Kalibrierung: PGA-Abgleich, Bereichskalibrierung mit Referenz je Bereich,
  Messung der ADC-Eingangslast je PGA, Nullabgleich (Offset und Leckstrom) bei
  offenem Prüfkopf
- Modell der ADC-Eingangsstufe (Z_diff, Z_cm, Gleichtaktspannung V_cm), aus
  einer Messung angepasst; Korrektur der Shunt-Last bei jeder Messung,
  Netzwerkrechnung der Kette bei der Kalibrierung, erwartete Abweichung in der
  Validierung; abschaltbar
- Diagnose: Versorgung, Leckströme je Bereich, I²C-Takt und Wandlungsrate,
  Rohdatenaufzeichnung für Rauschanalysen
- CSV-Export (Live-Verlauf und Serie) mit Rohwerten, Bereich, PGA, Unsicherheit;
  Metadaten als JSON
- Responsive UI für Tablet/Handy/Laptop
- Simulation ohne Hardware (`MLC4P_SIM=1`, Probenwiderstand `MLC4P_SIM_R`)
- Auto-Start beim Boot via systemd

## Hardware

Siehe [`docs/HARDWARE.md`](docs/HARDWARE.md) für Pinout, ADS1115-Beschaltung
und Range-Mapping.

| Komponente   | Wert                                         |
|--------------|----------------------------------------------|
| Pi           | Raspberry Pi 4 oder 5 (getestet auf Pi 5)    |
| ADC          | ADS1115 (I²C, Adresse 0x48)                  |
| Range-Switch | 4× BSS138 (Low-Side) an BCM 17, 27, 22, 24   |
| Shunts       | 100 Ω / 1 kΩ / 10 kΩ / 100 kΩ, 0,1 %, Dünnschicht |
| Probe        | 4-Punkt-Prüfkopf über LEMO 0B (Force/Sense)  |

## Quick Start

### 1. Repo klonen

Die Software liegt im MLC4P-Repository unter `software/host/`. Damit alle Pfade in
dieser Anleitung und in `install-autostart.sh` (`~/4pt`) unverändert gelten, wird
der Ordner per Symlink nach `~/4pt` verlinkt:

```bash
cd ~
git clone https://github.com/nicschn93/mlc4p.git mlc4p
ln -s ~/mlc4p/software/host ~/4pt
cd ~/4pt
```

### 2. Setup ausführen

```bash
chmod +x setup.sh
./setup.sh
```

Das Skript installiert apt-Pakete (ADS1115/GPIO-Treiber), legt ein Python-venv
an, installiert FastAPI/uvicorn und lädt Chart.js für die Offline-Nutzung
herunter. Braucht einmalig Internet.

### 3. App starten

```bash
source ~/4pt-venv/bin/activate
python 4pt_web_v4.py
```

Browser auf `http://<pi-ip>:8000` öffnen.

### 4. Auto-Start einrichten (optional)

```bash
sudo ./install-autostart.sh
```

Ab jetzt startet der Service automatisch beim Boot. Status:

```bash
sudo systemctl status 4pt-web
sudo journalctl -u 4pt-web -f
```

Beim Umstieg auf eine neue Programmversion `install-autostart.sh` erneut
ausführen, damit der Service `4pt_web_v4.py` startet.

### 5. Kalibrieren

In der Web-UI, in dieser Reihenfolge (Details in [`CHANGELOG.md`](CHANGELOG.md)
und [`docs/HARDWARE.md`](docs/HARDWARE.md)):

1. **Diagnostics → Check I²C / ADC speed** – sollte 400 kHz zeigen (setzt `setup.sh`).
2. **Diagnostics → Run diagnostics** bei offenem Prüfkopf – Leckströme je Bereich.
3. **Calibration → 1 PGA factors** – eine stabile Spannung von 0,05–0,23 V nötig
   (z. B. R1 = R3 = 1 kΩ, R2 = 100 Ω), dann **Save**.
4. **Calibration → 2 Zero** bei offenem Anschluss.
5. **Calibration → 3 Range resistors** – Kette R1 = R3 = 100 Ω; R2 = 100 Ω für
   den 100-Ω-Bereich, R2 = 1 kΩ für die anderen Bereiche. Wert eines
   Präzisions-DMM (4-Leiter) eintragen, dann **Save**.
6. **Calibration → 4 ADC input load** mit R2 ≈ 1 MΩ (Summe R1 + R2 + R3
   eintragen), dann **Save** – die Bereiche werden mit dem gemessenen Modell neu berechnet.
7. Kontrolle im Modus **Resistor validation** (Bereichs-Sweep; Spalten „Model“ und „Residual“).

## Pi-Hotspot für mobiles Messgerät

Damit der Pi unabhängig von einem WLAN funktioniert, spannt er seinen
eigenen Access Point auf:

```bash
sudo nmcli device wifi hotspot ssid MessPi password "DEIN_PASSWORT" ifname wlan0
sudo nmcli connection modify Hotspot connection.autoconnect yes
sudo nmcli connection modify Hotspot connection.autoconnect-priority 100
```

Pi ist dann unter `http://10.42.0.1:8000` erreichbar, sobald Tablet/Laptop
mit `MessPi` verbunden ist.

QR-Code für die Verbindung anzeigen:

```bash
sudo nmcli device wifi show-password
```

## Konfiguration

Die meisten Einstellungen werden in der Web-UI gesetzt und gespeichert.
Feste Vorgaben stehen oben in `4pt_web_v4.py`:

```python
GPIO_MAP = {100: 17, 1000: 27, 10000: 22, 100000: 24}   # Bereich → BCM-Pin
PROBE_HEADS = {"mlc4p": {"s_mm": 2.5}, "gp4test": {"s_mm": 1.5}}   # Prüfköpfe
DEFAULT_SETTINGS = {
    "integration_s": 0.1,     # Messfenster je Kanal (ganze Netzperioden)
    "offset_mode": "point",   # Sense-Nullmessung: "point", "periodic", "off"
    "auto_ratio": 30.0,       # Auto-Bereich: R_shunt ≤ R_extern / 30
    "adc_load_mode": "model", # ADC-Last an FORCE−: "model" oder "off"
    ...
}
REFERENCE_INSTRUMENTS = {...}  # Referenz-DMM für die Validierung (Keithley 2100)
```

Gespeicherte Dateien im Programmordner (geräteabhängig, nicht im Git):

| Datei                     | Inhalt                                              |
|---------------------------|-----------------------------------------------------|
| `calibration.json`        | Bereichswerte, PGA-Faktoren, ADC-Last, Nullabgleich |
| `settings.json`           | Mess-Einstellungen, Geometrie, Validierungsangaben  |
| `profiles.json`           | Probenprofile                                       |
| `validation_results.json` | Ergebnisse des Validierungsmodus                    |

`calibration.json` aus Version 1–3 wird beim ersten Start übernommen und
beim nächsten Speichern ins Format von Version 4 umgeschrieben. Die Bereiche
müssen mit Version 4 neu kalibriert werden (Hinweis „recalibrate“ im Dialog);
die PGA-Faktoren bleiben gültig.

## Architektur

```
┌──────────────────────────────────────────────────────────────────┐
│  Browser (Tablet/Laptop)                                          │
│  ┌──────────────────┐  ┌──────────────────┐  ┌────────────────┐  │
│  │  Live-Chart      │  │  Metric Tiles    │  │  Series Modal  │  │
│  │  (Chart.js)      │  │  (R, R_s, σ)     │  │  + Stats       │  │
│  └────────▲─────────┘  └────────▲─────────┘  └────────────────┘  │
│           │                     │                                  │
│        WebSocket           REST Calls                              │
│           │                     │                                  │
└───────────┼─────────────────────┼──────────────────────────────────┘
            │                     │
┌───────────▼─────────────────────▼──────────────────────────────────┐
│  FastAPI / uvicorn  (Port 8000)                                    │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  MeasurementController (Thread)                              │   │
│  │   ├── take_single_measurement()                              │   │
│  │   ├── Auto-Range, Auto-PGA                                   │   │
│  │   ├── RollingStats (Mean/σ/CI₉₅)                             │   │
│  │   └── broadcast() → asyncio.Queue → WebSocket                │   │
│  └────────┬────────────────────────────┬───────────────────────┘   │
│           │                            │                            │
│           ▼                            ▼                            │
│   ADS1115 (I²C, Single-Shot)   GPIO (rpi-lgpio)                     │
└─────────┬──────────────────────────────┬───────────────────────────┘
          │ I²C                          │ GPIO BCM 17/27/22/24
          ▼                              ▼
   ┌──────────────┐              ┌─────────────────┐
   │   ADS1115    │              │  Range-Switch   │
   │   (4 ch.)    │              │  100/1k/10k/100k│
   └──────┬───────┘              └────────┬────────┘
          └─────┬────────────────┬────────┘
                ▼                ▼
             Probe (4-Punkt-Konfiguration)
```

## Tech Stack

| Layer       | Technology                                       |
|-------------|--------------------------------------------------|
| Backend     | Python 3.11+, FastAPI, uvicorn, smbus, rpi-lgpio |
| Frontend    | Vanilla JS, Chart.js (lokal serviert), CSS Grid  |
| Transport   | REST (Kontrolle), WebSocket (Live-Stream)        |
| Deployment  | systemd service, optionale NetworkManager-Hotspot|

## Dokumentation

- [`docs/HARDWARE.md`](docs/HARDWARE.md) — Pinout, ADS1115-Beschaltung, Range-Mapping
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Schritt-für-Schritt von frischem Pi-OS zu betriebsbereit
- [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) — Häufige Probleme (GPIO-Konflikte, Trixie-Quirks, Captive Portal)
- [`docs/API.md`](docs/API.md) — REST-Endpoints und WebSocket-Nachrichtenformat
- [`CHANGELOG.md`](CHANGELOG.md) — Änderungen von Version 1 bis 4

## License

MIT — siehe [`LICENSE`](LICENSE).
