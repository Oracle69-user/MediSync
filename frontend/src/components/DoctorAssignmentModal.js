import React, { useState } from 'react';
import { Icon, Avatar } from './common';

export function DoctorAssignmentModal({ patient, doctors, onClose, onAssign }) {
  const [selectedDoctorId, setSelectedDoctorId] = useState(patient?.assigned_doctor?.id || '');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!patient) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedDoctorId) {
      setError('Please select a doctor to assign.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await onAssign(patient.id, selectedDoctorId, notes);
      onClose();
    } catch (err) {
      setError(err.message || 'Failed to assign doctor.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="appointment-modal modal-lg" onSubmit={handleSubmit}>
        <div className="modal-heading">
          <div>
            <span className="section-kicker">RECEPTION · CLINICAL DISPATCH</span>
            <h2>Assign Physician</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>

        {error && <div style={{ background: '#fdeded', color: '#c0392b', padding: '8px 12px', borderRadius: 6, fontSize: 11, marginBottom: 14 }}>{error}</div>}

        <div style={{ background: '#f8faf8', border: '1px solid #eef2ee', borderRadius: 8, padding: '12px 14px', marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Avatar initials={patient.initials} tone={patient.tone} />
            <div>
              <strong style={{ fontSize: 13, color: 'var(--ink)' }}>{patient.name}</strong>
              <div style={{ fontSize: 10, color: 'var(--ink-soft)' }}>
                {patient.id} · {patient.age} yrs · {patient.gender} · Condition: <b>{patient.condition || 'General'}</b>
              </div>
            </div>
          </div>
          <div style={{ marginTop: 8, fontSize: 10, color: '#68776e', borderTop: '1px solid #edf1ee', paddingTop: 6 }}>
            Currently Assigned: <strong>{patient.assigned_doctor?.title ? `${patient.assigned_doctor.title} (${patient.assigned_doctor.specialization})` : 'Unassigned'}</strong>
          </div>
        </div>

        <div style={{ marginBottom: 14 }}>
          <label style={{ display: 'block', fontSize: 10, fontWeight: 700, color: '#53645a', marginBottom: 8 }}>
            Select Attending Doctor:
          </label>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(250px, 1fr))', gap: 10, maxHeight: 240, overflowY: 'auto' }}>
            {doctors.map((doc) => {
              const isSelected = String(selectedDoctorId) === String(doc.id);
              return (
                <div
                  key={doc.id}
                  onClick={() => setSelectedDoctorId(doc.id)}
                  style={{
                    border: isSelected ? '2px solid var(--green-600)' : '1px solid var(--line)',
                    background: isSelected ? '#edf5ef' : '#fff',
                    borderRadius: 8,
                    padding: '10px 12px',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 10,
                    transition: 'all .15s'
                  }}
                >
                  <Avatar initials={doc.avatar_initials || 'DR'} tone={doc.avatar_tone || 'green'} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <strong style={{ display: 'block', fontSize: 11, color: 'var(--ink)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {doc.title}
                    </strong>
                    <span style={{ display: 'block', fontSize: 9, color: 'var(--ink-soft)' }}>
                      {doc.specialization} · {doc.department}
                    </span>
                    <div style={{ display: 'flex', gap: 6, marginTop: 4, alignItems: 'center' }}>
                      <span className="badge badge-mint" style={{ fontSize: 8 }}>
                        {doc.assigned_patients_count || 0} patients
                      </span>
                      {doc.is_available && (
                        <span style={{ fontSize: 8, color: '#4f9869', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                          <span style={{ width: 4, height: 4, borderRadius: '50%', background: '#4f9869' }} /> Available
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <label>
          Assignment Reason / Handover Notes
          <input
            name="notes"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. Assigned for cardiology review or routine follow-up"
          />
        </label>

        <div className="modal-actions">
          <button type="button" className="cancel-button" onClick={onClose}>Cancel</button>
          <button type="submit" className="soft-button" disabled={submitting}>
            <Icon name="userCheck" size={15} /> {submitting ? 'Assigning...' : 'Confirm Assignment'}
          </button>
        </div>
      </form>
    </div>
  );
}
