# Troubleshooting

Häufige Probleme und Lösungen — basiert auf realen Stolpersteinen bei der
Inbetriebnahme.

## "externally-managed-environment" beim pip install

```
error: externally-managed-environment
× This environment is externally managed
```

**Ursache:** Debian Bookworm/Trixie blockt globales pip per PEP 668.

**Lösung:** Immer ins venv installieren (macht `setup.sh` automatisch):

```bash
~/4pt-venv/bin/pip install -r requirements.txt
```

Nur im Notfall: `pip install --break-system-packages` (nicht empfohlen).

## `python3-fastapi` 404 beim apt install

```
Err:1 http://deb.debian.org/debian trixie/main arm64 python3-starlette
  404  Not Found
```

**Ursache:** Trixie ist rolling testing — Paket-Versionen ändern sich
unangekündigt, der lokale Index wird veraltet.

**Lösung:**

```bash
sudo apt update    # frischer Index
sudo apt install -y python3-fastapi python3-uvicorn
```

Wenn's wieder schiefgeht: Über pip+venv installieren (`setup.sh` macht das eh
so):

```bash
~/4pt-venv/bin/pip install fastapi 'uvicorn[standard]'
```

## "GPIO not allocated" → systemd-Service crasht in Loop

```
RuntimeError: The GPIO channel has not been set up as an OUTPUT
```

**Ursache 1:** Eine andere Python-Instanz hält die GPIO-Pins fest. Typischer
Fall: Du hast das Skript manuell mit `python 4pt_web_v4.py` (oder eine
Vorversion wie `4pt_web_v3.py`) gestartet und dann
zusätzlich den Service aktiviert.

**Lösung:**

```bash
# Alle laufenden Instanzen finden
ps aux | grep 4pt_web | grep -v grep

# Manuelle Instanzen killen (alle Versionen)
sudo pkill -f "4pt_web"

# Service neu starten
sudo systemctl reset-failed 4pt-web
sudo systemctl restart 4pt-web
```

Das aktuelle `install-autostart.sh` macht diesen Cleanup automatisch, bevor
es den Service startet.

**Ursache 2:** Auf Pi 5 mit altem `python3-rpi.gpio` (statt `rpi-lgpio`) —
das Modul funktioniert nicht mit dem RP1-Chip des Pi 5.

**Lösung:**

```bash
sudo apt install -y python3-rpi-lgpio
# entfernt automatisch python3-rpi.gpio (Conflict)
sudo systemctl restart 4pt-web
```

## ADS1115 wird nicht erkannt / Web-UI zeigt „Simulation (no ADC)“

```bash
sudo i2cdetect -y 1
# Zeigt keine Adresse 48
sudo journalctl -u 4pt-web -n 50 --no-pager | grep -i ADS1115
# z. B. "ADS1115 nicht erreichbar ([Errno 121] Remote I/O error) → SIMULATION."
```

Das Programm (ab Version 2) prüft beim Start, ob der ADC antwortet. Wenn nicht, läuft sie in der
Simulation – die angezeigten Werte sind dann **nicht gemessen**.

Checkliste:

1. **I²C-Konfiguration prüfen und reparieren:**
   ```bash
   grep -i i2c /boot/firmware/config.txt
   ```
   Erwartet genau `dtparam=i2c_arm=on` und `dtparam=i2c_arm_baudrate=…`.
   Typische Fehler: doppelte Kommas (`dtparam=i2c_arm=on,,i2c_arm_baudrate=…`),
   ein falscher Takt (z. B. `10000` = 10 kHz) oder ein zusätzliches
   Software-I²C `dtoverlay=i2c-gpio,bus=1,i2c_gpio_sda=2,i2c_gpio_scl=3`, das
   mit dem Hardware-I²C auf denselben Pins kollidiert. Reparieren (legt eine
   Sicherung `config.txt.bak-<Datum>` an):
   ```bash
   cd ~/4pt
   I2C_BAUDRATE=100000 ./setup.sh --i2c-only    # erst mit 100 kHz testen
   sudo reboot
   sudo i2cdetect -y 1                           # 48 muss erscheinen
   sudo systemctl restart 4pt-web
   ```
   Läuft alles, mit `./setup.sh --i2c-only` auf 400 kHz umstellen und erneut
   prüfen.

