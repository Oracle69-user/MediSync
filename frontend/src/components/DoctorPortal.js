import React, { useState } from 'react';
import { Icon, Avatar, Status, EmptyState } from './common';

export function DoctorPortal({
  doctorUser,
  dashboard,
  assignedPatients = [],
  appointments = [],
  query = '',
  onOpenMedicalHistory,
  onOpenNewConsultation,
  onOpenNewAppointment,
  notify,
}) {
  const [subTab, setSubTab] = useState('overview'); // overview | patients | consultations

  const filteredPatients = assignedPatients.filter((p) =>
    `${p.name} ${p.id} ${p.condition} ${p.phone}`.toLowerCase().includes(query.toLowerCase())
  );

  const filteredAppointments = appointments.filter((a) =>
    `${a.patient} ${a.detail} ${a.time}`.toLowerCase().includes(query.toLowerCase())
  );

  const recentConsultations = dashboard?.recent_consultations || [];

  return (
    <>
      {/* Doctor Welcome Banner */}
      <section className="welcome-banner">
        <div className="welcome-copy">
          <span className="eyebrow"><span className="live-dot" /> YOUR CARE, CONNECTED</span>
          <h2>Good morning, {doctorUser?.title || 'Dr. Morgan'} <span className="wave">✳</span></h2>
          <p>Here’s what’s happening with your practice and assigned patients today.</p>
          <div style={{ display: 'flex', gap: 10, marginTop: 14 }}>
            <button className="banner-button" onClick={() => setSubTab('patients')}>
              View Assigned Patients <Icon name="arrow" size={14} />
            </button>
          </div>
        </div>
        <div className="banner-art" aria-hidden="true">
          <div className="art-ring art-ring-one" /><div className="art-ring art-ring-two" />
          <div className="art-cross"><span /><i /></div>
          <div className="art-pill">Medi<span>+</span></div>
        </div>
      </section>

      {/* Doctor Practice Stats */}
      <section className="stat-grid" aria-label="Practice statistics">
        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon mint"><Icon name="users" /></span>
            <span className="trend">Caseload</span>
          </div>
          <div className="stat-number">{dashboard?.total_assigned_patients ?? assignedPatients.length}</div>
          <div className="stat-label">Assigned patients <span>under your care</span></div>
          <div className="stat-spark spark-a"><i /><i /><i /><i /><i /><i /><i /><i /></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon lilac"><Icon name="calendar" /></span>
            <span className="trend">Today</span>
          </div>
          <div className="stat-number">{dashboard?.today_appointments_count ?? appointments.length}</div>
          <div className="stat-label">Scheduled visits <span>for today</span></div>
          <div className="stat-spark spark-b"><i /><i /><i /><i /><i /><i /><i /><i /></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon peach"><Icon name="file" /></span>
            <span className="stat-note">Pacing</span>
          </div>
          <div className="stat-number">{dashboard?.avg_consultation_time?.replace(' min', '') ?? '—'}{dashboard?.avg_consultation_time && <span className="stat-unit"> min</span>}</div>
          <div className="stat-label">Avg. consultation <span>per encounter</span></div>
          <div className="stat-spark spark-c"><i /><i /><i /><i /><i /><i /><i /><i /></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon sky"><Icon name="heart" /></span>
            <span className="trend">↗ High</span>
          </div>
          <div className="stat-number">{dashboard?.satisfaction_rate ?? '—'}</div>
          <div className="stat-label">Patient satisfaction <span>last 30 days</span></div>
          <div className="stat-spark spark-d"><i /><i /><i /><i /><i /><i /><i /><i /></div>
        </article>
      </section>

      {/* Doctor Sub-Tabs */}
      <div className="sub-tabs">
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'overview' ? 'active' : ''}`}
          onClick={() => setSubTab('overview')}
        >
          Daily Overview
        </button>
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'patients' ? 'active' : ''}`}
          onClick={() => setSubTab('patients')}
        >
          My Assigned Patients ({filteredPatients.length})
        </button>
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'consultations' ? 'active' : ''}`}
          onClick={() => setSubTab('consultations')}
        >
          Recent Consultations ({recentConsultations.length})
        </button>
      </div>

      {/* TAB 1: DAILY OVERVIEW */}
      {subTab === 'overview' && (
        <div className="content-grid">
          <section className="panel schedule-panel">
            <div className="panel-heading">
              <div>
                <span className="section-kicker">TODAY'S SCHEDULE</span>
                <h3>Assigned appointments <span className="count-badge">{filteredAppointments.length}</span></h3>
              </div>
              <button className="soft-button" onClick={onOpenNewAppointment}>
                <Icon name="plus" size={14} /> Book visit
              </button>
            </div>

            <div className="schedule-date">
              <span className="date-mark"><Icon name="calendar" size={16} /></span>
              <div>
                <strong>Today's Clinic Hours</strong>
                <span>{filteredAppointments.length} patient visits on roster</span>
              </div>
            </div>

            <div className="appointment-list">
              {filteredAppointments.length ? (
                filteredAppointments.map((item, index) => (
                  <div className="appointment-row" key={item.id || index}>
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
                      className="soft-button"
                      style={{ height: 26, fontSize: 9, padding: '0 8px' }}
                      onClick={() => onOpenNewConsultation({ id: item.patient_id || item.patient, name: item.patient, initials: item.initials, tone: item.tone })}
                    >
                      Consult
                    </button>
                  </div>
                ))
              ) : (
                <EmptyState message="No appointments scheduled for today." />
              )}
            </div>
          </section>

          <div className="right-column">
            <section className="panel activity-panel">
              <div className="panel-heading">
                <div>
                  <span className="section-kicker">PATIENT ENCOUNTERS</span>
                  <h3>Recent consultations</h3>
                </div>
              </div>
              <div className="activity-list">
                {recentConsultations.length ? (
                  recentConsultations.map((c) => (
                    <div className="activity-item" key={c.id}>
                      <span className="activity-icon activity-check"><Icon name="check" size={15} /></span>
                      <div>
                        <p><strong>{c.patient_name}</strong> · {c.diagnosis}</p>
                        <span>{c.formatted_date}</span>
                      </div>
                    </div>
                  ))
                ) : (
                  <EmptyState message="No consultations recorded yet." />
                )}
              </div>
            </section>

            <section className="care-tip">
              <span className="tip-icon"><Icon name="pulse" size={17} /></span>
              <div>
                <strong>Practice Quality Note</strong>
                <p>Prescriptions authored here are synced directly to the Pharmacy Portal for safe fulfillment.</p>
              </div>
            </section>
          </div>
        </div>
      )}

      {/* TAB 2: MY ASSIGNED PATIENTS */}
      {subTab === 'patients' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">DOCTOR CASELOAD</span>
              <h3>Assigned Patients <span className="count-badge">{filteredPatients.length} active</span></h3>
            </div>
            <span>Dr. {doctorUser?.title || 'Emily Morgan'}'s Clinic</span>
          </div>

          <div className="filter-strip">
            <span><Icon name="users" size={16} /> Patients assigned to you</span>
            <span>Click any patient to review medical history</span>
          </div>

          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Patient</th>
                  <th>Patient ID</th>
                  <th>Primary Diagnosis</th>
                  <th>Contact</th>
                  <th>Last Visit</th>
                  <th>Actions</th>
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
                    <td>
                      <span className="badge badge-mint">{patient.condition || 'General'}</span>
                    </td>
                    <td className="muted-cell">{patient.phone || patient.email || 'N/A'}</td>
                    <td className="muted-cell">{patient.lastVisit}</td>
                    <td>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button
                          className="soft-button"
                          style={{ height: 26, fontSize: 9, padding: '0 8px' }}
                          onClick={() => onOpenNewConsultation(patient)}
                        >
                          <Icon name="plus" size={13} /> Consult
                        </button>
                        <button
                          className="soft-button"
                          style={{ height: 26, fontSize: 9, padding: '0 8px' }}
                          onClick={() => onOpenMedicalHistory(patient.id)}
                        >
                          <Icon name="file" size={13} /> Medical History
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!filteredPatients.length && <EmptyState message="No assigned patients match your search." />}
          </div>
        </section>
      )}

      {/* TAB 3: RECENT CONSULTATIONS */}
      {subTab === 'consultations' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">CLINICAL RECORDS AUDIT</span>
              <h3>Consultations conducted</h3>
            </div>
          </div>

          <div className="history-timeline" style={{ marginTop: 14 }}>
            {recentConsultations.length ? (
              recentConsultations.map((c) => (
                <article className="history-card" key={c.id}>
                  <div className="history-header">
                    <div>
                      <strong>{c.patient_name} — {c.diagnosis}</strong>
                      <div style={{ fontSize: 10, color: 'var(--ink-soft)' }}>
                        Attending: <b>{c.doctor}</b> · {c.formatted_date}
                      </div>
                    </div>
                    <button
                      className="soft-button"
                      style={{ height: 26, fontSize: 9 }}
                      onClick={() => onOpenMedicalHistory(c.patient_id)}
                    >
                      Full History
                    </button>
                  </div>
                  {c.treatment && <p style={{ fontSize: 10, margin: '6px 0', color: 'var(--ink)' }}><strong>Treatment: </strong>{c.treatment}</p>}
                  {c.notes && <p style={{ fontSize: 10, margin: '6px 0', color: 'var(--ink-soft)' }}><strong>Notes: </strong>{c.notes}</p>}
                  {c.prescriptions && c.prescriptions.length > 0 && (
                    <div style={{ marginTop: 8, fontSize: 9, color: 'var(--green-700)' }}>
                      Prescribed: {c.prescriptions.map(p => p.prescription_number).join(', ')}
                    </div>
                  )}
                </article>
              ))
            ) : (
              <EmptyState message="No previous consultations conducted yet." />
            )}
          </div>
        </section>
      )}
    </>
  );
}
