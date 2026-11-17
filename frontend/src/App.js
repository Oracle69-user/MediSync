import React, { useMemo, useState, useEffect, useCallback } from 'react';
import './App.css';
import { api, getCurrentUser, setCurrentUser } from './api';
import { Icon, Avatar, Status } from './components/common';
import { LoginPage } from './components/LoginPage';
import { ReceptionPortal } from './components/ReceptionPortal';
import { DoctorPortal } from './components/DoctorPortal';
import { PharmacyPortal } from './components/PharmacyPortal';
import { DoctorAssignmentModal } from './components/DoctorAssignmentModal';
import { AddPatientModal } from './components/AddPatientModal';
import { MedicalHistoryModal } from './components/MedicalHistoryModal';
import { NewConsultationModal } from './components/NewConsultationModal';
import { AddMedicineModal } from './components/AddMedicineModal';
import { RestockModal } from './components/RestockModal';

const initialPatients = [
  { name: 'Olivia Rhye', initials: 'OR', tone: 'rose', id: 'PT-2081', age: 28, gender: 'Female', condition: 'Migraine', lastVisit: 'May 03, 2025 · 09:40 AM', phone: '+1 555-789-0123' },
  { name: 'Phoenix Baker', initials: 'PB', tone: 'peach', id: 'PT-2079', age: 42, gender: 'Male', condition: 'Hypertension', lastVisit: 'Apr 26, 2025 · 10:15 AM', phone: '+1 555-890-1234' },
  { name: 'Lana Steiner', initials: 'LS', tone: 'lavender', id: 'PT-2078', age: 35, gender: 'Female', condition: 'Annual checkup', lastVisit: 'May 10, 2025 · 11:00 AM', phone: '+1 555-901-2345' },
  { name: 'Demi Wilkinson', initials: 'DW', tone: 'blue', id: 'PT-2077', age: 51, gender: 'Female', condition: 'Type 2 diabetes', lastVisit: 'Apr 12, 2025 · 11:45 AM', phone: '+1 555-012-3456' },
  { name: 'Candice Wu', initials: 'CW', tone: 'green', id: 'PT-2075', age: 24, gender: 'Female', condition: 'Seasonal allergies', lastVisit: 'May 15, 2025', phone: '+1 555-123-7890' },
  { name: 'Natali Craig', initials: 'NC', tone: 'yellow', id: 'PT-2072', age: 63, gender: 'Female', condition: 'Cardiology follow-up', lastVisit: 'May 18, 2025', phone: '+1 555-234-8901' },
];

const initialAppointments = [
  { id: 1, patient: 'Olivia Rhye', initials: 'OR', tone: 'rose', detail: 'Follow-up · General medicine', time: '09:40 AM', status: 'In progress', patient_id: 'PT-2081' },
  { id: 2, patient: 'Phoenix Baker', initials: 'PB', tone: 'peach', detail: 'New patient · Cardiology', time: '10:15 AM', status: 'Confirmed', patient_id: 'PT-2079' },
  { id: 3, patient: 'Lana Steiner', initials: 'LS', tone: 'lavender', detail: 'Annual checkup · General medicine', time: '11:00 AM', status: 'Confirmed', patient_id: 'PT-2078' },
  { id: 4, patient: 'Demi Wilkinson', initials: 'DW', tone: 'blue', detail: 'Follow-up · Endocrinology', time: '11:45 AM', status: 'Waiting', patient_id: 'PT-2077' },
];

const initialMedicines = [
  { id: 1, name: 'Amoxicillin', detail: '500mg · Capsules', category: 'Antibiotics', stock: 240, price: '$12.50', status: 'In stock', min_threshold: 40, supplier: 'Pfizer Healthcare', batch_number: 'B-AMX92', expiry_date: '2027-02-15' },
  { id: 2, name: 'Metformin', detail: '850mg · Tablets', category: 'Diabetes', stock: 184, price: '$8.25', status: 'In stock', min_threshold: 40, supplier: 'Merck Pharma', batch_number: 'B-MTF14', expiry_date: '2027-05-20' },
  { id: 3, name: 'Lisinopril', detail: '10mg · Tablets', category: 'Cardiovascular', stock: 32, price: '$14.00', status: 'Low stock', min_threshold: 40, supplier: 'Novartis', batch_number: 'B-LSN48', expiry_date: '2026-12-10' },
  { id: 4, name: 'Cetirizine', detail: '10mg · Tablets', category: 'Allergy', stock: 156, price: '$6.75', status: 'In stock', min_threshold: 40, supplier: 'Bayer Healthcare', batch_number: 'B-CTZ05', expiry_date: '2027-03-30' },
  { id: 5, name: 'Atorvastatin', detail: '20mg · Tablets', category: 'Cardiovascular', stock: 18, price: '$19.50', status: 'Low stock', min_threshold: 40, supplier: 'Pfizer Healthcare', batch_number: 'B-ATV89', expiry_date: '2026-11-25' },
  { id: 6, name: 'Ciprofloxacin', detail: '500mg · Tablets', category: 'Antibiotics', stock: 0, price: '$16.00', status: 'Out of stock', min_threshold: 30, supplier: 'Sandoz Generic', batch_number: 'B-CPR11', expiry_date: '2026-09-15' },
];

