import React, { useMemo, useState, useEffect, useCallback } from 'react';
import './App.css';
import { api, clearSession, getCurrentUser, setCurrentUser } from './api';
import { Icon, Avatar, Status } from './components/common';
import { LoginPage } from './components/LoginPage';
import { ReceptionPortal } from './components/ReceptionPortal';
import { DoctorPortal } from './components/DoctorPortal';
import { PatientConsultationDirectory } from './components/PatientConsultationDirectory';
import { PharmacyPortal } from './components/PharmacyPortal';
import { DoctorAssignmentModal } from './components/DoctorAssignmentModal';
import { AddPatientModal } from './components/AddPatientModal';
import { MedicalHistoryModal } from './components/MedicalHistoryModal';
import { NewConsultationModal } from './components/NewConsultationModal';
import { AddMedicineModal } from './components/AddMedicineModal';
import { RestockModal } from './components/RestockModal';
import { PatientPortal } from './components/PatientPortal';
import { HospitalPortal } from './components/HospitalPortal';
import { PharmacyCheckout } from './components/PharmacyCheckout';

const toInputTime = (value = '') => {
  const match = value.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (!match) return value;
  let hours = Number(match[1]) % 12;
  if (match[3].toUpperCase() === 'PM') hours += 12;
  return `${String(hours).padStart(2, '0')}:${match[2]}`;
};

