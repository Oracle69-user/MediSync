# Doctor Portal Documentation

## 1. Overview
The **Doctor Portal** equips clinicians with a dedicated clinical workspace to review their active patient caseload, inspect chronological longitudinal medical histories, conduct clinical encounters with vital signs tracking, and author digital prescriptions linked directly to the pharmacy inventory.

---

## 2. Dashboard Functionality
- **Physician Profile Card**: Displays logged-in doctor's identity, clinical specialty (e.g. General Practice, Cardiology), department, and active status.
- **Practice Statistics Grid**: Live operational metrics calculated directly from SQLite database records:
  - *Assigned Patients*: Count of patients assigned specifically to this doctor.
  - *Scheduled Visits*: Today's appointment workload.
  - *Average Consultation*: Clinical duration tracking.
  - *Patient Satisfaction*: Quality index.
- **Daily Encounter Timeline**: Real-time list of today's patient visits with queue indicators.
- **Recent Consultations Feed**: Historical log of recently concluded patient consultations.

---

## 3. Assigned Patient Management
- **Caseload Isolation**: Doctors primarily review patients assigned to their care, maintaining focused clinical workflows.
- **Real-Time Search & Filtering**: Instant search across patient names, patient IDs (`PT-XXXX`), and conditions.
- **Quick Action Triggers**: Direct access to "Start Consultation" or "Medical History" from any patient row.

---

## 4. Patient Medical History Structure
When a clinician selects a patient, the portal renders their complete medical history organized **strictly chronologically (most recent first)**:
- **Historical Consultations**:
  - Consultation timestamp and attending physician.
  - Reported clinical symptoms.
  - Formal diagnosis.
  - Recommended treatment plan.
  - Clinical notes and physician observations.
  - Vital Signs Grid: Blood Pressure (`bp`), Pulse (`pulse`), Temperature (`temp`), Weight (`weight`).
  - Prescribed medication items with dosage, frequency, and duration.
- **Prescription Record History**: Cumulative list of all prescriptions authored across encounters with fulfillment statuses (`Pending`, `Dispensed`).
- **Encounter Distinctions**:
  - Distinct separation between past medical history and active consultation.
  - Discrete database records ensure new consultations **never overwrite or delete** previous clinical records.

---

## 5. Consultation & Prescription Workflow
1. Physician clicks "Consult" on an assigned patient or within their medical history record.
2. The `NewConsultationModal` captures:
   - Primary diagnosis (required).
   - Reported symptoms.
   - Vitals: BP, Pulse, Temperature, Weight.
   - Treatment recommendations.
   - Clinical notes.
3. **Prescription Authoring**:
   - Physician clicks "Add Medication".
   - Selects from real database pharmaceuticals queried from `Medicine` model.
   - Enters dosage (e.g. `500mg`), frequency (e.g. `1 capsule, 3 times daily`), duration (e.g. `7 days`), prescribed quantity (e.g. `21`), and instructions.
4. On submission:
   - Consultation record is persistently stored in `Consultation`.
   - A corresponding `Prescription` is automatically created with status `Pending` along with associated `PrescriptionItem` records.
   - The prescription is immediately available in the **Pharmacy Portal** for dispensing.

---

## 6. Frontend Components & Pages
- **`DoctorPortal` (`frontend/src/components/DoctorPortal.js`)**:
  - `welcome-banner`: Welcome greeting with doctor's title and status indicators.
  - `stat-grid`: Real-time caseload and visit cards with visual sparkline accents.
  - Sub-navigation tabs:
    1. *Daily Overview*: Appointments timeline and recent consultations feed.
    2. *My Assigned Patients*: Caseload table with quick action triggers.
    3. *Recent Consultations*: Clinical encounters audit list.
- **`MedicalHistoryModal` (`frontend/src/components/MedicalHistoryModal.js`)**: Chronological encounter timeline modal with vitals chips, prescription tags, and sub-tabs for Consultations, Prescriptions, and Appointments.
- **`NewConsultationModal` (`frontend/src/components/NewConsultationModal.js`)**: Comprehensive clinical input dialog with dynamic multi-medication prescription builder.

---

## 7. Backend API Endpoints

| Method | Endpoint | Description | Allowed Roles |
|---|---|---|---|
| `GET` | `/api/doctor/dashboard/` | Calculated practice metrics and upcoming visits | Doctor, Admin |
| `GET` | `/api/doctor/assigned-patients/` | Retrieve patients assigned to logged-in doctor (`?q=`) | Doctor, Admin |
| `GET` | `/api/doctor/patients/<id>/history/` | Complete chronological medical history & past encounters | Doctor, Admin |
| `POST` | `/api/doctor/consultations/` | Save new consultation record & generate linked prescription | Doctor |
| `GET` | `/api/doctor/prescriptions/` | List prescriptions authored by doctor | Doctor, Pharmacist |
| `POST` | `/api/doctor/prescriptions/` | Standalone prescription authoring endpoint | Doctor |

---

## 8. Database Models & Relationships
- **`Consultation` (`backend/hospital/models.py`)**:
  - `patient`: `ForeignKey(Patient, on_delete=CASCADE, related_name='consultations')`
  - `doctor`: `ForeignKey(UserProfile, on_delete=CASCADE, related_name='consultations')`
  - `appointment`: `ForeignKey(Appointment, null=True, on_delete=SET_NULL)`
  - `consultation_date`: `DateTimeField(default=timezone.now)`
  - `symptoms`, `diagnosis`, `treatment`, `notes`: `TextField`
  - `vitals`: `JSONField(default=dict)`
- **`Prescription` (`backend/hospital/models.py`)**:
  - `prescription_number`: `CharField(max_length=30, unique=True)`
  - `patient`: `ForeignKey(Patient, on_delete=CASCADE)`
  - `doctor`: `ForeignKey(UserProfile, on_delete=CASCADE)`
  - `consultation`: `ForeignKey(Consultation, null=True, on_delete=SET_NULL)`
  - `status`: `CharField` ('Pending', 'Dispensed', 'Partially Dispensed', 'Cancelled')
  - `notes`: `TextField`
- **`PrescriptionItem` (`backend/hospital/models.py`)**:
  - `prescription`: `ForeignKey(Prescription, on_delete=CASCADE, related_name='items')`
  - `medicine`: `ForeignKey(Medicine, on_delete=PROTECT)`
  - `dosage`, `frequency`, `duration`: `CharField`
  - `quantity_prescribed`: `IntegerField`
  - `quantity_dispensed`: `IntegerField(default=0)`

---

## 9. Authentication & Permissions
- Enforced role: `doctor`.
- Authenticated via token or `X-User-Role: doctor` and `X-User-Id` headers.
- Backend RBAC prevents unauthorized non-clinical roles (e.g. pharmacy staff or receptionists) from authoring medical diagnoses or prescribing treatments.

---

## 10. Current Implementation & Testing Status
- **Backend APIs & Database**: **Implemented & Tested** (100% test pass rate in `backend/hospital/tests.py`).
- **Frontend Portal & Components**: **Implemented & Tested** (Unit tests passing in `frontend/src/App.test.js`).
- **Production Build**: **Verified & Passing** (Compiled clean with zero errors/warnings).
