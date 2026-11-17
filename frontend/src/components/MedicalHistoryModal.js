import React, { useState, useEffect } from 'react';
import { Icon, Avatar, Status, EmptyState } from './common';
import { api } from '../api';

export function MedicalHistoryModal({ patientId, initialHistory = null, onClose, onStartConsultation }) {
  const [history, setHistory] = useState(initialHistory);
  const [loading, setLoading] = useState(!initialHistory);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('consultations'); // consultations | prescriptions | appointments

  useEffect(() => {
    if (initialHistory) {
      setHistory(initialHistory);
      setLoading(false);
      return undefined;
    }
    let mounted = true;
    setLoading(true);
    api.getPatientHistory(patientId)
      .then((data) => {
        if (mounted) {
          setHistory(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (mounted) {
          setError(err.message || 'Failed to load medical history.');
          setLoading(false);
        }
      });
    return () => { mounted = false; };
  }, [patientId, initialHistory]);

  const patient = history?.patient;
  const consultations = history?.consultations || [];
  const prescriptions = history?.prescriptions || [];
  const appointments = history?.appointments || [];

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="appointment-modal modal-xl">
        <div className="modal-heading">
          <div>
            <span className="section-kicker">LONGITUDINAL CLINICAL RECORD</span>
            <h2>Patient Medical History</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>

        {loading ? (
          <div style={{ padding: '30px 10px', textAlign: 'center', color: 'var(--ink-faint)', fontSize: 12 }}>
            Loading patient medical records...
          </div>
        ) : error ? (
          <div style={{ padding: '16px', background: '#fdeded', color: '#c0392b', borderRadius: 8, fontSize: 12 }}>
            {error}
          </div>
        ) : (
          <>
            {/* Patient Header Banner */}
            <div style={{ background: '#f6f9f6', border: '1px solid #e7eee7', borderRadius: 9, padding: '14px 16px', marginBottom: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <Avatar initials={patient?.initials} tone={patient?.tone} size="large" />
                  <div>
                    <h3 style={{ margin: 0, fontSize: 16, color: 'var(--ink)' }}>{patient?.name}</h3>
                    <div style={{ fontSize: 11, color: 'var(--ink-soft)', marginTop: 2 }}>
                      {patient?.id} · {patient?.age} yrs · {patient?.gender} · Blood: <b>{patient?.blood_group || 'N/A'}</b>
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <button
                    type="button"
                    className="soft-button"
                    onClick={() => {
                      if (onStartConsultation) onStartConsultation(patient);
                    }}
                  >
                    <Icon name="plus" size={15} /> Start Consultation
                  </button>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 10, marginTop: 12, paddingTop: 10, borderTop: '1px solid #eef2ee', fontSize: 10 }}>
                <div><span style={{ color: 'var(--ink-faint)' }}>Current Condition:</span> <strong style={{ color: 'var(--ink)' }}>{patient?.condition || 'None recorded'}</strong></div>
                <div><span style={{ color: 'var(--ink-faint)' }}>Assigned Doctor:</span> <strong style={{ color: 'var(--green-800)' }}>{patient?.assigned_doctor?.title || 'Unassigned'}</strong></div>
                <div><span style={{ color: 'var(--ink-faint)' }}>Allergies:</span> <strong style={{ color: '#b34a42' }}>{patient?.allergies || 'None reported'}</strong></div>
                <div><span style={{ color: 'var(--ink-faint)' }}>Phone:</span> <strong style={{ color: 'var(--ink)' }}>{patient?.phone || 'N/A'}</strong></div>
              </div>
            </div>

            {/* Sub-Tabs */}
            <div className="sub-tabs">
              <button
                type="button"
                className={`sub-tab-btn ${tab === 'consultations' ? 'active' : ''}`}
                onClick={() => setTab('consultations')}
              >
                Previous Consultations ({consultations.length})
              </button>
              <button
                type="button"
                className={`sub-tab-btn ${tab === 'prescriptions' ? 'active' : ''}`}
                onClick={() => setTab('prescriptions')}
              >
                Prescription History ({prescriptions.length})
              </button>
              <button
                type="button"
                className={`sub-tab-btn ${tab === 'appointments' ? 'active' : ''}`}
                onClick={() => setTab('appointments')}
              >
                Appointments ({appointments.length})
              </button>
            </div>

            {/* Content per sub-tab */}
            {tab === 'consultations' && (
              <div className="history-timeline" style={{ maxHeight: 380, overflowY: 'auto' }}>
                {consultations.length === 0 ? (
                  <EmptyState message="No prior consultation records in database for this patient." />
                ) : (
                  consultations.map((c) => (
                    <article className="history-card" key={c.id}>
                      <div className="history-header">
                        <div>
                          <strong>{c.diagnosis}</strong>
                          <div style={{ fontSize: 10, color: 'var(--ink-soft)', marginTop: 2 }}>
                            Conducted by <b>{c.doctor}</b> ({c.doctor_specialization})
                          </div>
                        </div>
                        <span>{c.formatted_date}</span>
                      </div>

                      {c.symptoms && (
                        <p style={{ margin: '6px 0', fontSize: 10, color: 'var(--ink-soft)' }}>
                          <strong style={{ color: 'var(--ink)' }}>Symptoms: </strong>{c.symptoms}
                        </p>
                      )}

                      {c.treatment && (
                        <p style={{ margin: '6px 0', fontSize: 10, color: 'var(--ink-soft)' }}>
                          <strong style={{ color: 'var(--ink)' }}>Treatment Plan: </strong>{c.treatment}
                        </p>
                      )}

                      {c.notes && (
                        <p style={{ margin: '6px 0', fontSize: 10, color: '#68776e', fontStyle: 'italic' }}>
                          <strong style={{ fontStyle: 'normal', color: 'var(--ink)' }}>Clinical Notes: </strong>{c.notes}
                        </p>
                      )}

                      {/* Vitals */}
                      {c.vitals && Object.keys(c.vitals).length > 0 && (
                        <div className="vitals-grid">
                          {c.vitals.bp && <div className="vitals-item"><small>Blood Pressure</small><strong>{c.vitals.bp}</strong></div>}
                          {c.vitals.pulse && <div className="vitals-item"><small>Pulse Rate</small><strong>{c.vitals.pulse}</strong></div>}
                          {c.vitals.temp && <div className="vitals-item"><small>Temperature</small><strong>{c.vitals.temp}</strong></div>}
                          {c.vitals.weight && <div className="vitals-item"><small>Weight</small><strong>{c.vitals.weight}</strong></div>}
                        </div>
                      )}

                      {/* Linked Prescriptions */}
                      {c.prescriptions && c.prescriptions.length > 0 && (
                        <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid #f1f4f2' }}>
                          <span style={{ fontSize: 9, fontWeight: 700, color: 'var(--ink-faint)', textTransform: 'uppercase', letterSpacing: 0.5 }}>
                            Prescribed Medications:
                          </span>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>
                            {c.prescriptions.map((p) => (
                              <div key={p.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', background: '#fbfcfb', padding: '6px 10px', borderRadius: 6, border: '1px solid #edf1ed', fontSize: 10 }}>
                                <div>
                                  <strong style={{ color: 'var(--ink)' }}>{p.prescription_number}</strong>
                                  <span style={{ color: 'var(--ink-soft)', marginLeft: 8 }}>
                                    {p.items?.map(i => `${i.medicine_name} (${i.dosage}, ${i.duration})`).join(', ')}
                                  </span>
                                </div>
                                <Status>{p.status}</Status>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </article>
                  ))
                )}
              </div>
            )}

            {tab === 'prescriptions' && (
              <div style={{ maxHeight: 380, overflowY: 'auto' }}>
                {prescriptions.length === 0 ? (
                  <EmptyState message="No prescriptions issued yet for this patient." />
                ) : (
                  <div className="prescription-list">
                    {prescriptions.map((p) => (
                      <div className="prescription-row" key={p.id} style={{ padding: '10px 0' }}>
                        <div className="prescription-person">
                          <strong>{p.prescription_number}</strong>
                          <span>Issued by {p.doctor_name} · {p.formatted_date}</span>
                        </div>
                        <div style={{ flex: 1.5, fontSize: 10 }}>
                          {p.items?.map((item, idx) => (
                            <div key={idx} style={{ marginBottom: 3 }}>
                              <strong style={{ color: 'var(--ink)' }}>{item.medicine_name}</strong> - {item.dosage} ({item.frequency}, {item.duration})
                            </div>
                          ))}
                        </div>
                        <Status>{p.status}</Status>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {tab === 'appointments' && (
              <div style={{ maxHeight: 380, overflowY: 'auto' }}>
                {appointments.length === 0 ? (
                  <EmptyState message="No appointment records found." />
                ) : (
                  <div className="appointment-list">
                    {appointments.map((a) => (
                      <div className="appointment-row" key={a.id}>
                        <div className="appointment-time">{a.time}<span>{a.date}</span></div>
                        <div className="appointment-person">
                          <strong>{a.detail}</strong>
                          <span>Physician: {a.doctor}</span>
                        </div>
                        <Status>{a.status}</Status>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="modal-actions">
              <button type="button" className="cancel-button" onClick={onClose}>Close Record</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
