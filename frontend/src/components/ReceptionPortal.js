import React, { useState } from 'react';
import { Icon, Avatar, Status, EmptyState } from './common';

export function ReceptionPortal({
  overview,
  patients = [],
  appointments = [],
  doctors = [],
  query = '',
  onOpenAddPatient,
  onOpenAssignDoctor,
  onOpenNewAppointment,
  onRescheduleAppointment,
  onCancelAppointment,
  onUpdateAppointmentStatus,
  notify,
}) {
  const [subTab, setSubTab] = useState('queue'); // queue | directory | assignments

  const filteredPatients = patients.filter((p) =>
    `${p.name} ${p.id} ${p.condition} ${p.phone} ${p.assigned_doctor?.title || ''} ${p.pending_doctor || ''}`.toLowerCase().includes(query.toLowerCase())
  );

  const filteredAppointments = appointments.filter((a) =>
    `${a.patient} ${a.patient_id} ${a.appointment_id} ${a.detail} ${a.time} ${a.date} ${a.status} ${a.doctor || ''}`.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <>
      {/* Front Desk Banner */}
      <section className="reception-banner">
        <span className="stat-icon mint">
          <Icon name="building" />
        </span>
        <div>
          <span className="section-kicker">FRONT DESK · MAIN LOBBY</span>
          <h3>Good morning, front desk</h3>
          <p>Coordinate patient arrivals, streamline physician triage, and manage the clinic schedule.</p>
        </div>
        <span className="availability">
          <i /> Desk is open
        </span>
      </section>

      {/* Front Desk Live Stats */}
      <section className="stat-grid reception-stats" aria-label="Reception desk metrics">
        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon mint"><Icon name="users" /></span>
            <span className="stat-note">Right now</span>
          </div>
          <div className="stat-number">{String(overview?.total_patients ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Registered patients</div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon lilac"><Icon name="clock" /></span>
          <span className="stat-note">Today</span>
          </div>
          <div className="stat-number">{String(overview?.upcoming_appointments ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Upcoming appointments</div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon peach"><Icon name="calendar" /></span>
            <span className="stat-note">Today</span>
          </div>
          <div className="stat-number">{String(overview?.scheduled_today ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Scheduled visits</div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon sky"><Icon name="check" /></span>
            <span className="trend">↗ Completed</span>
          </div>
          <div className="stat-number">{String(overview?.completed ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Visits completed</div>
        </article>

        <article className="stat-card">
          <div className="stat-top"><span className="stat-icon peach"><Icon name="close" /></span><span className="stat-note">All time</span></div>
          <div className="stat-number">{String(overview?.cancelled ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Cancelled appointments</div>
        </article>
      </section>

      {/* Sub-Tabs for Reception Desk */}
      <div className="sub-tabs">
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'queue' ? 'active' : ''}`}
          onClick={() => setSubTab('queue')}
        >
          Waiting Room & Queue ({filteredAppointments.length})
        </button>
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'directory' ? 'active' : ''}`}
          onClick={() => setSubTab('directory')}
        >
          Patient Directory ({filteredPatients.length})
        </button>
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'assignments' ? 'active' : ''}`}
          onClick={() => setSubTab('assignments')}
        >
          Doctor Assignment Hub ({doctors.length} Doctors)
        </button>
      </div>

      {!!overview?.recent_patients?.length && <section className="panel data-panel" style={{ marginTop: 14 }}>
        <div className="panel-heading"><div><span className="section-kicker">LATEST INTAKE</span><h3>Recent patient registrations</h3></div></div>
        <div className="appointment-list">{overview.recent_patients.map((patient) => <div className="appointment-row" key={patient.id}>
          <Avatar initials={patient.initials} tone={patient.tone} /><div className="appointment-person"><strong>{patient.name}</strong><span>{patient.id} · {patient.created_at ? new Date(patient.created_at).toLocaleDateString() : 'Recently registered'}</span></div>
          <button className="soft-button" onClick={() => onOpenNewAppointment(patient)}>Book appointment</button>
        </div>)}</div>
      </section>}

      {/* TAB 1: WAITING ROOM & QUEUE */}
      {subTab === 'queue' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
                <span className="section-kicker">LIVE SCHEDULE · {overview?.scheduled_today || 0} TODAY</span>
                <h3>Appointments <span className="count-badge">{filteredAppointments.length} records</span></h3>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="soft-button" onClick={onOpenNewAppointment}>
                <Icon name="plus" size={16} /> Book appointment
              </button>
            </div>
          </div>

          <div className="filter-strip">
            <span><Icon name="clock" size={16} /> Queue order</span>
            <span className="availability"><i /> Live updates</span>
          </div>

          <div className="appointment-list">
            {filteredAppointments.length ? (
              filteredAppointments.map((item, index) => (
                <div className="appointment-row" key={item.id || `${item.patient}-${index}`}>
                  <div className="appointment-time">
                    {item.time}
                    <span>{item.date} · {item.appointment_id}</span>
                  </div>
                  <Avatar initials={item.initials} tone={item.tone} />
                  <div className="appointment-person">
                    <strong>{item.patient}</strong>
                    <span>{item.detail} · Dr. {item.doctor || 'Assigned Physician'}</span>
                  </div>
                  <Status>{item.status}</Status>
                  <div style={{ display: 'flex', gap: 4, marginLeft: 8 }}>
                    {item.status === 'Requested' && <button className="cancel-button" onClick={() => onCancelAppointment(item)}>Cancel request</button>}
                    {['Scheduled', 'Confirmed'].includes(item.status) && <>
                      <button className="soft-button" onClick={() => onRescheduleAppointment(item)}>Reschedule</button>
                      <button className="cancel-button" onClick={() => onCancelAppointment(item)}>Cancel</button>
                    </>}
                  </div>
                </div>
              ))
            ) : (
              <EmptyState message="No appointments match your search." />
            )}
          </div>
        </section>
      )}

      {/* TAB 2: PATIENT DIRECTORY */}
      {subTab === 'directory' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">PATIENT RECORDS</span>
              <h3>Patient directory <span className="count-badge">{filteredPatients.length} registered</span></h3>
            </div>
            <button className="soft-button" onClick={onOpenAddPatient}>
              <Icon name="plus" size={16} /> Register patient
            </button>
          </div>

          <div className="filter-strip">
            <span><Icon name="users" size={16} /> All registered patients</span>
            <span>Patient intake</span>
          </div>

          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Patient</th>
                  <th>Patient ID</th>
                  <th>Condition</th>
                  <th>Assigned Physician</th>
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
                      <span className="badge badge-mint" style={{ fontSize: 9 }}>
                        {patient.condition || 'General'}
                      </span>
                    </td>
                    <td>
                      {patient.assigned_doctor?.title ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <Avatar initials={patient.assigned_doctor.avatar_initials || 'DR'} tone={patient.assigned_doctor.avatar_tone || 'green'} size="small" />
                          <div>
                            <strong style={{ fontSize: 10, color: 'var(--ink)' }}>{patient.assigned_doctor.title}</strong>
                            <span style={{ display: 'block', fontSize: 8, color: 'var(--ink-soft)' }}>{patient.assigned_doctor.specialization}</span>
                          </div>
                        </div>
                      ) : patient.pending_doctor ? (
                        <span style={{ color: '#b37c42', fontSize: 10, fontWeight: 600 }}>Awaiting {patient.pending_doctor}</span>
                      ) : (
                        <span style={{ color: '#b37c42', fontSize: 10, fontWeight: 600 }}>Unassigned</span>
                      )}
                    </td>
                    <td className="muted-cell">{patient.lastVisit}</td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <button className="soft-button" style={{ height: 26, fontSize: 9, padding: '0 8px' }} onClick={() => onOpenNewAppointment(patient)}><Icon name="calendar" size={13} /> Book</button>
                        <button
                          className="soft-button"
                          style={{ height: 26, fontSize: 9, padding: '0 8px' }}
                          onClick={() => onOpenAssignDoctor(patient)}
                        >
                          <Icon name="userCheck" size={13} /> {patient.assigned_doctor || patient.pending_doctor ? 'Change Doctor' : 'Assign Dr.'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!filteredPatients.length && <EmptyState message="No patients match your search." />}
          </div>
        </section>
      )}

      {/* TAB 3: DOCTOR ASSIGNMENT HUB */}
      {subTab === 'assignments' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">WORKLOAD TRIAGE & CLINICAL ROUTING</span>
              <h3>Doctor Assignment Hub</h3>
            </div>
          </div>

          {/* Doctor Roster Cards */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12, marginTop: 14 }}>
            {doctors.map((doc) => (
              <div key={doc.id} style={{ border: '1px solid var(--line)', borderRadius: 9, padding: 14, background: '#fff' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <Avatar initials={doc.avatar_initials || 'DR'} tone={doc.avatar_tone || 'green'} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <strong style={{ fontSize: 12, color: 'var(--ink)', display: 'block' }}>{doc.title}</strong>
                    <span style={{ fontSize: 10, color: 'var(--ink-soft)' }}>{doc.specialization} · {doc.department}</span>
                  </div>
                  {doc.is_available && (
                    <span style={{ fontSize: 8, color: '#4f9869', display: 'flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#4f9869' }} /> Active
                    </span>
                  )}
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 12, paddingTop: 10, borderTop: '1px solid #f1f4f2', fontSize: 10 }}>
                  <div>
                    <span style={{ color: 'var(--ink-faint)' }}>Assigned Patients: </span>
                    <strong style={{ color: 'var(--green-800)' }}>{doc.assigned_patients_count || 0}</strong>
                  </div>
                  <div>
                    <span style={{ color: 'var(--ink-faint)' }}>Today's Visits: </span>
                    <strong style={{ color: 'var(--ink)' }}>{doc.today_appointments_count || 0}</strong>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Quick Assignment Table */}
          <div style={{ marginTop: 20 }}>
            <h4 style={{ fontSize: 12, color: 'var(--ink)', marginBottom: 8 }}>Patient Physician Assignments</h4>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Patient</th>
                    <th>ID</th>
                    <th>Clinical Complaint</th>
                    <th>Current Attending Doctor</th>
                    <th>Assignment Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredPatients.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <div className="table-person">
                          <Avatar initials={p.initials} tone={p.tone} size="small" />
                          <strong>{p.name}</strong>
                        </div>
                      </td>
                      <td className="muted-cell">{p.id}</td>
                      <td>{p.condition}</td>
                      <td>
                        <strong>{p.assigned_doctor?.title || (p.pending_doctor ? `Awaiting ${p.pending_doctor}` : 'None (Unassigned)')}</strong>
                      </td>
                      <td>
                        <Status>{p.assigned_doctor ? 'Active' : p.pending_doctor ? 'Requested' : 'Waiting'}</Status>
                      </td>
                      <td>
                        <button
                          className="soft-button"
                          style={{ height: 26, fontSize: 9, padding: '0 8px' }}
                          onClick={() => onOpenAssignDoctor(p)}
                        >
                          <Icon name="userCheck" size={13} /> {p.assigned_doctor || p.pending_doctor ? 'Change Doctor' : 'Assign Doctor'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
    </>
  );
}
