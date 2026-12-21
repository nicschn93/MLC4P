# Static assets

This folder holds static front-end files that the FastAPI server delivers under `/static/...`.

## Required files

| File                   | Source                                                              | Purpose           |
|------------------------|---------------------------------------------------------------------|-------------------|
| `chart.umd.min.js`     | [Chart.js 4.4.1](https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/) | Live plot library |

## Why not in the git repository?

`chart.umd.min.js` is listed in `.gitignore` because it is a 200 kB third-party library. `setup.sh` downloads it once.

If you need a repository that can be deployed completely offline, remove the file from `.gitignore` and commit it.

## Manual download

```bash
wget -O chart.umd.min.js \
    https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js
```
