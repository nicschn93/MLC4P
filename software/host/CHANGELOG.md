# MLC4P-Messsoftware – Change Log

## Version 4.1 (`4pt_web_v4.py`, 30.10.2026)

| Änderung | Auswirkung |
|---|---|
| ADC-Last-Fit nur mit den Stufen ±2,048 … ±0,256 V, ohne gemeinsamen Versatz. ±4,096 und ±6,144 V werden angezeigt, gehen aber nicht in den Fit ein; Standarddauer 10 s je PGA | Messung am MLC4P vom 30.10.: Die Stufen ±6,144/±4,096 V lagen um ≈ 0,5 % (im 100-kΩ-Bereich) neben dem Modell, ihre Z_cm sind offenbar kleiner als im Datenblatt. Der Fit mit Versatz in Version 4.0 hat das als gemeinsamen Versatz (−0,55 %) gedeutet und dadurch die wichtige Last bei ±0,512/±0,256 V um 0,6 % zu hoch angesetzt. Ohne diese Stufen: Z_diff = 1,077 ± 0,015 × Datenblatt, V_cm = 0,594 ± 0,013 V, χ² ≈ 0. Das stimmt mit dem unabhängigen Fit vom 29.10. überein (1,077 / 0,589 V). ±4,096/±6,144 V werden nur oberhalb von 1,8 V verwendet; dort hängt der Knoten fast fest an der Versorgung, und die Korrektur ist klein (Simulation: Restfehler ≤ 0,06 %, z. B. R2 = 10 kΩ im 100-kΩ-Bereich). |
| Simulation: Z_cm der Stufen ±6,144/±4,096 V × 0,7 (`MLC4P_SIM_ZC_HIGH`) | Test unter denselben Bedingungen wie am Gerät. |

## Version 4.0 (`4pt_web_v4.py`)

Ersetzt Version 3 (`4pt_web_v3.py`). Endpunkte und CSV-Spalten bleiben kompatibel. Die Kalibrierung muss neu aufgenommen werden, die PGA-Faktoren bleiben gültig.

### Warum

Die ADC-Last-Messung mit Version 3 vom 29.10.2026 ließ sich mit einer reinen Impedanz je PGA nicht beschreiben:
- ±0,512 V: 768 kΩ, also wie im Datenblatt.
- ±1,024 V und ±2,048 V: etwa zehnmal weniger Last als im Datenblatt.
- ±4,096 V und ±6,144 V: leicht negative Last.

Dazu lag die Gegenprobe des 100-kΩ-Bereichs mit R2 = 100 kΩ um 0,7 % über der Kalibrierung mit R2 = 1 kΩ.

Alle Werte erklärt ein Modell der Eingangsstufe mit drei Parametern, auf ±0,05 % genau:
- Z_diff gegen GND bzw. zwischen den Eingängen,
- Z_cm gegen eine interne Gleichtaktspannung V_cm,
- Belastung auch der Sense-Eingänge.

Fit: Z_diff = 1,08 × Datenblatt, Z_cm = Datenblatt, V_cm = 0,59 V.

### Änderungen

