# MediSync Hospital Management System

MediSync is an isolated Django + React hospital management project. It lives entirely under this folder and uses its own SQLite database (`backend/hospitalmanagement.sqlite3`). It does not import or connect to the original `cfc-finals/backend` or `cfc-finals/frontend` application.

From the repository root, `./run-local.sh` starts this app alongside the MediSync app. The MediSync sign-in page has a **Hospital Management** choice that signs into this app and routes the user here. The HMS API and frontend use ports 8001 and 3001 when started by that launcher.

## Start locally

Requirements: Python 3.11+, Node.js 20+, and npm.

1. Copy `backend/.env.example` to `backend/.env` and set a unique `DJANGO_SECRET_KEY` before deployment. Local development uses Django's development defaults.
2. From `hospitalmanagement/backend`, install Python packages and initialize the database:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py seed_demo
   python manage.py runserver 127.0.0.1:8000
   ```

3. In another terminal, from `hospitalmanagement/frontend`:

   ```powershell
   npm ci
   npm start
   ```

Set `REACT_APP_API_URL` to override the default API URL (`http://127.0.0.1:8000/api`). Django uses `TIME_ZONE=Asia/Kathmandu` by default. Uploaded lab documents are stored under `backend/media` during development.

## Development-only accounts

Running `python manage.py seed_demo` creates fictional demo records and these logins. Every account uses `HospitalDemo!2026`; these credentials must never be used in a deployed environment.

| Portal | Username |
|---|---|
| Administrator | `admin` |
| Reception | `reception` |
| Doctor | `doctor` |
| Nursing | `nurse` |
| Pharmacy | `pharmacist` |
| Laboratory | `labtech` |
| Billing | `billing` |
| Patient | `patient` |

## Portals and connected workflows

- Admin manages staff, departments, services, schedules, beds, inventory, finances, and audit activity.
- Reception registers patients, schedules/checks in appointments, and allocates beds.
- Doctors start visits, document consultations, prescribe medicines, and request lab work.
- Lab staff collect samples, enter results, and verify them; the assigned doctor receives a notification.
- Pharmacists receive prescriptions, dispense only available unexpired batches, and create stock transactions and invoices atomically.
- Billing records partial or complete payments and views outstanding balances.
- Nursing records vitals and notes, tracks admissions, and can discharge patients with the bed released in the same transaction.
- Patients can review their own appointments, history, prescriptions, lab requests, admissions, invoices, and notifications.

All APIs enforce role permissions server-side. Patient lists and records are scoped to the authenticated patient, doctors see patients linked through appointments or consultations, and pharmacy/billing/laboratory patient summaries omit clinical history fields. Mutations and record views write audit entries.

## Validation

From `backend`, run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `python manage.py test hms`. From `frontend`, run `npm test -- --watchAll=false` and `npm run build`.

## Integration notes

The internal hospital workflows, SQLite persistence, and local lab-document uploads work without external services. Email/SMS reminders, insurance adjudication, electronic payment processors, and remote document storage need provider credentials and are not configured here. Refund accounting and formal standards-based interoperability (such as HL7/FHIR exchange) remain integration work. For production, configure HTTPS, a production database and storage backend, secure secrets, backups, and an operational privacy/security review.
