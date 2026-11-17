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

After migrations, run `python manage.py seed_demo_accounts` to create local accounts: doctor `saroj.thapa` / `test123`, receptionist `receptionist.alex` / `test123`, IMS/pharmacy `pharma.sam` / `test123`, and hospital `suju` / `test123`. Passwords are saved through Django's password hasher. The command is idempotent and creates accounts only; it does not populate patient or inventory records.

`python manage.py seed_data` is an optional sample-data generator for isolated development only. The demo accounts are for local presentations; do not use their fixed passwords in a deployed environment.

Run the backend with `python manage.py runserver 127.0.0.1:8000`. The React app uses `http://127.0.0.1:8000/api` by default; set `REACT_APP_API_URL` in `frontend/.env.local` to override it.

## API and roles

- `POST /api/auth/login/` accepts username/password and returns an access token, refresh token, and user profile.
- `POST /api/auth/register/` creates a patient account and patient record. Staff accounts must be created by an administrator.
- `POST /api/auth/refresh/` rotates JWTs. `POST /api/auth/logout/` blacklists the current refresh token.
- Clinical workflows live under `/api/patients/`, `/api/appointments/`, and `/api/doctor/`.
- Receptionists manage their hospital's patients and appointments. Appointments move from `Scheduled` or `Confirmed` to `In Progress` when the assigned doctor starts the visit, then to `Completed` when the doctor saves the consultation. The completion timestamp and consultation are stored together.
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
