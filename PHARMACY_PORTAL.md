# Pharmacy Portal (Inventory Management System) Documentation

## 1. Overview
The **Pharmacy Portal** provides an enterprise medication inventory management system and digital dispensary for Green Valley Medical Center. Directly integrated with the Doctor Portal, it allows pharmacy staff to inspect physician prescriptions, verify real-time inventory levels, conduct stock additions and adjustments, and safely fulfill prescriptions with atomic stock deduction and double-dispensing prevention.

---

## 2. Pharmacy Dashboard
Real-time inventory statistics computed directly from SQLite database queries:
- **Total Units in Stock**: Physical balance of all pharmaceutical stock in the warehouse.
- **Distinct Medicines**: Count of distinct pharmaceutical formulations.
- **Low-Stock Alert**: Items where `stock <= min_threshold` and unexpired.
- **Out-of-Stock Alert**: Items with 0 units remaining.
- **Expired Medicines Alert**: Items where `expiry_date < today`.
- **Nearing Expiry (30d)**: Items approaching expiration within the next 30 days.
- **Pending Prescriptions**: Prescriptions awaiting pharmacist review and dispensing.
- **Dispensed Today**: Prescriptions successfully fulfilled during today's shift.
- **Audit Log**: Chronological trail of recent stock transactions (`StockTransaction`).

---

## 3. Medicine Management (Full CRUD)
Pharmacy staff can:
- **Browse & Search**: Filter catalog by trade name, category, dosage form, supplier, or batch number.
- **Add New Medication**: Input trade name, category, dosage form, strength, initial stock, low-stock threshold, unit price, expiry date, batch number, supplier, and description (`AddMedicineModal`).
- **Edit Medication**: Modify unit pricing, reorder thresholds, formulation details, or supplier contacts.
- **Delete Medication**: Safely delete medications, with referential integrity protection blocking deletion if linked to active prescriptions.
- **Status Badges**: Automatic visual indicators for `In stock`, `Low stock`, `Out of stock`, and `Expired`.

---

## 4. Stock Management & Movements
- **Stock Addition (Restock)**: Receive new pharmaceutical shipments, incrementing inventory balances and logging a `RESTOCK` audit transaction.
- **Stock Deduction**: Manually adjust stock for shrinkage or dispensary transfers with strict validation preventing negative balances.
- **Audit Logging (`StockTransaction`)**: Every change stores:
  - Timestamp.
  - Medicine ID and name.
  - Transaction type (`RESTOCK`, `DISPENSED`, `ADJUSTMENT`, `EXPIRED_REMOVAL`).
  - Quantity changed (`+` or `-`).
  - Balance after update.
  - Reference number (e.g. `Prescription RX-2025-0101` or `PO-9912`).
  - Responsible staff member.

---

## 5. Prescription Fulfillment & Dispensing Workflow
1. Pharmacy staff navigates to the **Prescription Fulfillment** tab.
2. The interface lists incoming prescriptions with:
   - Prescription Number (`RX-XXXX`).
   - Patient Name & ID.
   - Prescribing Doctor & Specialization.
   - Prescribed medications, dosages, frequencies, and required quantities.
   - Real-time stock status for each prescribed item.
3. **Stock Safety Verification**:
   - The system checks whether warehouse stock is sufficient for every item on the prescription.
   - If any medication is out of stock or insufficient, the "Dispense" action warns the pharmacist and blocks execution.
4. **Atomic Dispensing Execution**:
   - The transaction executes inside Django's `transaction.atomic()` with row-level database locking (`select_for_update`).
   - Verifies the prescription is not already in `Dispensed` status to strictly prevent duplicate deductions.
   - Deducts the prescribed quantity from `Medicine.stock`.
   - Records an immutable `StockTransaction` of type `DISPENSED`.
   - Marks the prescription as `Dispensed` with timestamp and dispensing pharmacist identity.

---

