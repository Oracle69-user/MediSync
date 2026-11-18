import React, { useState, useEffect } from 'react';
import { Icon, Avatar } from './common';
import { api } from '../api';

export function NewConsultationModal({ patient, medicines = [], appointment = null, patientHistory = null, sessionId = null, onClose, onSave }) {
  const [symptoms, setSymptoms] = useState('');
  const [diagnosis, setDiagnosis] = useState(patient?.condition || '');
  const [treatment, setTreatment] = useState('');
  const [notes, setNotes] = useState('');
  const [vitals, setVitals] = useState({
    bp: '120/80',
    pulse: '72 bpm',
    temp: '98.6 F',
    weight: '70 kg',
  });

  const [prescriptionItems, setPrescriptionItems] = useState([]);
  const [prescriptionNotes, setPrescriptionNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [clinicalSummary, setClinicalSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState('');
  const appointmentId = appointment?.id;

  useEffect(() => {
    if (!patient?.id || !appointmentId) return;
    let mounted = true;
    setSummaryLoading(true);
    setSummaryError('');
    api.getPatientSummary(patient.id)
      .then((summary) => { if (mounted) setClinicalSummary(summary); })
      .catch((err) => { if (mounted) setSummaryError(err.message || 'Could not load the AI history summary.'); })
      .finally(() => { if (mounted) setSummaryLoading(false); });
    return () => { mounted = false; };
  }, [patient?.id, appointmentId]);

  if (!patient) return null;

  const addPrescriptionItem = () => {
    setPrescriptionItems([
      ...prescriptionItems,
      {
        medicine_name: '',
        dosage: '',
        frequency: '1 tablet, twice daily',
        duration: '7 days',
        quantity: 14,
        instructions: 'Take after meals with water',
      },
    ]);
  };

  const removePrescriptionItem = (index) => {
    setPrescriptionItems(prescriptionItems.filter((_, i) => i !== index));
  };

  const updateItem = (index, field, value) => {
    const updated = [...prescriptionItems];
    updated[index][field] = value;
    if (field === 'medicine_name') {
      const match = medicines.find((medicine) => medicine.name.toLowerCase() === value.trim().toLowerCase());
      if (match?.strength) updated[index].dosage = match.strength;
    }
    setPrescriptionItems(updated);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!diagnosis.trim()) {
      setError('Diagnosis is required.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await onSave({
        patient_id: patient.id,
        ...(appointment ? { appointment_id: appointment.id } : {}),
        ...(sessionId ? { session_id: sessionId } : {}),
        diagnosis,
        symptoms,
        treatment,
        notes,
        vitals,
        prescriptions: prescriptionItems.map((item) => ({
          medicine_name: item.medicine_name.trim(), dosage: item.dosage,
          frequency: item.frequency, duration: item.duration,
          quantity: Number(item.quantity), instructions: item.instructions,
        })),
        prescription_notes: prescriptionNotes,
      });
      onClose();
    } catch (err) {
      setError(err.message || 'Failed to save consultation.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="appointment-modal modal-xl" onSubmit={handleSubmit}>
        <div className="modal-heading">
          <div>
            <span className="section-kicker">{appointment ? `APPOINTMENT WORKSPACE · ${appointment.appointment_id}` : 'CLINICAL ENCOUNTER'}</span>
            <h2>{appointment ? 'Patient appointment workspace' : 'New Medical Consultation'}</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>

        {appointment && <section className="appointment-history-context" aria-label="Patient clinical history">
          <h3>Previous details &amp; reports · AI clinical highlights</h3>
          {summaryLoading && <p className="history-status" role="status">Preparing clinician summary…</p>}
          {summaryError && <p role="alert" style={{ color: '#b34a42' }}>{summaryError}</p>}
          {clinicalSummary && !clinicalSummary.source_references?.length ? (
            <div className="empty-state" role="status">
              No clinical history or reports are saved for this patient yet. Add verified records before relying on AI highlights.
            </div>
          ) : clinicalSummary && <>
            {clinicalSummary.is_synthetic && <p className="history-disclaimer" role="note"><strong>Demo patient.</strong> Synthetic data for demonstration.</p>}
            {clinicalSummary.requires_doctor_review && <p className="history-disclaimer"><strong>Clinician review required.</strong> Summary supports review; it does not diagnose or prescribe.</p>}
            {clinicalSummary.brief_summary?.text && <div className="clinical-history-brief" aria-label="AI history summary">
              <strong>AI clinical summary</strong>
              <p>{clinicalSummary.brief_summary.text} {clinicalSummary.brief_summary.source_references?.map((ref) => {
                const source = clinicalSummary.source_references?.find((row) => row.id === ref);
                return source ? <small key={ref}> · {source.record_date || 'Date not recorded'} · {source.source_name}</small> : null;
              })}</p>
            </div>}
            <details className="history-details"><summary>View supporting clinical details</summary>
            {clinicalSummary.missing_information?.map((item, i) => <p key={`missing-${i}`}>{typeof item === 'string' ? item : item.text}</p>)}
            {['relevant_medical_history', 'historical_changes', 'important_clinical_highlights', 'important_lab_findings', 'items_for_doctor_review'].map((field) => clinicalSummary[field]?.length > 0 && <div key={field}>
              <strong>{field.replaceAll('_', ' ')}</strong>
              {clinicalSummary[field].slice(0, 5).map((finding, i) => <p key={`${field}-${i}`}>{finding.text || String(finding)} {finding.source_references?.map((ref) => {
                const source = clinicalSummary.source_references?.find((row) => row.id === ref);
                return source ? <small key={ref}> · {source.record_date || 'Date not recorded'} · {source.source_name}{source.download_url && <> · <button type="button" className="text-button" onClick={() => api.openReportDocument(source.download_url).catch((err) => setSummaryError(err.message))}>Open original report</button></>}</small> : null;
              })}</p>)}
            </div>)}
            <div><strong>Current conditions</strong>{clinicalSummary.active_conditions?.length ? clinicalSummary.active_conditions.map((row, i) => <p key={i}>{row.text}</p>) : <p>No active conditions recorded.</p>}</div>
            <div><strong>Active prescriptions</strong>{clinicalSummary.active_medications?.length ? clinicalSummary.active_medications.map((row, i) => <p key={i}>{row.text}</p>) : <p>No active prescriptions recorded.</p>}</div>
            <div><strong>Allergies</strong>{clinicalSummary.allergies?.length ? clinicalSummary.allergies.map((row, i) => <p key={i}>{row.text}</p>) : <p>No allergy information recorded.</p>}</div>
            </details>
          </>}
          <details className="history-details supporting-history"><summary>Supporting history</summary>
          <div className="appointment-history-columns">
            <div><strong>Previous consultations</strong>{patientHistory?.consultations?.length ? patientHistory.consultations.slice(0, 3).map((item) => <p key={item.id}>{item.formatted_date} · {item.diagnosis}</p>) : <p>No previous consultations.</p>}</div>
            <div><strong>Previous prescriptions</strong>{patientHistory?.prescriptions?.length ? patientHistory.prescriptions.slice(0, 3).map((item) => <p key={item.id}>{item.prescription_number} · {item.items?.map((line) => line.medicine_name).join(', ')}</p>) : <p>No previous prescriptions.</p>}</div>
          </div>
          </details>
        </section>}

        {error && <div style={{ background: '#fdeded', color: '#c0392b', padding: '8px 12px', borderRadius: 6, fontSize: 11, marginBottom: 14 }}>{error}</div>}

        <div style={{ background: '#f8faf8', border: '1px solid #eef2ee', borderRadius: 8, padding: '10px 14px', marginBottom: 14, display: 'flex', alignItems: 'center', gap: 10 }}>
          <Avatar initials={patient.initials} tone={patient.tone} />
          <div>
            <strong style={{ fontSize: 12, color: 'var(--ink)' }}>{patient.name}</strong>
            <div style={{ fontSize: 10, color: 'var(--ink-soft)' }}>
              {patient.id} · {patient.age} yrs · {patient.gender} · Assigned to {patient.assigned_doctor?.title || 'Current Doctor'}
            </div>
          </div>
        </div>

        <div className="form-row">
          <label>
            Primary Diagnosis *
            <input
              name="diagnosis"
              value={diagnosis}
              onChange={(e) => setDiagnosis(e.target.value)}
              placeholder="e.g. Acute Migraine without aura, Type 2 Diabetes"
              required
              autoFocus
            />
          </label>
          <label>
            Reported Symptoms
            <input
              name="symptoms"
              value={symptoms}
              onChange={(e) => setSymptoms(e.target.value)}
              placeholder="e.g. Throbbing unilateral headache, nausea"
            />
          </label>
        </div>

        {/* Vitals Input Row */}
        <div style={{ margin: '10px 0', padding: '10px 12px', background: '#f9fbf9', border: '1px solid #edf1ee', borderRadius: 8 }}>
          <span style={{ fontSize: 9, fontWeight: 700, color: '#68776e', textTransform: 'uppercase', letterSpacing: 0.5 }}>
            Patient Vital Signs
          </span>
          <div className="vitals-grid">
            <label style={{ margin: 0 }}>
              <span style={{ fontSize: 9 }}>Blood Pressure</span>
              <input
                value={vitals.bp}
                onChange={(e) => setVitals({ ...vitals, bp: e.target.value })}
                placeholder="120/80"
              />
            </label>
            <label style={{ margin: 0 }}>
              <span style={{ fontSize: 9 }}>Pulse Rate</span>
              <input
                value={vitals.pulse}
                onChange={(e) => setVitals({ ...vitals, pulse: e.target.value })}
                placeholder="72 bpm"
              />
            </label>
            <label style={{ margin: 0 }}>
              <span style={{ fontSize: 9 }}>Body Temp</span>
              <input
                value={vitals.temp}
                onChange={(e) => setVitals({ ...vitals, temp: e.target.value })}
                placeholder="98.6 F"
              />
            </label>
            <label style={{ margin: 0 }}>
              <span style={{ fontSize: 9 }}>Weight</span>
              <input
                value={vitals.weight}
                onChange={(e) => setVitals({ ...vitals, weight: e.target.value })}
                placeholder="70 kg"
              />
            </label>
          </div>
        </div>

        <label>
          Recommended Treatment Plan
          <textarea
            name="treatment"
            value={treatment}
            onChange={(e) => setTreatment(e.target.value)}
            placeholder="e.g. Hydration therapy, rest, low sodium dietary adjustment"
          />
        </label>

        <label>
          Clinical Notes / Physician Observations
          <textarea
            name="notes"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Confidential observations, follow-up instructions, patient compliance notes"
          />
        </label>

        {/* Prescription Builder */}
        <div style={{ marginTop: 14, borderTop: '1px solid #eef2ef', paddingTop: 12 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <div>
              <strong style={{ fontSize: 12, color: 'var(--ink)' }}>Prescribe Medications</strong>
              <div style={{ fontSize: 9, color: 'var(--ink-soft)' }}>
                Prescriptions are automatically transmitted to the Pharmacy Portal for fulfillment.
              </div>
            </div>
            <button
              type="button"
              className="soft-button"
              style={{ height: 28, fontSize: 10 }}
              onClick={addPrescriptionItem}
            >
              <Icon name="plus" size={13} /> Add Medication
            </button>
          </div>

          {prescriptionItems.length > 0 && (
            <div style={{ marginBottom: 12 }}>
              {prescriptionItems.map((item, idx) => (
                <div key={idx} className="rx-item-row">
                  <input
                    aria-label="Medicine name"
                    list="consultation-medicine-catalog"
                    value={item.medicine_name}
                    onChange={(e) => updateItem(idx, 'medicine_name', e.target.value)}
                    placeholder="Type a medicine name"
                    required
                  />
                  <input
                    value={item.dosage}
                    onChange={(e) => updateItem(idx, 'dosage', e.target.value)}
                    placeholder="Dosage (500mg)"
                  />
                  <input
                    value={item.frequency}
                    onChange={(e) => updateItem(idx, 'frequency', e.target.value)}
                    placeholder="Frequency"
                  />
                  <input
                    type="number"
                    value={item.quantity}
                    onChange={(e) => updateItem(idx, 'quantity', parseInt(e.target.value, 10) || 1)}
                    placeholder="Qty"
                    min="1"
                    style={{ width: '100%' }}
                  />
                  <button
                    type="button"
                    className="icon-button"
                    onClick={() => removePrescriptionItem(idx)}
                    style={{ color: '#c0392b' }}
                  >
                    <Icon name="close" size={14} />
                  </button>
                </div>
              ))}
              <datalist id="consultation-medicine-catalog">
                {medicines.map((medicine) => <option key={medicine.id} value={medicine.name}>{medicine.detail}</option>)}
              </datalist>
              <input
                value={prescriptionNotes}
                onChange={(e) => setPrescriptionNotes(e.target.value)}
                placeholder="Prescription administration instructions (e.g. Complete full course)"
                style={{ fontSize: 10, marginTop: 6 }}
              />
            </div>
          )}
        </div>

        <div className="modal-actions">
          <button type="button" className="cancel-button" onClick={onClose}>Cancel</button>
          <button type="submit" className="soft-button" disabled={submitting}>
            <Icon name="check" size={15} /> {submitting ? (appointment ? 'Completing Appointment...' : 'Saving Encounter...') : appointment ? 'Complete Appointment' : 'Save Consultation Record'}
          </button>
        </div>
      </form>
    </div>
  );
}