| Änderung | Auswirkung |
|---|---|
| ADC-Eingangsmodell `AdcInputModel`: I = U/Z_diff + (U − V_cm)/Z_cm je PGA (Datenblatt-Impedanzen, Skalierung sd, V_cm) | Liegt der Knoten unter V_cm, speist der ADC Strom ein. Damit sind auch scheinbar negative Lasten richtig beschrieben. Standard ohne Messung: sd = 1, V_cm = 0,59 V. |
| Stromberechnung: I = (U/R_s + I_ADC)/(1 + R_s · I_ADC/U_supply) mit gemessener Versorgung (AIN2, alle 10 s) | Ersetzt das Knotenmodell von Version 3 (dort ohne V_cm und mit U_force). Simulation (R2 = 100 Ω … 100 kΩ, alle Bereiche): Messung minus Modellerwartung ≤ 0,03 %. Die verbleibenden Abweichungen sind die nicht korrigierte Sense-Last, z. B. −1,1 % bei R2 = 10 kΩ im 100-kΩ-Bereich oder −0,7 % bei R2 = 1 MΩ im 100-kΩ-Bereich (dort ohne Korrektur +11 %). |
| Bereichskalibrierung über das Netzwerk R1 – R2 – R3 (R1, R3 eingeben) mit ADC-Last auf Shunt **und** Sense; Rohdaten werden gespeichert | Die Kalibrierung ist von der Sense-Last befreit: Mit R2 = 1 kΩ im 100-kΩ-Bereich wären das sonst ≈ 0,05 %, mit R2 = 10 kΩ im 10-kΩ-Bereich ≈ 0,1 %. Neue Regel: R2 = 100 Ω für den 100-Ω-Bereich, **R2 = 1 kΩ für alle anderen Bereiche**. Nach jeder Änderung des Modells werden die Bereichswerte aus den Rohdaten neu berechnet. |
| Kalibrierschritt „ADC input load“: gewichteter Fit von sd, V_cm und einem gemeinsamen Versatz *(ab 4.1 ohne Versatz und ohne ±4,096/±6,144 V)* an die scheinbare Last aller messbaren PGA-Stufen; R_100k wird dabei aus den Rohdaten mit dem jeweils neuen Modell nachgerechnet (Iteration) | Simulation (wahr: sd = 1,08, V_cm = 0,55 V): Fit sd = 1,079 ± 0,005, V_cm = 0,556 ± 0,006 V; Bereichswerte danach auf ≤ 40 ppm richtig. Die Tabelle zeigt gemessene und modellierte Last, Residuen in σ, χ²/dof und den Versatz. Die Warnung „common offset“ deutet auf einen Fehler in R_ext oder in der 100-kΩ-Kalibrierung. |
| Nullabgleich: Die Einspeisung des ADC in den offenen Knoten (Modell) wird vom Messwert abgezogen; längere Messdauer in den großen Bereichen (×4, ×10); ist der Rest nicht signifikant, wird der Offset des 100-Ω-Bereichs verwendet | Bisher landete die Einspeisung (≈ 0,5 mV im 100-kΩ-Bereich) zusammen mit viel Brummrauschen im Nullwert. Neue Reihenfolge: PGA → **Null** → Bereiche → ADC-Last. |
| PGA-Abgleich rechnet den Lastanteil der Quelle (≈ 95 Ω) mit dem Modell heraus | Fehler der Faktoren für ±1,024/±2,048 V durch V_cm (bis ≈ 0,01 %) entfällt. |
| Validierungstabelle und ZIP (`validation_summary.csv`): neue Spalten „Model“ (vom Eingangsmodell erwartete Abweichung, v. a. Sense-Last auf R2) und „Residual“ (Abweichung − Modell) | Hochohmige Kombinationen sind damit erklärbar (z. B. R2 = 10 kΩ im 100-kΩ-Bereich: −1,1 %, Modell −1,1 %). Fürs Manuskript: Residuen als Maß für die Elektronik, Modell als dokumentierter Einfluss der ADC-Eingänge. |
| Kalibrierdatei Version 4 (`adc_load.model`, Rohdaten je Bereich). Bereiche aus Version 3 werden als „v3 – recalibrate“ markiert, ADC-Last-Werte aus Version 3 verworfen | |
| Simulation mit demselben Netzwerk- und Eingangsmodell (`MLC4P_SIM_SD`, `MLC4P_SIM_SC`, `MLC4P_SIM_VCM`, `MLC4P_SIM_INOISE`) | Test des ganzen Ablaufs ohne Hardware. |

**Grenze:** Im Schichtmodus wird die Sense-Last nicht korrigiert. Für Schichtproben (R zwischen den Sense-Nadeln ≪ 1 kΩ) liegt sie unter 0,01 %.

**Nach dem Update:**
1. PGA-Abgleich (Save).
2. Nullabgleich bei offenem Anschluss.
3. Bereiche (R1 = R3 = 100 Ω; R2 = 100 Ω bzw. 1 kΩ), Save.
4. ADC-Last mit R2 ≈ 1 MΩ, Save.
5. Validierung.

