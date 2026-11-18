import React, { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import './PatientConsultationDirectory.css';

const formatEndedAt = (value) => new Intl.DateTimeFormat(undefined, {
  month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
}).format(new Date(value));

const emptyItem = () => ({
  medicine_name: '', dosage: '', frequency: '', duration: '7 days', quantity: 1, instructions: '',
});

export function PatientConsultationDirectory({ patients = [], medicines = [], query = '', onSearchChange }) {
  const [selectedId, setSelectedId] = useState('');
  const [activeSession, setActiveSession] = useState(null);
  const [sessionStates, setSessionStates] = useState({});
  const [records, setRecords] = useState(null);
  const [draft, setDraft] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [medicationMenuOpen, setMedicationMenuOpen] = useState(false);
  const [clinicalSummary, setClinicalSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState('');

  const directoryPatients = useMemo(() => patients.filter((patient) =>
    `${patient.name} ${patient.id}`.toLowerCase().includes(query.toLowerCase())
  ), [patients, query]);
  const selected = (activeSession && patients.find((patient) => patient.id === activeSession.patient_id))
    || directoryPatients.find((patient) => patient.id === selectedId)
    || directoryPatients[0]
    || null;
  const selectedState = selected ? (sessionStates[selected.id] || { status: 'Pending' }) : null;
  const selectedPatientId = selected?.id;
  const sessionIsActive = Boolean(activeSession && selected && activeSession.patient_id === selected.id);
  const clinicalPatient = records?.patient;
  const today = new Date().toISOString().slice(0, 10);
  const activePrescriptions = (records?.prescriptions || [])
    .filter((prescription) => prescription.status !== 'Cancelled')
    .map((prescription) => ({
      ...prescription,
      items: (prescription.items || []).filter((item) =>
        item.lifecycle_status === 'Active'
        && (!item.start_date || item.start_date <= today)
        && (!item.end_date || item.end_date >= today)
      ),
    }))
    .filter((prescription) => prescription.items.length > 0);
  const summaryParagraphs = [
    ...(clinicalSummary?.brief_summary?.text
      ? [{ text: clinicalSummary.brief_summary.text, source_references: clinicalSummary.brief_summary.source_references || [] }]
      : (clinicalSummary?.relevant_medical_history || []).slice(0, 1)),
  ].filter((item) => item && typeof item.text === 'string' && item.text.trim());

  useEffect(() => {
    if (!sessionIsActive || !selectedPatientId) {
      setClinicalSummary(null);
      setSummaryError('');
      setSummaryLoading(false);
      return undefined;
    }
    let cancelled = false;
    setSummaryLoading(true);
    setSummaryError('');
    api.getPatientSummary(selectedPatientId)
      .then((summary) => { if (!cancelled) setClinicalSummary(summary); })
      .catch((err) => { if (!cancelled) setSummaryError(err.message || 'Could not summarize the saved consultation notes.'); })
      .finally(() => { if (!cancelled) setSummaryLoading(false); });
    return () => { cancelled = true; };
  }, [sessionIsActive, selectedPatientId, activeSession?.id]);

  useEffect(() => {
    let cancelled = false;
    Promise.all(patients.map(async (patient) => {
      try { return [patient.id, await api.getPatientSessionState(patient.id)]; }
      catch (_) { return [patient.id, { patient_id: patient.id, status: 'Pending' }]; }
    })).then((entries) => {
      if (!cancelled) setSessionStates((current) => ({ ...Object.fromEntries(entries.map(([id, state]) => [id, current[id] || { status: state.status, endedAt: state.ended_at }])) }));
    });
    return () => { cancelled = true; };
  }, [patients]);

  const startSession = async () => {
    if (!selected || activeSession) return;
    setLoading(true);
    setError('');
    setMessage('');
    try {
      const session = await api.startPatientSession(selected.id);
      const patientRecords = await api.getPatientSessionRecords(selected.id, session.id);
      setActiveSession(session);
      setRecords(patientRecords);
      setSessionStates((current) => ({ ...current, [selected.id]: { status: 'Active' } }));
      setMessage('Session started. Patient records are available for this active session.');
    } catch (err) {
      setError(err.message || 'Could not start this patient session.');
    } finally {
      setLoading(false);
    }
  };

  const endSession = async () => {
    if (!activeSession || !selected) return;
    const session = activeSession;
    const patientId = selected.id;
    const localEndedAt = new Date().toISOString();
    setSessionStates((current) => ({ ...current, [patientId]: { status: 'Ended', endedAt: localEndedAt } }));
    setActiveSession(null);
    setRecords(null);
    setDraft(null);
    setMessage('Session ended. Patient records and prescription controls were cleared.');
    setLoading(true);
    setError('');
    try {
      const ended = await api.endPatientSession(session.id);
      setSessionStates((current) => ({ ...current, [patientId]: { status: 'Ended', endedAt: ended.ended_at } }));
    } catch (err) {
      setError(`${err.message || 'Could not confirm session closure with the server.'} Clinical data remains hidden in this view.`);
    } finally {
      setLoading(false);
    }
  };

  const openNewPrescription = () => {
    if (!sessionIsActive) return;
    setDraft({ id: null, notes: '', items: [emptyItem()] });
    setMessage('');
  };

  const openPrescriptionForEdit = (prescription) => {
    if (!sessionIsActive || prescription.status !== 'Pending' || prescription.doctor_id !== activeSession.doctor_id) return;
    setDraft({
      id: prescription.id,
      notes: prescription.notes || '',
      items: prescription.items.map((item) => ({
        medicine_name: item.medicine_name,
        dosage: item.dosage,
        frequency: item.frequency,
        duration: item.duration,
        quantity: item.quantity_prescribed,
        instructions: item.instructions || '',
      })),
    });
    setMessage('');
  };

  const updateDraftItem = (index, field, value) => {
    setDraft((current) => ({ ...current, items: current.items.map((item, itemIndex) => {
      if (itemIndex !== index) return item;
      if (field === 'medicine_name') {
        const match = medicines.find((medicine) => medicine.name.toLowerCase() === value.trim().toLowerCase());
        return { ...item, medicine_name: value, dosage: match?.strength || item.dosage };
      }
      return { ...item, [field]: value };
    }) }));
  };

  const savePrescription = async (event) => {
    event.preventDefault();
    if (!sessionIsActive || !selected || !activeSession || !draft?.items.length) return;
    setSaving(true);
    setError('');
    try {
      await api.saveSessionPrescription({
        patient_id: selected.id,
        session_id: activeSession.id,
        ...(draft.id ? { prescription_id: draft.id } : {}),
        notes: draft.notes,
        items: draft.items.map((item) => ({
          medicine_name: item.medicine_name.trim(), dosage: item.dosage,
          frequency: item.frequency, duration: item.duration,
          quantity: Number(item.quantity), instructions: item.instructions,
        })),
      });
      const refreshed = await api.getPatientSessionRecords(selected.id, activeSession.id);
      setRecords(refreshed);
      setDraft(null);
      setMessage('Prescription saved to the patient record. Authorized doctors will see the updated medications.');
    } catch (err) {
      setError(err.message || 'Prescription could not be saved.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="patient-consultation" aria-label="Patient consultation and directory">
      {error && <div className="session-notice session-error" role="alert">{error}<button type="button" aria-label="Dismiss error" onClick={() => setError('')}>×</button></div>}
      {message && <div className="session-notice" role="status">{message}<button type="button" aria-label="Dismiss message" onClick={() => setMessage('')}>×</button></div>}

      <div className="consultation-split">
        <aside className="directory-pane" aria-label="Patient directory">
          <div className="directory-heading"><div><span className="consultation-kicker">CARE COMMUNITY</span><h3>Patient directory <span>{directoryPatients.length}</span></h3></div></div>
          <label className="directory-search"><span aria-hidden="true">⌕</span><input aria-label="Search patient directory" placeholder="Search by name or patient ID" value={query} onChange={(event) => onSearchChange?.(event.target.value)} /></label>
          <div className="directory-list">
            {directoryPatients.map((patient) => {
              const state = sessionStates[patient.id] || { status: 'Pending' };
              const isSelected = selected?.id === patient.id;
              const blocked = Boolean(activeSession && activeSession.patient_id !== patient.id);
              return <button type="button" key={patient.id} className={`directory-patient ${isSelected ? 'is-selected' : ''} ${state.status === 'Ended' ? 'is-ended' : ''}`} onClick={() => { if (!blocked) { setSelectedId(patient.id); setError(''); setMessage(''); } }} disabled={blocked || loading} aria-pressed={isSelected}>
                <span className={`patient-avatar avatar-${patient.tone || 'mint'}`}>{patient.initials}</span>
                <span className="directory-patient-copy"><strong>{patient.name}</strong>{state.status === 'Ended' ? <small>Session ended at {formatEndedAt(state.endedAt)}</small> : <small>{patient.age} years · {patient.gender}</small>}</span>
                <span className={`session-badge badge-${state.status.toLowerCase()}`}><i />{state.status}</span>
              </button>;
            })}
            {!directoryPatients.length && <div className="directory-empty">No patients match this search.</div>}
          </div>
          <p className="directory-demo-note">Patient directory shows basic identity only. Clinical records load after session authorization.</p>
        </aside>

        <section className="clinical-pane" aria-label="Selected patient workspace">
          {!selected ? <div className="clinical-empty">No authorized patients are available.</div> : <>
            <header className="clinical-patient-header">
              <div className="clinical-patient-identity"><span className={`patient-avatar patient-avatar-large avatar-${selected.tone || 'mint'}`}>{selected.initials}</span><div><span className="consultation-kicker">{selectedState.status === 'Ended' && !sessionIsActive ? 'SESSION CLOSED' : 'SELECTED PATIENT'}</span><h3>{selected.name}</h3></div></div>
              {sessionIsActive ? <button type="button" className="session-action end-session" onClick={endSession} disabled={loading}>{loading ? 'Please wait…' : 'End Session'}<span aria-hidden="true">×</span></button> : <button type="button" className="session-action start-session" onClick={startSession} disabled={loading || Boolean(activeSession && activeSession.patient_id !== selected.id)}>{loading ? 'Please wait…' : selectedState.status === 'Ended' ? 'Start New Session' : selectedState.status === 'Active' ? 'Resume Session' : 'Start Session'}<span aria-hidden="true">↗</span></button>}
            </header>

            {selectedState.status === 'Ended' && !sessionIsActive ? <div className="session-ended-panel" role="status"><span className="ended-icon">✓</span><div><strong>Session ended at {formatEndedAt(selectedState.endedAt)}</strong><p>Access to this patient’s clinical details has been revoked and cleared from this view.</p></div></div> : !sessionIsActive || !clinicalPatient ? <div className="records-locked-panel"><span className="lock-icon" aria-hidden="true">⌑</span><div><h4>Clinical records are locked</h4><p>Start a patient session to reveal patient details, previous consultations, and active medications.</p></div><span className="locked-badge">ACCESS RESTRICTED</span></div> : <div className="clinical-records" key={selected.id}>
              <div className="patient-details-card"><div className="record-section-heading"><div><span className="consultation-kicker">AUTHORIZED SESSION</span><h4>Patient details</h4></div><span className="session-badge badge-active"><i />Active</span></div><dl className="patient-detail-grid"><div><dt>Patient ID</dt><dd>{clinicalPatient.id}</dd></div><div><dt>Condition</dt><dd><span className="condition-pill">{clinicalPatient.condition || 'Not recorded'}</span></dd></div><div><dt>Assigned doctor</dt><dd>{clinicalPatient.assigned_doctor?.title || 'Unassigned'}</dd></div><div><dt>Last visit</dt><dd>{clinicalPatient.lastVisit || 'No previous visit'}</dd></div></dl><div className="clinical-notes"><span>Clinical notes</span><p>{records.consultations?.[0]?.notes || records.consultations?.[0]?.diagnosis || 'No previous consultation notes.'}</p></div></div>
              <div className="patient-details-card history-medication-card">
                <div className="record-section-heading"><div><span className="consultation-kicker">CARE SUMMARY</span><h4>Previous details and active medications</h4></div></div>
                <div className="history-medication-grid">
                  <div className="clinical-summary-column consultation-summary-column">
                    <h5><span>↺</span> Previous consultations</h5>
                    {clinicalPatient.is_synthetic && <p className="synthetic-history-note">Synthetic demonstration history · summarized from saved notes, vitals, conditions, and lab results.</p>}
                    {summaryLoading && <p className="ai-summary-status" role="status">Ollama is summarizing the saved history…</p>}
                    {summaryError && <p className="ai-summary-error" role="status">AI summary unavailable; showing the saved visit notes below.</p>}
                    {summaryParagraphs.length ? <div className="ai-history-paragraphs">{summaryParagraphs.map((item, index) => {
                      const citedSources = (item.source_references || [])
                        .map((reference) => clinicalSummary?.source_references?.find((source) => source.id === reference))
                        .filter(Boolean);
                      return <p key={`${item.text}-${index}`}>{item.text}{citedSources.length > 0 && <small>{citedSources.map((source) => `${source.record_date || 'Date not recorded'} · ${source.source_name}`).join('  |  ')}</small>}</p>;
                    })}</div> : !summaryLoading && records.consultations?.length ? <p className="summary-fallback">{records.consultations[0].diagnosis}: {records.consultations[0].notes?.replace(/^\[SYNTHETIC DEMO\]\s*/, '') || records.consultations[0].symptoms || records.consultations[0].treatment}</p> : !records.consultations?.length && !summaryLoading ? <p className="no-active-medications">No previous consultations.</p> : null}
                    {records.consultations?.length > 0 && <details className="saved-history-details"><summary>View {records.consultations.length} saved visit notes</summary><div className="saved-visit-notes">{records.consultations.map((item) => <article key={item.id}><strong>{item.formatted_date} · {item.diagnosis}</strong><p>{item.notes?.replace(/^\[SYNTHETIC DEMO\]\s*/, '') || item.symptoms || item.treatment}</p></article>)}</div></details>}
                  </div>
                  <div className="clinical-summary-column prescription-column">
                    <div className="prescription-column-heading"><h5><span>＋</span> Active medications</h5><div className="medication-add-wrap"><button type="button" className="prescription-add-button" aria-haspopup="menu" aria-expanded={medicationMenuOpen} onClick={() => setMedicationMenuOpen((open) => !open)}>＋ Add medication</button>{medicationMenuOpen && <div className="medication-add-menu" role="menu"><button type="button" role="menuitem" onClick={() => { openNewPrescription(); setMedicationMenuOpen(false); }}>New prescription</button></div>}</div></div>
                    {activePrescriptions.length ? activePrescriptions.map((prescription) => <article className="saved-prescription" key={prescription.id}><div className="saved-prescription-head"><div><strong>{prescription.prescription_number}</strong><small>{prescription.status} · {prescription.doctor_name}</small></div>{prescription.status === 'Pending' && prescription.doctor_id === activeSession.doctor_id && <button type="button" onClick={() => openPrescriptionForEdit(prescription)}>Edit</button>}</div><ul className="active-medication-list">{prescription.items.map((item) => <li key={item.id}><div><strong>{item.medicine_name}</strong><small>{item.dosage} · {item.frequency} · {item.duration}</small></div></li>)}</ul></article>) : <p className="no-active-medications">No active medications recorded.</p>}
                    {draft && <form className="medication-editor" onSubmit={savePrescription}>
                      <div className="draft-prescription-title"><strong>{draft.id ? 'Edit prescription' : 'New prescription'}</strong><button type="button" onClick={() => setDraft(null)}>Discard</button></div>
                      {draft.items.map((item, index) => <fieldset className="prescription-item-editor" key={index}><legend>Medicine {index + 1}</legend><label>Medicine name<input aria-label="Medicine name" list="patient-medicine-catalog" value={item.medicine_name} onChange={(event) => updateDraftItem(index, 'medicine_name', event.target.value)} placeholder="Type a medicine name" required /></label><div className="medication-editor-row"><label>Dose<input value={item.dosage} onChange={(event) => updateDraftItem(index, 'dosage', event.target.value)} required /></label><label>Frequency<input value={item.frequency} onChange={(event) => updateDraftItem(index, 'frequency', event.target.value)} placeholder="e.g. Twice daily" required /></label></div><div className="medication-editor-row"><label>Duration<input value={item.duration} onChange={(event) => updateDraftItem(index, 'duration', event.target.value)} required /></label><label>Quantity<input type="number" min="1" value={item.quantity} onChange={(event) => updateDraftItem(index, 'quantity', event.target.value)} required /></label></div><label>Instructions<input value={item.instructions} onChange={(event) => updateDraftItem(index, 'instructions', event.target.value)} placeholder="Optional directions" /></label>{draft.items.length > 1 && <button type="button" className="remove-draft-item" onClick={() => setDraft((current) => ({ ...current, items: current.items.filter((_, itemIndex) => itemIndex !== index) }))}>Remove this medicine</button>}</fieldset>)}
                      <datalist id="patient-medicine-catalog">{medicines.map((medicine) => <option key={medicine.id} value={medicine.name}>{medicine.strength || medicine.detail}</option>)}</datalist>
                      <button type="button" className="prescription-add-button" onClick={() => setDraft((current) => ({ ...current, items: [...current.items, emptyItem()] }))}>＋ Add another medicine</button>
                      <label className="prescription-notes-label">Prescription notes<textarea value={draft.notes} onChange={(event) => setDraft((current) => ({ ...current, notes: event.target.value }))} /></label>
                      <div className="medication-editor-actions"><button type="submit" disabled={saving || !draft.items.length}>{saving ? 'Saving…' : 'Save prescription'}</button></div>
                    </form>}
                  </div>
                </div>
                <p className="session-footnote">Prescription updates are saved to the shared patient record and appear for other authorized doctors.</p>
              </div>
            </div>}
          </>}
        </section>
      </div>
    </section>
  );
}
