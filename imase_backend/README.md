# IMASE Backend

FastAPI backend for the Intelligent Motorsports Analytics and Strategy Engine (React frontend in `imase_fe`).

## Setup
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Data
- **Real data** (needs internet): `python scripts/ingest.py --seasons 2023 2024` (Jolpica + FastF1, cached on disk, resumable).
- **Offline demo**: `python scripts/seed_demo.py --seasons 2023 2024 2025 2026 --train` creates SYNTHETIC races, labelled `dataSource: "synthetic"` everywhere. Real data always takes precedence once ingested.
- Recompute derived stats: `python scripts/recompute_stats.py`.

## Train models
`python scripts/train_models.py --kind all --epochs 80` (add `--allow-synthetic` for demo data; those models are labelled "Demo model").
Tyre LSTM/GRU: chronological split by race, MAE/RMSE/R^2 vs Ridge and persistence baselines. Safety Car LR/RF/GB: class-imbalance handling, probability of a SC within the next N laps (not the exact lap). Metrics are always computed, never hardcoded.

## Run
```
uvicorn app.main:create_app --factory --port 8000
```
Docs: http://localhost:8000/docs. Frontend: set `VITE_API_BASE_URL` (see `imase_fe/.env.example`), `npm install && npm run dev`. If the backend is unreachable the frontend falls back to its local demo data and says so in a banner.

## API (`/api/v1`)
GET `seasons`, `sessions`, `races`, `drivers`, `races/{id}/live-state`, `races/{id}/laps`, `telemetry/compare`, `predictions/tyre-degradation`, `predictions/safety-car`, `simulation/{id}/replay`, `models/performance`, `status`, `admin/jobs`;
POST `strategy/evaluate`, `simulation/{id}/counterfactual`, `admin/ingest`, `admin/seed-demo`, `admin/train`; WebSocket `/ws/live/{race_id}` (historical replay stream); `/health`.

## Honest limitations
- Real ingestion was **not tested against live Jolpica/FastF1** (the build sandbox blocked those hosts); only parsers/transforms are unit-tested with fixtures. Expect to fix small issues on first real run.
- "Live" means replay of historical data, not real-time F1 timing.
- Strategy outputs are model estimates under listed assumptions (fuel effect is an assumption), not guarantees.
- Safety Car prediction on synthetic data is near chance by design (random onsets).

## Tests
`pytest -q`
