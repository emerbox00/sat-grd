# SAT-GRD

[Versión en español](README.md) · Formerly named TERRASCOPE.

SAT-GRD is an open-source tool that lets communities on Colombia's Caribbean coast monitor their own territory and the public infrastructure that affects them: coastal erosion, wetlands (ciénagas), and roads and canals left without maintenance. The community records photos and measurements and keeps them in a history that cannot be silently rewritten. It can then present them to an authority as a case file, which that authority can check on its own without having to trust whoever produced it.

## Public demo

https://sat-grd.onrender.com. The verifier needs no account: https://sat-grd.onrender.com/verificador.html ("Try an example case file"). To explore OBSERVE without an account, read only: https://sat-grd.onrender.com/revisar?lang=en. Field photos appear there once someone has reviewed them and published the area's case file. To create areas or take photos, each person creates a free account with their email at https://sat-grd.onrender.com/registro. Demo accounts with a known password are disabled on the public server; they are enabled locally with `DEMO_ACCOUNTS=1`. Field capture: https://sat-grd.onrender.com/captura.

The series for Palomino, Puerto Colombia, and the Ciénaga de los Manatíes were measured on real Sentinel-2 images. The verifier's example case file combines real satellite images with three simulated field photos, marked as simulated.

It runs on Render's free plan: it sleeps after 15 minutes without visits, and takes about a minute to wake up. Data are stored in a separate PostgreSQL database and are kept.

Fingerprint of the key this demo signs dossiers with: `F6A9 5961 A5B3 2A2E 50AA F6C0 2710 603F`. Compare it with the one the verifier shows.


User guide, in Spanish and English with screenshots: https://sat-grd.onrender.com/guia

## What it does today

- **Offline field capture from a phone.** Photo, GPS position, date and time, and a short note, linked to a monitored area. The phone computes the SHA-256 of the photo at the moment of capture. Everything is stored on the phone and synced when a connection is available. It is an installable web app (PWA), with no app store involved.
- **Verifiable history.** Each area has a hash-chained log: every record includes the hash of the previous one. Corrections create a new version and the original is kept. On PostgreSQL, the database rejects updates and deletes on that log.
- **Case file per area.** A ZIP containing a signed `expediente.json` (Ed25519), the photos, and a readable PDF. For every observation it lists the hash, origin, capture time, reception time, and version history. The format is documented in [docs/FORMATO_EXPEDIENTE.md](docs/FORMATO_EXPEDIENTE.md) (in Spanish).
- **Public verifier.** A page with no login where anyone loads the case file and the photos. It checks hashes, the chain, and the signature inside the browser without sending anything to a server, and explains in plain language what was and was not verified.
- **From satellite to field.** An alert can request a field inspection: someone from the community sees it in the capture app, goes to the site, and their photos confirm or dismiss the alert. All of it stays in the chain.
- **Is this normal for the season?** Each month is compared with the same months of other years at the same site. Anomalies can trigger alerts.
- **Automatic monthly analysis with an email notice**, which each observer turns on or off per area.
- **Two-date slider and timelapse** (GIF or video) built from the images already recorded; the timelapse also goes into the case file with its fingerprint.
- **Monitoring platform (Phase 1).** Map, areas, indicators with uncertainty, date comparison, rule-based alerts, action plans, and reports.

## What the system does not prove

A photo whose hash matches proves that the file was not altered after that hash was computed. It does not prove that the phone's GPS location or clock were right, or that the photo shows what the note says. Each area's chain is sealed on Bitcoin once a day with OpenTimestamps: records before the last confirmed seal cannot be rebuilt without it showing. Later records are only protected by the signature and the case file timestamp, and whoever controls the server could drop the seals from a new case file (not from copies already in circulation). A seasonal anomaly says a value is unusual for the time of year, not why it changed. The verifier and the case file state all of this explicitly.

## What is real and what is simulated

With `DEMO_SEED=true`, the installation creates three test users and six areas in real places.

- **With real Sentinel-2 measurements:** Ciénaga de los Manatíes, the Palomino coast, the Puerto Colombia coast, and a banana block in Zona Bananera.
- **With simulated observations:** Pumarejo Bridge and Arroyo de la 84. The interface, CSV exports, PDFs, and case files mark them as simulated. On the public server they are archived.

The verifier's example case file is marked as simulated and signed with a demo key: its Sentinel-2 images are real and its three field photos are simulated.

The system downloads and processes open Sentinel-2 and Sentinel-1 images when someone requests an analysis of an area's past. Shoreline measurements are not corrected for tide or waves: differences under about 10 to 15 m may be due to that.

## Install with Docker

```bash
cp .env.example .env    # fill in SECRET_KEY, POSTGRES_PASSWORD, DEMO_PASSWORD and SIGNING_KEY_B64
docker compose up --build
```

Once it is running:

- App: http://localhost:8080
- Verifier: http://localhost:8080/verificador.html
- API: http://localhost:8000/docs

Field capture on a phone needs HTTPS for GPS and the camera. It works on `localhost` for testing. For a public server, follow [deploy/DESPLIEGUE.md](deploy/DESPLIEGUE.md), which sets up an automatic certificate.

## Install without Docker

Requirements: Python 3.12+ and Node 20+. PostgreSQL with PostGIS is optional; without it, SQLite is used.

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
alembic upgrade head
python -m app.seed --demo
uvicorn app.main:app --port 8000

cd ../frontend && npm ci && npm run dev    # http://localhost:5173
```

## Tests

```bash
cd backend && pytest -q                                   # 76 tests (one is skipped on SQLite)
TEST_DATABASE_URL=postgresql+psycopg://... pytest -q       # the same tests against PostGIS
cd frontend && npm test && npm run build                  # unit tests, cross-language Python/JS check, types
python e2e/flujo_completo.py                              # full monitoring flow in Chrome
python e2e/captura_y_verificador.py                       # offline capture on an emulated phone, then the verifier
```

## License

The code is released under the [GNU Affero General Public License 3.0](LICENSE). Anyone may use, study, and modify it, and anyone who offers a modified version as an online service must publish their changes. The documentation and the case-file format are released under [CC BY 4.0](docs/LICENSE-CC-BY-4.0.txt), so that others can write compatible verifiers.

## Status

Details of what is implemented, verified, and pending are in [docs/ESTADO_FASE1B.md](docs/ESTADO_FASE1B.md) (in Spanish).