2. **Verkabelung:** SDA an GPIO 2 (Pin 3), SCL an GPIO 3 (Pin 5), VDD an
   3,3 V, GND an GND, ADDR an GND (für 0x48).

3. **Pull-ups:** Manche ADS1115-Module haben interne Pull-ups, manche nicht.
   Falls nichts gefunden wird, 4,7 kΩ zwischen SDA/3,3V und SCL/3,3V.

4. **User in i2c-Gruppe?**
   ```bash
   groups | grep i2c
   # Wenn leer: sudo usermod -aG i2c $USER && einmal aus/einloggen
   ```

## Smartphone-Hotspot (iPhone) wird nicht gefunden

```
Error: No network with SSID '<Hotspot-Name>' found.
```

**Lösungen, in Reihenfolge:**

1. **Hotspot-Seite am iPhone offen lassen** — iPhones deaktivieren den
   Hotspot nach ~90 s, wenn kein Gerät verbunden ist.

2. **Rescan und dann sofort verbinden** (in einem Befehl, damit der Hotspot
   nicht zwischendurch schläft):
   ```bash
   sudo nmcli device wifi rescan && sleep 3 && \
       sudo nmcli device wifi connect "<Hotspot-Name>" password "<Passwort>"
   ```

3. **5-GHz-Problem:** iPhone-Hotspot ist default 5 GHz, Pi 3/Zero 2 W können
   das nicht. Am iPhone: Einstellungen → Persönlicher Hotspot →
   **"Kompatibilität maximieren"** an.

4. **Apostroph-Check:** SSID aus `nmcli device wifi list` kopieren — manche
   iPhones nutzen typografische Apostrophe (`'`), nicht ASCII (`'`).

## Captive Portal im Uni-WLAN

Öffentliche WLAN-Netze leiten oft auf eine Login-Seite um (HTTP/HTTPS-Redirect).
`apt` und `wget` ohne Browser kommen da nicht durch.

**Lösungen:**

- **Handy-Hotspot** ist meistens der schnellste Workaround.
- **USB-Tethering** vom Handy zum Pi (kein WLAN nötig).
- **Eduroam** mit Pi: braucht WPA2-Enterprise mit Username/Passwort —
  komplex einzurichten, lohnt sich nur, wenn du den Pi dauerhaft an der Uni
  laufen lässt.

## Service ist "active (running)", aber nichts läuft

Manchmal startet `systemctl status` zu früh und zeigt `active`, obwohl das
Skript nach 1-2 s crasht.

**Längeren Test machen:**

```bash
sleep 5 && sudo systemctl status 4pt-web --no-pager
```

Wenn dann der Restart-Counter hoch ist (`restart counter is at N`), läuft er
in einer Restart-Loop. Logs anschauen:

```bash
sudo journalctl -u 4pt-web -n 50 --no-pager
```

Loop unterbrechen für Diagnose:

```bash
sudo systemctl stop 4pt-web
sudo systemctl reset-failed 4pt-web
# Manuell starten und Fehler direkt sehen:
source ~/4pt-venv/bin/activate
python ~/4pt/4pt_web_v4.py
```

## Plot ist leer / Chart.js lädt nicht

Browser-Konsole (F12) zeigt:

```
GET http://<pi-ip>:8000/static/chart.umd.min.js 404 Not Found
```

**Lösung:** Chart.js fehlt im `static/`-Ordner:

```bash
cd ~/4pt
mkdir -p static
wget -O static/chart.umd.min.js \
    https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js
sudo systemctl restart 4pt-web
```

## Port 8000 belegt

```
[Errno 98] Address already in use
```

**Wer hält den Port?**

```bash
sudo lsof -i :8000
# oder
sudo ss -tlnp | grep :8000
```

Meist ist es eine alte manuelle Instanz oder ein doppelter Service:

```bash
sudo pkill -f "4pt_web"
sudo systemctl restart 4pt-web
```

## Auto-Range schaltet zwischen Ranges

Das Programm wählt den Bereich nach dem gemessenen Kreiswiderstand mit Hysterese;
eine Serie bleibt immer in einem Bereich. Wechselt der Bereich im
kontinuierlichen Betrieb trotzdem, ist meist der Kontakt instabil (Warnung
„Current changed during the point“). Abhilfe: Prüfkopf ruhig halten bzw.
Teststand verwenden, oder den Bereich manuell festlegen (100/1k/10k/100k).
Die Schwelle lässt sich über `auto_ratio` (`POST /api/settings`) anpassen.

