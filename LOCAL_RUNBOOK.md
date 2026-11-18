# Local runbook: MediSync, HMS and the home-server Ollama model

This runbook is for the current local Mac checkout at `/Users/bnee/team-unfiltered`. It documents the actual workspace ports, server model names, and demo accounts found in the checked-in seed code and current local databases.

## 1. Services and addresses

| Service | Address | Notes |
|---|---|---|
| MediSync frontend | http://localhost:3002 | Main login and MediSync clinical/pharmacy workspace. |
| Hospital Management frontend | http://localhost:3003 | Opens from the Hospital Management workspace choice on MediSync login. |
| MediSync API | http://127.0.0.1:8000/api/ | Django development server. |
| HMS API | http://127.0.0.1:8001/api/ | Separate Django development server and database. |
| Ollama tunnel on Mac | http://127.0.0.1:11434 | Forwards requests to Ollama on the host reached by `ssh home`. |

## 2. Ollama model on the home server

The configured chat model is **`qwen3.5:9b`** and the embedding model is **`nomic-embed-text:latest`**. I checked the remote model list with `ssh home ollama list`; both models are currently installed on that server.

First check SSH and the model list from Terminal on the Mac:

```sh
ssh home ollama list
```

If either model is missing, pull it on the home server:

```sh
ssh home ollama pull qwen3.5:9b
ssh home ollama pull nomic-embed-text:latest
```

Ollama must be serving on the home server's loopback address at port 11434. If the Ollama service is not already running, open a server shell and run `ollama serve` there, leaving that process running. If the server manages Ollama as a background service, start it using that service manager instead; do not start a second Ollama process if port 11434 is already in use.

The Mac needs an SSH local port forward from its port 11434 to the home server's port 11434. The project launcher starts this automatically when `http://127.0.0.1:11434/api/tags` is not already reachable. To establish the tunnel manually in a separate Mac Terminal window:

```sh
ssh -N -L 127.0.0.1:11434:127.0.0.1:11434 home
```

Leave that terminal open while using AI features. In another terminal, check the tunnel:

```sh
curl http://127.0.0.1:11434/api/tags
```

The response should include both model names. If `ssh home` fails, check that the Mac's SSH config has a working `home` host alias and that the home server is reachable; the application cannot connect to a tunnel that SSH cannot establish.

## 3. Install dependencies on the Mac

Run these from the repository root:

```sh
python3 -m pip install -r backend/requirements.txt -r hospitalmanagement/backend/requirements.txt
cd frontend
npm ci
cd ../hospitalmanagement/frontend
npm ci
cd ../..
```

This project uses two backends and two frontends. Install requirements for both Django projects and run `npm ci` in each frontend directory.

## 4. Start both applications

From the repository root:

```sh
./run-local.sh
```

The launcher:

1. Uses the existing Ollama connection or opens `ssh home` as a tunnel.
2. Applies migrations to the MediSync and HMS SQLite databases.
3. Seeds fictional HMS demo data if the HMS database has no users.
4. Starts both Django APIs and React development servers.

