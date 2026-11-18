# MediSync Hackathon Project

This repository contains two local healthcare workflow applications:

- **MediSync**: patient intake, doctor appointments and consultations, patient history and consent, clinician-reviewed AI summaries, and pharmacy inventory/POS.
- **Hospital Management System (HMS)**: hospital administration, appointments, consultations, laboratory, pharmacy, admissions/nursing, billing and audit workflows.

The applications have separate APIs, databases, and user accounts. The MediSync login page provides a workspace selector and transfers an HMS login token to the HMS frontend; this is not a shared account system or single sign-on.

## Local addresses

| Service | Address |
|---|---|
| MediSync frontend | [http://localhost:3002](http://localhost:3002) |
| Hospital Management frontend | [http://localhost:3003](http://localhost:3003) |
| MediSync API | `http://127.0.0.1:8000/api/` |
| HMS API | `http://127.0.0.1:8001/api/` |
| Mac Ollama tunnel | `http://127.0.0.1:11434` |

## Install dependencies on macOS

Run once from the repository root:

```sh
python3 -m pip install -r backend/requirements.txt -r hospitalmanagement/backend/requirements.txt
cd frontend
npm ci
cd ../hospitalmanagement/frontend
npm ci
cd ../..
```

## Start both apps

From the repository root:

```sh
./run-local.sh
```

The launcher applies migrations to both databases, seeds HMS development data if its database has no users, and starts both APIs and frontends. It opens the SSH tunnel to the Ollama server if the Mac's local Ollama endpoint is not already reachable. Open MediSync at [http://localhost:3002](http://localhost:3002); choose **Hospital Management** on its login page to sign in to HMS at port 3003.

Press **Ctrl+C** in the launcher terminal to stop services it started. Services that were already running are reused and are not stopped by the launcher.

The launcher does not seed MediSync staff accounts. On a fresh MediSync database, run this once after the launcher has applied migrations:

```sh
python3 backend/manage.py seed_demo_accounts
```

This command is safe to rerun for the built-in local accounts, but it resets their passwords to `test123`.

## Ollama on the home server

MediSync uses Ollama on the host configured by the SSH alias `home`. The current model names are:

- Chat model: `qwen3.5:9b`
- Embedding model: `nomic-embed-text:latest`

Both models were verified installed on the home server with `ssh home ollama list`. Check them with:

```sh
ssh home ollama list
```

If a model is missing, pull it on the server:

```sh
ssh home ollama pull qwen3.5:9b
ssh home ollama pull nomic-embed-text:latest
```

Ollama must be serving on port 11434 on the home server. If it is not already running, start it on the server with `ollama serve` (or start its configured background service). Do not start a second server if port 11434 is already occupied.

The root launcher creates the SSH tunnel automatically when needed. To create it manually in a separate Mac Terminal window:

```sh
ssh -N -L 127.0.0.1:11434:127.0.0.1:11434 home
```

Keep that terminal open while using AI features. Check the tunnel from another terminal:

```sh
curl http://127.0.0.1:11434/api/tags
```

The response should list both model names. If `ssh home` fails, verify the Mac's SSH host alias and network access to the server.

The launcher defaults `MEDISYNC_OLLAMA_URL` to `http://127.0.0.1:11434`, `MEDISYNC_RAG_LLM_MODEL` to `qwen3.5:9b`, and `MEDISYNC_RAG_EMBEDDING_MODEL` to `nomic-embed-text:latest`. These can be overridden in `backend/.env`.

## Database and encryption key note

The checked-out local database already contains encrypted clinical text. **Do not create a new `backend/.env` with different `DJANGO_SECRET_KEY` or `MEDISYNC_FIELD_ENCRYPTION_KEY` values for an existing database.** Encrypted fields and private report files depend on the key used when they were written; changing or losing that key can make the data unreadable. Preserve any existing keys and back them up securely.

For a genuinely fresh MediSync database, copy `backend/.env.example` to `backend/.env`, replace the development `DJANGO_SECRET_KEY` and `MEDISYNC_FIELD_ENCRYPTION_KEY` values with unique persistent secrets before inserting data, then migrate and seed:

```sh
cd backend
python3 manage.py migrate
python3 manage.py seed_demo_accounts
cd ..
```

The root launcher initializes and seeds the separate HMS database when it is empty. To initialize HMS manually instead:

```sh
cd hospitalmanagement/backend
python3 manage.py migrate
python3 manage.py seed_demo
cd ../..
```

The existing synthetic patient Sugam is **`PT-2082`** and has no MediSync login. Avoid `python3 backend/manage.py seed_sugam_demo --apply` unless you have reviewed its dry-run output and intentionally want its cleanup behavior; that command currently creates a different synthetic ID (`PT-SUGAM-001`).

## Demo sign-ins

These development accounts were verified in the local databases. Do not use fixed demo passwords outside local development or hackathon presentations.

### MediSync — `http://localhost:3002`

| Username | Role | Password |
|---|---|---|
| `saroj.thapa` | Doctor | `test123` |
| `receptionist.alex` | Receptionist | `test123` |
| `pharma.sam` | Pharmacist | `test123` |
| `suju` | Hospital organization workspace | `test123` |

`suju` is not the HMS administrator. Reception-created patients do not automatically get login accounts. Patients can register their own MediSync accounts from the login page.

### Hospital Management — `http://localhost:3003`

| Username | Role | Password |
|---|---|---|
| `admin` | Administrator | `HospitalDemo!2026` |
| `reception` | Receptionist | `HospitalDemo!2026` |
| `doctor` | Doctor | `HospitalDemo!2026` |
| `nurse` | Nurse | `HospitalDemo!2026` |
| `pharmacist` | Pharmacist | `HospitalDemo!2026` |
| `labtech` | Laboratory technician | `HospitalDemo!2026` |
| `billing` | Billing | `HospitalDemo!2026` |
| `patient` | Patient (Samira Demo) | `HospitalDemo!2026` |

The HMS patient account is linked to patient ID `PT-DEMO-1001`. Its `patient` username and the MediSync patient registration system are separate.

## Optional manual start

Use separate Terminal windows. Start Ollama and the SSH tunnel first if the root launcher is not managing the tunnel. Then start the backends and frontends individually.

MediSync backend:

```sh
cd /Users/bnee/team-unfiltered/backend
python3 manage.py migrate
python3 manage.py seed_demo_accounts
MEDISYNC_OLLAMA_URL=http://127.0.0.1:11434 MEDISYNC_RAG_LLM_MODEL=qwen3.5:9b MEDISYNC_RAG_EMBEDDING_MODEL=nomic-embed-text:latest python3 manage.py runserver 127.0.0.1:8000
```

HMS backend:

```sh
cd /Users/bnee/team-unfiltered/hospitalmanagement/backend
python3 manage.py migrate
python3 manage.py seed_demo
python3 manage.py runserver 127.0.0.1:8001
```

MediSync frontend:

```sh
cd /Users/bnee/team-unfiltered/frontend
PORT=3002 BROWSER=none REACT_APP_API_URL=/api REACT_APP_HOSPITAL_API_URL=http://127.0.0.1:8001/api REACT_APP_HOSPITAL_APP_URL=http://localhost:3003 npm start
```

HMS frontend:

```sh
cd /Users/bnee/team-unfiltered/hospitalmanagement/frontend
PORT=3003 BROWSER=none REACT_APP_API_URL=http://127.0.0.1:8001/api npm start
```

If `backend/.env` exists, load its variables before manually starting Django. Do not change keys for a database containing encrypted data.

## Quick checks and troubleshooting

```sh
curl -I http://localhost:3002/
curl -I http://localhost:3003/
curl -I http://127.0.0.1:8000/api/schema/
curl -I http://127.0.0.1:8001/api/dashboard/
curl http://127.0.0.1:11434/api/tags
```

The frontend and MediSync schema endpoints should return HTTP 200. The unauthenticated HMS dashboard should return HTTP 401, which confirms the API is reachable and enforcing login.

- **“Failed to fetch”:** check that both APIs are running on ports 8000 and 8001. MediSync uses its React proxy to reach port 8000; HMS calls port 8001 directly.
- **AI reports a missing model:** check `ssh home ollama list`, the local `/api/tags` response, and model names in `backend/.env`.
- **Port already in use:** identify the process before stopping it. The launcher uses ports 3002, 3003, 8000, 8001 and 11434.
- **Encrypted data becomes unreadable:** restore the original Django and MediSync encryption keys used when that data was stored.

## AI summary behavior

Clinical history summaries use the configured Ollama model by default. The prompt requests a data description in one paragraph of no more than 60 words, but the response validator does not enforce the paragraph length/count. The summaries support clinician review and do not diagnose or prescribe.

The local launcher uses Django and React development servers. The project is not configured for public internet exposure or production deployment.