## Hochohmige Proben (≳ 100 kΩ) rauschen stark

Bei 3,3 V fließen durch 1 MΩ nur ≈ 3 µA; das Stromrauschen im Messkreis
(≈ 0,2 µA) ist dann der begrenzende Faktor, unabhängig vom Shunt.

- Messfenster verlängern (**Acquisition → Integration time** 200 oder 500 ms).
- I²C auf 400 kHz (mehr Wandlungen pro Fenster), siehe `docs/HARDWARE.md`.
- Kurze, verdrillte Leitungen; Rauschquelle mit **Diagnostics → Raw data
  capture** (FFT) eingrenzen.

## Systematische Abweichung (z. B. +1 % in allen Messungen eines Bereichs)

Fast immer ein falscher Bereichswert in `calibration.json` (z. B. aus
Version 1 oder 2). Bereich neu kalibrieren (Hinweise im Kalibrierdialog)
und im Modus **Resistor validation** kontrollieren. Die Spalte „Cal. needed“
der Ergebnistabelle zeigt, welcher Bereichswert die Messung exakt gemacht
hätte.

## Abweichung wächst mit dem Probenwiderstand (zu kleine Werte bei 100 kΩ … 1 MΩ)

Typisch für einen Leckstrom oder Offset im Strompfad (FORCE−). Prüfkopf offen
lassen, **Diagnostics → Run diagnostics**: zeigt der Strom in allen Bereichen
einige µA, Platine reinigen (Flussmittelreste zwischen den ADS1115-Pins) und
**Calibration → Measure zero (open)** ausführen.

## Abweichung in den großen Bereichen hängt vom Messobjekt ab (ADC-Eingangslast)

Die ADC-Eingänge belasten Shunt und Sense (Modell in `docs/HARDWARE.md`).
Version 4 korrigiert die Shunt-Last bei jeder Messung und rechnet bei der
Kalibrierung das ganze Netzwerk durch. Die Sense-Last auf R2 bleibt in der
Messung und steht in der Validierung als „Model“.

- Erst prüfen, ob **Calibration → 4 ADC input load** gemessen und gespeichert
  ist. Der Hinweis unter dem Schalter **ADC input load on FORCE−** zeigt
  „Measured input model“.
- In der Validierung zählt die Spalte **Residual**: Werte über etwa 0,05 %
  bei R2 ≤ 100 kΩ deuten auf Kalibrier- oder Verdrahtungsfehler.
- Ergebnis des ADC-Last-Schritts unplausibel (Warnung „implausible fit“,
  χ²/dof ≫ 1, alle Stufen weichen in dieselbe Richtung ab): R1 + R2 + R3 prüfen,
  100-kΩ-Bereich mit R2 = 1 kΩ neu kalibrieren und speichern, Messung mit 10 s je
  PGA wiederholen. Abweichungen nur bei ±4,096/±6,144 V („not in fit“) sind
  bekannt und unkritisch.
- Vergleich **Circuit model / Off**: Bei niederohmiger Kette (R2 ≤ 1 kΩ) müssen
  beide fast gleich sein (< 0,05 %).

## Große Fehler in allen Bereichen, Strom ohne Probe ≠ 0: MOSFET defekt

Ein BSS138 mit beschädigtem Gate-Oxid (ESD beim Löten oder Stecken) bildet
einen Pfad FORCE− → Gate → GPIO (≈ 1–10 kΩ). Symptome: der 100-Ω-Bereich liegt
≈ 1 % daneben, die größeren Bereiche um 10 % bis > 100 %, „Cal. needed“ ist
unplausibel (z. B. 888 Ω für den 1-kΩ-Bereich).

Prüfung mit dem Multimeter (Pi ausgeschaltet und abgezogen):

1. Drain–Gate jedes MOSFET (Q1–Q4): intakt > 1 MΩ, defekt einige kΩ.
2. J1 Pin 4 (FORCE−) gegen J2 Pin 2 (GND) bei offenem Prüfkopf: intakt
   hochohmig (≫ 100 kΩ, alle MOSFETs sperren), defekt wenige kΩ
   (z. B. 12 kΩ).

Abhilfe: alle vier MOSFETs (oder die Platine) tauschen; beim Löten und Stecken
Erdungsarmband (über 1 MΩ an Masse) verwenden. Danach neu kalibrieren.
