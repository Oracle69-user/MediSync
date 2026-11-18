# Technical Implementation Report

**Repository inspected:** `team-unfiltered`

**Report basis:** source under `frontend/`, `backend/`, `hospitalmanagement/frontend/`, and `hospitalmanagement/backend/`; route, model, permission, serializer, seed and test files; local launch configuration.

**Status:** implementation inventory, not a proposal or business case.

## 1. Project overview

The repository contains two local web applications for clinical and hospital workflows:

1. **MediSync** is a React and Django application for patient intake, receptionist appointment routing, doctor visits and clinical records, AI-assisted review of a patient's saved history, patient self-service, and pharmacy inventory and sales.
2. **Hospital Management System (HMS)** is a separate React and Django application for broader hospital operations: admissions, nursing, laboratory, pharmacy, billing, staffing, and audit records.

The primary implemented purpose is to keep patient and operational records in a database and expose role-specific screens and APIs to move a patient through intake, appointment, care, treatment, and (in HMS) lab, admission, and billing workflows. AI in MediSync summarizes and retrieves stored records for clinician review. The UI explicitly frames the AI summary as support for review, not diagnosis or prescribing.

The high-level care flow in MediSync is: receptionist registers a patient or finds an existing record → assigns a doctor or schedules an appointment → doctor sees the request, accepts and starts it → doctor reviews authorized history and records a consultation and optional prescription → pharmacy reviews and dispenses the prescription. A patient account can view its own record and manage consent for doctor access.

HMS has a similar but independent flow: receptionist registers and schedules → doctor documents a visit and may order medication or lab tests → laboratory staff record and verify results → pharmacy dispenses → billing records payments → nursing/reception workflows manage admissions and discharge.

### Users represented in the implementation

- **MediSync:** receptionist, doctor, pharmacist, patient, and hospital organization account.
- **HMS:** administrator, receptionist, doctor, nurse, pharmacist, laboratory technician, billing staff, and patient.

The MediSync login page offers both workspaces. This is a shared entry experience and token handoff, not a unified identity system: each application authenticates against its own API and stores its own users and patient data.

## 2. Complete feature inventory

“Functional” below means a UI/API workflow is implemented and is represented in automated tests or has a complete request/response path in the source. It does not mean the feature is production-certified. “Partial” means the UI or integration is intentionally limited, read-only, or dependent on an external service. All clinical functions remain demonstration software and require human review.

### MediSync application

