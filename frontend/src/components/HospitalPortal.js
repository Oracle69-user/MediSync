import React, { useEffect, useMemo, useState } from 'react';
import { Avatar, EmptyState, Icon, Status } from './common';

const TABS = ['Overview', 'Doctors', 'Patients', 'Appointments', 'Medical records', 'Profile & settings'];

export function HospitalPortal({ user, dashboard, doctors = [], patients = [], appointments = [], query = '', onAddPatient, onOpenPatient, onLogout, onRefresh, onSaveProfile }) {
  const [tab, setTab] = useState('Overview');
  const [profile, setProfile] = useState({ name: '', address: '', phone: '' });
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState('');
  useEffect(() => setProfile({ name: dashboard?.name || user.title || '', address: dashboard?.address || '', phone: dashboard?.phone || '' }), [dashboard, user.title]);
  const filteredPatients = useMemo(() => patients.filter((p) => `${p.name} ${p.id} ${p.condition || ''} ${p.phone || ''}`.toLowerCase().includes(query.toLowerCase())), [patients, query]);
  const filteredDoctors = useMemo(() => doctors.filter((d) => `${d.title} ${d.specialization} ${d.department}`.toLowerCase().includes(query.toLowerCase())), [doctors, query]);
  const filteredAppointments = useMemo(() => appointments.filter((a) => `${a.patient} ${a.doctor} ${a.detail || ''} ${a.status}`.toLowerCase().includes(query.toLowerCase())), [appointments, query]);
  const openPatient = (patient) => onOpenPatient(patient.id);

  return <div className="hospital-portal">
    <section className="hospital-banner">
      <div><span className="eyebrow"><span className="live-dot" /> HOSPITAL OPERATIONS</span><h2>{dashboard?.name || user.title}</h2><p>Operational overview for your registered care community.</p></div>
      <span className="hospital-mark"><Icon name="building" size={26} /></span>
    </section>
    <nav className="sub-tabs hospital-tabs" aria-label="Hospital sections">{TABS.map((item) => <button key={item} type="button" className={`sub-tab-btn ${tab === item ? 'active' : ''}`} onClick={() => setTab(item)}>{item}</button>)}</nav>

    {tab === 'Overview' && <>
      <section className="stat-grid hospital-stats" aria-label="Hospital statistics">
        {[['Registered patients', dashboard?.patient_count ?? patients.length, 'users'], ['Registered doctors', dashboard?.doctor_count ?? doctors.length, 'pulse'], ['Appointments', dashboard?.appointment_count ?? appointments.length, 'calendar'], ['Records and reports', dashboard?.medical_record_count ?? '—', 'file']].map(([label, value, icon]) => <article className="stat-card" key={label}><div className="stat-top"><span className="stat-icon sky"><Icon name={icon} /></span><span className="trend">Live data</span></div><div className="stat-number">{value}</div><div className="stat-label">{label}</div></article>)}
      </section>
      <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">TODAY AT A GLANCE</span><h3>Upcoming care activity</h3></div><button className="soft-button" onClick={() => setTab('Appointments')}>View appointments <Icon name="arrow" size={14} /></button></div>
        {filteredAppointments.length ? <div className="table-scroll"><table><thead><tr><th>Patient</th><th>Doctor</th><th>Date & time</th><th>Visit</th><th>Status</th></tr></thead><tbody>{filteredAppointments.slice(0, 6).map((a) => <tr key={a.id}><td>{a.patient}</td><td>{a.doctor}</td><td>{a.date} · {a.time}</td><td>{a.detail || a.visit_type}</td><td><Status>{a.status}</Status></td></tr>)}</tbody></table></div> : <EmptyState message="No appointments have been registered for this hospital." />}
      </section>
    </>}

    {tab === 'Doctors' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">MEDICAL STAFF</span><h3>Registered doctors <span className="count-badge">{filteredDoctors.length}</span></h3></div></div>{filteredDoctors.length ? <div className="hospital-doctor-grid">{filteredDoctors.map((d) => <article className="hospital-doctor-card" key={d.id}><Avatar initials={d.avatar_initials} tone={d.avatar_tone} /><div><strong>{d.title}</strong><span>{d.specialization}</span><small>{d.department}</small></div><div className="doctor-card-count"><strong>{d.assigned_patients_count}</strong><span>patients</span></div></article>)}</div> : <EmptyState message="No doctors are registered with this hospital." />}</section>}

    {(tab === 'Patients' || tab === 'Medical records') && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">{tab === 'Patients' ? 'PATIENT DIRECTORY' : 'AUTHORIZED CLINICAL RECORDS'}</span><h3>{tab === 'Patients' ? 'Hospital patients' : 'Medical records'} <span className="count-badge">{filteredPatients.length}</span></h3></div>{tab === 'Patients' && <button className="soft-button" onClick={onAddPatient}><Icon name="plus" size={15} /> Add patient</button>}</div><div className="table-scroll"><table><thead><tr><th>Patient</th><th>Patient ID</th><th>Condition</th><th>Assigned doctor</th><th>Last visit</th><th>Details</th></tr></thead><tbody>{filteredPatients.map((p) => <tr key={p.id}><td><div className="table-person"><Avatar initials={p.initials} tone={p.tone} /><div><strong>{p.name}</strong><span>{p.age} years · {p.gender}</span></div></div></td><td>{p.id}</td><td>{p.condition || '—'}</td><td>{p.assigned_doctor?.title || 'Unassigned'}</td><td>{p.lastVisit || '—'}</td><td><button type="button" className="soft-button" onClick={() => openPatient(p)}>View records</button></td></tr>)}</tbody></table>{!filteredPatients.length && <EmptyState message="No hospital patients match your search." />}</div></section>}

    {tab === 'Appointments' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">HOSPITAL SCHEDULE</span><h3>Appointments <span className="count-badge">{filteredAppointments.length}</span></h3></div></div>{filteredAppointments.length ? <div className="table-scroll"><table><thead><tr><th>Patient</th><th>Doctor</th><th>Date</th><th>Time</th><th>Visit</th><th>Status</th></tr></thead><tbody>{filteredAppointments.map((a) => <tr key={a.id}><td>{a.patient}</td><td>{a.doctor}</td><td>{a.date}</td><td>{a.time}</td><td>{a.detail || a.visit_type}</td><td><Status>{a.status}</Status></td></tr>)}</tbody></table></div> : <EmptyState message="No appointments match your search." />}</section>}

    {tab === 'Profile & settings' && <section className="panel data-panel profile-settings"><div className="panel-heading"><div><span className="section-kicker">ORGANIZATION ACCOUNT</span><h3>Hospital profile & settings</h3></div></div><p className="profile-account-id">Signed in as <strong>{user.username}</strong> · Hospital administrator</p><form className="hospital-profile-form" onSubmit={async (event) => { event.preventDefault(); setSavingProfile(true); setProfileMessage(''); try { await onSaveProfile(profile); setProfileMessage('Hospital profile saved.'); } catch (error) { setProfileMessage(error.message || 'Unable to save profile.'); } finally { setSavingProfile(false); } }}><label>Organization name<input required maxLength="180" value={profile.name} onChange={(event) => setProfile({ ...profile, name: event.target.value })} /></label><label>Address<input maxLength="255" value={profile.address} onChange={(event) => setProfile({ ...profile, address: event.target.value })} /></label><label>Phone<input maxLength="30" value={profile.phone} onChange={(event) => setProfile({ ...profile, phone: event.target.value })} /></label><div className="profile-actions"><button type="submit" className="soft-button" disabled={savingProfile}>{savingProfile ? 'Saving…' : 'Save profile'}</button><button type="button" className="cancel-button" onClick={onLogout}>Sign out</button></div>{profileMessage && <p role="status" className="profile-message">{profileMessage}</p>}</form><button type="button" className="text-button" onClick={onRefresh}>Refresh hospital records</button></section>}
  </div>;
}
