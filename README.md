# MediSync Hackathon Project

The Doctor, Reception, Pharmacy, Patient, and Hospital Management workspaces run in one React app and use the same login page. The signed-in account's role opens its matching workspace. The hospital operations UI is `HospitalPortal` in `frontend/src/components/HospitalPortal.js`; the `hospital/` and `MediSyncAI/` folders at the repository root contain generated build artifacts, not a second source app.

## Run locally

Install the backend requirements and frontend dependencies once:

```sh
python3 -m pip install -r backend/requirements.txt
cd frontend && npm ci && cd ..
```

Then start the app with:

```sh
./run-local.sh
```

The script applies database migrations, starts Django on port 8000 and React on port 3000, and opens `ssh home` as an Ollama tunnel when the local Ollama endpoint is not already reachable. It reuses services already responding on those ports. Press Ctrl+C to stop services started by the script.

For a fresh database, copy `backend/.env.example` to `backend/.env`, set a unique `DJANGO_SECRET_KEY` and generated `MEDISYNC_FIELD_ENCRYPTION_KEY`, then run `python3 backend/manage.py seed_demo_accounts` after the first launch. Existing local demo accounts are listed in the backend README. They are for local presentations only.

## AI summaries

Clinical history summaries use the Ollama model configured by `MEDISYNC_RAG_LLM_MODEL` (default `qwen3.5:9b`) through `MEDISYNC_OLLAMA_URL` (default `http://127.0.0.1:11434`). The summary prompt limits the data description to one paragraph of at most 60 words. Summaries are clinician support and must be reviewed by a clinician.