| Feature | What it does and how it works | Users | Status |
|---|---|---|---|
| Login, session and role routing | Username/password is checked by Django. The API issues JWT access and refresh tokens; the React app routes to role-specific navigation, refreshes an expired access token once, and clears local credentials on logout. | All MediSync roles | Functional for local app; production identity operations are not included. |
| Patient account registration | Public registration creates a Django user, patient profile, and patient record, then returns tokens and a patient ID. Password validators are applied. | Patient | Functional. |
| Reception overview | Counts patient and appointment activity and shows recently registered patients for the receptionist's organization. | Receptionist | Functional. |
| Patient directory and intake | Search patients; register demographic/contact information; the API checks for likely duplicates and creates a patient identifier. Reception intake deliberately clears clinical fields. | Receptionist | Functional. |
| Doctor assignment and appointment routing | Reception can assign a patient to a hospital doctor. The API creates a pending assignment and a `Requested` appointment; the doctor sees it in incoming appointments, accepts it, and the assignment becomes active. | Receptionist, doctor | Functional; covered by an end-to-end backend workflow test. |
| Appointment scheduling and status | Reception can book/reschedule/cancel or mark a no-show. Doctor accepts a request (`Confirmed`) and starts it (`In Progress`). Saving the consultation completes the appointment. | Receptionist, doctor | Functional. Patient self-booking is not available in this app. |
| Doctor dashboard and patient directory | Shows doctor appointment/clinical data and lists patients assigned to or consented to the doctor. Search is supported. | Doctor | Functional. |
| Patient care session | Doctor starts an authorized care session, views session records, and can end the session. History and report access are checked against assignment/consent and active session rules. | Doctor | Functional. |
| Consultation documentation | Doctor records diagnosis, symptoms, treatment, notes, and vitals. A consultation is linked to the active appointment or session; the current diagnosis also updates the patient's displayed condition. | Doctor | Functional. |
| Prescription writing and lifecycle | Consultation can create medicine prescription items; the separate session prescription API supports updates. Pharmacy sees the prescription queue and can fulfill or deliver items, with lifecycle and stock records. | Doctor, pharmacist | Functional; prescription fulfillment, partial item delivery, and stock tracking have backend tests. |
| Clinical history and allergies | Saved conditions, allergies, consultations, lab results, prescriptions, reports, and appointments are combined for a patient's history view. Patient can view its own records; doctor access is constrained. | Doctor, patient | Functional, subject to data existing and authorized access. |
| Patient consent | Patient grants or revokes a doctor's access. The API supports optional expiry and checks active consent when reading history or starting care. | Patient, doctor | Functional; consent grant/revoke is tested. |
| Medical report upload and retrieval | Doctor can ingest supported record files. Text is extracted, encrypted report content is stored privately, and authenticated report access is provided. Supported ingestion formats are PDF, TXT, Markdown, CSV, and EMR JSON, up to 12 MB. | Doctor | Functional for listed formats; extraction quality depends on source file text (scanned-image OCR is not implemented). |
| AI history summary | Local Ollama (default) or configured OpenAI-compatible API generates a cited summary from patient records. The prompt asks for one paragraph up to 60 words and a brief sentence up to 35 words; source IDs and numeric clinical measurements are checked before returning. | Doctor | Partially verified: implementation and mocked-provider tests exist; the brief sentence is length-limited, but paragraph length/count is prompt-only and not enforced by output validation. AI text quality is not guaranteed and is not a diagnosis. |
| AI patient-record question answering | Retrieves patient-specific record chunks using stored embeddings plus lexical ranking, requests an answer with citations, rejects unsupported citations/measurements and flags unverified dosage/quantity. | Doctor | Partially verified: logic and provider-call tests are present; live clinical answer quality is not medically validated. |
| Hospital organization portal | Organization role sees organization dashboard, doctors, patients, appointments, and records; can add patients and update organization name/address/phone. Organization membership scopes returned records. | Hospital organization account | Functional for listed screens; it is not the separate HMS administrator module. |
| Pharmacy dashboard and inventory | Shows pharmacy activity and medicine catalog; pharmacist can add/edit/delete medicines and adjust stock. | Pharmacist | Functional. |
| Supplier and purchase/stock intake | Supplier records, purchases, batch receipt, stock import, and stock transaction history are persisted. CSV/XLSX spreadsheet parsing is supported by the backend. | Pharmacist | Functional for local inventory management. No external purchasing network. |
| Point of sale | Cart checkout creates a sale and receipt, updates aggregate stock, and now consumes unexpired tracked batches FEFO. Duplicate medicine lines are consolidated before stock deduction. | Pharmacist | Functional; POS/batch behavior is regression-tested. Payment method is recorded, not processed by a payment provider. |
| Prescription dispense and delivery | Pharmacy can fulfill a prescription from unexpired inventory and deliver prescription items; stock movements and alerts are recorded. | Pharmacist | Functional for demo data and configured inventory. |
| Alerts and reorder rules | API supports inventory scan, low/out-of-stock and expiry alerts, resolution, and reorder-rule records. | Pharmacist | Partially implemented in UI/API; no supplier ordering integration or automatic purchase order transmission. |
| Pharmacy customers/due and cash drawer | The navigation exposes Customers/Due and Cash Management, but those screens state that customer due-balance accounts and cash-drawer/settlement data are not available from the current service. | Pharmacist | Not implemented beyond placeholder screens. |
| Pharmacy reports and settings | Reports route to stock movement reporting; settings expose display theme. User/permission management says it is controlled by an administrator and is not provided in this portal. | Pharmacist | Partial; no pharmacy user administration or cash reconciliation. |

### Hospital Management System (HMS)

HMS is a distinct application with separate storage and credentials. Its frontend uses role-based menus and a reusable table/form screen for model collections. The backend uses role permissions, filtered querysets for several clinical resources, and custom actions for workflow transitions.