function App() {
  const [active, setActive] = useState(() => {
    const role = getCurrentUser().role;
    return role === 'receptionist' ? 'Reception' : role === 'pharmacist' ? 'Dashboard' : role === 'patient' ? 'My health' : role === 'hospital' ? 'Hospital' : 'Overview';
  });
  const [query, setQuery] = useState('');
  const [toast, setToast] = useState('');
  const [showNotifications, setShowNotifications] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [dataLoading, setDataLoading] = useState(false);
  const [apiError, setApiError] = useState('');
  const [dashboardTheme, setDashboardTheme] = useState(() => localStorage.getItem('pharmacy-theme') || 'light');

  // Authentication state
  const [isLoggedIn, setIsLoggedIn] = useState(
    () => Boolean(sessionStorage.getItem('medisync_access'))
  );

  // Active user / role state
  const [currentUser, setUserState] = useState(getCurrentUser());

  // Data states from backend
  const [patients, setPatients] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [medicines, setMedicines] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [prescriptions, setPrescriptions] = useState([]);
  const [receptionOverview, setReceptionOverview] = useState(null);
  const [doctorDashboard, setDoctorDashboard] = useState(null);
  const [pharmacyDashboard, setPharmacyDashboard] = useState(null);
  const [pharmacyExtra, setPharmacyExtra] = useState({ alerts: [], batches: [], suppliers: [], transactions: [], rules: [] });
  const [hospitalDashboard, setHospitalDashboard] = useState(null);
  const [hospitalDoctors, setHospitalDoctors] = useState([]);
  const [hospitalPatients, setHospitalPatients] = useState([]);
  const [hospitalAppointments, setHospitalAppointments] = useState([]);
  const [hospitalRecord, setHospitalRecord] = useState(null);

  // Modal states
  const [showAppointment, setShowAppointment] = useState(false);
  const [editingAppointment, setEditingAppointment] = useState(null);
  const [appointmentPatientId, setAppointmentPatientId] = useState('');
  const [showAddPatient, setShowAddPatient] = useState(false);
  const [assigningPatient, setAssigningPatient] = useState(null);
  const [historyPatientId, setHistoryPatientId] = useState(null);
  const [historyCareSession, setHistoryCareSession] = useState(null);
  const [sessionPatientHistory, setSessionPatientHistory] = useState(null);
  const [consultingPatient, setConsultingPatient] = useState(null);
  const [appointmentWorkspace, setAppointmentWorkspace] = useState(null);
  const [appointmentHistory, setAppointmentHistory] = useState(null);
  const [showAddMedicine, setShowAddMedicine] = useState(false);
  const [editingMedicine, setEditingMedicine] = useState(null);
  const [restockingMedicine, setRestockingMedicine] = useState(null);
  const [showPharmacyCheckout, setShowPharmacyCheckout] = useState(false);
  const [posInventory, setPosInventory] = useState([]);
  const [posLoading, setPosLoading] = useState(false);
  const [posLoadError, setPosLoadError] = useState('');
  const [pharmacyReceipt, setPharmacyReceipt] = useState(null);
  const [pharmacyView, setPharmacyView] = useState('Dashboard');

  const notify = useCallback((message) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3000);
  }, []);

  // Fetch all live data from backend
  const refreshData = useCallback(async () => {
    setDataLoading(true);
    setApiError('');
    const role = getCurrentUser().role;
    if (role === 'patient') { setDataLoading(false); return; }
    const specs = role === 'receptionist'
      ? [['patients', api.getPatients], ['appointments', api.getAppointments], ['doctors', api.getDoctors], ['receptionOverview', api.getReceptionOverview]]
      : role === 'pharmacist'
      ? [['medicines', api.getMedicines], ['pharmacyDashboard', api.getPharmacyDashboard], ['prescriptions', api.getPharmacyPrescriptions], ['patients', api.getPharmacyCustomers], ['pharmacyExtra', async () => { const [alerts,batches,suppliers,transactions,rules,commerce] = await Promise.all([api.getInventoryAlerts(),api.getBatches(),api.getSuppliers(),api.getStockTransactions(),api.getReorderRules(),api.getPharmacyCommerce()]); return {alerts,batches,suppliers,transactions,rules,...commerce}; }]]
      : role === 'hospital'
      ? [['hospitalDashboard', api.getHospitalDashboard], ['hospitalDoctors', api.getHospitalDoctors], ['hospitalPatients', api.getHospitalPatients], ['hospitalAppointments', api.getHospitalAppointments]]
      : [['patients', api.getAssignedPatients], ['appointments', api.getAppointments], ['medicines', api.getMedicines], ['doctors', api.getDoctors], ['doctorDashboard', api.getDoctorDashboard], ['prescriptions', api.getPrescriptions]];
    try {
      const results = await Promise.all(specs.map(async ([key, fn]) => [key, await fn()]));
      const next = Object.fromEntries(results);
      if ('patients' in next) setPatients(Array.isArray(next.patients) ? next.patients : []);
      if ('appointments' in next) setAppointments(Array.isArray(next.appointments) ? next.appointments : []);
      if ('medicines' in next) setMedicines(Array.isArray(next.medicines) ? next.medicines : []);
      if ('doctors' in next) setDoctors(Array.isArray(next.doctors) ? next.doctors : []);
      if ('receptionOverview' in next) setReceptionOverview(next.receptionOverview);
      if ('doctorDashboard' in next) setDoctorDashboard(next.doctorDashboard);
      if ('pharmacyDashboard' in next) setPharmacyDashboard(next.pharmacyDashboard);
      if ('pharmacyExtra' in next) {
        const extra = next.pharmacyExtra || {};
        setPharmacyExtra({ ...extra, alerts: Array.isArray(extra.alerts) ? extra.alerts : [], batches: Array.isArray(extra.batches) ? extra.batches : [], suppliers: Array.isArray(extra.suppliers) ? extra.suppliers : [], transactions: Array.isArray(extra.transactions) ? extra.transactions : [], rules: Array.isArray(extra.rules) ? extra.rules : [], orders: Array.isArray(extra.orders) ? extra.orders : [], purchases: Array.isArray(extra.purchases) ? extra.purchases : [] });
      }
      if ('prescriptions' in next) setPrescriptions(Array.isArray(next.prescriptions) ? next.prescriptions : []);
      if ('hospitalDashboard' in next) setHospitalDashboard(next.hospitalDashboard);
      if ('hospitalDoctors' in next) setHospitalDoctors(Array.isArray(next.hospitalDoctors) ? next.hospitalDoctors : []);
      if ('hospitalPatients' in next) setHospitalPatients(Array.isArray(next.hospitalPatients) ? next.hospitalPatients : []);
      if ('hospitalAppointments' in next) setHospitalAppointments(Array.isArray(next.hospitalAppointments) ? next.hospitalAppointments : []);
    } catch (error) {
      setApiError(error.message || 'Unable to load MediSync data.');
      throw error;
    } finally { setDataLoading(false); }
  }, []);

  useEffect(() => {
    if (isLoggedIn) {
      refreshData().catch((error) => { setApiError(error.message); setDataLoading(false); });
    }
  }, [refreshData, currentUser, isLoggedIn]);

  useEffect(() => {
    if (!isLoggedIn) return undefined;
    let activeSession = true;
    api.getMe().then((user) => {
      if (!activeSession) return;
      setCurrentUser(user);
      setUserState(user);
      setActive(user.role === 'receptionist' ? 'Reception' : user.role === 'pharmacist' ? 'Dashboard' : user.role === 'patient' ? 'My health' : user.role === 'hospital' ? 'Hospital' : 'Overview');
    }).catch(() => {
      if (!activeSession) return;
      clearSession();
      setIsLoggedIn(false);
    });
    return () => { activeSession = false; };
  }, [isLoggedIn]);

  const handleLogin = async (credentials, workspace = 'core') => {
    try {
      if (workspace === 'hospital') {
        const response = await api.loginHospital(credentials);
        const hospitalAppUrl = process.env.REACT_APP_HOSPITAL_APP_URL || 'http://localhost:3003';
        const handoff = new URLSearchParams({ access: response.access, refresh: response.refresh });
        window.location.assign(`${hospitalAppUrl}/#${handoff.toString()}`);
        return;
      }
      const res = await api.login(credentials);
      if (res && res.user) {
        setCurrentUser(res.user);
        setUserState(res.user);
        setIsLoggedIn(true);
        sessionStorage.setItem('medisync_access', res.access || res.token);
        if (res.refresh) sessionStorage.setItem('medisync_refresh', res.refresh);
        if (res.user.role === 'receptionist') setActive('Reception');
        else if (res.user.role === 'pharmacist') setActive('Dashboard');
        else if (res.user.role === 'patient') setActive('My health');
        else if (res.user.role === 'hospital') setActive('Hospital');
        else setActive('Overview');
        notify(`Signed in as ${res.user.title}`);
      }
    } catch (err) { throw err; }
  };

  const handlePatientRegister = async (details) => {
    const res = await api.registerPatient(details);
    sessionStorage.setItem('medisync_access', res.token);
    sessionStorage.setItem('medisync_refresh', res.refresh);
    setCurrentUser(res.user);
    setUserState(res.user);
    setActive('My health');
    setIsLoggedIn(true);
    notify('Patient account created');
  };

  const handleLogout = async () => {
    try { if (sessionStorage.getItem('medisync_refresh')) await api.logout(); } catch (_) { /* Clear the local session even if the server cannot be reached. */ }
    setApiError('');
    clearSession();
    setIsLoggedIn(false);
    notify('Successfully signed out');
  };

  // Appointment Submission
  const addAppointment = async (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const patientId = form.get('patient_id');
    const selectedPatient = patients.find((p) => p.id === patientId);
    const timeVal = form.get('time');
    const reason = form.get('reason') || 'Consultation';
    const appointmentData = {
      patient_id: patientId,
      doctor_id: currentUser.role === 'receptionist' ? Number(form.get('doctor_id')) : currentUser.id,
      date: form.get('date'), time: timeVal, reason,
      notes: form.get('notes') || '', priority: form.get('priority') || 'Normal',
    };
    if (!patientId || !selectedPatient || !timeVal || !appointmentData.date || !appointmentData.doctor_id) return;

    try {
      const result = editingAppointment
        ? await api.updateAppointment(editingAppointment.id, appointmentData)
        : await api.createAppointment(appointmentData);
      await refreshData();
      setShowAppointment(false);
      setEditingAppointment(null);
      setAppointmentPatientId('');
      notify(editingAppointment ? `${result.appointment_id} rescheduled` : `Appointment ${result.appointment_id} booked for ${selectedPatient.name}`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  const openAppointmentDialog = (item = null) => {
    if (item?.status) {
      setEditingAppointment(item);
      setAppointmentPatientId(item.patient_id);
    } else {
      setEditingAppointment(null);
      setAppointmentPatientId(item?.id || '');
    }
    setShowAppointment(true);
  };

  // Patient Registration Handler
  const handleAddPatient = async (patientData) => {
    try {
      const result = currentUser.role === 'hospital'
        ? await api.createHospitalPatient(patientData)
        : await api.createPatient(patientData);
      await refreshData();
      notify(`Registered ${patientData.name} · ${result.id}`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  const handleSaveHospitalProfile = async (profile) => {
    try {
      await api.updateHospitalProfile(profile);
      await refreshData();
      notify('Hospital profile updated');
    } catch (error) {
      setApiError(error.message);
      throw error;
    }
  };

  // Doctor Assignment Handler
  const handleAssignDoctor = async (patientId, doctorId, notes) => {
    const doc = doctors.find((d) => String(d.id) === String(doctorId));
    try {
      await api.assignDoctor(patientId, doctorId, notes);
      await refreshData();
      notify(`Appointment request sent to ${doc?.title || 'physician'} for acceptance`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  // Appointment Status Updater
  const handleUpdateAppointmentStatus = async (apptId, status) => {
    try {
      await api.updateAppointmentStatus(apptId, status);
      await refreshData();
      notify(`Appointment marked as ${status}`);
    } catch (err) { setApiError(err.message); }
  };

  const handleStartAppointment = async (appointment) => {
    try {
      const session = await api.startPatientSession(appointment.patient_id);
      if (appointment.status !== 'In Progress') {
        try { await api.updateAppointmentStatus(appointment.id, 'In Progress'); }
        catch (error) {
          await api.endPatientSession(session.id).catch(() => {});
          throw error;
        }
      }
      const history = await api.getPatientSessionRecords(appointment.patient_id, session.id);
      setHistoryCareSession(session);
      setSessionPatientHistory(history);
      setAppointmentWorkspace(appointment);
      setAppointmentHistory(history);
      setConsultingPatient(history.patient);
      await refreshData();
    } catch (err) {
      setApiError(err.message || 'Could not open this appointment workspace.');
    }
  };

  const handleOpenMedicalHistory = async (patientId) => {
    try {
      setApiError('');
      const session = await api.startPatientSession(patientId);
      const history = await api.getPatientSessionRecords(patientId, session.id);
      setHistoryCareSession(session);
      setSessionPatientHistory(history);
      setHistoryPatientId(patientId);
    } catch (err) {
      setApiError(err.message || 'Could not open this patient record.');
    }
  };

  const handleCloseMedicalHistory = async () => {
    const session = historyCareSession;
    setHistoryPatientId(null);
    setHistoryCareSession(null);
    setSessionPatientHistory(null);
    if (session) {
      try { await api.endPatientSession(session.id); }
      catch (err) { setApiError(`Could not confirm patient session closure: ${err.message}`); }
    }
  };

  const handleStartConsultation = async (patient) => {
    try {
      const localNow = new Date();
      const localDate = `${localNow.getFullYear()}-${String(localNow.getMonth() + 1).padStart(2, '0')}-${String(localNow.getDate()).padStart(2, '0')}`;
      const appointment = await api.createAppointment({
        patient_id: patient.id,
        doctor_id: currentUser.id,
        date: localDate,
        time: localNow.toTimeString().slice(0, 5),
        reason: 'Consultation',
      });
      await handleStartAppointment(appointment);
    } catch (err) {
      setApiError(err.message || 'Could not start a consultation for this patient.');
    }
  };

  // Consultation Submission
  const handleSaveConsultation = async (consultationData) => {
    try {
      await api.createConsultation(consultationData);
      if (consultationData.session_id) {
        try { await api.endPatientSession(consultationData.session_id); }
        catch (endError) { setApiError(`Consultation saved, but session closure needs attention: ${endError.message}`); }
        setHistoryCareSession(null);
        setSessionPatientHistory(null);
      }
      await refreshData();
      notify(consultationData.appointment_id ? 'Appointment completed and consultation saved' : `Consultation for ${consultationData.diagnosis} recorded successfully`);
      setAppointmentWorkspace(null);
      setAppointmentHistory(null);
      setConsultingPatient(null);
    } catch (err) {
      setApiError(err.message || 'Error recording consultation');
      throw err;
    }
  };

  // Medicine Addition Handler
  const handleAddMedicine = async (medData) => {
    try {
      await api.createMedicine(medData);
      await refreshData();
      notify(`Added ${medData.name} to pharmacy inventory`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  // Medicine Edit Handler
  const handleEditMedicine = async (medData) => {
    try {
      await api.updateMedicine(editingMedicine.id, medData);
      await refreshData();
      notify(`Updated ${medData.name} inventory details`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  // Medicine Delete Handler
  const handleDeleteMedicine = async (medId) => {
    if (!window.confirm('Are you sure you want to delete this medication?')) return;
    try {
      await api.deleteMedicine(medId);
      await refreshData();
      notify('Medication deleted from inventory');
    } catch (err) {
      notify(err.message || 'Cannot delete medication');
    }
  };

  // Stock Adjustment Handler
  const handleUpdateStock = async (medId, action, quantity, notes, reference) => {
    try {
      await api.updateStock(medId, action, quantity, notes, reference);
      await refreshData();
      notify(`Stock successfully ${action === 'ADD' ? 'restocked' : 'deducted'}`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  const handleDeliverPrescriptionItem = async (prescriptionId, itemId) => {
    await api.deliverPrescriptionItem(prescriptionId, itemId);
    await refreshData();
  };

  // Prescription Fulfillment Handler
  const handleFulfillPrescription = async (rxId) => {
    try {
      await api.fulfillPrescription(rxId);
      await refreshData();
    } catch (err) {
      throw err;
    }
  };

  const handlePharmacyCheckout = async (payload) => {
    const receipt = await api.checkoutPharmacy(payload);
    const normalizedReceipt = {
      ...receipt,
      bill_number: receipt.bill_number || receipt.reference || '',
      customer: receipt.customer || receipt.customer_name || 'Walk-in customer',
      tax: Number(receipt.tax || 0),
      items: (receipt.items || []).map((item) => ({
        ...item,
        name: item.name || item.medicine_name || 'Medicine',
        line_total: item.line_total ?? Number(item.unit_price || 0) * Number(item.quantity || 0),
      })),
    };
    setPharmacyReceipt(normalizedReceipt); setShowPharmacyCheckout(false); await refreshData(); return normalizedReceipt;
  };
  const openPharmacyPOS = async () => {
    setPosLoading(true); setPosLoadError('');
    try {
      const inventory = await api.getPOSInventory();
      setPosInventory(Array.isArray(inventory) && inventory.length ? inventory : medicines);
    }
    catch (error) { setPosLoadError(error.message || 'Could not load active inventory.'); }
    finally { setPosLoading(false); setShowPharmacyCheckout(true); }
  };
  const handleStockImport = async (file) => { const result = await api.importStock(file); await refreshData(); notify(`Imported ${result.imported} inventory rows`); return result; };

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
    return patients;
  }, [patients, currentUser]);

  const pageTitle = {
    Dashboard: 'Dashboard', Overview: 'Overview',
    Appointments: 'Appointments',
    'Incoming Appointments': 'Incoming appointments',
    Patients: 'Patients',
    Prescriptions: 'Prescriptions',
    Profile: 'Profile & settings',
    Reception: 'Reception desk',
    POS: 'Point of Sale',
    Inventory: 'Inventory',
    Purchase: 'Purchase',
    'Stock movements': 'Stock movements',
    'Excel import': 'Excel import',
    'My health': 'My health',
    Hospital: 'Hospital overview',
  }[active];

  // Render Appointments View
  const renderAppointmentsPage = () => (
    <section className="panel data-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">{currentUser.role === 'doctor' ? 'DOCTOR SCHEDULE' : 'HOSPITAL SCHEDULE'}</span>
          <h3>{currentUser.role === 'doctor' ? 'Incoming appointments' : 'Appointments'} <span className="count-badge">{filteredAppointments.length} visits</span></h3>
        </div>
        {currentUser.role === 'receptionist' && <button className="soft-button" onClick={() => openAppointmentDialog()}><Icon name="plus" size={16} /> Book appointment</button>}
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
                <span>{item.date}</span>
              </div>
              <Avatar initials={item.initials} tone={item.tone} />
              <div className="appointment-person">
                <strong>{item.patient}</strong>
                <span>{item.appointment_id} · {item.detail}</span>
              </div>
              <Status>{item.status}</Status>
              {currentUser.role === 'doctor' && ['Requested', 'Scheduled'].includes(item.status) && <button className="soft-button" onClick={() => handleUpdateAppointmentStatus(item.id, 'Confirmed')}>Accept appointment</button>}
              {currentUser.role === 'doctor' && ['Confirmed', 'In Progress'].includes(item.status) && <button className="soft-button" onClick={() => handleStartAppointment(item)}>{item.status === 'In Progress' ? 'Continue appointment' : 'Start Appointment'}</button>}
              {currentUser.role === 'receptionist' && ['Scheduled', 'Confirmed'].includes(item.status) && <><button className="soft-button" onClick={() => openAppointmentDialog(item)}>Reschedule</button><button className="cancel-button" onClick={() => handleUpdateAppointmentStatus(item.id, { status: 'Cancelled' })}>Cancel</button></>}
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
        {currentUser.role === 'receptionist' && <button className="soft-button" onClick={() => setShowAddPatient(true)}>
          <Icon name="plus" size={16} /> Add patient
        </button>}
      </div>
      <div className="filter-strip">
        <span><Icon name="users" size={16} /> Patient directory</span>
        <span>Recently active</span>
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
                <td>{patient.assigned_doctor?.title || (patient.pending_doctor ? `Awaiting ${patient.pending_doctor}` : 'Unassigned')}</td>
                <td className="muted-cell">{patient.lastVisit}</td>
                <td>
                  <div style={{ display: 'flex', gap: 4 }}>
                    {currentUser.role === 'doctor' && <button
                      className="icon-button"
                      aria-label={`View ${patient.name}`}
                      onClick={() => handleOpenMedicalHistory(patient.id)}
                      title="Medical History"
                    >
                      <Icon name="file" />
                    </button>}
                    {currentUser.role === 'receptionist' && <button
                      className="icon-button"
                      aria-label={`Assign ${patient.name}`}
                      onClick={() => setAssigningPatient(patient)}
                      title="Assign Doctor"
                    >
                      <Icon name="userCheck" />
                    </button>}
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
          <h3>Prescriptions <span className="count-badge">{prescriptions.length} active</span></h3>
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
        {prescriptions.filter((item) => `${item.patient_name} ${item.items?.[0]?.medicine_name || ''} ${item.status}`.toLowerCase().includes(query.toLowerCase())).map((item) => (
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
          </div>
        ))}
      </div>
    </section>
  );

  const roleMeta = useMemo(() => {
    if (currentUser.role === 'patient') {
      return { symbol: 'P', brandSubtitle: 'PATIENT PORTAL · YOUR HEALTH RECORD', workspaceTitle: 'My health', workspaceSub: 'Patient Portal', tagClass: 'role-badge-doctor', roleLabel: 'Patient' };
    } else if (currentUser.role === 'receptionist') {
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
        brandSubtitle: 'IMS · INVENTORY MANAGEMENT SYSTEM',
        workspaceTitle: 'Inventory Management',
        workspaceSub: 'Pharmacy Operations',
        tagClass: 'role-badge-pharmacist',
        roleLabel: 'IMS Pharmacist',
      };
    } else if (currentUser.role === 'hospital') {
      return {
        symbol: 'H',
        brandSubtitle: 'HOSPITAL PORTAL · ORGANIZATION MANAGEMENT',
        workspaceTitle: hospitalDashboard?.name || 'Hospital Management',
        workspaceSub: 'Organization Suite',
        tagClass: 'role-badge-hospital',
        roleLabel: 'Hospital',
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
  }, [currentUser.role, hospitalDashboard]);

  const navItems = useMemo(() => {
    if (currentUser.role === 'patient') {
      return [{ label: 'My health', icon: 'pulse', group: 'PERSONAL' }];
    } else if (currentUser.role === 'receptionist') {
      return [
        { label: 'Reception', icon: 'building', group: 'WORKSPACE' },
        { label: 'Appointments', icon: 'calendar', group: 'CLINICAL' },
        { label: 'Patients', icon: 'users', group: 'CLINICAL' },
      ];
    } else if (currentUser.role === 'pharmacist') {
      return [
        { label: 'Dashboard', icon: 'grid', group: 'WORKSPACE' },
        { label: 'POS / Sales', icon: 'file', group: 'WORKSPACE' },
        { label: 'Inventory', icon: 'pill', group: 'WORKSPACE' },
        { label: 'Purchase / Vendors', icon: 'building', group: 'WORKSPACE' },
        { label: 'Excel import', icon: 'file', group: 'WORKSPACE' },
        { label: 'Customers / Due', icon: 'users', group: 'MANAGEMENT' },
        { label: 'Reports', icon: 'activity', group: 'MANAGEMENT' },
        { label: 'Cash Management', icon: 'pulse', group: 'MANAGEMENT' },
        { label: 'Users & Settings', icon: 'shield', group: 'MANAGEMENT' },
      ];
    } else if (currentUser.role === 'hospital') {
      return [{ label: 'Hospital', icon: 'building', group: 'ORGANIZATION' }];
    } else {
      return [
        { label: 'Overview', icon: 'grid', group: 'WORKSPACE' },
        { label: 'Incoming Appointments', icon: 'calendar', group: 'CLINICAL' },
        { label: 'Patients', icon: 'users', group: 'CLINICAL' },
        { label: 'Profile', icon: 'users', group: 'ACCOUNT' },
      ];
    }
  }, [currentUser.role]);

  if (!isLoggedIn) {
    return (
      <LoginPage
        onLogin={handleLogin}
        onRegister={handlePatientRegister}
      />
    );
  }

  return (
    <div className={`app-shell ${currentUser.role === 'pharmacist' ? `pharmacy-shell theme-${dashboardTheme}` : ''}`}>
      {/* Sidebar Navigation */}
      <aside className={`sidebar ${mobileNavOpen ? 'mobile-open' : ''}`}>
        <a className="brand" href="#overview" onClick={() => setActive(currentUser.role === 'receptionist' ? 'Reception' : currentUser.role === 'pharmacist' ? 'Dashboard' : currentUser.role === 'patient' ? 'My health' : currentUser.role === 'hospital' ? 'Hospital' : 'Overview')} aria-label="MediSync home">
          <span className="brand-mark"><span /><i /></span>
            <span className="brand-name">Mero<span>Pharma</span><small>{roleMeta.brandSubtitle}</small></span>
        </a>

        <div style={{ position: 'relative' }}>
          <div className="workspace-switch" aria-label="Active workspace">
            <span className="workspace-symbol">
              {roleMeta.symbol}
            </span>
            <span>
              <strong>{roleMeta.workspaceTitle}</strong>
              <small style={{ color: 'var(--green-700)', fontWeight: 600 }}>
                {roleMeta.workspaceSub}
              </small>
            </span>
          </div>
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
                  aria-label={currentUser.role === 'pharmacist' && item.label === 'POS / Sales' ? 'POS' : currentUser.role === 'pharmacist' && item.label === 'Purchase / Vendors' ? 'Purchase' : undefined}
                  onClick={() => { setActive(item.label); setQuery(''); setMobileNavOpen(false); if(currentUser.role==='pharmacist') { setPharmacyView(item.label); if(item.label==='POS / Sales') openPharmacyPOS(); } }}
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
          <div className="profile-button">
            <Avatar initials={currentUser.avatar_initials} tone={currentUser.avatar_tone} />
            <span>
              <strong>{currentUser.title}</strong>
              <small>{currentUser.department || currentUser.specialization}</small>
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
                  <span>MediSync</span>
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
                  <p>{apiError ? 'Some records could not be loaded.' : 'Workspace data is provided by the MediSync API.'}</p>
                  <button onClick={() => setShowNotifications(false)}>Close</button>
                </div>
              )}
            </div>

            {currentUser.role === 'pharmacist' && <>
              <span className="pharmacy-clock"><Icon name="clock" size={14} />{new Date().toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'})}</span>
              <div className="theme-switch"><button className={dashboardTheme === 'light' ? 'selected' : ''} onClick={() => {setDashboardTheme('light');localStorage.setItem('pharmacy-theme','light');}}>Light</button><button className={dashboardTheme === 'dark' ? 'selected' : ''} onClick={() => {setDashboardTheme('dark');localStorage.setItem('pharmacy-theme','dark');}}>Dark</button></div>
            </>}

            <span className="topbar-divider" />
            <div className="top-profile">
              <Avatar initials={currentUser.avatar_initials} tone={currentUser.avatar_tone} />
            </div>
          </div>
        </header>

        <div className="mobile-brand">
          <span className="brand-mark"><span /><i /></span>
          <span className="brand-name">medi<span>sync</span></span>
          <button className="icon-button" aria-label={mobileNavOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={mobileNavOpen} onClick={() => setMobileNavOpen((open) => !open)}>
            <Icon name="menu" />
          </button>
        </div>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <span className="page-date">{new Date().toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' }).toUpperCase()}</span>
              <h1>{pageTitle}</h1>
              <p>
                {active === 'Overview'
                  ? 'A clearer picture of care, all in one place.'
                  : active === 'Reception'
                  ? 'Front desk operations, patient check-ins, and physician dispatch.'
                  : currentUser.role === 'pharmacist'
                  ? ({ Dashboard: 'Sales, stock, expiries, and pharmacy activity.', POS: 'Create cash sales and update stock automatically.', Inventory: 'Add medicines, update prices, and manage stock levels.', Purchase: 'Record supplier deliveries and receive stock.', Prescriptions: 'Review and dispense doctor prescriptions.', 'Stock movements': 'Review recorded stock additions and deductions.', 'Excel import': 'Import medicines and opening stock from a spreadsheet.' }[active] || 'Manage pharmacy operations.')
                  : `Everything you need to manage ${active.toLowerCase()} in MediSync.`}
              </p>
            </div>
            {active === 'Overview' && (
              <button className="soft-button heading-appointment" onClick={() => openAppointmentDialog()}>
                <Icon name="plus" size={16} /> New appointment
              </button>
            )}
          </div>

          {dataLoading && <div className="data-status" role="status">Loading records…</div>}
          {apiError && <div className="api-error-banner" role="alert">{apiError}<button type="button" onClick={() => setApiError('')}>Dismiss</button></div>}

          {/* ACTIVE PORTAL CONTENT */}
          {active === 'My health' && currentUser.role === 'patient' && <PatientPortal user={currentUser} notify={notify} />}

          {active === 'Overview' && currentUser.role === 'doctor' && (
            <DoctorPortal
              doctorUser={currentUser}
              dashboard={doctorDashboard}
              assignedPatients={assignedPatients}
              appointments={appointments}
              query={query}
              onOpenMedicalHistory={handleOpenMedicalHistory}
              onOpenNewConsultation={handleStartConsultation}
              onOpenNewAppointment={() => openAppointmentDialog()}
              onStartAppointment={handleStartAppointment}
              onAcceptAppointment={(item) => handleUpdateAppointmentStatus(item.id, 'Confirmed')}
              notify={notify}
            />
          )}

          {active === 'Reception' && currentUser.role === 'receptionist' && (
            <ReceptionPortal
              overview={receptionOverview}
              patients={patients}
              appointments={appointments}
              doctors={doctors}
              query={query}
              onOpenAddPatient={() => setShowAddPatient(true)}
              onOpenAssignDoctor={(pt) => setAssigningPatient(pt)}
          onOpenNewAppointment={(patient) => openAppointmentDialog(patient)}
              onRescheduleAppointment={openAppointmentDialog}
              onCancelAppointment={(item) => handleUpdateAppointmentStatus(item.id, { status: 'Cancelled' })}
              onUpdateAppointmentStatus={handleUpdateAppointmentStatus}
              notify={notify}
            />
          )}

          {currentUser.role === 'pharmacist' && ['Dashboard', 'POS', 'POS / Sales', 'Inventory', 'Purchase', 'Purchase / Vendors', 'Customers / Due', 'Reports', 'Cash Management', 'Users & Settings', 'Prescriptions', 'Stock movements', 'Excel import'].includes(active) && (
            <PharmacyPortal
              section={active}
              dashboard={pharmacyDashboard}
              currentUser={currentUser}
              medicines={medicines}
              prescriptions={prescriptions}
              alerts={pharmacyExtra.alerts}
              batches={pharmacyExtra.batches}
              suppliers={pharmacyExtra.suppliers}
              transactions={pharmacyExtra.transactions}
              orders={pharmacyExtra.orders || []}
              purchases={pharmacyExtra.purchases || []}
              commerce={pharmacyExtra}
              patients={patients}
              query={query}
              onOpenAddMedicine={() => { setEditingMedicine(null); setShowAddMedicine(true); }}
              onOpenRestock={(med) => setRestockingMedicine(med)}
              onOpenEditMedicine={(med) => { setEditingMedicine(med); setShowAddMedicine(true); }}
              onDeleteMedicine={handleDeleteMedicine}
              onFulfillPrescription={handleFulfillPrescription}
              onDeliverPrescriptionItem={handleDeliverPrescriptionItem}
              onRefresh={refreshData}
              notify={notify}
              theme={dashboardTheme}
              activeView={pharmacyView}
              onOpenPOS={openPharmacyPOS}
              onCheckout={handlePharmacyCheckout}
              onImportStock={handleStockImport}
            />
          )}

          {active === 'Hospital' && currentUser.role === 'hospital' && <HospitalPortal
            user={currentUser}
            dashboard={hospitalDashboard}
            doctors={hospitalDoctors}
            patients={hospitalPatients}
            appointments={hospitalAppointments}
            query={query}
            onAddPatient={() => setShowAddPatient(true)}
            onOpenPatient={async (patientId) => {
              try { setHospitalRecord(await api.getHospitalPatientRecords(patientId)); }
              catch (err) { setApiError(err.message); }
            }}
            onLogout={handleLogout}
            onRefresh={refreshData}
            onSaveProfile={handleSaveHospitalProfile}
          />}

          {(active === 'Appointments' || active === 'Incoming Appointments') && renderAppointmentsPage()}
          {active === 'Patients' && currentUser.role === 'doctor' && <PatientConsultationDirectory patients={assignedPatients} medicines={medicines} query={query} onSearchChange={setQuery} />}
          {active === 'Patients' && currentUser.role !== 'doctor' && renderPatientsPage()}
          {active === 'Prescriptions' && renderPrescriptionsPage()}
          {active === 'Profile' && currentUser.role === 'doctor' && <section className="panel data-panel profile-settings"><div className="panel-heading"><div><span className="section-kicker">DOCTOR ACCOUNT</span><h3>Profile & settings</h3></div></div><dl><div><dt>Name</dt><dd>{currentUser.title}</dd></div><div><dt>Username</dt><dd>{currentUser.username}</dd></div><div><dt>Specialization</dt><dd>{currentUser.specialization || 'Not provided'}</dd></div><div><dt>Department</dt><dd>{currentUser.department || 'Not provided'}</dd></div><div><dt>Phone</dt><dd>{currentUser.phone || 'Not provided'}</dd></div><div><dt>Role</dt><dd>Doctor</dd></div></dl><div className="profile-actions"><button type="button" className="soft-button" onClick={refreshData}>Refresh clinical records</button><button type="button" className="cancel-button" onClick={handleLogout}>Sign out</button></div></section>}

          <footer className="page-footer">
            <span>© {new Date().getFullYear()} MediSync Health</span>
            <span><i /> Session active · Records available by role</span>
          </footer>
        </div>
      </main>

      {/* MODALS */}
      {showAppointment && (
        <div
          className="modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) { setShowAppointment(false); setEditingAppointment(null); setAppointmentPatientId(''); }
          }}
        >
          <form className="appointment-modal" onSubmit={addAppointment}>
            <div className="modal-heading">
              <div>
                <span className="section-kicker">{editingAppointment ? 'UPDATE SCHEDULE' : 'APPOINTMENT BOOKING'}</span>
                <h2>{editingAppointment ? `Reschedule ${editingAppointment.appointment_id}` : 'Book an appointment'}</h2>
              </div>
              <button
                type="button"
                className="icon-button"
                aria-label="Close dialog"
                onClick={() => { setShowAppointment(false); setEditingAppointment(null); setAppointmentPatientId(''); }}
              >
                <Icon name="close" />
              </button>
            </div>
            <label>
              Patient
              <select name="patient_id" defaultValue={appointmentPatientId} required autoFocus disabled={Boolean(editingAppointment)}>
                <option value="" disabled>Select a registered patient</option>
                {patients.map((patient) => <option key={patient.id} value={patient.id}>{patient.name} · {patient.id}</option>)}
              </select>
            </label>
            {currentUser.role === 'receptionist' && <label>Doctor<select name="doctor_id" defaultValue={editingAppointment?.doctor_id || ''} required><option value="" disabled>Select an available doctor</option>{doctors.filter((doctor) => doctor.is_available).map((doctor) => <option key={doctor.id} value={doctor.id}>{doctor.title.toLowerCase().startsWith('dr.') ? doctor.title : `Dr. ${doctor.title}`} · {doctor.specialization}</option>)}</select></label>}
            <div className="form-row">
              <label>Appointment date<input type="date" name="date" defaultValue={editingAppointment?.date || new Date().toISOString().slice(0, 10)} min={new Date().toISOString().slice(0, 10)} required /></label>
              <label>
                Appointment time
                <input type="time" name="time" defaultValue={editingAppointment ? toInputTime(editingAppointment.time) : ''} required />
              </label>
              <label>
                Visit type
                <select name="reason" defaultValue={editingAppointment?.visit_type || 'Consultation'}>
                  <option>Consultation</option>
                  <option>Follow-up</option>
                  <option>Annual checkup</option>
                  <option>New patient</option>
                  <option>Urgent assessment</option>
                </select>
              </label>
            </div>
            <div className="form-row">
              <label>Priority<select name="priority" defaultValue={editingAppointment?.priority || 'Normal'}><option>Normal</option><option>Urgent</option></select></label>
              <label>Additional notes<input name="notes" defaultValue={editingAppointment?.notes || ''} placeholder="Reason for visit or scheduling notes" /></label>
            </div>
            <div className="modal-actions">
              <button type="button" className="cancel-button" onClick={() => { setShowAppointment(false); setEditingAppointment(null); setAppointmentPatientId(''); }}>
                Cancel
              </button>
              <button type="submit" className="soft-button" disabled={!patients.length}>
                <Icon name="plus" size={16} /> {editingAppointment ? 'Save reschedule' : 'Book appointment'}
              </button>
            </div>
          </form>
        </div>
      )}

      {showAddPatient && (
        <AddPatientModal
          doctors={currentUser.role === 'hospital' ? hospitalDoctors : doctors}
          patients={currentUser.role === 'receptionist' ? patients : []}
          onClose={() => setShowAddPatient(false)}
          onAdd={handleAddPatient}
          context={currentUser.role === 'hospital' ? 'HOSPITAL PATIENT INTAKE' : 'FRONT DESK INTAKE'}
        />
      )}

      {hospitalRecord && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setHospitalRecord(null); }}><section className="appointment-modal modal-xl"><div className="modal-heading"><div><span className="section-kicker">AUTHORIZED HOSPITAL RECORD</span><h2>{hospitalRecord.patient?.name}</h2></div><button className="icon-button" aria-label="Close patient records" onClick={() => setHospitalRecord(null)}><Icon name="close" /></button></div><div className="record-summary"><span>{hospitalRecord.patient?.id} · {hospitalRecord.patient?.age} years · {hospitalRecord.patient?.gender}</span><span>Condition: {hospitalRecord.patient?.condition || '—'}</span><span>Blood group: {hospitalRecord.patient?.blood_group || '—'}</span></div><h3>Medical history</h3>{hospitalRecord.consultations?.length ? hospitalRecord.consultations.map((item) => <article className="history-card" key={item.id}><strong>{item.diagnosis}</strong><p>{item.formatted_date || item.consultation_date}</p><p>{item.symptoms}</p><p>{item.treatment}</p></article>) : <div className="empty-state">No consultation records are available.</div>}<h3>Prescriptions</h3>{hospitalRecord.prescriptions?.length ? hospitalRecord.prescriptions.map((item) => <article className="history-card" key={item.id}><strong>{item.prescription_number} · {item.status}</strong><p>{item.items?.map((line) => `${line.medicine_name} ${line.dosage} · ${line.frequency}`).join(' · ')}</p></article>) : <div className="empty-state">No prescriptions are available.</div>}</section></div>}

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
          initialHistory={sessionPatientHistory}
          onClose={handleCloseMedicalHistory}
          onStartConsultation={async (pt) => {
            await handleCloseMedicalHistory();
            handleStartConsultation(pt);
          }}
        />
      )}

      {consultingPatient && (
        <NewConsultationModal
          patient={consultingPatient}
          medicines={medicines}
          appointment={appointmentWorkspace}
          patientHistory={appointmentHistory}
          sessionId={historyCareSession?.id}
          onClose={() => {
            const session = historyCareSession;
            setConsultingPatient(null); setAppointmentWorkspace(null); setAppointmentHistory(null);
            setHistoryCareSession(null); setSessionPatientHistory(null);
            if (session) api.endPatientSession(session.id).catch(() => setApiError('Could not confirm patient session closure with the server.'));
          }}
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

      {showPharmacyCheckout && <PharmacyCheckout medicines={posInventory} patients={patients} inventoryLoading={posLoading} inventoryError={posLoadError} onSubmit={handlePharmacyCheckout} onClose={() => setShowPharmacyCheckout(false)} />}
      {pharmacyReceipt && <div className="modal-backdrop receipt-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setPharmacyReceipt(null); }}><section className="pharm-receipt" role="dialog" aria-modal="true" aria-labelledby="receipt-title"><div className="receipt-print"><span className="receipt-kicker">MEROPHARMA · PAYMENT RECEIPT</span><h2 id="receipt-title">Sale bill</h2><p className="receipt-number">{pharmacyReceipt.bill_number}</p><p className="receipt-meta">{new Date(pharmacyReceipt.created_at).toLocaleString()}<br/>{pharmacyReceipt.customer}</p><hr/>{pharmacyReceipt.items.map((i,n)=><div className="receipt-line" key={n}><span>{i.name} <small>× {i.quantity}</small></span><b>Rs. {Number(i.line_total).toFixed(2)}</b></div>)}<hr/><div className="receipt-totals"><p><span>Subtotal</span><b>Rs. {Number(pharmacyReceipt.subtotal).toFixed(2)}</b></p><p><span>Discount</span><b>− Rs. {Number(pharmacyReceipt.discount).toFixed(2)}</b></p><p><span>Tax</span><b>Rs. {Number(pharmacyReceipt.tax).toFixed(2)}</b></p><h3><span>Total</span><strong>Rs. {Number(pharmacyReceipt.total).toFixed(2)}</strong></h3></div><p className="receipt-payment">{pharmacyReceipt.payment_method} · {pharmacyReceipt.status}</p></div><footer><button type="button" className="cancel-button" onClick={() => setPharmacyReceipt(null)}>Close</button><button type="button" className="pharm-primary" onClick={() => window.print()}>Print bill</button></footer></section></div>}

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
