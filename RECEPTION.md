# Reception Portal Documentation

## 1. Overview
The **Reception Portal** serves as the central administrative hub for hospital front-desk staff at Green Valley Medical Center. It handles patient onboarding, real-time waiting room queue triage, persistent physician assignment, and appointment scheduling.

---

## 2. Main Functionalities
- **Live Waiting Room & Queue Tracker**: Real-time statistics showing checked-in patients, scheduled visits, completed consultations, and current wait-time estimations calculated from actual database records.
- **Patient Directory & Registration**: Comprehensive patient management including full search (by name, ID, condition, phone), filtering, profile viewing, and direct patient onboarding.
- **Doctor Assignment System**: A dedicated workflow enabling receptionists to view registered doctors, review their current workload, specialization, and availability, and assign/reassign patients with persistent database records.
- **Appointment Scheduling**: Interactive appointment booking directly linking patients with available physicians and specific time slots.

---

## 3. Workflows

### A. Patient Registration & Intake
1. Receptionist opens the "Register patient" modal (`AddPatientModal`).
2. Demographics captured: Full Name, Age, Gender, Primary Clinical Complaint/Condition, Blood Group, Phone, Email, Emergency Contact, Allergies, and Home Address.
3. Receptionist can assign an attending doctor directly at intake or defer to triage.
4. Backend generates a persistent `patient_id` (e.g. `PT-2082`) and stores demographic and clinical data in SQLite database.
5. The patient becomes instantly searchable and visible across the system.

### B. Doctor Assignment System
1. Receptionist clicks "Assign Doctor" or navigates to the **Doctor Assignment Hub** tab.
2. The interface queries `/api/doctors/`, displaying registered doctors with:
   - Physician Title & Avatar.
   - Specialization and Department.
   - Current assigned patient caseload count.
   - Availability status indicator.
3. Receptionist selects the target doctor, enters clinical handover or assignment notes, and submits.
4. The backend updates the patient's `assigned_doctor` foreign key and records a new immutable entry in `DoctorAssignment` with status `Active` (marking any prior assignment as `Reassigned`).
5. The assignment is immediately reflected in the Doctor Portal under the designated doctor's assigned patient list.

### C. Appointment Management Workflow
1. Receptionist clicks "Check in patient" or "New appointment".
2. Receptionist selects/enters patient name, appointment time, and visit type (`Consultation`, `Follow-up`, `Annual checkup`, `New patient`).
3. An appointment record is created in `Appointment` with status `Confirmed` or `Waiting`.
4. Front-desk staff can transition visit statuses (`Waiting` -> `In progress` -> `Completed` -> `Cancelled`).

---

## 4. Frontend Components & Pages
- **`ReceptionPortal` (`frontend/src/components/ReceptionPortal.js`)**:
  - `reception-banner`: Front desk status, desk availability indicator.
  - `reception-stats`: Live metrics card grid (Checked in, Wait time, Scheduled visits, Completed visits).
  - Sub-navigation tabs:
    1. *Waiting Room & Queue*: Appointment cards with live status indicators and quick status progress actions.
    2. *Patient Directory*: Filterable directory table with avatar badges, condition tags, assigned doctor details, and quick action buttons.
    3. *Doctor Assignment Hub*: Doctor workload cards and patient assignment matrix.
- **`DoctorAssignmentModal` (`frontend/src/components/DoctorAssignmentModal.js`)**: Modal dialog with physician card selectors, workload counts, and assignment note inputs.
- **`AddPatientModal` (`frontend/src/components/AddPatientModal.js`)**: Structured intake modal with full demographic and clinical validation.

---

## 5. Backend API Endpoints

| Method | Endpoint | Description | Allowed Roles |
|---|---|---|---|
| `GET` | `/api/reception/overview/` | Summary metrics (checked in, waiting, scheduled today, completed) | Receptionist, Doctor, Admin |
| `GET` | `/api/patients/` | Filterable list of all registered patients (`?q=`, `?doctor_id=`) | Receptionist, Doctor, Admin |
| `POST` | `/api/patients/` | Register a new patient in the database | Receptionist, Admin |
| `GET` | `/api/patients/<id>/` | View individual patient profile & assignment history | Receptionist, Doctor, Admin |
| `PUT` | `/api/patients/<id>/` | Update demographic or clinical details | Receptionist, Admin |
| `POST` | `/api/patients/<id>/assign-doctor/` | Persistently assign/reassign patient to a doctor | Receptionist, Admin |
| `GET` | `/api/doctors/` | List registered doctors with specialization and workload | Receptionist, Doctor, Admin |
| `GET` | `/api/appointments/` | Retrieve scheduled appointments with date & status filters | All authenticated |
| `POST` | `/api/appointments/` | Create a new appointment record | Receptionist, Doctor, Admin |
| `PATCH` | `/api/appointments/<id>/status/` | Update appointment status (`Waiting`, `In progress`, `Completed`) | Receptionist, Doctor |

---

## 6. Database Models & Relationships
- **`Patient` (`backend/hospital/models.py`)**:
  - `patient_id` (CharField, unique)
  - `name`, `initials`, `tone`, `age`, `gender`, `phone`, `email`, `address`, `condition`, `blood_group`, `emergency_contact`, `allergies`
  - `assigned_doctor`: `ForeignKey(UserProfile, null=True, on_delete=SET_NULL, related_name='assigned_patients')`
  - `assigned_at`: `DateTimeField`
- **`DoctorAssignment` (`backend/hospital/models.py`)**:
  - `patient`: `ForeignKey(Patient, on_delete=CASCADE, related_name='assignment_history')`
  - `doctor`: `ForeignKey(UserProfile, on_delete=CASCADE, related_name='patient_assignments')`
  - `assigned_by`: `ForeignKey(UserProfile, null=True, on_delete=SET_NULL)`
  - `status`: `CharField` ('Active', 'Reassigned', 'Completed')
  - `notes`: `TextField`
  - `assigned_at`: `DateTimeField(auto_now_add=True)`
- **`Appointment` (`backend/hospital/models.py`)**:
  - `patient`: `ForeignKey(Patient, on_delete=CASCADE, related_name='appointments')`
  - `doctor`: `ForeignKey(UserProfile, on_delete=CASCADE, related_name='appointments')`
  - `date`: `DateField`
  - `time`: `CharField`
  - `detail`: `CharField`
  - `visit_type`: `CharField`
  - `status`: `CharField` ('Waiting', 'In progress', 'Confirmed', 'Completed', 'Cancelled')

---

## 7. Authentication and Permissions
- Enforced role: `receptionist` (with supervisor override).
- Authenticated via token or `X-User-Role: receptionist` and `X-User-Id` headers.
- Backend RBAC strictly blocks non-receptionist roles (e.g. pharmacy staff) from modifying doctor assignments or onboarding patients with HTTP `403 Forbidden`.

---

## 8. Error Handling
- Comprehensive frontend and backend validation for required patient fields.
- Verifies doctor existence and physician role prior to completing assignments.
- Validates appointment time formats and prevents duplicate or contradictory statuses.
- Standard JSON error envelopes (`{ "error": "<details>" }`).

---

## 9. Current Implementation & Testing Status
- **Backend APIs & Database**: **Implemented & Tested** (100% test pass rate in `backend/hospital/tests.py`).
- **Frontend Portal & Components**: **Implemented & Tested** (Unit tests passing in `frontend/src/App.test.js`).
- **Production Build**: **Verified & Passing** (Compiled clean with zero errors/warnings).