| Feature | What it does and how it works | Users | Status |
|---|---|---|---|
| HMS login, patient registration and token handoff | HMS has its own login, logout, `me`, refresh and patient-registration API. MediSync's workspace selector sends credentials to HMS; after successful login it passes HMS access/refresh tokens to the HMS frontend in a URL fragment, which stores and removes them from the address bar. | HMS roles | Functional in tests; it is not shared-account SSO. |
| Role dashboard | Role-filtered totals for patients, appointments, admissions/beds, revenue/outstanding invoices, pharmacy stock, prescriptions, and lab work as applicable. | All HMS roles | Functional for computed database counts. |
| Patient records | Register/search/view patients; patients can see their own record and update a restricted set of demographics. Clinical text fields are encrypted at rest. | Admin, reception, clinical/operations roles, patient | Functional; list scope varies by role. |
| Staff, departments and services | Admin manages staff credentials/roles, departments, and priced hospital services. | Admin; service lists also available to operations roles | Functional CRUD paths; staff role is limited to admin. |
| Doctor schedules | Doctors see their own schedule; admin manages schedules; appointment serializer checks schedule time when a doctor has configured schedules. | Admin, doctor, receptionist | Functional with a limitation: if no schedule rows exist for a doctor, appointment time is not blocked by schedule validation. |
| Appointments | Create/search/update bookings; receptionist checks in/cancels; assigned doctor starts a waiting visit; patient can book/cancel its own appointment. Appointment IDs and token numbers are generated. | Receptionist, doctor, patient, admin | Functional in API; covered as part of connected workflow. |
| Consultations and diagnoses | Doctor records chief complaint, symptoms, observations, diagnosis, treatment plan and notes; optional linked prescription/lab order is created; appointment can be completed and service invoice created. | Doctor | Functional in backend and generic form; the generic form exposes one medicine and one lab test per consultation even though API accepts lists. |
| Prescriptions and medicine dispensing | Doctor creates prescription items; pharmacist dispenses against unexpired batches in FEFO order. Dispense updates batch quantities, stock transactions, prescription state and an invoice atomically. | Doctor, pharmacist, patient (read view) | Functional; exercised by integration test. |
| Medicine catalog, suppliers and batches | Catalog and supplier CRUD; batch receive/edit/delete restrictions; inventory transactions are recorded. | Admin, pharmacist | Functional in local database. |
| Laboratory | Doctor orders tests; lab staff moves request through requested → sample collected → processing → completed → verified, enters result, and verification notifies the doctor. | Doctor, lab technician, patient (read view) | Functional workflow. Uploaded result document access has a development-mode security caveat in Section 7. |
| Wards, rooms, beds and admissions | Admin configures wards/rooms/beds; receptionist or nurse creates admission against an available bed; discharge closes admission, releases the bed, and may create a room/bed charge. | Admin, receptionist, nurse, doctor/billing for supported discharge action | Functional workflow; bed allocation and release are implemented transactionally. |
| Nursing notes, vitals and care tasks | Record nursing notes, vital values and assigned/completed tasks against patients/admissions. | Nurse, doctor, admin (depending on resource) | Functional CRUD paths, with less automated coverage than core appointment/lab/pharmacy flow. |
| Emergency cases | Create and track priority, assessment, assigned doctor, and status. | Admin, reception, doctor, nurse | Partial: data model and generic resource screens exist; no dedicated triage/dispatch workflow or integration is present. |
| Invoices and payments | Billing/admin creates itemized invoices with discount/tax fields; billing records positive payments up to the remaining balance; patients view their invoices/payments. | Billing, admin, patient | Functional for internal records; no payment processor, insurance adjudication, refund, or adjustment workflow. |
| Notifications | Workflows create in-app notifications; authenticated users see only their own and can mark them read. | HMS staff and patients | Functional in-app only; no email/SMS/push delivery. |
| Audit activity | Mutations and dashboard/read events create audit records; admin can view the audit collection. | Admin | Functional in code; coverage and audit retention/operations are not production-validated. |
| HMS uploaded lab documents | Lab result accepts a document upload; local MEDIA storage is configured. | Lab technician, authorized users | Partial: upload and URL serialization exist, but protected download/storage is not configured for production. |

