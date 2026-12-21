# Safety

Hazards of building and operating the MLC4P-System and the precautions taken.

| Hazard | Cause | Mitigation |
|---|---|---|
| Electrical | Probe interface and measurement PCB | The probe interface carries at most 3.3 V; the active shunt limits the current to about 33 mA. All ranges are switched off in the idle state, so the probe head is placed without current. |
| Electrical (supply) | USB-C power supply | Power the unit only with the power supply listed in the BOM (official Raspberry Pi 27 W USB-C). No mains voltage is present inside the enclosure. |
| Thermal | Shunt resistor at high current | At about 30 mA the 100 Ω shunt dissipates up to about 0.09 W; the software flags shunt power above 50 mW (`shunt_power`). The enclosure is ventilated by two fans. |
| Thermal, soldering | Assembly | Usual precautions for soldering and hot-air work (fume extraction, eye protection). |
| Mechanical | Spring-loaded probe tips | The tips are pointed; store the probe head with the tips protected. |
| Chemical | Battery electrodes harvested from cells | Handle according to the safety rules of the laboratory; air-sensitive materials under inert atmosphere, e.g. inside a glovebox. |
| Data loss | Removing power while the system writes to the SD card | Shut down with `sudo shutdown -h now` before disconnecting the power supply. |

Operators are responsible for compliance with local regulations. The design files are provided without warranty (see the license texts in [`LICENSES/`](../LICENSES)).
