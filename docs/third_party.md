# Third-party components

Third-party components keep their original licenses. They are not part of the MLC4P design files.

## Software

| Component | Version | License | Use | How it gets onto the device |
|---|---|---|---|---|
| [Chart.js](https://www.chartjs.org) | 4.4.1 (pinned, tested) | MIT | Live plots in the web UI | Downloaded by `software/host/setup.sh` to `software/host/static/chart.umd.min.js` (not tracked in git) |
| [FastAPI](https://fastapi.tiangolo.com) | see `software/host/requirements.txt` | MIT | Web server / API | `pip install -r requirements.txt` |
| [Uvicorn](https://www.uvicorn.org) | see `software/host/requirements.txt` | BSD-3-Clause | ASGI server | `pip install -r requirements.txt` |
| [Pydantic](https://docs.pydantic.dev) | see `software/host/requirements.txt` | MIT | Data validation | `pip install -r requirements.txt` |