## 3. User workflows

### Entering the system

1. Open MediSync at `http://localhost:3002` (the root `run-local.sh` launcher uses this port).
2. Select the MediSync or Hospital Management workspace on the login screen.
3. MediSync login calls `POST /api/auth/login/`. HMS login calls the separate `POST /api/auth/login/` on port 8001. Successful login provides role information and JWT credentials.
4. For HMS, the MediSync frontend hands its HMS token pair to `http://localhost:3003` in the URL fragment. HMS verifies the token via its own `/api/auth/me/` endpoint.
5. Patient accounts can be registered from the relevant patient-registration UI. Staff accounts are seeded for the demo or created by HMS administrators; MediSync does not offer staff self-registration.

### MediSync role journeys

- **Receptionist:** review the reception dashboard → search/register patient → assign a doctor or create an appointment → doctor receives a requested appointment → receptionist can reschedule or cancel eligible requests.
- **Doctor:** open incoming appointments → accept a request → start the appointment → view authorized history and AI summary/source citations → document consultation/vitals/diagnosis/treatment → optionally add prescription → save completes appointment. Doctor can also upload patient reports and ask grounded record questions.
- **Patient:** register/sign in → view own health history and appointments/prescriptions → grant or revoke a doctor's access, optionally with an expiry. The current MediSync patient UI/API does not provide appointment booking.
- **Pharmacist:** review dashboard and inventory → add or adjust medicine stock/receive purchase/import spreadsheet → process POS sale or prescription queue → record fulfillment/delivery → review alerts, batches, suppliers and stock movements. Cash-drawer, credit/due account and user-admin screens are placeholders.
- **Hospital organization role:** review organization metrics and directory → add patients → inspect appointments and authorized hospital records → update organization profile.

### HMS role journeys

- **Administrator:** create staff and operational catalogs; manage schedules, hospital spaces, services and inventory; inspect financial/operational dashboards and audit records.
- **Receptionist:** register/search patients, schedule/check in/cancel appointments, and create admissions when a bed is available.
- **Doctor:** start an assigned appointment, document consultation, prescribe medicine/request lab, review results, and participate in admission/discharge workflows.
- **Nurse:** view admitted patients, record vitals/nursing notes/tasks, and participate in admission/discharge.
- **Laboratory technician:** work the lab request queue, collect sample, move test to processing, enter result/document, and verify it.
- **Pharmacist:** review prescription, dispense available unexpired batches, and inspect stock/suppliers.
- **Billing:** create invoices and record payments; inspect discharge records and balances.
- **Patient:** review own appointment, consultation, prescription, lab, admission, invoice, discharge and notification records; booking and canceling own appointments is supported by HMS.

Outputs include persisted patient and workflow records, status transitions, prescription and stock ledgers, invoices/payment receipts, AI summaries with source references, and in-app notifications/audit events.

## 4. Technical implementation

### Frontend

- Both active frontends use **React 19** with **Create React App / `react-scripts` 5.0.1**, JavaScript, CSS, and the Fetch API. UI tests use React Testing Library/Jest packages.
- MediSync sources are in `frontend/src/`. Role portals are composed in `App.js`, with dedicated receptionist, doctor, patient, hospital organization, and pharmacy components.
- HMS sources are in `hospitalmanagement/frontend/src/`. `App.js` maps role menus, CRUD fields, lookups and API paths; `Actions.js` renders appointment, lab, prescription, admission, payment and notification workflow actions.
- The current root launcher exposes MediSync at port **3002** and HMS at **3003**. Separate built `dist` directories also exist in the repository but are not used by `run-local.sh`.

### Backend and libraries

- MediSync: **Django 6.1.3**, Django REST Framework 3.18.3, SimpleJWT, `drf-spectacular`, `cryptography`, `pypdf`, `openpyxl`, and `xlrd` (see `backend/requirements.txt`).
- HMS: **Django 5.2.19**, Django REST Framework, SimpleJWT and `cryptography` (see `hospitalmanagement/backend/requirements.txt`).
- Both use JSON APIs, custom CORS middleware, JWT authentication and server-side role permissions. MediSync exposes OpenAPI schema/docs at `/api/schema/`, `/api/docs/`, and `/api/redoc/`.
- Default persistence is two separate **SQLite** files: `backend/db.sqlite3` and `hospitalmanagement/backend/hospitalmanagement.sqlite3`. Both projects have independent migrations and seed commands. The database engine can be overridden by environment settings in MediSync; HMS settings currently define SQLite from `DB_NAME`.

