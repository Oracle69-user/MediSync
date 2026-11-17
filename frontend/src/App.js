import React, { useMemo, useState, useEffect, useCallback } from 'react';
import './App.css';
import { api, clearSession, getCurrentUser, setCurrentUser } from './api';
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
import { PatientPortal } from './components/PatientPortal';

function App() {
  const [active, setActive] = useState(() => {
    const role = getCurrentUser().role;
    return role === 'receptionist' ? 'Reception' : role === 'pharmacist' ? 'Pharmacy' : role === 'patient' ? 'My health' : 'Overview';
  });
  const [query, setQuery] = useState('');
  const [toast, setToast] = useState('');
  const [showNotifications, setShowNotifications] = useState(false);
  const [dataLoading, setDataLoading] = useState(false);
  const [apiError, setApiError] = useState('');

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
    setDataLoading(true);
    setApiError('');
    const role = getCurrentUser().role;
    if (role === 'patient') { setDataLoading(false); return; }
    const specs = role === 'receptionist'
      ? [['patients', api.getPatients], ['appointments', api.getAppointments], ['doctors', api.getDoctors], ['receptionOverview', api.getReceptionOverview]]
      : role === 'pharmacist'
      ? [['medicines', api.getMedicines], ['pharmacyDashboard', api.getPharmacyDashboard], ['prescriptions', api.getPharmacyPrescriptions]]
      : [['patients', api.getAssignedPatients], ['appointments', api.getAppointments], ['medicines', api.getMedicines], ['doctors', api.getDoctors], ['doctorDashboard', api.getDoctorDashboard], ['prescriptions', api.getPrescriptions]];
    try {
      const results = await Promise.all(specs.map(async ([key, fn]) => [key, await fn()]));
      const next = Object.fromEntries(results);
      if ('patients' in next) setPatients(next.patients);
      if ('appointments' in next) setAppointments(next.appointments);
      if ('medicines' in next) setMedicines(next.medicines);
      if ('doctors' in next) setDoctors(next.doctors);
      if ('receptionOverview' in next) setReceptionOverview(next.receptionOverview);
      if ('doctorDashboard' in next) setDoctorDashboard(next.doctorDashboard);
      if ('pharmacyDashboard' in next) setPharmacyDashboard(next.pharmacyDashboard);
      if ('prescriptions' in next) setPrescriptions(next.prescriptions);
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
      setActive(user.role === 'receptionist' ? 'Reception' : user.role === 'pharmacist' ? 'Pharmacy' : user.role === 'patient' ? 'My health' : 'Overview');
    }).catch(() => {
      if (!activeSession) return;
      clearSession();
      setIsLoggedIn(false);
    });
    return () => { activeSession = false; };
  }, [isLoggedIn]);

  const handleLogin = async (credentials) => {
    try {
      const res = await api.login(credentials);
      if (res && res.user) {
        setCurrentUser(res.user);
        setUserState(res.user);
        setIsLoggedIn(true);
        sessionStorage.setItem('medisync_access', res.access || res.token);
        if (res.refresh) sessionStorage.setItem('medisync_refresh', res.refresh);
        if (res.user.role === 'receptionist') setActive('Reception');
        else if (res.user.role === 'pharmacist') setActive('Pharmacy');
        else if (res.user.role === 'patient') setActive('My health');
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
    if (!patientId || !selectedPatient || !timeVal) return;

    try {
      await api.createAppointment({
        patient_id: patientId,
        time: timeVal,
        reason,
        date: new Date().toISOString().split('T')[0],
      });
      await refreshData();
      setShowAppointment(false);
      notify('Appointment added to today’s schedule');
    } catch (err) { setApiError(err.message); throw err; }
  };

  // Patient Registration Handler
  const handleAddPatient = async (patientData) => {
    try {
      await api.createPatient(patientData);
      await refreshData();
      notify(`Registered ${patientData.name} into patient directory`);
    } catch (err) { setApiError(err.message); throw err; }
  };

  // Doctor Assignment Handler
  const handleAssignDoctor = async (patientId, doctorId, notes) => {
    const doc = doctors.find((d) => String(d.id) === String(doctorId));
    try {
      await api.assignDoctor(patientId, doctorId, notes);
      await refreshData();
      notify(`Successfully assigned to ${doc?.title || 'physician'}`);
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

  // Consultation Submission
  const handleSaveConsultation = async (consultationData) => {
    try {
      await api.createConsultation(consultationData);
      await refreshData();
      notify(`Consultation for ${consultationData.diagnosis} recorded successfully`);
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

  // Prescription Fulfillment Handler
  const handleFulfillPrescription = async (rxId) => {
    try {
      await api.fulfillPrescription(rxId);
      await refreshData();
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
    'My health': 'My health',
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
        {prescriptions.map((item) => (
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
        { label: 'Pharmacy', icon: 'pill', group: 'WORKSPACE' },
      ];
    } else {
      return [
        { label: 'Overview', icon: 'grid', group: 'WORKSPACE' },
        { label: 'Appointments', icon: 'calendar', group: 'CLINICAL' },
        { label: 'Patients', icon: 'users', group: 'CLINICAL' },
        { label: 'Prescriptions', icon: 'file', group: 'CLINICAL', badge: prescriptions.filter((p) => p.status === 'Pending').length || null },
      ];
    }
  }, [currentUser.role, prescriptions]);

  if (!isLoggedIn) {
    return (
      <LoginPage
        onLogin={handleLogin}
        onRegister={handlePatientRegister}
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
            <Icon name="down" size={15} />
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
          <div className="profile-button">
            <Avatar initials={currentUser.avatar_initials} tone={currentUser.avatar_tone} />
            <span>
              <strong>{currentUser.title}</strong>
              <small>{currentUser.department || currentUser.specialization}</small>
            </span>
            <Icon name="more" size={17} />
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

            <span className="topbar-divider" />
            <div className="top-profile">
              <Avatar initials={currentUser.avatar_initials} tone={currentUser.avatar_tone} />
              <Icon name="down" size={14} />
            </div>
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
              <span className="page-date">{new Date().toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' }).toUpperCase()}</span>
              <h1>{pageTitle}</h1>
              <p>
                {active === 'Overview'
                  ? 'A clearer picture of care, all in one place.'
                  : active === 'Reception'
                  ? 'Front desk operations, patient check-ins, and physician dispatch.'
                  : active === 'Pharmacy'
                  ? 'Dispensary warehouse, stock movements, and prescription fulfillment.'
                  : `Everything you need to manage ${active.toLowerCase()} in MediSync.`}
              </p>
            </div>
            {active === 'Overview' && (
              <button className="soft-button heading-appointment" onClick={() => setShowAppointment(true)}>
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
              onOpenMedicalHistory={(pId) => setHistoryPatientId(pId)}
              onOpenNewConsultation={(pt) => setConsultingPatient(pt)}
              onOpenNewAppointment={() => setShowAppointment(true)}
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
              onOpenNewAppointment={() => setShowAppointment(true)}
              onUpdateAppointmentStatus={handleUpdateAppointmentStatus}
              notify={notify}
            />
          )}

          {active === 'Pharmacy' && currentUser.role === 'pharmacist' && (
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
            <span>© {new Date().getFullYear()} MediSync Health</span>
            <span><i /> Session active · Records available by role</span>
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
              Patient
              <select name="patient_id" defaultValue="" required autoFocus>
                <option value="" disabled>Select a registered patient</option>
                {patients.map((patient) => <option key={patient.id} value={patient.id}>{patient.name} · {patient.id}</option>)}
              </select>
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
              <button type="submit" className="soft-button" disabled={!patients.length}>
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