## Version 3.0 (`4pt_web_v3.py`)

Ersetzt Version 2 (`4pt_web_v2.py`). Endpunkte, CSV-Spalten und Dateien bleiben kompatibel; neu sind eine CSV-Spalte am Ende und ein Kalibrierschritt.

### ADC-Eingangslast an FORCE− (AIN3)

| Änderung | Auswirkung |
|---|---|
| **Fehler in Version 2 behoben:** Die Lastkorrektur rechnete R_eff = R_Shunt ∥ Z_ADC, also so, als ob die Messkette immer eine Stromquelle wäre. Das gilt nur, wenn der Außenwiderstand R_ext (FORCE+ → FORCE−) viel größer ist als der Shunt. | Bei niederohmiger Kette in einem großen Bereich (z. B. R2 = 100 Ω im 100-kΩ-Bereich) wurde der Strom um R_Shunt/Z_ADC zu groß berechnet: Validierung vom 29.10.2026 −2,5 % (100 kΩ), −0,36 % (10 kΩ). Richtig wären dort 0,007 % bzw. 0,001 % Korrektur gewesen. |
| Neues Knotenmodell mit dem gemessenen U_force (AIN2 − AIN3): I = U/R_s · k, k = (1 + x)/(1 + x · U/(U_force + U)), x = R_s/Z_ADC *(in Version 4 durch das Eingangsmodell mit V_cm ersetzt)* | Korrekt für beide Grenzfälle: Stromquelle (Auto-Bereich, k = 1 + x) und fest an 3,3 V hängender Knoten (k ≈ 1). Simulation mit 1,4-fach abweichender Impedanz: Abweichung im 100-kΩ-Bereich mit R2 = 100 Ω … 1 kΩ ≤ 0,005 %. |
| Neuer Kalibrierschritt 3 „ADC input load“ (`POST /api/calibrate/adc_load`): misst Z_ADC je PGA aus 1/Z = (U_supply − U)/(U · R_ext) − 1/R_100k mit R2 ≈ 1 MΩ | Die Korrektur verwendet danach gemessene statt typischer Datenblattwerte. Simulation (wahres Z = 1,4 × Datenblatt): Fehler bei R2 = 1 MΩ im 100-kΩ-Bereich von −3,6 % (Datenblattwerte) bzw. +9,2 % (ohne Korrektur) auf ≈ 0,2 % (Rauschgrenze). Die Tabelle zeigt Z, Verhältnis zum Datenblatt und die Wirkung im 100-kΩ-Bereich mit Unsicherheit. Ohne Messung gelten weiter die Datenblattwerte. |
| Schalter „ADC input load on FORCE−“ in „Acquisition“ (Einstellung `adc_load_mode`: `model` oder `off`, Standard `model`) | Vergleich mit und ohne Korrektur ohne Programmänderung. Die Einstellung `adc_load_correction` aus Version 2 wird ignoriert. |
| Bereichskalibrierung mit demselben Knotenmodell (Fixpunktiteration); Anzeige „Load corr.“ je Bereich; Warnung, wenn die Korrektur > 0,2 % beträgt und noch auf Datenblattwerten beruht | Empfehlung für den 100-kΩ-Bereich: Kette R1 = R3 = 100 Ω, R2 = 1 kΩ (Referenz = R2). Die Kalibrierung hängt dann praktisch nicht von Z_ADC ab (Korrektur ≈ 0,02 %), und U_Sense ≈ 33 mV ist groß genug. |
| PGA-Abgleich wählt die niederohmigste gefundene Quelle (statt der ersten) und warnt, wenn ihre Impedanz die Faktoren für ±0,256/±0,512 V um > 0,03 % verschieben kann | Die PGA-Faktoren enthalten keine Lastanteile mehr. |
| Neue CSV-Spalte `ADC_load_factor_k` (letzte Spalte); k auch in der Statuszeile und in der Diagnose (dort jetzt mit U_force) | Die Korrektur ist je Messpunkt nachvollziehbar. |
| Kalibrierdatei Version 3 (Abschnitt `adc_load`). Werte aus Version 2 werden auf den unkorrigierten Messwert zurückgerechnet und als „v2 – recalibrate“ markiert; Werte aus Version 1 werden unverändert übernommen | Alte Kalibrierungen bleiben lesbar, sollten aber mit Version 3 neu aufgenommen werden. |
| Simulation: Knotenmodell mit ADC-Last; `MLC4P_SIM_ZFACTOR` (wahres Z / Datenblatt), `MLC4P_SIM_ROUTER` (R1 + R3) | Test der Korrektur und des Kalibrierschritts ohne Hardware. |

