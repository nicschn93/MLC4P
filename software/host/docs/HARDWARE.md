# Hardware

## Übersicht

```
┌─────────────────────┐
│   Raspberry Pi      │
│                     │
│   I²C-1 ───────────────────┐
│   GPIO 17 ────┐            │
│   GPIO 27 ──┐ │            │
│   GPIO 22 ┐ │ │            │
│   GPIO 24 ┐│ │ │           │
│           │││ │ │          ▼
└───────────┼┼┼┼┼┼──────────────────┐
            ││││││   ADS1115       │
            ││││││   (0x48)         │
            ││││││                  │
            ▼▼▼▼ ▼▼                  │
  ┌────────────────────┐     AIN0   │
  │   Range-Switch     │ ◄─── AIN1  │
  │  100 / 1k / 10k    │     AIN2 ──┤
  │  / 100k Shunt-R    │     AIN3   │
  └──────────┬─────────┘            │
             │                       │
             └──┬───┬────────────────┘
                ▼   ▼
         ┌──────────────────┐
         │   4-Punkt-Probe  │
         │                  │
         │  F+  S+  S-  F-  │
         └──┬───┬───┬───┬───┘
            │   │   │   │
          Sample under test
```

## ADS1115 Channel Mapping

| ADC Pin | Netz      | Messung in `4pt_web_v4.py`                                   |
|---------|-----------|--------------------------------------------------------------|
| AIN0    | SENSE+    | `probe`: AIN0 − AIN1 differentiell (Spannung an der Probe)   |
| AIN1    | SENSE−    |                                                              |
| AIN2    | FORCE+ = 3,3 V | `supply`: AIN2 gegen GND (Versorgung, Diagnose); `force`: AIN2 − AIN3 (Spannung über den ganzen Probenkreis, für Auto-Range und Außenwiderstand) |
| AIN3    | FORCE−    | `shunt`: AIN3 gegen GND = Spannung über Shunt + MOSFET → Strom |

Strom: `I = U(AIN3) / R_Bereich,kal`, korrigiert um den Strom in den ADC-Eingang
(siehe unten), Widerstand: `R = U(AIN0−AIN1) / I`.
Gewandelt wird im Einzelwandlungsbetrieb mit 860 SPS; je Kanal wird über ein
Fenster aus ganzen Netzperioden gemittelt (Standard 100 ms). Die Verstärkung
(PGA) wird je Kanal automatisch gewählt (bis 90 % des Messbereichs).

### Eingangsstufe des ADC (Belastung von Shunt und Sense)

Der ADS1115 hat Switched-Capacitor-Eingänge. Belastet sind nur die Eingänge, die
gerade gewandelt werden: AIN3 während der Shunt-Messung, AIN0/AIN1 während der
Sense-Messung. Zeitlich gemittelt verhält sich die Eingangsstufe je PGA-Stufe wie:

- Z_diff zwischen den gewandelten Eingängen (single-ended: gegen GND),
  Datenblatt SBAS444 typ. 22 MΩ (±6,144 V) … 0,71 MΩ (±0,512/±0,256 V);
- Z_cm von jedem gewandelten Eingang gegen eine interne Gleichtaktspannung V_cm,
  Datenblatt typ. 10 MΩ (±6,144 V) … 3 MΩ (±1,024 V), 100 MΩ (±0,512/±0,256 V).

Strom aus einem single-ended gemessenen Knoten:

    I_ADC = U/Z_diff + (U − V_cm)/Z_cm

Liegt U unter V_cm, speist der ADC über Z_cm Strom ein. Bei U ≈ 0,3 V wirkt die
Last bei ±1,024 V und ±2,048 V deshalb etwa zehnmal kleiner als Z_diff ∥ Z_cm,
bei ±4,096 V und ±6,144 V sogar negativ. Gemessen am MLC4P (29. und 30.10.2026, zwei unabhängige Messungen):
Z_diff = 1,077 × Datenblatt, Z_cm = Datenblatt, V_cm = 0,59 V (V_cm steht nicht
im Datenblatt). Ausnahme: Bei ±4,096/±6,144 V ist Z_cm offenbar kleiner
(≈ 0,5 % mehr Einspeisung im 100-kΩ-Bereich bei 0,3 V).

**Shunt (jede Messung, Version 4):** Probenstrom aus U(FORCE−) mit der Versorgung
U_supply (AIN2, alle 10 s gemessen):

    I = (U/R_s + I_ADC) / (1 + R_s · I_ADC / U_supply)