## 6. Frontend Components & Pages
- **`PharmacyPortal` (`frontend/src/components/PharmacyPortal.js`)**:
  - `pharmacy-banner`: Dispensary branch status and operational badge.
  - `reception-stats`: Live metrics card grid (Available stock, Low stock count, Pending prescriptions, Dispensed today).
  - Sub-navigation tabs:
    1. *Inventory Management*: Complete catalog table with category & status filters, restock buttons, edit/delete actions.
    2. *Prescription Fulfillment*: Clinical dispensary orders with real-time stock availability verification and one-click atomic dispensing.
    3. *Stock Movement History*: Chronological audit table of stock transactions.
- **`AddMedicineModal` (`frontend/src/components/AddMedicineModal.js`)**: Comprehensive form modal for catalog additions and edits.
- **`RestockModal` (`frontend/src/components/RestockModal.js`)**: Quick stock adjustment dialog with quantity increment/decrement, transaction reference, and audit reason inputs.

---

## 7. Backend API Endpoints

| Method | Endpoint | Description | Allowed Roles |
|---|---|---|---|
| `GET` | `/api/pharmacy/dashboard/` | Real-time calculated inventory metrics & audit log | Pharmacist, Admin |
| `GET` | `/api/medicines/` | Filterable catalog with search, category, and status filters | Pharmacist, Doctor, Admin |
| `POST` | `/api/medicines/` | Register new medication into catalog | Pharmacist, Admin |
| `GET` | `/api/medicines/<id>/` | View medication details and stock transaction history | Pharmacist, Doctor, Admin |
| `PUT` | `/api/medicines/<id>/` | Update medication attributes | Pharmacist, Admin |
| `DELETE` | `/api/medicines/<id>/` | Remove medication if not in pending prescriptions | Pharmacist, Admin |
| `POST` | `/api/medicines/<id>/stock/` | Adjust stock balance (`ADD` or `DEDUCT`) | Pharmacist, Admin |
| `GET` | `/api/pharmacy/prescriptions/` | List all prescriptions with status and patient info | Pharmacist, Doctor, Admin |
| `POST` | `/api/pharmacy/prescriptions/<id>/fulfill/` | Atomically dispense prescription and deduct stock | Pharmacist, Admin |

---

## 8. Database Models & Relationships
- **`Medicine` (`backend/hospital/models.py`)**:
  - `name`, `category`, `detail`, `description`, `dosage_form`, `strength`
  - `stock`: `IntegerField(default=0)`
  - `min_threshold`: `IntegerField(default=40)`
  - `unit_price`: `DecimalField(max_digits=10, decimal_places=2)`
  - `expiry_date`: `DateField`
  - `batch_number`, `supplier`: `CharField`
- **`StockTransaction` (`backend/hospital/models.py`)**:
  - `medicine`: `ForeignKey(Medicine, on_delete=CASCADE, related_name='transactions')`
  - `transaction_type`: `CharField` (`RESTOCK`, `DISPENSED`, `ADJUSTMENT`, `EXPIRED_REMOVAL`)
  - `quantity_changed`: `IntegerField`
  - `balance_after`: `IntegerField`
  - `reference`: `CharField`
  - `user`: `ForeignKey(UserProfile, null=True, on_delete=SET_NULL)`
  - `notes`: `TextField`
- **`Prescription` & `PrescriptionItem`**:
  - Direct integration linking doctor-issued items to `Medicine` inventory records.

---

## 9. Authentication & Permissions
- Enforced role: `pharmacist`.
- Authenticated via token or `X-User-Role: pharmacist` and `X-User-Id` headers.
- Backend RBAC prevents unauthorized non-pharmacy roles (e.g. receptionists) from dispensing medications or modifying warehouse stock.

---

## 10. Current Implementation & Testing Status
- **Backend APIs & Database**: **Implemented & Tested** (100% test pass rate in `backend/hospital/tests.py`).
- **Frontend Portal & Components**: **Implemented & Tested** (Unit tests passing in `frontend/src/App.test.js`).
- **Production Build**: **Verified & Passing** (Compiled clean with zero errors/warnings).