**Grenzen (nicht korrigiert):** Auch die Sense-Eingänge AIN0/AIN1 belasten die Probe (Z_diff typ. 15 MΩ bei ±4,096 V, Z_cm ≈ 6 MΩ je Eingang). Für Schichtproben (R ≪ 1 kΩ) ist das ohne Bedeutung. Bei der Widerstandsvalidierung mit R2 = 1 MΩ verursacht es Abweichungen bis ≈ 0,1 % im 10-kΩ-Bereich und bis ≈ 1 % im 100-kΩ-Bereich.

**Nach dem Update:** Kalibrierung in der Reihenfolge PGA-Abgleich → Bereiche (100-kΩ-Bereich mit der 1-kΩ-Kette) → ADC-Last (R2 ≈ 1 MΩ) → Nullabgleich → Save, danach Validierung.

## Version 2.0 (`4pt_web_v2.py`)

Ersetzt Version 1 (`4pt_web.py`). Die REST-Endpunkte von Version 1 und die CSV-Spalten 1–7 bleiben erhalten.

**Kompatibilität**

- `calibration.json` aus Version 1 wird beim ersten Start übernommen und beim nächsten Speichern ins erweiterte Format von Version 2 umgeschrieben.
- Neue Laufzeitdateien im Programmordner: `settings.json` (Einstellungen, Geometrie, Validierung), `profiles.json` (Probenprofile), `validation_results.json` (Validierungsergebnisse).
- Autostart und Setup verwenden jetzt `4pt_web_v2.py` (`install-autostart.sh`, `setup.sh`); `4pt_web.py` ist entfernt.
- `setup.sh` bereinigt die I²C-Konfiguration in `config.txt` (genau ein `dtparam=i2c_arm=on` + Takt, kaputte Einträge ersetzt, Software-I²C auf GPIO2/3 auskommentiert, Sicherung `config.txt.bak-<Datum>`). Nur diesen Schritt ausführen: `./setup.sh --i2c-only`. `apt` und `pip` brechen ohne Internet nicht mehr ab, wenn die Pakete schon installiert sind.
- Die Versionsbezeichnung („Version 2“) steht oben in der Oberfläche, im Browser-Tab und in den exportierten Metadaten (`VERSION_LABEL` im Programm).

### Validierungsmodus für die Widerstandskette