- R_ext ≫ R_s (Stromquelle, Auto-Bereich): I = U/R_s + I_ADC. Im 100-kΩ-Bereich
  bei ±0,256 V sind das ≈ 13 %.
- R_ext ≪ R_s (FORCE− hängt fest an 3,3 V, z. B. R2 = 100 Ω im
  100-kΩ-Bereich): I = U_supply/R_s, praktisch keine Korrektur.

Version 2 nahm immer den Stromquellenfall an (−2,3 % bei niederohmiger Kette im
100-kΩ-Bereich). Version 3 ließ V_cm weg.

**Sense:** Z_diff liegt parallel zu R2, Z_cm zieht Strom aus beiden Sense-Knoten.
Bei der Kalibrierung rechnet die Software das ganze Netzwerk R1 – R2 – R3 –
Shunt durch. Bei der Messung wird die Sense-Last nicht korrigiert, sondern in
der Validierung als erwartete Abweichung („Model“) ausgewiesen. Beispiele
(Simulation): R2 = 10 kΩ im 100-kΩ-Bereich −1,1 %, R2 = 100 kΩ im
100-kΩ-Bereich −0,4 %, R2 = 1 MΩ im 100-kΩ-Bereich −0,7 %. Für Schichtproben
(R zwischen den Sense-Nadeln ≪ 1 kΩ) liegt die Sense-Last unter 0,01 %.

**Offener Anschluss:** Die Einspeisung erzeugt am offenen FORCE−-Knoten
U ≈ V_cm · R_s/Z_cm, im 100-kΩ-Bereich ≈ 0,5 mV. Der Nullabgleich rechnet
diesen Anteil heraus.

## I²C

| Signal | GPIO       | Pi-Header-Pin |
|--------|------------|---------------|
| SDA    | GPIO 2     | Pin 3         |
| SCL    | GPIO 3     | Pin 5         |
| 3V3    | -          | Pin 1 oder 17 |
| GND    | -          | Pin 6 (z.B.)  |

ADS1115 I²C-Adresse: **0x48** (ADDR-Pin an GND).

Aktivierung via `raspi-config` oder durch `dtparam=i2c_arm=on` in
`/boot/firmware/config.txt`. Das `setup.sh`-Skript erledigt das automatisch.

Sanity-Check:

```bash
sudo i2cdetect -y 1
# Erwartete Ausgabe:
#      0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f
# 40: -- -- -- -- -- -- -- -- 48 -- -- -- -- -- -- --
```

### I²C-Takt

Standard ohne Eintrag in `config.txt` sind 100 kHz. Der ADS1115 unterstützt
400 kHz (Fast Mode); damit passen etwa 1,5-mal so viele Wandlungen in jedes
Messfenster. `setup.sh` trägt den Takt ein (nur diesen Schritt:
`./setup.sh --i2c-only`, für 100 kHz `I2C_BAUDRATE=100000 ./setup.sh --i2c-only`):

```
dtparam=i2c_arm_baudrate=400000
```

Prüfen nach dem Neustart in der Web-UI: **Diagnostics → Check I²C / ADC speed**
(zeigt Takt laut System, gemessenen Takt und Wandlungen pro Sekunde) oder:

```bash
od -An -tu4 --endian=big /sys/class/i2c-adapter/i2c-1/of_node/clock-frequency
```

## Range-Switching (GPIO)

Vier Widerstände als Shunt für die Strommessung — der Pi wählt einen aus
(GPIO HIGH = aktiv), die anderen drei sind hochohmig isoliert.

| Wert    | GPIO (BCM) | Pi-Header-Pin | Variable                |
|---------|------------|---------------|-------------------------|
| 100 Ω   | GPIO 17    | Pin 11        | `GPIO_MAP[100]`         |
| 1 kΩ    | GPIO 27    | Pin 13        | `GPIO_MAP[1000]`        |
| 10 kΩ   | GPIO 22    | Pin 15        | `GPIO_MAP[10000]`       |
| 100 kΩ  | GPIO 24    | Pin 18        | `GPIO_MAP[100000]`      |

Geschaltet über Low-Side-N-MOSFETs BSS138 (Q1–Q4, Gate über 1 kΩ), Shunts
R5–R8 mit 0,1 % (Dünnschicht). Aktiv-HIGH-Logik. Es ist immer höchstens ein
Bereich eingeschaltet; im Ruhezustand sind alle aus (kein Probenstrom).
Der Durchlasswiderstand des MOSFET ist im kalibrierten Bereichswert enthalten.

## Auto-Range-Algorithmus

