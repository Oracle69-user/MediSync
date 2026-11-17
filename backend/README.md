# MediSync backend

## Architecture

The Django project keeps the existing clinical database in `hospital` and exposes domain APIs through separate `accounts`, `clinical`, and `pharmacy` apps. DRF provides request parsing, JWT authentication, role permissions, and OpenAPI schema generation. Clinical text fields use Fernet encryption at rest; patient access is restricted to assigned doctors or doctors with current patient consent. Audit events record medical history reads, patient updates, consent changes, consultation creation, and pharmacy prescription access/dispensing.

The local database remains SQLite, matching the repository’s existing configuration. `DB_ENGINE` and the other `DB_*` variables allow selecting a different Django database backend without changing models.

## Setup

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set a unique `DJANGO_SECRET_KEY` and generate `MEDISYNC_FIELD_ENCRYPTION_KEY` with:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Load the variables into the shell, then initialize the database:

```sh
set -a
source .env
set +a
python manage.py migrate
python manage.py createsuperuser
```

After migrations, run `python manage.py seed_demo_accounts` to create the hackathon accounts: doctor `saroj.thapa` / `test123`, hospital `suju` / `test123`, and receptionist `receptionist.alex` / `test123`. Passwords are saved through Django's password hasher. The command is idempotent and only associates the repository's known sample patients with Suju Hospital; it does not claim unrelated patient records.

To populate the existing sample patient, appointment, inventory, and clinical history records first, set a unique `MEDISYNC_SEED_PASSWORD` (at least 12 characters) and run `python manage.py seed_data`, then run `python manage.py seed_demo_accounts`. The demo accounts are for local hackathon presentations only; do not use their fixed passwords in a deployed environment.

Run the backend with `python manage.py runserver 127.0.0.1:8000`. The React app uses `http://127.0.0.1:8000/api` by default; set `REACT_APP_API_URL` in `frontend/.env.local` to override it.

## API and roles

- `POST /api/auth/login/` accepts username/password and returns an access token, refresh token, and user profile.
- `POST /api/auth/register/` creates a patient account and patient record. Staff accounts must be created by an administrator.
- `POST /api/auth/refresh/` rotates JWTs. `POST /api/auth/logout/` blacklists the current refresh token.
- Clinical workflows live under `/api/patients/`, `/api/appointments/`, and `/api/doctor/`.
- Receptionists manage their hospital's patients and appointments. Appointments move from `Scheduled` or `Confirmed` to `In Progress` when the assigned doctor starts the visit, then to `Completed` when the doctor saves the consultation. The completion timestamp and consultation are stored together.
- Inventory and fulfillment live under `/api/medicines/` and `/api/pharmacy/`.
- OpenAPI schema: `/api/schema/`; interactive docs: `/api/docs/`; ReDoc: `/api/redoc/`.

Use the JWT in `Authorization: Bearer <access-token>`. The API does not trust user ID or role headers. Doctors can read records for assigned patients or patients who have granted unexpired consent. Patients can read their own history and grant/revoke doctor consent.

## Security configuration

Production must set `DJANGO_DEBUG=false`, a unique `DJANGO_SECRET_KEY`, and a stable generated `MEDISYNC_FIELD_ENCRYPTION_KEY`. Losing or rotating the encryption key without re-encrypting the database makes encrypted clinical fields unreadable. Set exact `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `SECURE_SSL_REDIRECT=true`, and a suitable `SECURE_HSTS_SECONDS` behind HTTPS. JWT access tokens last 30 minutes; refresh tokens last one day and rotate on use.

## Verification

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test hospital
```
# Patient record RAG

Doctor-only endpoints are available at `POST /api/records/ingest/` and `POST /api/query/patient-rag/`. Both require JWT authentication and verify the doctor has an active assignment, qualifying appointment, or unrevoked consent for the requested patient. Audit events are written for ingestion and query. Clinical chunk text and dense vectors use the existing `EncryptedTextField`; the patient foreign key and denormalized patient identifier are both applied as retrieval filters.

Ingestion accepts text/Markdown/CSV, EMR JSON, or PDF (requires `pypdf`, included in requirements). Multipart fields are `patient_id`, `record_date` (`YYYY-MM-DD`), `document_type`, optional `source_ref`, and `file`; JSON requests may provide `text` instead of `file`. Existing consultations are indexed lazily on first authorized query. Clinical sections are preserved when splitting chunks. Files are limited to 12 MB and extracted text to 200,000 characters.

Embeddings and generation use configurable local Ollama by default. Set `MEDISYNC_RAG_EMBEDDING_PROVIDER=ollama`, `MEDISYNC_RAG_EMBEDDING_MODEL`, `MEDISYNC_RAG_LLM_PROVIDER=ollama`, `MEDISYNC_RAG_LLM_MODEL`, and `MEDISYNC_OLLAMA_URL`. For OpenAI-compatible services use provider `openai`, `OPENAI_API_KEY`, optional `MEDISYNC_OPENAI_BASE_URL`, and the corresponding model variables. Do not send PHI to a third-party endpoint without the organization’s approval and applicable data-processing safeguards. No external AI call is made unless an authenticated doctor invokes these endpoints.

Retrieval combines patient-filtered cosine similarity and BM25-style exact-term scoring, followed by lexical relevance ordering. Generation receives only the selected sources, must cite source IDs, and is rejected to a safe review message if citations or dosage quantities fail validation. This is a clinician-support summary, not an autonomous diagnosis or treatment recommendation.