| Änderung | Auswirkung |
|---|---|
| Neuer Modus „Resistor validation (4-wire)“ neben „Sheet sample“ | Geometrie, Prüfkopf und Nadelabstand werden nicht verwendet; Schichtwiderstand und Leitfähigkeit entfallen (CSV: `nan`). R = U/I wird direkt mit der Referenz verglichen. Der gewählte Modus steht in den Metadaten. |
| Eingabe von R2 (Nennwert und Referenzwert), R1, R3, Toleranz und Referenzgerät; Keithley-2100-Spezifikation (1 Jahr) hinterlegt, alternativ eigene Unsicherheit | Die Referenzunsicherheit wird je Messbereich des DMM automatisch berechnet (u = Grenze/√3) und in die Gesamtunsicherheit (k = 2) übernommen – wie im Auswerteskript `auswertung_validierung_v3.py`. |
| Live-Anzeige: Abweichung zur Referenz (Mittel des Fensters und Einzelpunkt), Referenzwert mit Unsicherheit, gemessener Außenwiderstand gegen R1 + R3 | Fehlverdrahtung (z. B. Sense nicht direkt an R2) und Bereichsfehler sind sofort sichtbar. |
| Bereichs-Sweep: eine Messreihe je gewähltem Shunt mit demselben R2; Vorauswahl der sinnvollen Bereiche aus der Abschätzung (U_shunt und U_R2 ≥ 10 mV); Abbruch jederzeit | Die komplette Validierungsmatrix (R2 × Bereich) wird ohne manuelles Umschalten aufgenommen. |
| Ergebnistabelle je R2 und Bereich (Mittelwert, σ/R, Abweichung, ±U, Bestanden, Strom, U_shunt, Außenwiderstand, „Cal. needed“); gespeichert in `validation_results.json`, Wiederholung ersetzt die Zeile | Ergebnisse bleiben nach einem Neustart erhalten; „Cal. needed“ zeigt den Bereichswert, mit dem die Zeile exakt wäre (Plausibilitätsprüfung der Kalibrierung). |
| ZIP-Export: eine CSV je Zeile mit Dateinamen `series_<Datum>_3Rsetup_<R2>ohm_v<Shunt>ohm.csv`, `references.csv`, `validation_summary.csv` (Semikolon, Dezimalkomma), Metadaten | Direkt auswertbar mit `python auswertung_validierung_v3.py series_*_3Rsetup_*.csv --ref references.csv`. |
| Jede Serie im Validierungsmodus wird automatisch in die Tabelle übernommen; Ergebnisdialog zeigt Abweichung, ±U und Bestanden | Auch Einzelmessungen in einem gewählten Bereich zählen zur Validierung. |
| Allgemeiner Abbruch-Knopf für Serie und Sweep (`POST /api/abort`) | Lange Sweeps lassen sich ohne Neustart beenden; abgebrochene Reihen werden nicht gewertet. |
| Neue CSV-Spalte `Deviation_ref_rel`; „Rolling window“ in die Karte „Acquisition“ verschoben | Gilt in beiden Modi. |

### Prüfkopf und I²C

| Änderung | Auswirkung |
|---|---|
| Prüfkopfauswahl: MLC4P (s = 2,5 mm, Standard), GP Solar 4-TEST (s = 1,5 mm) oder frei eingeben | Rand- und Dickenkorrektur rechnen mit dem richtigen Nadelabstand. Der Prüfkopf steht in den Metadaten. |
| I²C-Prüfung (Diagnose oder eigener Knopf, `GET /api/i2c`): Takt aus Device Tree und `config.txt`, gemessener effektiver Takt, Wandlungen pro Sekunde und pro Messfenster, Rücklesen der ADC-Konfiguration | Zeigt, ob der Bus mit 100 oder 400 kHz läuft und wie viele Wandlungen in die Mittelung eingehen. Bei 100 kHz kommt eine konkrete Empfehlung mit erwartetem Gewinn (Simulation: ≈ 355 → ≈ 550 Wandlungen/s, Rauschen je Punkt ≈ −20 %). |
| Messung des effektiven Takts über die Laufzeitdifferenz zweier Lesezugriffe (2 und 32 Byte) | Unabhängig vom Python- und Treiber-Overhead. Erkennt auch, wenn ein eingetragener Takt nach dem Neustart nicht aktiv ist. |
| Wandlungsrate je Messpunkt in der Statuszeile und als CSV-Spalte `Conv_rate_SPS` | Unterschiede in der Mittelung zwischen Messungen sind nachvollziehbar. |

### Messgenauigkeit

