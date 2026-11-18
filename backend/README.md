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

After migrations, run `python manage.py seed_demo_accounts` to create or refresh the local hackathon logins. The doctor `saroj.thapa`, hospital `suju`, receptionist `receptionist.alex`, and pharmacist `pharma.sam` all use `test123`. Passwords are saved through Django's password hasher. The command is idempotent and does not create patient records.

To seed the pharmacy catalog and demo staff, set a unique `MEDISYNC_SEED_PASSWORD` (at least 12 characters) and run `python manage.py seed_data`, then run `python manage.py seed_demo_accounts`. To add the built-in synthetic clinical history to an existing Sugam patient without changing his assignment, run `python manage.py seed_sugam_history` (defaults to `PT-2082`). To preview removal of verified synthetic fixture patients and create a separate Sugam patient, run `python manage.py seed_sugam_demo`; the command is dry-run by default. After reviewing the counts, use `python manage.py seed_sugam_demo --apply` to apply that synthetic cleanup. The previous six-patient synthetic fixture set is available only with the explicit `--legacy-demo-patients` option on `seed_data`. The demo accounts are for local hackathon presentations only; do not use their fixed passwords in a deployed environment.

Run the backend with `python manage.py runserver 127.0.0.1:8000`. During local development, the React dev server proxies same-origin `/api` requests to this backend; set `REACT_APP_API_URL` in `frontend/.env.local` to use a different API URL.

## API and roles

- `POST /api/auth/login/` accepts username/password and returns an access token, refresh token, and user profile.
- `POST /api/auth/register/` creates a patient account and patient record. Staff accounts must be created by an administrator.
- `POST /api/auth/refresh/` rotates JWTs. `POST /api/auth/logout/` blacklists the current refresh token.
- Clinical workflows live under `/api/patients/`, `/api/appointments/`, and `/api/doctor/`.
- Receptionists manage their hospital's patients and appointments. Assigning a doctor sends a `Requested` appointment to that doctor's Incoming Appointments queue. The doctor accepts it to activate the patient assignment and move it to `Confirmed`; the patient then appears in the doctor's Patients list. Starting the confirmed visit moves it to `In Progress`, and saving the consultation moves it to `Completed`.
- Doctors start a persisted patient care session before the patient workspace returns clinical details. Session-scoped prescription changes are written to shared `Prescription` and `PrescriptionItem` records, so other doctors with patient authorization see them in their next session. Ending a session revokes record and prescription-write access for that session.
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

The doctor history assistant follows this pipeline:

```mermaid
flowchart LR
    A[PDF, text, JSON, or legacy consultation] --> B[Extract and split by clinical section]
    B --> C[Ollama nomic-embed-text]
    C --> D[Encrypted patient-scoped chunks and vectors]
    E[Doctor requests history summary] --> F[Authorization and patient filter]
    D --> G[Cosine similarity plus BM25 retrieval]
    F --> G
    G --> H[Top relevant excerpts with source IDs]
    H --> I[Ollama Qwen3.5 9B structured summary]
    I --> J[Citation validation and deterministic clinical fields]
    J --> K[Doctor review with source links]
```

Doctor-only endpoints are available at `POST /api/records/ingest/`, `POST /api/query/patient-rag/`, and `POST /api/records/summary/`. They require JWT authentication and verify the doctor has an active assignment, qualifying appointment, or unrevoked consent for the requested patient. Audit events are written for ingestion, query, and summary. Clinical chunk text and dense vectors use the existing `EncryptedTextField`; the patient foreign key and denormalized patient identifier are both applied as retrieval filters.

Ingestion accepts text/Markdown/CSV, EMR JSON, or PDF (requires `pypdf`, included in requirements). Multipart fields are `patient_id`, `record_date` (`YYYY-MM-DD`), `document_type`, optional `source_ref`, and `file`; JSON requests may provide `text` instead of `file`. Existing consultations are indexed lazily on first authorized query. Clinical sections are preserved when splitting chunks. Files are limited to 12 MB and extracted text to 200,000 characters.

Embeddings and generation use local Ollama by default (`nomic-embed-text:latest` and `qwen3.5:9b`, configurable through `MEDISYNC_RAG_EMBEDDING_MODEL` and `MEDISYNC_RAG_LLM_MODEL`). Set `MEDISYNC_OLLAMA_URL` if Ollama is not at `http://127.0.0.1:11434`; `MEDISYNC_RAG_LLM_TIMEOUT` defaults to 180 seconds to allow local inference on slower hardware. For OpenAI-compatible services use provider `openai`, `OPENAI_API_KEY`, optional `MEDISYNC_OPENAI_BASE_URL`, and the corresponding model variables. Do not send PHI to a third-party endpoint without the organization’s approval and applicable data-processing safeguards. No external AI call is made unless an authenticated doctor invokes these endpoints.

Uploaded report originals are Fernet-encrypted under `backend/private_medical_records` by default (override with `MEDISYNC_PRIVATE_DOCUMENTS_DIR`), with mode-restricted files and doctor-authorized downloads. Back up this directory together with the database and encryption key. The current PDF parser extracts embedded text; scanned-image OCR is not configured and must be added before scanned PDFs can be ingested.

Retrieval combines patient-filtered cosine similarity and BM25-style exact-term scoring, followed by lexical relevance ordering. Generation receives only the selected sources, must cite source IDs, and is rejected to a safe review message if citations or dosage quantities fail validation. This is a clinician-support summary, not an autonomous diagnosis or treatment recommendation.

`POST /api/records/summary/` accepts `{"patient_id":"..."}` and returns a `summary` plus cited `sources`. It lazily indexes legacy consultation paragraphs, retrieves the most relevant recent chunks for a general patient-history summary, and uses the configured local Ollama model by default. Example:

```sh
curl -X POST http://127.0.0.1:8000/api/records/summary/ \
  -H "Authorization: Bearer <access-token>" -H "Content-Type: application/json" \
  -d '{"patient_id":"<patient-id>"}'
```

GovReport can be used to fine-tune or evaluate general long-document summarization, but it contains government reports rather than clinical records. The Hugging Face dataset card currently lists its license as TBD, so check the source terms before using it for training or distributing resulting weights. This application endpoint uses the configured Ollama model and patient database records; it does not require GovReport to run.

## PubMed summarizer fine-tuning

The optional GPU training script is `backend/training/finetune_pubmed.py`. It fine-tunes Qwen3.5-4B with LoRA on streamed `article` → `abstract` examples from the `document` configuration, evaluates on the validation split, and exports both the adapter and a Q4_K_M GGUF. The default is a 3,000-example, 1,000-step starter run with a 2,048-token context. Increase `--train-samples`, `--max-steps`, or `--max-seq-length` for larger experiments.

Qwen3.5-4B is chosen for the 12 GiB RTX 3060: current Unsloth guidance estimates around 10 GiB for BF16 LoRA on 4B, versus around 22 GiB for 9B. This trains a scientific-paper summarizer, not a medical-record model; keep the database RAG retrieval, source citations, and clinician review in place. Training dependencies live in an isolated `backend/training/.venv` and are not part of the Django runtime. Check the dataset’s source rights before distributing weights trained on it.
