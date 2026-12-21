# Build instructions

Assembly of the MLC4P-System from the parts in [`bom/BOM.csv`](../bom/BOM.csv). Corresponds to the "Build instructions" section of the article.

Not included in the BOM and its total cost: a microSD card (≥ 16 GB) for the operating system of the Raspberry Pi, see [`setup.md`](setup.md).

## Required tools

| Tool | Purpose |
|---|---|
| FDM 3D printer, PLA | Enclosure, intermediate plate and probe head |
| Soldering iron, solder, flux | Pin headers, probe wires, LEMO socket and plug |
| Hot-air station or fine soldering tip (optional) | Only if the ADS1115 has to be soldered by hand |
| Multimeter | Checks before the first power-up |
| Screwdriver, M2.5 and M4 hardware | Mounting the boards and closing the probe head |

## 1. Measurement PCB

1. **Fabrication.** Order the two-layer board from the Gerber and drill files in [`hardware/pcb/gerber/`](../hardware/pcb/gerber) with SMT assembly of all surface-mount parts (assembly BOM `jlcpcb_bom.csv`, pick-and-place file `jlcpcb_positions.csv`): 0805 passives, BSS138 MOSFETs (SOT-23) and the ADS1115 ADC (MSOP-10). The board measures about 30 mm × 28 mm.
   - If the ADS1115 is out of stock at the assembly service, exclude it from the assembly and solder it by hand with a fine tip and flux or with hot air (0.5 mm pitch).
   - The shunt resistors R5–R8 define the measurement ranges and must be 0.1 % thin-film types. Do not replace them with 1 % resistors.
2. **Through-hole parts.** Solder the pin headers by hand: J1 (1 × 4, 2.54 mm) for the probe interface and J2 (1 × 10, 2.54 mm) for the Raspberry Pi.
3. **Inspection before the first power-up.** Check the solder joints of U1 for bridges. Use a multimeter to verify that +3.3 V (J2-1) and GND (J2-2) are not shorted and that R5–R8 match their nominal values.

## 2. Enclosure

Print the enclosure body, lid and intermediate plate from [`hardware/cad/stl/`](../hardware/cad/stl) in PLA, layer height 0.16 mm, infill 15 %. No post-processing was needed.

## 3. Mechanical integration

1. Attach the Raspberry Pi 5 Active Cooler (FAN1) to the Raspberry Pi 5 and connect it to its fan header.
2. Mount the measurement PCB in the lower compartment of the enclosure on M2.5 standoffs. The printed intermediate plate on the standoffs above it insulates the PCB and carries the Raspberry Pi, which is fixed on top with M2.5 screws.
3. Mount the 30 mm × 30 mm enclosure fan (FAN2) in the enclosure wall and connect it to a 5 V pin and a GND pin of the GPIO header.

## 4. Wiring

1. **PCB to Raspberry Pi.** Connect header J2 to the 40-pin GPIO header with 10 cm female–female jumper wires. The PCB is powered from the 3.3 V rail of the Raspberry Pi.

   | J2 pin | Signal | Function | Raspberry Pi 5 pin |
   |---|---|---|---|
   | 1 | +3.3 V | Supply / FORCE+ | 1 |
   | 2 | GND | Ground | 14 |
   | 3 | SCL | I²C clock (GPIO3) | 5 |
   | 4 | SDA | I²C data (GPIO2) | 3 |
   | 5 | GPIO17 | Range 100 Ω (Q1) | 11 |
   | 6 | GPIO27 | Range 1 kΩ (Q2) | 13 |
   | 7 | GPIO22 | Range 10 kΩ (Q3) | 15 |
   | 8 | GPIO24 | Range 100 kΩ (Q4) | 18 |
   | 9–10 | – | not connected | – |

2. **LEMO 0B socket.** Mount the 4-pin socket X1 in the front panel and connect its contacts to J1 with short wires. Route the force pair (FORCE+/FORCE−) and the sense pair (SENSE+/SENSE−) as separate twisted pairs.

   | J1 pin | Signal | Probe needle |
   |---|---|---|
   | 1 | FORCE+ (+3.3 V) | outer needle 1 |
   | 2 | SENSE+ | inner needle 2 |
   | 3 | SENSE− | inner needle 3 |
   | 4 | FORCE− | outer needle 4 |

   The cable plug P1 of the probe head uses the same assignment.

## 5. Probe head

Print the two housing halves and the pin plate from [`hardware/cad/stl/`](../hardware/cad/stl); the three parts share one coordinate system in the STEP files.

1. Place the four spring-loaded test probes (1015-D-0.7N-AU-0.65C: contact force 0.7 N, gold-plated, barrel Ø 1.37 mm, length 25.4 mm, spring travel 4.4 mm) in the recesses of one housing half. The resulting pin spacing is s = 2.5 mm.
2. Push the probes upwards until they rest flush against the stop plate.
3. Solder a connecting wire to the upper terminal of each probe and connect the wires to the LEMO plug P1 according to the table above.
4. Place the second housing half on top and fasten both halves with two screws, so that the pins are held in place and aligned.

## 6. Software and functional test

1. Set up the Raspberry Pi and install the measurement software as described in [`setup.md`](setup.md).
2. Check that the ADC is detected: `i2cdetect -y 1` must show address `0x48`. With all ranges switched off, no current flows through the probe interface.
3. Calibrate the device and check it with reference resistors, see [`validation.md`](validation.md).