| Änderung | Auswirkung |
|---|---|
| ADC im Einzelwandlungsbetrieb (860 SPS, Abfrage des Fertig-Bits) statt Dauerbetrieb mit festen 50 ms Wartezeit | Jeder Wert ist eine frische Wandlung. Pro Messpunkt gehen jetzt ~70–150 Werte je Kanal in die Mittelung statt einem einzigen. |
| Mittelung über ganze Netzperioden (Standard 100 ms = 5 × 50 Hz bzw. 6 × 60 Hz, wählbar 20–500 ms) | 50-Hz-Einstreuung mittelt sich heraus. Das Stromrauschen sinkt um etwa √N (abgeschätzt für 1 MΩ: von ≈ 6 % auf ≈ 0,5 % je Punkt). |
| Messfolge Shunt – Sense – Shunt, Mittel der beiden Shunt-Fenster | Lineare Drift zwischen Strom- und Spannungsmessung hebt sich auf. |
| PGA-Abgleich (Kalibrierschritt 1): alle sechs ADC-Messbereiche gegen ±4,096 V | Gleicht Verstärkungsunterschiede zwischen den Messbereichen aus (laut Datenblatt typ. ≈ 0,02 %, max. ≈ 0,15 %). Die +0,8 … +1,3 % im 100-Ω-Bereich der Validierung vom 12.05.2026 erklärt das nicht. *Ursache waren später gefundene defekte BSS138 (Gate-Leckstrom, Platine getauscht).* |
| Kalibrierung je Bereich mit eigenem Referenzwert, automatischer PGA-Wahl, 3 s Mittelung und Nullabgleich (bisher: ein Referenzwert für alle Bereiche, feste ±4,096 V, 5 Werte) | Statistische Kalibrierunsicherheit wird je Bereich angezeigt (Simulation: 1–500 ppm). Warnung, wenn die Referenz nicht zum Bereich passt. |
| Sense-Nullmessung bei abgeschaltetem Strom (je Punkt, alle 10 s oder aus) | ADC-Offset und Thermospannungen werden abgezogen, ähnlich wie bei einer Stromumkehr. |
| Nullabgleich der Strommessung mit offenem Prüfkopf (Kalibrierschritt 3) | Offset und Leckströme in FORCE− werden je Bereich gespeichert und abgezogen. In der Simulation wird ein Leckstrom von 2 µA dadurch von −40 % auf < 1 % korrigiert. |
| Korrektur der ADC-Eingangsimpedanz an AIN3 (typ. 0,7–6,9 MΩ je PGA) | Sollte die Belastung des Shunts durch den ADC ausgleichen. *Das Modell war nur für hochohmige Ketten richtig – in Version 3 ersetzt.* |
| Vorzeichenrichtige Messwerte (bisher wurden negative Werte auf 0 gesetzt) | Kein systematischer Fehler mehr bei sehr kleinen Signalen. |
| Auswahl der Verstärkung bis 90 % statt 80 % des Messbereichs | Doppelte Auflösung an den Bereichsgrenzen, z. B. 0,21–0,23 V jetzt mit ±0,256 V statt ±0,512 V. |
| Konfidenzintervall mit t-Quantil statt 1,96 | Bei n ≈ 15 ist das Intervall jetzt korrekt (vorher ca. 9 % zu schmal). |

### Messbereich und Ablauf

| Änderung | Auswirkung |
|---|---|
| Auto-Bereich nach Kreiswiderstand (U(FORCE+→FORCE−)/I): größter Shunt mit R_shunt ≤ R_extern/30, mit Hysterese | Springt direkt in den passenden Bereich statt eine Stufe pro Messung. U_shunt liegt bei ≈ 10–100 mV, Strom und Rauschabstand bleiben hoch. *Achtung: Die Schwellen 0,1 V / 3,0 V in Abschnitt 2.2 des Manuskripts gelten nicht mehr.* |
| Serie: Bereich wird einmal bestimmt und festgehalten | Keine gemischten Bereiche innerhalb einer Serie. |
| Grundzustand: alle Bereiche aus. Strom nur während der Messung, bei Nullmessung je Punkt zwischen den Punkten aus | Probe lässt sich stromlos aufsetzen (wie im Manuskript beschrieben). Weniger Eigenerwärmung von Shunt und Probe. |
| Ungültige Punkte (kein Kontakt, Übersteuerung, I²C-Fehler) liefern NaN mit Kennzeichnung statt 0 | Statistik und Mittelwerte werden nicht mehr durch Nullwerte verfälscht. |
| Gemeinsame Hardware-Sperre für alle I²C/GPIO-Zugriffe; Kalibrierung und Diagnose nur ohne laufende Messung | Keine Störungen durch gleichzeitige Zugriffe. |
| I²C-Fehler: 3 Wiederholungen, Fehlerzähler | Robuster gegen gelegentliche Busfehler. |

### Geometrie und Ergebnisse