```
Kreiswiderstand R_extern = U(FORCE+ − FORCE−) / I  (Probe + Kontakte bzw. R1+R2+R3)
Ziel: größter Shunt mit R_shunt ≤ R_extern / 30          (Einstellung auto_ratio)
Hysterese: Bereich bleibt, solange R_extern/(30·30) ≤ R_shunt ≤ 1,5·R_extern/30
```

Damit liegt U(FORCE−) typisch bei 10–100 mV und fast die ganze Spannung an
der Probe. Eine Serie bestimmt den Bereich einmal zu Beginn und bleibt dabei.
Implementiert in `autorange()` / `choose_range()`.

## 4-Punkt-Korrektur

```
R_s = C · U/I                    C = π/ln2 ≈ 4,532 für eine unendlich ausgedehnte dünne Schicht
ρ   = R_s · t · C(t/s)           σ = 1/ρ
```

- **Randkorrektur C** nach Smits (1958): Kreis (geschlossene Formel) oder
  Rechteck (Prüfkopf mittig, Nadelreihe parallel zur Länge a; exakte
  Reihenlösung, Abweichung zur Smits-Tabelle ≤ 0,05 %).
- **Dickenkorrektur** C(t/s) = ln2 / ln[sinh(t/s) / sinh(t/2s)] für eine
  nichtleitende Unterlage; t ist die Dicke der leitfähigen Schicht, nicht des
  Substrats.
- **Nadelabstand s** über die Prüfkopfauswahl: MLC4P 2,5 mm, GP Solar 4-TEST
  1,5 mm oder frei.

Beispiel 25 × 25 mm (Prüfkopf mittig): C = 4,4145 bei s = 1,5 mm und
C = 4,2208 bei s = 2,5 mm – ohne Korrektur also +2,7 % bzw. +7,4 %.

Im Modus **Resistor validation** wird keine Geometrie verwendet (nur R = U/I).

## Kalibrierung

Gespeichert in `calibration.json` (geräteabhängig, nicht im Git). In der
Web-UI unter **Calibration**, in dieser Reihenfolge:

1. **PGA-Abgleich**: gleicht die sechs Verstärkungsstufen des ADS1115 gegen
   ±4,096 V ab. Nötig ist eine stabile Spannung von 0,05–0,23 V in einem
   Bereich, z. B. Widerstandskette R1 = R3 = 1 kΩ, R2 = 100 Ω
   (U(FORCE−) ≈ 0,15 V im 100-Ω-Bereich). Verwendet wird die niederohmigste
   gefundene Quelle; ihr Lastanteil wird mit dem Modell herausgerechnet. **Save.**
2. **Nullabgleich**: Anschluss offen (keine Probe) – speichert je Bereich den
   Offset (und einen signifikanten Leckstrom) ohne den Modellanteil der
   ADC-Einspeisung.
3. **Bereiche**: Kette R1 – R2 – R3, Sense an R2; R1 und R3 eintragen
   (Standard 100 Ω). R2 = 100 Ω für den 100-Ω-Bereich, R2 = 1 kΩ für die
   anderen Bereiche; mit einem Präzisions-DMM (4-Leiter) gemessenen Wert
   eintragen, **Measure**. R_s wird so bestimmt, dass das Netzwerkmodell mit
   den ADC-Lasten auf Shunt und Sense dasselbe Verhältnis U_shunt/U_sense ergibt
   wie gemessen; die Rohwerte werden gespeichert. **Save.**
4. **ADC-Last**: R1 = R3 = 100 Ω, R2 ≈ 1 MΩ, Summe R1 + R2 + R3 eintragen.
   Für jede PGA-Stufe, in die U(FORCE−) ≈ 0,3 V passt, wird die scheinbare Last
   y = (U_supply − U)/(U · R_ext) − 1/R_100k gemessen (10 s je Stufe). Ein
   gewichteter Fit an die Stufen ±2,048 … ±0,256 V liefert die Skalierung von
   Z_diff und V_cm; ±4,096/±6,144 V werden nur zum Vergleich angezeigt (am MLC4P
   ≈ 0,5 % neben dem Modell, wirken nur bei U > 1,8 V mit kleiner Korrektur).
   **Save** – alle Bereiche werden mit dem neuen Modell aus ihren Rohdaten neu
   berechnet.

Kontrolle anschließend im Modus **Resistor validation** mit Bereichs-Sweep.
`calibration.json` aus Version 1–3 wird beim ersten Start übernommen (Bereiche
mit Hinweis „recalibrate“, PGA-Faktoren gültig); nach dem Speichern können
ältere Versionen die Datei nicht mehr zuverlässig lesen.