### Data models

- **MediSync domain:** Django User/UserProfile; Patient and organization; DoctorAssignment; Appointment; PatientCareSession; Consultation; Prescription/PrescriptionItem; Medicine/MedicineBatch/Supplier/StockTransaction; purchase/order/payment records; PatientConsent; PatientCondition/PatientAllergy/LabResult; MedicalReport/PatientRecordChunk; InventoryAlert/ReorderRule; and AuditLog.
- **HMS domain:** Department, StaffProfile, Patient, DoctorSchedule, Appointment, Consultation/Diagnosis, Prescription/PrescriptionItem, Medicine/MedicineBatch/Supplier/InventoryTransaction, LabTest/LabRequest/LabResult, Ward/Room/Bed/Admission, NursingNote/Vital/CareTask, HospitalService, Invoice/InvoiceItem/Payment/Discharge, EmergencyCase, Notification and AuditLog.
- Several clinical text fields are Fernet-encrypted in database columns using custom Django fields. MediSync private report files are separately encrypted before writing to a private directory. HMS model text is encrypted, but uploaded documents use Django MEDIA storage.

### API endpoint map

#### MediSync (`http://localhost:8000/api/`)

- Authentication: `/auth/login/`, `/auth/register/`, `/auth/refresh/`, `/auth/me/`, `/auth/logout/`, `/auth/users/`, `/doctors/`.
- AI and record ingestion: `/records/ingest/`, `/records/summary/`, `/query/patient-rag/`.
- Reception/patients/appointments: `/reception/overview/`, `/patients/`, `/patients/{patient_id}/`, `/patients/{patient_id}/assign-doctor/`, `/patients/{patient_id}/consents/`, `/appointments/`, `/appointments/{id}/status/`.
- Doctor workflow: `/doctor/dashboard/`, `/doctor/assigned-patients/`, `/doctor/patients/{id}/sessions/`, `/doctor/patients/{id}/sessions/{session_id}/records/`, `/doctor/sessions/{id}/end/`, `/doctor/patients/{id}/history/`, `/doctor/consultations/`, `/doctor/prescriptions/`, `/doctor/reports/`, `/doctor/reports/{id}/document/`.
- Organization portal: `/hospital/dashboard/`, `/hospital/profile/`, `/hospital/doctors/`, `/hospital/patients/`, `/hospital/appointments/`, `/hospital/patients/{id}/records/`.
- Pharmacy: `/pharmacy/dashboard/`, `/pharmacy/pos-inventory/`, `/pharmacy/commerce/`, `/pharmacy/checkout/`, `/pharmacy/sales/`, `/pharmacy/purchases/`, `/pharmacy/import/`, `/pharmacy/import-stock/`, `/pharmacy/import-template/`, `/medicines/`, `/medicines/{id}/stock/`, `/pharmacy/batches/`, `/pharmacy/suppliers/`, `/pharmacy/prescriptions/`, `/pharmacy/prescriptions/{id}/fulfill/`, `/pharmacy/prescriptions/{id}/items/{item_id}/deliver/`, `/pharmacy/alerts/`, `/pharmacy/scan/`, `/pharmacy/transactions/`, `/pharmacy/reorder-rules/` (plus detail routes for medicines, batches and suppliers).

#### HMS (`http://localhost:8001/api/`)

- Auth: `/auth/login/`, `/auth/logout/`, `/auth/me/`, `/auth/refresh/`, `/register-patient/`.
- Dashboard and directory: `/dashboard/`, `/doctors/`.
- REST collections with list/detail operations where allowed: `staff`, `departments`, `services`, `schedules`, `patients`, `appointments`, `consultations`, `prescriptions`, `medicines`, `suppliers`, `batches`, `inventory-transactions`, `lab-tests`, `lab-requests`, `lab-results`, `wards`, `rooms`, `beds`, `admissions`, `nursing-notes`, `vitals`, `care-tasks`, `invoices`, `payments`, `discharges`, `emergencies`, `notifications`, and `audit-logs`.
- Custom actions include appointment check-in/start/cancel; prescription dispense; lab status/result/verify; admission discharge; payment receive; notification mark-read.

