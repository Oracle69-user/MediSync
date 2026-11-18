# MediSync Hackathon Project

The project has two applications: the MediSync clinical/pharmacy system and a full Hospital Management System in `hospitalmanagement/`. The main sign-in page offers both workspaces. Choose **Hospital Management** there to authenticate against its separate user database and open the HMS app. The apps keep separate databases and demo accounts.

## Run locally

Install both backends and frontends once:

```sh
python3 -m pip install -r backend/requirements.txt -r hospitalmanagement/backend/requirements.txt
cd frontend && npm ci && cd ../hospitalmanagement/frontend && npm ci && cd ../..
```

Then start the app with:

```sh
./run-local.sh
```

The script applies both database migrations, seeds fictional HMS accounts on first launch, starts both Django APIs (ports 8000 and 8001), the main React app on port 3002, and the HMS React app on port 3003. It opens `ssh home` as an Ollama tunnel when the local Ollama endpoint is not already reachable. It reuses services already responding on those ports. Press Ctrl+C to stop services started by the script.

For a fresh MediSync database, copy `backend/.env.example` to `backend/.env`, set a unique `DJANGO_SECRET_KEY` and generated `MEDISYNC_FIELD_ENCRYPTION_KEY`, then run `python3 backend/manage.py seed_demo_accounts` after the first launch. The launcher seeds the separate HMS demo users on first launch. Demo accounts are for local presentations only.

## Demo sign-ins

MediSync staff accounts use `test123`: `saroj.thapa` (doctor), `receptionist.alex` (reception), `pharma.sam` (pharmacy), and `suju` (the original hospital overview role). The synthetic patient Sugam is `PT-2082` and does not have a patient login account.

Hospital Management accounts use `HospitalDemo!2026`: `admin`, `reception`, `doctor`, `nurse`, `pharmacist`, `labtech`, `billing`, and `patient`.

## AI summaries

Clinical history summaries use the Ollama model configured by `MEDISYNC_RAG_LLM_MODEL` (default `qwen3.5:9b`) through `MEDISYNC_OLLAMA_URL` (default `http://127.0.0.1:11434`). The summary prompt asks for a one-paragraph data description of at most 60 words; the response validator does not enforce this length. Summaries are clinician support and must be reviewed by a clinician.
