# Static Assets

Dieses Verzeichnis enthält statische Frontend-Dateien, die vom FastAPI-Server
unter `/static/...` ausgeliefert werden.

## Benötigte Dateien

| Datei                  | Quelle                                                              | Zweck             |
|------------------------|---------------------------------------------------------------------|-------------------|
| `chart.umd.min.js`     | [Chart.js 4.5.1](https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/) | Live-Plot-Library |

## Warum nicht im Git-Repo?

`chart.umd.min.js` ist in `.gitignore` aufgenommen, weil es eine 200 KB große
Vendored-Library ist. Sie wird einmalig durch `setup.sh` heruntergeladen.

Falls du ein vollständig offline-bereitsstellbares Repo brauchst, kannst du
die Datei aus dem `.gitignore` entfernen und einchecken.

## Manueller Download

```bash
wget -O chart.umd.min.js \
    https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/chart.umd.min.js
```