### Authentication and authorization

- MediSync `MediSyncPermission` maps resolved route name and HTTP method to permitted profile roles. Patient and doctor data queries add scope checks; receptionist endpoints are constrained to the linked hospital; report reads and record operations check doctor assignment/consent.
- HMS `RolePermission` has separate role allowlists. Querysets restrict patient, doctor, nurse, patient billing, lab and notification access in several viewsets. Patient clinical fields are omitted/read-only for some operational roles. Audit events are written by generic viewsets and workflow code.
- JWT defaults in both settings are 30-minute access tokens and one-day refresh tokens with rotation/blacklisting configured. No external identity provider is configured.

### AI, files, and integrations

- MediSync RAG code defaults to Ollama at `http://127.0.0.1:11434`; the root launcher uses `ssh home` to establish a local tunnel if Ollama is not reachable. Default model names in the launcher are `qwen3.5:9b` for chat and `nomic-embed-text:latest` for embeddings. Code also supports an OpenAI API provider if explicitly configured with an API key and provider environment variables.
- Clinical data is chunked and embedded; persisted chunk embeddings are combined with BM25-style lexical ranking and cosine similarity to select up to six sources for question-answering. Summary output is structured, source-checked, and forced to include clinician-review state.
- MediSync ingest extracts text from PDF, TXT, MD, CSV or JSON. It does not include OCR for image-only scans. Private report documents are encrypted and accessed via authenticated API.
- HMS lab document files are written under its local MEDIA root. Local development routing serves MEDIA URLs when `DEBUG` is enabled.
- The source does not configure email/SMS, payment gateways, insurance adjudication, remote object storage, or HL7/FHIR exchange.

## 5. Development progress

### Completed

- Two React/Django applications with separate migrations, APIs, role systems and SQLite defaults.
- MediSync login, patient registration, intake, assignment/request/accept/start/complete appointment flow, consultation and prescription persistence, patient history/consent, pharmacy inventory/POS, and hospital organization views.
- HMS role-based modules for staff/catalog, care records, lab, pharmacy, admissions/nursing and internal billing/payment tracking.
- AI record parsing, indexing/retrieval, brief history generation, cited answer validation, synthetic Sugam demo data, and local Ollama configuration.
- Root local launcher and app/database seed commands.
- Automated checks have passed in this workspace: MediSync backend 33 tests; HMS backend 4 tests; MediSync frontend 13 tests; HMS frontend 2 tests. Both frontend production builds compiled successfully, and both Django migration checks reported no pending migrations. These checks cover core workflows, not every role/action combination.

### In progress / partial

- AI summarization is implemented, but generation depends on the configured model being available and clinical accuracy/utility has not been clinically validated. Provider unit tests mock HTTP responses.
- Main pharmacy includes navigation for cash drawer, due accounts and staff settings whose data workflows are explicitly unavailable. Reports and theme are limited.
- HMS emergency module is generic record management rather than a full dispatch/triage system. The generic consultation UI captures one medicine and one test per form submission.
- HMS document upload has a path and URL, but protected production storage/download is not configured.
- The separate apps have no patient/account/record synchronization layer.

### Planned / documented integration work

HMS documentation explicitly identifies email/SMS reminders, insurance adjudication, electronic payment processing, refund accounting, standards-based HL7/FHIR exchange, remote document storage, production HTTPS/database/secret management/backups, and operational privacy/security review as work requiring additional configuration or implementation.

### Not implemented

- A shared user directory, true single sign-on, or data interchange between MediSync and HMS. The current shared login screen is a workspace selector plus token handoff.
- MediSync patient-side appointment booking.
- Real payment settlement, cash drawer reconciliation, credit/due customer accounts, refunds, insurance claims, e-prescribing/pharmacy network, email/SMS/push notices, OCR for scanned records, external EHR exchange, or production deployment pipeline.
- Clinical decision automation: no autonomous diagnosis or prescribing is implemented or claimed by the system.

