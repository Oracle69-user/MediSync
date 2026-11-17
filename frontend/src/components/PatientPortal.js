import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { Icon, EmptyState } from './common';

export function PatientPortal({ user, notify }) {
  const [history, setHistory] = useState(null);
  const [consents, setConsents] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [selectedDoctor, setSelectedDoctor] = useState('');
  const [purpose, setPurpose] = useState('Continuity of care');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!user.patient_id) throw new Error('This account is not linked to a patient record. Contact the clinic administrator.');
    const [medicalHistory, permissions, staff] = await Promise.all([
      api.getPatientHistory(user.patient_id), api.getPatientConsents(user.patient_id), api.getDoctors(),
    ]);
    setHistory(medicalHistory);
    setConsents(permissions);
    setDoctors(staff);
  }, [user.patient_id]);

  useEffect(() => {
    load().catch((err) => setError(err.message)).finally(() => setBusy(false));
  }, [load]);

  const grant = async (event) => {
    event.preventDefault();
    setError('');
    try {
      await api.grantPatientConsent(user.patient_id, { doctor_id: selectedDoctor, purpose });
      await load();
      notify('Doctor access granted');
    } catch (err) { setError(err.message); }
  };

  const revoke = async (consentId) => {
    try {
      await api.revokePatientConsent(user.patient_id, consentId);
      await load();
      notify('Doctor access revoked');
    } catch (err) { setError(err.message); }
  };

  return (
    <>
      <section className="welcome-banner">
        <div className="welcome-copy">
          <span className="eyebrow"><span className="live-dot" /> YOUR HEALTH RECORD</span>
          <h2>Welcome, {user.title}</h2>
          <p>Review your visit history and control which doctors can access your medical record.</p>
        </div>
      </section>
      {error && <div role="alert" className="api-error-banner">{error}</div>}
      {busy ? <div role="status" className="panel">Loading your health record…</div> : (
        <div className="dashboard-grid">
          <section className="panel data-panel">
            <div className="panel-heading"><div><span className="section-kicker">CLINICAL HISTORY</span><h3>Consultations</h3></div></div>
            <div className="activity-list">
              {history?.consultations?.length ? history.consultations.map((visit) => (
                <article className="activity-item" key={visit.id}>
                  <span className="activity-icon activity-check"><Icon name="check" size={15} /></span>
                  <div><p><strong>{visit.diagnosis}</strong></p><span>{visit.formatted_date} · {visit.doctor}</span>{visit.treatment && <p>{visit.treatment}</p>}</div>
                </article>
              )) : <EmptyState message="No consultation records are available yet." />}
            </div>
          </section>
          <section className="panel data-panel">
            <div className="panel-heading"><div><span className="section-kicker">RECORD SHARING</span><h3>Doctor access</h3></div></div>
            <form onSubmit={grant} className="consent-form">
              <label>Doctor<select required value={selectedDoctor} onChange={(event) => setSelectedDoctor(event.target.value)}><option value="">Select a doctor</option>{doctors.map((doctor) => <option key={doctor.id} value={doctor.id}>{doctor.title}</option>)}</select></label>
              <label>Purpose<input value={purpose} onChange={(event) => setPurpose(event.target.value)} required /></label>
              <button className="soft-button" disabled={!selectedDoctor}><Icon name="plus" size={15} /> Grant access</button>
            </form>
            <div className="activity-list">
              {consents.length ? consents.map((consent) => (
                <div className="activity-item" key={consent.id}><div><strong>{consent.doctor.title}</strong><span>{consent.purpose} · {consent.revoked_at ? 'Revoked' : consent.expires_at ? `Expires ${new Date(consent.expires_at).toLocaleDateString()}` : 'No expiry'}</span></div>{!consent.revoked_at && <button className="cancel-button" onClick={() => revoke(consent.id)}>Revoke</button>}</div>
              )) : <EmptyState message="You have not granted additional doctor access." />}
            </div>
          </section>
        </div>
      )}
    </>
  );
}
