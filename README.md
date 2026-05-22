# fleet-dashboard

Static dashboard for Norwegian fishing fleet monitoring. Deployed via GitHub Pages, refreshed daily from GCS.

## Live

https://sondreskarsten.github.io/fleet-dashboard/

## Data sources

Fleet panel at `gs://sondre_brreg_data/ais/gold/fleet_panel.parquet` (34K rows × 36 cols), joining:
- **Fangstdata** (sluttseddel 2020-2025) — catch, species, gear, landing days
- **Fartøyregisteret** — vessel registry, orgnr, callsign
- **Finstat** — revenue, costs, net income (R-type, 2020-2024)
- **BarentsWatch** — live vessel positions (15-min refresh)
- **Løsøreregisteret** — bank lien segmentation (DNB / other / none)
- **AIS parsed positions** — days at sea (91-day backfill, Apr-Jun 2025)

## Refresh

GitHub Action runs daily at 08:30 UTC. Reads `fleet_panel.parquet` from GCS, computes summary stats, writes `data.json`, commits, and triggers Pages redeploy.

Requires `GCP_SA_KEY` repo secret (service account JSON for `sondreskarsten-d7d14`).

## Local dev

```
python3 -m http.server 8000
# open http://localhost:8000
```