## 6. Project scope

The current scope is a local, role-based healthcare workflow demonstration with persistent records, basic audit events, synthetic data, internal pharmacy stock accounting, and clinician-reviewed AI summarization/retrieval. The implementation models selected outpatient care and hospital operations.

It is not a production EHR/HMS deployment. There is no cross-organization interoperability, real payment/insurance process, provider communications service, OCR pipeline, production storage/service monitoring, backup/restore process, or evidence of regulatory certification. HMS and MediSync can contain separate records for what may be the same person; records do not sync.

## 7. Technical risks and issues

1. **Development security defaults:** both settings default to `DEBUG=True` and development-only `SECRET_KEY` values. Production mode checks for a configured secret and field-encryption key, but deployment hardening, HTTPS, host/origin configuration, secret rotation, backups and privacy review are still required.
2. **Encryption key continuity:** encrypted database values and MediSync private report files depend on the configured key (or a development-derived key). Losing/changing the key makes existing encrypted clinical data unreadable. Backups must preserve keys securely.
3. **HMS media exposure in development:** `config/urls.py` serves MEDIA files directly while `DEBUG` is enabled, and the lab serializer returns the document URL. That development URL is not protected by an authenticated download view; do not treat local MEDIA serving as secure production document delivery.
4. **Two identity/data silos:** separate databases and JWT issuers mean common usernames do not imply a common account, and a patient record created in one app is not automatically available in the other. URL-fragment handoff is temporary login transfer, not federated SSO.
5. **AI variability and privacy configuration:** default inference is routed to the local tunneled Ollama service. If an OpenAI provider is configured, record excerpts may be sent to that external API. Citation/numeric checks reduce some unsupported output but cannot guarantee clinical correctness. The AI-history prompt requests one paragraph of at most 60 words, but the response validator does not enforce that limit or paragraph count. Model output should remain clinician-reviewed.
6. **SQLite and concurrency:** SQLite is appropriate for the local demo but not evidence of concurrent production operation. Some workflows use row locks/transactions, whose behavior differs by database backend.
7. **Partial portal navigation:** MediSync displays cash management, due-balance and user settings entries that are placeholders. HMS emergency screens are generic CRUD, not a complete coordinated emergency response process.
8. **Coverage limits:** automated tests cover important connected flows and recent regressions but do not provide exhaustive tests for all API permissions, malformed inputs, concurrency, UI actions, browser compatibility, or clinical AI output. Live Ollama model response quality has not been verified by the test suite.
9. **Local launcher assumptions:** `./run-local.sh` expects Python/npm dependencies already installed, an SSH host alias named `home` if local Ollama is unavailable, and the configured model(s) on that server. It runs Django development servers and React development servers, not production servers.

## 8. Project deliverables

- MediSync React frontend (`frontend/`) and Django backend (`backend/`).
- Separate HMS React frontend (`hospitalmanagement/frontend/`) and Django backend (`hospitalmanagement/backend/`).
- Django models, migrations, serializers, role permissions, API routes and automated tests for both systems.
- Local run script (`run-local.sh`), demo/synthetic seed commands, environment-driven AI and database settings, and project documentation.
- Clinical record extraction, encrypted data fields and MediSync private report storage; local HMS lab document storage.
- AI retrieval/summarization integration for MediSync, with Ollama defaults and optional OpenAI provider support.
- Current local launch addresses: MediSync frontend `http://localhost:3002`, HMS frontend `http://localhost:3003`, APIs on ports 8000 and 8001, and Ollama tunnel on 11434 when started by the launcher.

## 9. Final summary

The repository implements two working local healthcare workflow applications. MediSync focuses on receptionist-to-doctor outpatient care, patient records/consent, clinician-reviewed AI summaries and pharmacy inventory/sales. HMS adds hospital administration, nursing, lab, admission, and internal invoice/payment workflows. Core backend and frontend tests pass and both frontends build. The systems remain separate in identity and data, several named pharmacy features are placeholders, payment/communications/interoperability integrations are absent, and the AI is a documentation aid rather than a validated clinical decision system. Production use would require security, storage, database, operational, privacy and clinical validation work that is not present in this repository.