Open [http://localhost:3002](http://localhost:3002) for the MediSync login. Choose **Hospital Management** on the login page to authenticate with an HMS account and open the app at port 3003. Press **Ctrl+C** in the launcher terminal to stop services that the launcher started. If it reused an already-running service, the launcher does not own or stop that service.

The launcher does **not** create MediSync staff demo accounts on a fresh MediSync database. After the launcher has applied migrations, run this once in another terminal from the repository root:

```sh
python3 backend/manage.py seed_demo_accounts
```

This is safe to rerun for the local demo accounts, but resets their passwords to the fixed demo password shown below. Do not use these accounts outside local development or presentations.

## 5. Optional fresh-database setup and encryption key note

The current checkout already has local SQLite databases and encrypted clinical data. **Do not create a new `backend/.env` with a newly generated encryption key for those existing databases.** Changing the key used for existing encrypted fields/report files makes that data unreadable. Keep using the existing key configuration for the current database; if you previously configured an encryption key, preserve that exact key.

For a genuinely fresh MediSync database, first copy `backend/.env.example` to `backend/.env`, replace the development `DJANGO_SECRET_KEY` and `MEDISYNC_FIELD_ENCRYPTION_KEY` values with unique persistent secrets, and keep those secrets backed up securely. The example file now selects the two models installed on the home server. Then run migrations and the staff seed command:

```sh
cd backend
python3 manage.py migrate
python3 manage.py seed_demo_accounts
cd ..
```

HMS uses a separate database. The root launcher migrates it and seeds its development accounts automatically when no HMS users exist. To run the HMS initialization manually instead:

```sh
cd hospitalmanagement/backend
python3 manage.py migrate
python3 manage.py seed_demo
cd ../..
```

Avoid running `python3 backend/manage.py seed_sugam_demo --apply` on a database with demo records unless you have reviewed its dry-run output and intentionally want it to remove its selected synthetic fixtures and create a new Sugam fixture. The current local patient is already `PT-2082` and has synthetic history. The command's current source creates a different ID, `PT-SUGAM-001`; it is not needed to start the application.

## 6. Demo sign-in accounts

These are the accounts present in the local database during preparation of this runbook. MediSync and HMS accounts are separate even when usernames overlap.

### MediSync (`http://localhost:3002`)

| Username / ID | Role | Password |
|---|---|---|
| `saroj.thapa` | Doctor | `test123` |
| `receptionist.alex` | Receptionist | `test123` |
| `pharma.sam` | Pharmacist | `test123` |
| `suju` | Hospital organization workspace | `test123` |

The synthetic patient **Sugam** has ID **`PT-2082`** and does not have a MediSync patient login. Reception-created patient records also do not automatically get a login. Patients can create their own MediSync accounts through the patient registration option.

### Hospital Management (`http://localhost:3003`)

| Username / ID | Role | Password |
|---|---|---|
| `admin` | Administrator | `HospitalDemo!2026` |
| `reception` | Receptionist | `HospitalDemo!2026` |
| `doctor` | Doctor | `HospitalDemo!2026` |
| `nurse` | Nurse | `HospitalDemo!2026` |
| `pharmacist` | Pharmacist | `HospitalDemo!2026` |
| `labtech` | Laboratory technician | `HospitalDemo!2026` |
| `billing` | Billing | `HospitalDemo!2026` |
| `patient` | Patient (Samira Demo) | `HospitalDemo!2026` |

`suju` is the MediSync organization role; `admin` is the separate HMS administrator. The HMS patient login is linked to patient ID `PT-DEMO-1001`.

## 7. Optional manual start without the root launcher

Use separate Terminal windows and start the model tunnel first (unless the root launcher is managing it). Then start each backend and frontend in its own window.

**MediSync backend:**

```sh
cd /Users/bnee/team-unfiltered/backend
python3 manage.py migrate
python3 manage.py seed_demo_accounts
MEDISYNC_OLLAMA_URL=http://127.0.0.1:11434 MEDISYNC_RAG_LLM_MODEL=qwen3.5:9b MEDISYNC_RAG_EMBEDDING_MODEL=nomic-embed-text:latest python3 manage.py runserver 127.0.0.1:8000
```

If you use `backend/.env`, load it into the shell before running Django, and preserve its encryption key for existing data.

**HMS backend:**

```sh
cd /Users/bnee/team-unfiltered/hospitalmanagement/backend
python3 manage.py migrate
python3 manage.py seed_demo
python3 manage.py runserver 127.0.0.1:8001
```

**MediSync frontend:**

```sh
cd /Users/bnee/team-unfiltered/frontend
PORT=3002 BROWSER=none REACT_APP_API_URL=/api REACT_APP_HOSPITAL_API_URL=http://127.0.0.1:8001/api REACT_APP_HOSPITAL_APP_URL=http://localhost:3003 npm start
```

**HMS frontend:**

```sh
cd /Users/bnee/team-unfiltered/hospitalmanagement/frontend
PORT=3003 BROWSER=none REACT_APP_API_URL=http://127.0.0.1:8001/api npm start
```

## 8. Quick checks and common failures

In another terminal, these should return HTTP 200 (HMS dashboard returns 401 without a token, which means the API is reachable and enforcing login):

```sh
curl -I http://localhost:3002/
curl -I http://localhost:3003/
curl -I http://127.0.0.1:8000/api/schema/
curl -I http://127.0.0.1:8001/api/dashboard/
curl http://127.0.0.1:11434/api/tags
```

- **“Failed to fetch” on login or API actions:** confirm both API servers are listening on ports 8000 and 8001, and that the selected frontend is 3002 or 3003. The MediSync frontend uses the development proxy `/api` to port 8000; HMS calls port 8001 directly.
- **AI summary says model unavailable:** check `ssh home ollama list`, check the local `curl` tags request, and verify `MEDISYNC_RAG_LLM_MODEL=qwen3.5:9b` and `MEDISYNC_RAG_EMBEDDING_MODEL=nomic-embed-text:latest` in any loaded `backend/.env`.
- **Port already in use:** identify the process using the port before stopping it. This project launcher uses 3002, 3003, 8000, 8001 and 11434.
- **Unreadable clinical text after changing `.env`:** restore the original `DJANGO_SECRET_KEY`/`MEDISYNC_FIELD_ENCRYPTION_KEY` used when that database was written. Do not rotate encryption keys without a planned data re-encryption process.

These are development servers and fixed demo credentials. They are not configured for public internet exposure or production use.
