# Alita Live Cyber & Outage Intelligence Monitor

A public, source-attributed OSINT dashboard for monitoring major service outages and cybersecurity incident reporting. It distinguishes global, regional and Pakistan-specific signals while keeping attribution and analytical caveats visible.

## Public architecture

- `index.html` is the interactive GitHub Pages dashboard.
- `intel.json` is the published intelligence snapshot.
- `server.py` collects and normalizes official status and news RSS sources.
- `build_static.py` generates a Pages-compatible feed.
- `.github/workflows/pages.yml` runs tests, refreshes intelligence and redeploys Pages every 15 minutes.

GitHub Pages does not run Python. GitHub Actions performs the collection on a schedule and deploys the resulting static JSON alongside the dashboard.

## Local development

```bash
python3 -m unittest -v test_server.py
python3 -u server.py --host 127.0.0.1 --port 8765 --refresh 300
```

Open `http://127.0.0.1:8765/`.

## Generate the static feed

```bash
python3 build_static.py --output intel.json
python3 -m http.server 8080
```

Open `http://127.0.0.1:8080/`.

## Analytical limitations

- News reports are detection signals, not authoritative root-cause attribution.
- An outage is not automatically a cyberattack.
- Absence of a Pakistan-specific signal is not proof that no localized ISP or service problem exists.
- Published data may be up to one workflow interval old, plus normal GitHub Actions scheduling delay.

## Security

Untrusted source text is escaped in the browser, and links are restricted to HTTP/HTTPS schemes. No credentials or private telemetry are included in the published artifact.