| Änderung | Auswirkung |
|---|---|
| Randkorrektur nach Smits: Kreis (geschlossene Formel), Rechteck (exakte Reihenlösung, Abweichung zur Smits-Tabelle ≤ 0,05 %) | Die im Manuskript beschriebene Geometriekorrektur ist jetzt tatsächlich umgesetzt. Bisher galt immer 4,532. |
| Dickenkorrektur C(t/s) = ln2 / ln[sinh(t/s)/sinh(t/2s)] | Richtige Leitfähigkeit auch bei t ≳ s/2 (z. B. dicke Elektroden). |
| Probenprofile (Geometrie, Dicke, Bereich) speichern und laden | Entspricht der „Material- und Geometriedatenbank“ aus dem Manuskript. |
| Nadelabstand s als Eingabe | Voraussetzung für beide Korrekturen. |

### Qualität, Export und Diagnose

| Änderung | Auswirkung |
|---|---|
| Unsicherheit je Punkt, Stromsignal in LSB, Außenwiderstand (Kontakte), Warnungen (kein Kontakt, Signal klein, Drift, Shunt-Leistung > 50 mW) | Schlechte Kontakte und ungünstige Bereiche sind direkt sichtbar. |
| CSV: Spalten 1–7 unverändert, dazu 23 Spalten (Bereich, R_eff, PGA, Rohwerte, Nullwerte, n, u, R_ext, Wandlungsrate …); kontinuierlicher Export jetzt mit allen Spalten | Messungen sind vollständig nachvollziehbar, die Auswerteskripte laufen unverändert. |
| Metadaten-Export (JSON: Version, Einstellungen, Geometrie, Kalibrierung) | Rückverfolgbarkeit für die Veröffentlichung. |
| Diagnose: Versorgungsspannung (AIN2), Sense-Null, Strom/Spannung je Bereich | Leckströme und Bereichsfehler (z. B. der 1-kΩ-Bereich) lassen sich in einem Schritt prüfen. |
| Rohdatenaufzeichnung je Kanal (CSV, ≈ 350 Werte/s bei 100 kHz, ≈ 550 bei 400 kHz) | FFT-Analyse des Stromrauschens (50 Hz, Lüfter, WLAN). |
| Physikalische Simulation (`MLC4P_SIM=1`, `MLC4P_SIM_R`) | Test der Software ohne Hardware. |

### Nach dem Umstieg in dieser Reihenfolge

1. „Diagnostics → Check I²C / ADC speed“ ausführen; bei 100 kHz `dtparam=i2c_arm_baudrate=400000` in `/boot/firmware/config.txt` eintragen (macht `setup.sh` automatisch), neu starten und erneut prüfen.
2. Diagnose bei offenem Prüfkopf ausführen: Leckströme je Bereich ansehen.
3. PGA-Abgleich, z. B. mit R1 = R3 = 1 kΩ und R2 = 100 Ω.
4. Bereiche kalibrieren, jeweils mit Referenz ≈ Bereichswert und Keithley-Wert eintragen.
5. Nullabgleich bei offenem Prüfkopf.
6. Validierung im Modus „Resistor validation“ mit Bereichs-Sweep wiederholen, ZIP exportieren und mit `auswertung_validierung_v3.py` auswerten. Für die TCO-Proben zusätzlich R2 = 1 Ω und 10 Ω mit R1 = R3 = 10 Ω messen.

Messzeit pro Punkt: ≈ 0,45 s (100 ms, Nullmessung je Punkt), ≈ 0,1 s im schnellen Modus (20 ms, periodische Nullmessung). Die Zahl der gemittelten Wandlungen hängt vom I²C-Takt ab (siehe I²C-Prüfung).

## Version 1 (`4pt_web.py`)

Erste Web-Version (Port der Tkinter-GUI auf FastAPI + WebSocket): Live-Messung, Auto-Range mit festen Schwellen (0,1 V / 3,0 V), Serienmessung, Kalibrierung gegen einen Referenzwiderstand, CSV-Export, Korrekturfaktor 4,532 ohne Rand- und Dickenkorrektur.