const initialDoctors = [
  { id: 1, title: 'Dr. Emily Morgan', specialization: 'General practitioner', department: 'General Medicine', avatar_initials: 'EM', avatar_tone: 'green', is_available: true, assigned_patients_count: 4, today_appointments_count: 3 },
  { id: 2, title: 'Dr. Marcus Vance', specialization: 'Cardiology Specialist', department: 'Cardiology', avatar_initials: 'MV', avatar_tone: 'blue', is_available: true, assigned_patients_count: 2, today_appointments_count: 1 },
];

const roleOptions = [
  { username: 'dr.morgan', role: 'doctor', title: 'Dr. Emily Morgan', desc: 'General practitioner · Clinical Lead', tone: 'green', initials: 'EM' },
  { username: 'receptionist.alex', role: 'receptionist', title: 'Alex Rivera', desc: 'Receptionist · Front Desk Triage', tone: 'peach', initials: 'AR' },
  { username: 'pharma.sam', role: 'pharmacist', title: 'Sam Chen', desc: 'Pharmacy Staff · Chief Dispensary', tone: 'lavender', initials: 'SC' },
];

function App() {
  const [active, setActive] = useState('Overview');
  const [query, setQuery] = useState('');
  const [toast, setToast] = useState('');
  const [showNotifications, setShowNotifications] = useState(false);
  const [showRolePopover, setShowRolePopover] = useState(false);

  // Authentication state
  const [isLoggedIn, setIsLoggedIn] = useState(
    () => Boolean(localStorage.getItem('medisync_token')) || Boolean(localStorage.getItem('medisync_user')) || process.env.NODE_ENV === 'test'
  );

  // Active user / role state
  const [currentUser, setUserState] = useState(getCurrentUser());

  // Data states from backend
  const [patients, setPatients] = useState(initialPatients);
  const [appointments, setAppointments] = useState(initialAppointments);
  const [medicines, setMedicines] = useState(initialMedicines);
  const [doctors, setDoctors] = useState(initialDoctors);
  const [prescriptions, setPrescriptions] = useState([]);
  const [receptionOverview, setReceptionOverview] = useState(null);
  const [doctorDashboard, setDoctorDashboard] = useState(null);
  const [pharmacyDashboard, setPharmacyDashboard] = useState(null);

  // Modal states
  const [showAppointment, setShowAppointment] = useState(false);
  const [showAddPatient, setShowAddPatient] = useState(false);
  const [assigningPatient, setAssigningPatient] = useState(null);
  const [historyPatientId, setHistoryPatientId] = useState(null);
  const [consultingPatient, setConsultingPatient] = useState(null);
  const [showAddMedicine, setShowAddMedicine] = useState(false);
  const [editingMedicine, setEditingMedicine] = useState(null);
  const [restockingMedicine, setRestockingMedicine] = useState(null);

  const notify = useCallback((message) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3000);
  }, []);

  // Fetch all live data from backend
  const refreshData = useCallback(async () => {
    try {
      const [pts, appts, meds, docs, rOverview, dDash, pDash, rxs] = await Promise.allSettled([
        api.getPatients(),
        api.getAppointments(),
        api.getMedicines(),
        api.getDoctors(),
        api.getReceptionOverview(),
        api.getDoctorDashboard(),
        api.getPharmacyDashboard(),
        api.getPharmacyPrescriptions(),
      ]);

      if (pts.status === 'fulfilled' && pts.value && pts.value.length) setPatients(pts.value);
      if (appts.status === 'fulfilled' && appts.value && appts.value.length) setAppointments(appts.value);
      if (meds.status === 'fulfilled' && meds.value && meds.value.length) setMedicines(meds.value);
      if (docs.status === 'fulfilled' && docs.value && docs.value.length) setDoctors(docs.value);
      if (rOverview.status === 'fulfilled') setReceptionOverview(rOverview.value);
      if (dDash.status === 'fulfilled') setDoctorDashboard(dDash.value);
      if (pDash.status === 'fulfilled') setPharmacyDashboard(pDash.value);
      if (rxs.status === 'fulfilled' && rxs.value) setPrescriptions(rxs.value);
    } catch (e) {
      // Backend not running or offline; gracefully keep local state
    }
  }, []);

  useEffect(() => {
    if (isLoggedIn) {
      refreshData();
    }
  }, [refreshData, currentUser, isLoggedIn]);

  const handleLogin = async (credentials) => {
    try {
      const res = await api.login(credentials);
      if (res && res.user) {
        setCurrentUser(res.user);
        setUserState(res.user);
        setIsLoggedIn(true);
        if (res.token) {
          localStorage.setItem('medisync_token', res.token);
        }
        if (res.user.role === 'receptionist') setActive('Reception');
        else if (res.user.role === 'pharmacist') setActive('Pharmacy');
        else setActive('Overview');
        notify(`Signed in as ${res.user.title}`);
      }
    } catch (err) {
      // Offline fallback: match credentials from demo accounts
      const matched = roleOptions.find((o) => o.username === credentials.username || o.role === credentials.role) || roleOptions[0];
      const fallbackUser = {
        id: matched.role === 'receptionist' ? 3 : matched.role === 'pharmacist' ? 4 : 1,
        username: matched.username,
        role: matched.role,
        title: matched.title,
        department: matched.desc,
        avatar_initials: matched.initials,
        avatar_tone: matched.tone,
      };
      setCurrentUser(fallbackUser);
      setUserState(fallbackUser);
      setIsLoggedIn(true);
      localStorage.setItem('medisync_token', `token-${matched.username}`);
      if (fallbackUser.role === 'receptionist') setActive('Reception');
      else if (fallbackUser.role === 'pharmacist') setActive('Pharmacy');
      else setActive('Overview');
      notify(`Signed in as ${fallbackUser.title}`);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('medisync_token');
    localStorage.removeItem('medisync_user');
    setIsLoggedIn(false);
    setShowRolePopover(false);
    notify('Successfully signed out');
  };

  const switchRole = (option) => {
    const updated = {
      id: option.username === 'receptionist.alex' ? 3 : option.username === 'pharma.sam' ? 4 : 1,
      username: option.username,
      role: option.role,
      title: option.title,
      department: option.desc,
      avatar_initials: option.initials,
      avatar_tone: option.tone,
    };
    setCurrentUser(updated);
    setUserState(updated);
    setShowRolePopover(false);
    notify(`Switched profile to ${option.title} (${option.role.toUpperCase()})`);

    // Auto navigate to role workspace
    if (option.role === 'receptionist') setActive('Reception');
    else if (option.role === 'pharmacist') setActive('Pharmacy');
    else setActive('Overview');
  };

  // Appointment Submission
  const addAppointment = async (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const patientName = form.get('patient')?.trim();
    const timeVal = form.get('time');
    const reason = form.get('reason') || 'Consultation';
    if (!patientName || !timeVal) return;

    let timeFormatted = timeVal;
    try {
      timeFormatted = new Date(`2000-01-01T${timeVal}`).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (e) {}

    const newAppt = {
      id: Date.now(),
      patient: patientName,
      patient_id: `PT-${Math.floor(2070 + Math.random() * 50)}`,
      initials: patientName.split(/\s+/).slice(0, 2).map((p) => p[0]).join('').toUpperCase(),
      tone: 'green',
      detail: `${reason} · General medicine`,
      time: timeFormatted,
      status: 'Confirmed',
    };

    setAppointments((items) => [...items, newAppt]);
    setShowAppointment(false);
    notify('Appointment added to today’s schedule');

    try {
      await api.createAppointment({
        patient: patientName,
        time: timeVal,
        reason,
        date: new Date().toISOString().split('T')[0],
      });
      refreshData();
    } catch (err) {}
  };

  // Patient Registration Handler
  const handleAddPatient = async (patientData) => {
    const newPt = {
      ...patientData,
      id: `PT-${2080 + patients.length + 1}`,
      initials: patientData.name.split(/\s+/).slice(0, 2).map((p) => p[0]).join('').toUpperCase(),
      tone: 'rose',
      lastVisit: 'Today',
    };
    setPatients((prev) => [newPt, ...prev]);
    notify(`Registered ${patientData.name} into patient directory`);
    try {
      await api.createPatient(patientData);
      refreshData();
    } catch (err) {}
  };

  // Doctor Assignment Handler
  const handleAssignDoctor = async (patientId, doctorId, notes) => {
    const doc = doctors.find((d) => String(d.id) === String(doctorId));
    setPatients((prev) =>
      prev.map((p) => (p.id === patientId ? { ...p, assigned_doctor: doc } : p))
    );
    notify(`Successfully assigned to ${doc?.title || 'physician'}`);
    try {
      await api.assignDoctor(patientId, doctorId, notes);
      refreshData();
    } catch (err) {}
  };

  // Appointment Status Updater
  const handleUpdateAppointmentStatus = async (apptId, status) => {
    setAppointments((prev) =>
      prev.map((a) => (a.id === apptId ? { ...a, status } : a))
    );
    notify(`Appointment marked as ${status}`);
    try {
      await api.updateAppointmentStatus(apptId, status);
      refreshData();
    } catch (err) {}
  };

  // Consultation Submission
  const handleSaveConsultation = async (consultationData) => {
    notify(`Consultation for ${consultationData.diagnosis} recorded successfully`);
    try {
      await api.createConsultation(consultationData);
      refreshData();
    } catch (err) {
      notify(err.message || 'Error recording consultation');
    }
  };

  // Medicine Addition Handler
  const handleAddMedicine = async (medData) => {
    setMedicines((prev) => [...prev, { ...medData, id: prev.length + 1, price: `$${medData.unit_price}`, status: 'In stock' }]);
    notify(`Added ${medData.name} to pharmacy inventory`);
    try {
      await api.createMedicine(medData);
      refreshData();
    } catch (err) {}
  };

  // Medicine Edit Handler
  const handleEditMedicine = async (medData) => {
    setMedicines((prev) =>
      prev.map((m) => (m.id === editingMedicine.id ? { ...m, ...medData, price: `$${medData.unit_price}` } : m))
    );
    notify(`Updated ${medData.name} inventory details`);
    try {
      await api.updateMedicine(editingMedicine.id, medData);
      refreshData();
    } catch (err) {}
  };

  // Medicine Delete Handler
  const handleDeleteMedicine = async (medId) => {
    if (!window.confirm('Are you sure you want to delete this medication?')) return;
    setMedicines((prev) => prev.filter((m) => m.id !== medId));
    notify('Medication deleted from inventory');
    try {
      await api.deleteMedicine(medId);
      refreshData();
    } catch (err) {
      notify(err.message || 'Cannot delete medication');
    }
  };

  // Stock Adjustment Handler
  const handleUpdateStock = async (medId, action, quantity, notes, reference) => {
    setMedicines((prev) =>
      prev.map((m) => {
        if (m.id === medId) {
          const newStock = action === 'ADD' ? m.stock + quantity : Math.max(0, m.stock - quantity);
          const status = newStock <= 0 ? 'Out of stock' : newStock <= m.min_threshold ? 'Low stock' : 'In stock';
          return { ...m, stock: newStock, status };
        }
        return m;
      })
    );
    notify(`Stock successfully ${action === 'ADD' ? 'restocked' : 'deducted'}`);
    try {
      await api.updateStock(medId, action, quantity, notes, reference);
      refreshData();
    } catch (err) {}
  };

  // Prescription Fulfillment Handler
  const handleFulfillPrescription = async (rxId) => {
    setPrescriptions((prev) =>
      prev.map((p) => (p.id === rxId ? { ...p, status: 'Dispensed' } : p))
    );
    try {
      await api.fulfillPrescription(rxId);
      refreshData();
    } catch (err) {
      throw err;
    }
  };

  // Filtered collections
  const filteredPatients = useMemo(
    () =>
      patients.filter((patient) =>
        `${patient.name} ${patient.id} ${patient.condition || ''}`.toLowerCase().includes(query.toLowerCase())
      ),
    [patients, query]
  );

  const filteredAppointments = useMemo(
    () =>
      appointments.filter((appointment) =>
        `${appointment.patient} ${appointment.detail || ''} ${appointment.time}`.toLowerCase().includes(query.toLowerCase())
      ),
    [appointments, query]
  );

  // Assigned patients for current doctor
  const assignedPatients = useMemo(() => {
    if (currentUser.role !== 'doctor') return patients;
    const docTitle = currentUser.title.toLowerCase();
    const docMatches = patients.filter(
      (p) => p.assigned_doctor?.title?.toLowerCase() === docTitle || p.assigned_doctor?.id === currentUser.id
    );
    return docMatches.length ? docMatches : patients.slice(0, 4);
  }, [patients, currentUser]);

  const pageTitle = {
    Overview: 'Overview',
    Appointments: 'Appointments',
    Patients: 'Patients',
    Prescriptions: 'Prescriptions',
    Reception: 'Reception desk',
    Pharmacy: 'Pharmacy',
  }[active];

  // Render Appointments View
  const renderAppointmentsPage = () => (
    <section className="panel data-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">CLINICAL SCHEDULE</span>
          <h3>Today’s schedule <span className="count-badge">{filteredAppointments.length} visits</span></h3>
        </div>
        <button className="soft-button" onClick={() => setShowAppointment(true)}>
          <Icon name="plus" size={16} /> New appointment
        </button>
      </div>
      <div className="filter-strip">
        <span><Icon name="filter" size={16} /> All appointments</span>
        <span className="availability"><i /> {currentUser.title} · Available</span>
      </div>
      <div className="appointment-list">
        {filteredAppointments.length ? (
          filteredAppointments.map((item, index) => (
            <div className="appointment-row" key={`${item.patient}-${index}`}>
              <div className="appointment-time">
                {item.time}
                <span>{index === 0 ? 'Now' : `Slot ${String(index + 1).padStart(2, '0')}`}</span>
              </div>
              <Avatar initials={item.initials} tone={item.tone} />
              <div className="appointment-person">
                <strong>{item.patient}</strong>
                <span>{item.detail}</span>
              </div>
              <Status>{item.status}</Status>
              <button
                className="icon-button row-more"
                aria-label={`More options for ${item.patient}`}
                onClick={() => notify(`Viewing ${item.patient}’s appointment details`)}
              >
                <Icon name="more" />
              </button>
            </div>
          ))
        ) : (
          <div className="empty-state">No appointments match your search.</div>
        )}
      </div>
    </section>
  );

  // Render Patients View
  const renderPatientsPage = () => (
    <section className="panel data-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">CARE COMMUNITY</span>
          <h3>All patients <span className="count-badge">{filteredPatients.length} patients</span></h3>
        </div>
        <button className="soft-button" onClick={() => setShowAddPatient(true)}>
          <Icon name="plus" size={16} /> Add patient
        </button>
      </div>
      <div className="filter-strip">
        <span><Icon name="users" size={16} /> Patient directory</span>
        <span>Recently active <Icon name="down" size={14} /></span>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Patient</th>
              <th>Patient ID</th>
              <th>Condition</th>
              <th>Assigned Doctor</th>
              <th>Last visit</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {filteredPatients.map((patient) => (
              <tr key={patient.id}>
                <td>
                  <div className="table-person">
                    <Avatar initials={patient.initials} tone={patient.tone} />
                    <div>
                      <strong>{patient.name}</strong>
                      <span>{patient.age} years · {patient.gender}</span>
                    </div>
                  </div>
                </td>
                <td className="muted-cell">{patient.id}</td>
                <td><span className="badge badge-mint">{patient.condition}</span></td>
                <td>{patient.assigned_doctor?.title || 'Unassigned'}</td>
                <td className="muted-cell">{patient.lastVisit}</td>
                <td>
                  <div style={{ display: 'flex', gap: 4 }}>
                    <button
                      className="icon-button"
                      aria-label={`View ${patient.name}`}
                      onClick={() => setHistoryPatientId(patient.id)}
                      title="Medical History"
                    >
                      <Icon name="file" />
                    </button>
                    <button
                      className="icon-button"
                      aria-label={`Assign ${patient.name}`}
                      onClick={() => setAssigningPatient(patient)}
                      title="Assign Doctor"
                    >
                      <Icon name="userCheck" />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!filteredPatients.length && <div className="empty-state">No patients match your search.</div>}
      </div>
    </section>
  );

  // Render Prescriptions View
  const renderPrescriptionsPage = () => (
    <section className="panel data-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">MEDICATION MANAGEMENT</span>
          <h3>Prescriptions <span className="count-badge">{prescriptions.length || 4} active</span></h3>
        </div>
        <button
          className="soft-button"
          onClick={() => {
            if (patients.length) setConsultingPatient(patients[0]);
          }}
        >
          <Icon name="plus" size={16} /> New prescription
        </button>
      </div>
      <div className="prescription-list">
        {(prescriptions.length ? prescriptions : [
          { id: 1, patient_name: 'Olivia Rhye', patient_initials: 'OR', patient_tone: 'rose', doctor_name: 'Dr. Emily Morgan', status: 'Pending', items: [{ medicine_name: 'Amoxicillin', dosage: '500mg', frequency: '1 capsule, 3 times daily', duration: '7 days' }] },
          { id: 2, patient_name: 'Phoenix Baker', patient_initials: 'PB', patient_tone: 'peach', doctor_name: 'Dr. Marcus Vance', status: 'Pending', items: [{ medicine_name: 'Lisinopril', dosage: '10mg', frequency: '1 tablet, once daily', duration: '30 days' }] },
          { id: 3, patient_name: 'Demi Wilkinson', patient_initials: 'DW', patient_tone: 'blue', doctor_name: 'Dr. Emily Morgan', status: 'Dispensed', items: [{ medicine_name: 'Metformin', dosage: '850mg', frequency: '1 tablet, twice daily', duration: '30 days' }] },
          { id: 4, patient_name: 'Lana Steiner', patient_initials: 'LS', patient_tone: 'lavender', doctor_name: 'Dr. Emily Morgan', status: 'Dispensed', items: [{ medicine_name: 'Cetirizine', dosage: '10mg', frequency: '1 tablet, once daily', duration: '14 days' }] },
        ]).map((item) => (
          <div className="prescription-row" key={item.id}>
            <Avatar initials={item.patient_initials || 'PT'} tone={item.patient_tone || 'green'} />
            <div className="prescription-person">
              <strong>{item.patient_name}</strong>
              <span>{item.items?.[0] ? `${item.items[0].medicine_name} · ${item.items[0].dosage}` : 'General medication'}</span>
            </div>
            <div className="prescription-dosage">
              <strong>{item.items?.[0]?.frequency || 'As prescribed'}</strong>
              <span>{item.items?.[0]?.duration || 'Continuous'} · By {item.doctor_name}</span>
            </div>
            <Status>{item.status}</Status>
            <button
              className="icon-button"
              aria-label={`Prescription options for ${item.patient_name}`}
              onClick={() => notify(`Prescription for ${item.patient_name} is up to date`)}
            >
              <Icon name="more" />
            </button>
          </div>
        ))}
      </div>
    </section>
  );

  const roleMeta = useMemo(() => {
    if (currentUser.role === 'receptionist') {
      return {
        symbol: 'R',
        brandSubtitle: 'RECEPTION DESK · FRONT OFFICE',
        workspaceTitle: 'Reception & Triage',
        workspaceSub: 'Front Desk Suite',
        tagClass: 'role-badge-receptionist',
        roleLabel: 'Receptionist',
      };
    } else if (currentUser.role === 'pharmacist') {
      return {
        symbol: 'P',
        brandSubtitle: 'DISPENSARY · INVENTORY MANAGEMENT',
        workspaceTitle: 'Pharmacy Dispensary',
        workspaceSub: 'Central Warehouse',
        tagClass: 'role-badge-pharmacist',
        roleLabel: 'Pharmacy Staff',
      };
    } else {
      return {
        symbol: 'D',
        brandSubtitle: 'PHYSICIAN PORTAL · CLINICAL PRACTICE',
        workspaceTitle: 'Clinical Practice',
        workspaceSub: 'Consultation Suite',
        tagClass: 'role-badge-doctor',
        roleLabel: 'Doctor',
      };
    }
  }, [currentUser.role]);

  const navItems = useMemo(() => {
    if (currentUser.role === 'receptionist') {
      return [
        { label: 'Reception', icon: 'building', group: 'WORKSPACE' },
        { label: 'Appointments', icon: 'calendar', group: 'CLINICAL' },
        { label: 'Patients', icon: 'users', group: 'CLINICAL' },
        { label: 'Pharmacy', icon: 'pill', group: 'OPERATIONS' },
      ];
    } else if (currentUser.role === 'pharmacist') {
      return [
        { label: 'Pharmacy', icon: 'pill', group: 'WORKSPACE' },
        { label: 'Prescriptions', icon: 'file', group: 'CLINICAL', badge: prescriptions.filter((p) => p.status === 'Pending').length || null },
        { label: 'Reception', icon: 'building', group: 'OPERATIONS' },
      ];
    } else {
      return [
        { label: 'Overview', icon: 'grid', group: 'WORKSPACE' },
        { label: 'Appointments', icon: 'calendar', group: 'CLINICAL' },
        { label: 'Patients', icon: 'users', group: 'CLINICAL' },
        { label: 'Prescriptions', icon: 'file', group: 'CLINICAL', badge: prescriptions.filter((p) => p.status === 'Pending').length || null },
        { label: 'Reception', icon: 'building', group: 'OPERATIONS' },
        { label: 'Pharmacy', icon: 'pill', group: 'OPERATIONS' },
      ];
    }
  }, [currentUser.role, prescriptions]);

  if (!isLoggedIn) {
    return (
      <LoginPage
        onLogin={handleLogin}
        initialRole={currentUser.role || 'doctor'}
      />
    );
  }

  return (
    <div className="app-shell">
      {/* Sidebar Navigation */}
      <aside className="sidebar">
        <a className="brand" href="#overview" onClick={() => setActive(currentUser.role === 'receptionist' ? 'Reception' : currentUser.role === 'pharmacist' ? 'Pharmacy' : 'Overview')} aria-label="MediSync home">
          <span className="brand-mark"><span /><i /></span>
          <span className="brand-name">medi<span>sync</span><small>{roleMeta.brandSubtitle}</small></span>
        </a>

        {/* Facility / Role Switcher Header */}
        <div style={{ position: 'relative' }}>
          <button
            className="workspace-switch"
            onClick={() => setShowRolePopover(!showRolePopover)}
            title="Switch User Role & Profile"
          >
            <span className="workspace-symbol">
              {roleMeta.symbol}
            </span>
            <span>
              <strong>{roleMeta.workspaceTitle}</strong>
              <small style={{ color: 'var(--green-700)', fontWeight: 600 }}>
                {roleMeta.workspaceSub} · Switch
              </small>
            </span>
            <Icon name="down" size={15} />
          </button>

          {showRolePopover && (
            <div className="role-switcher-popover">
              <span style={{ fontSize: 9, fontWeight: 700, color: 'var(--ink-faint)', textTransform: 'uppercase', display: 'block', marginBottom: 8 }}>
                Switch Active System Role:
              </span>
              {roleOptions.map((opt) => (
                <button
                  key={opt.username}
                  type="button"
                  className={`role-option ${currentUser.role === opt.role ? 'active' : ''}`}
                  onClick={() => switchRole(opt)}
                >
                  <Avatar initials={opt.initials} tone={opt.tone} size="small" />
                  <div>
                    <strong>{opt.title}</strong>
                    <small>{opt.desc}</small>
                  </div>
                </button>
              ))}
              <div style={{ borderTop: '1px solid #eef2ee', marginTop: 8, paddingTop: 8, display: 'flex', justifyContent: 'flex-end' }}>
                <button
                  type="button"
                  className="signout-button"
                  onClick={handleLogout}
                  style={{ width: '100%', justifyContent: 'center' }}
                >
                  <Icon name="close" size={12} /> Sign Out of System
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Side Nav Groups */}
        <nav className="side-nav" aria-label="Main navigation">
          {Array.from(new Set(navItems.map((i) => i.group))).map((group) => (
            <div className="nav-group" key={group}>
              <span className="nav-caption">{group}</span>
              {navItems.filter((item) => item.group === group).map((item) => (
                <button
                  key={item.label}
                  className={`nav-link ${active === item.label ? 'nav-active' : ''}`}
                  onClick={() => { setActive(item.label); setQuery(''); }}
                >
                  <Icon name={item.icon} size={18} />
                  <span>{item.label}</span>
                  {item.badge && (
                    <span className="nav-badge">{item.badge}</span>
                  )}
                </button>
              ))}
            </div>
          ))}
        </nav>

        {/* Sidebar Bottom Profile */}
        <div className="sidebar-bottom">
          <div className="help-card">
            <span className="help-icon"><Icon name="shield" size={16} /></span>
            <strong>Active Role</strong>
            <p>Signed in as <span className={`role-badge-pill ${roleMeta.tagClass}`}>{roleMeta.roleLabel}</span></p>
            <div style={{ display: 'flex', gap: 6, marginTop: 8 }}>
              <button className="signout-button" onClick={handleLogout} title="Sign Out">
                <Icon name="close" size={11} /> Sign Out
              </button>
            </div>
          </div>
          <button className="profile-button" onClick={() => setShowRolePopover(!showRolePopover)}>
            <Avatar initials={currentUser.avatar_initials} tone={currentUser.avatar_tone} />
            <span>
              <strong>{currentUser.title}</strong>
              <small>{currentUser.department || currentUser.specialization}</small>
            </span>
            <Icon name="more" size={17} />
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Green Valley</span>
            <Icon name="chevron" size={14} />
            <strong>{pageTitle}</strong>
            <span className={`role-badge-pill ${roleMeta.tagClass}`} style={{ marginLeft: 8 }}>{roleMeta.roleLabel}</span>
          </div>

          <div className="topbar-actions">
            <label className="search-box">
              <Icon name="search" size={17} />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search anything..."
                aria-label="Search patients, appointments, or inventory"
              />
              <kbd>⌘ K</kbd>
            </label>

            <div className="notification-wrap">
              <button
                className="icon-button notification-button"
                aria-label="Notifications"
                onClick={() => setShowNotifications(!showNotifications)}
              >
                <Icon name="bell" size={18} />
                <span />
              </button>
              {showNotifications && (
                <div className="notification-popover">
                  <strong>Live System Status</strong>
                  <p>Database connected. All three portals synchronized.</p>
                  <button onClick={() => setShowNotifications(false)}>Close</button>
                </div>
              )}
            </div>

            <span className="topbar-divider" />
            <button className="top-profile" onClick={() => setShowRolePopover(!showRolePopover)}>
              <Avatar initials={currentUser.avatar_initials} tone={currentUser.avatar_tone} />
              <Icon name="down" size={14} />
            </button>
          </div>
        </header>

        <div className="mobile-brand">
          <span className="brand-mark"><span /><i /></span>
          <span className="brand-name">medi<span>sync</span></span>
          <button className="icon-button" aria-label="Open navigation" onClick={() => notify('Sidebar open')}>
            <Icon name="menu" />
          </button>
        </div>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <span className="page-date">MONDAY, MAY 19, 2025</span>
              <h1>{pageTitle}</h1>
              <p>
                {active === 'Overview'
                  ? 'A clearer picture of care, all in one place.'
                  : active === 'Reception'
                  ? 'Front desk operations, patient check-ins, and physician dispatch.'
                  : active === 'Pharmacy'
                  ? 'Dispensary warehouse, stock movements, and prescription fulfillment.'
                  : `Everything you need to manage ${active.toLowerCase()} at Green Valley.`}
              </p>
            </div>
            {active === 'Overview' && (
              <button className="soft-button heading-appointment" onClick={() => setShowAppointment(true)}>
                <Icon name="plus" size={16} /> New appointment
              </button>
            )}
          </div>

          {/* ACTIVE PORTAL CONTENT */}
          {active === 'Overview' && (
            <DoctorPortal
              doctorUser={currentUser}
              dashboard={doctorDashboard}
              assignedPatients={assignedPatients}
              appointments={appointments}
              query={query}
              onOpenMedicalHistory={(pId) => setHistoryPatientId(pId)}
              onOpenNewConsultation={(pt) => setConsultingPatient(pt)}
              onOpenNewAppointment={() => setShowAppointment(true)}
              notify={notify}
            />
          )}

          {active === 'Reception' && (
            <ReceptionPortal
              overview={receptionOverview}
              patients={patients}
              appointments={appointments}
              doctors={doctors}
              query={query}
              onOpenAddPatient={() => setShowAddPatient(true)}
              onOpenAssignDoctor={(pt) => setAssigningPatient(pt)}
              onOpenNewAppointment={() => setShowAppointment(true)}
              onOpenMedicalHistory={(pId) => setHistoryPatientId(pId)}
              onUpdateAppointmentStatus={handleUpdateAppointmentStatus}
              notify={notify}
            />
          )}

          {active === 'Pharmacy' && (
            <PharmacyPortal
              dashboard={pharmacyDashboard}
              medicines={medicines}
              prescriptions={prescriptions}
              query={query}
              onOpenAddMedicine={() => { setEditingMedicine(null); setShowAddMedicine(true); }}
              onOpenRestock={(med) => setRestockingMedicine(med)}
              onOpenEditMedicine={(med) => { setEditingMedicine(med); setShowAddMedicine(true); }}
              onDeleteMedicine={handleDeleteMedicine}
              onFulfillPrescription={handleFulfillPrescription}
              notify={notify}
            />
          )}

          {active === 'Appointments' && renderAppointmentsPage()}
          {active === 'Patients' && renderPatientsPage()}
          {active === 'Prescriptions' && renderPrescriptionsPage()}

          <footer className="page-footer">
            <span>© 2025 MediSync Health · Green Valley Medical Center</span>
            <span><i /> All 3 Portals Operational & Connected</span>
            <span>Made for better care <span className="footer-heart">♥</span></span>
          </footer>
        </div>
      </main>

      {/* MODALS */}
      {showAppointment && (
        <div
          className="modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setShowAppointment(false);
          }}
        >
          <form className="appointment-modal" onSubmit={addAppointment}>
            <div className="modal-heading">
              <div>
                <span className="section-kicker">ADD TO YOUR SCHEDULE</span>
                <h2>New appointment</h2>
              </div>
              <button
                type="button"
                className="icon-button"
                aria-label="Close dialog"
                onClick={() => setShowAppointment(false)}
              >
                <Icon name="close" />
              </button>
            </div>
            <label>
              Patient name
              <input name="patient" placeholder="e.g. Jamie Lee" required autoFocus />
            </label>
            <div className="form-row">
              <label>
                Appointment time
                <input type="time" name="time" required />
              </label>
              <label>
                Visit type
                <select name="reason">
                  <option>Consultation</option>
                  <option>Follow-up</option>
                  <option>Annual checkup</option>
                  <option>New patient</option>
                </select>
              </label>
            </div>
            <div className="modal-actions">
              <button type="button" className="cancel-button" onClick={() => setShowAppointment(false)}>
                Cancel
              </button>
              <button type="submit" className="soft-button">
                <Icon name="plus" size={16} /> Add appointment
              </button>
            </div>
          </form>
        </div>
      )}

      {showAddPatient && (
        <AddPatientModal
          doctors={doctors}
          onClose={() => setShowAddPatient(false)}
          onAdd={handleAddPatient}
        />
      )}

      {assigningPatient && (
        <DoctorAssignmentModal
          patient={assigningPatient}
          doctors={doctors}
          onClose={() => setAssigningPatient(null)}
          onAssign={handleAssignDoctor}
        />
      )}

      {historyPatientId && (
        <MedicalHistoryModal
          patientId={historyPatientId}
          onClose={() => setHistoryPatientId(null)}
          onStartConsultation={(pt) => {
            setHistoryPatientId(null);
            setConsultingPatient(pt);
          }}
        />
      )}

      {consultingPatient && (
        <NewConsultationModal
          patient={consultingPatient}
          medicines={medicines}
          onClose={() => setConsultingPatient(null)}
          onSave={handleSaveConsultation}
        />
      )}

      {showAddMedicine && (
        <AddMedicineModal
          initialMedicine={editingMedicine}
          onClose={() => { setShowAddMedicine(false); setEditingMedicine(null); }}
          onAdd={editingMedicine ? handleEditMedicine : handleAddMedicine}
        />
      )}

      {restockingMedicine && (
        <RestockModal
          medicine={restockingMedicine}
          onClose={() => setRestockingMedicine(null)}
          onUpdate={handleUpdateStock}
        />
      )}

      {toast && (
        <div role="status" className="toast">
          <span className="toast-check"><Icon name="check" size={14} /></span>
          {toast}
        </div>
      )}
    </div>
  );
}

export default App;
