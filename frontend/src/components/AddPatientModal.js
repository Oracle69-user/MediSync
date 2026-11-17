import React, { useState } from 'react';
import { Icon } from './common';

export function AddPatientModal({ doctors = [], patients = [], onClose, onAdd, context = 'FRONT DESK INTAKE' }) {
  const [formData, setFormData] = useState({
    name: '',
    age: '',
    gender: 'Female',
    phone: '',
    email: '',
    address: '',
    condition: '',
    blood_group: '',
    emergency_contact: '',
    allergies: '',
    doctor_id: String(doctors.find((doctor) => doctor.is_available !== false)?.id || ''),
  });
  const availableDoctors = doctors.filter((doctor) => doctor.is_available !== false);
  const requireDoctor = context === 'FRONT DESK INTAKE';
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const duplicate = patients.find((patient) => {
    const sameName = patient.name?.trim().toLowerCase() === formData.name.trim().toLowerCase();
    if (!sameName || !formData.name.trim()) return false;
    if (formData.phone.trim()) return patient.phone?.trim() === formData.phone.trim();
    return Number(patient.age) === Number(formData.age) && patient.gender === formData.gender;
  });

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      setError('Patient name is required');
      return;
    }
    if (!formData.age || Number(formData.age) <= 0) {
      setError('Please enter a valid age');
      return;
    }
    if (duplicate) {
      setError(`This patient may already be registered (${duplicate.id}). Find the existing record and book the appointment there.`);
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await onAdd({
        ...formData,
        age: parseInt(formData.age, 10),
      });
      onClose();
    } catch (err) {
      setError(err.message || 'Failed to register patient');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="appointment-modal modal-lg" onSubmit={handleSubmit}>
        <div className="modal-heading">
          <div>
            <span className="section-kicker">{context}</span>
            <h2>Register New Patient</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>

        {error && <div style={{ background: '#fdeded', color: '#c0392b', padding: '8px 12px', borderRadius: 6, fontSize: 11, marginBottom: 14 }}>{error}</div>}
        {duplicate && !error && <div role="status" style={{ background: '#fff6e9', color: '#805b28', padding: '8px 12px', borderRadius: 6, fontSize: 11, marginBottom: 14 }}>Possible existing patient: {duplicate.name} · {duplicate.id}. Check the patient directory before registering.</div>}

        <label>
          Full Name *
          <input
            name="name"
            value={formData.name}
            onChange={handleChange}
            placeholder="e.g. Eleanor Vance"
            required
            autoFocus
          />
        </label>

        <div className="form-row">
          <label>
            Age *
            <input
              type="number"
              name="age"
              value={formData.age}
              onChange={handleChange}
              placeholder="e.g. 34"
              min="0"
              max="130"
              required
            />
          </label>
          <label>
            Gender *
            <select name="gender" value={formData.gender} onChange={handleChange}>
              <option>Female</option>
              <option>Male</option>
              <option>Other</option>
            </select>
          </label>
        </div>

        <div className="form-row">
          <label>
            Primary Condition / Complaint
            <input
              name="condition"
              value={formData.condition}
              onChange={handleChange}
              placeholder="e.g. Hypertension, Migraine, Annual Checkup"
            />
          </label>
          <label>
            Blood Group
            <select name="blood_group" value={formData.blood_group} onChange={handleChange}>
              <option value="">Unknown / Not Tested</option>
              <option>O+</option>
              <option>O-</option>
              <option>A+</option>
              <option>A-</option>
              <option>B+</option>
              <option>B-</option>
              <option>AB+</option>
              <option>AB-</option>
            </select>
          </label>
        </div>

        <div className="form-row">
          <label>
            Phone Number
            <input
              name="phone"
              value={formData.phone}
              onChange={handleChange}
              placeholder="+1 (555) 000-0000"
            />
          </label>
          <label>
            Email Address
            <input
              type="email"
              name="email"
              value={formData.email}
              onChange={handleChange}
              placeholder="patient@example.com"
            />
          </label>
        </div>

        <div className="form-row">
          <label>
            Emergency Contact
            <input
              name="emergency_contact"
              value={formData.emergency_contact}
              onChange={handleChange}
              placeholder="e.g. Spouse (+1 555-123-4567)"
            />
          </label>
          <label>
            {requireDoctor ? 'Assigned doctor *' : 'Assign Attending Doctor'}
            <select name="doctor_id" value={formData.doctor_id} onChange={handleChange} required={requireDoctor}>
              {!requireDoctor && <option value="">None (Assign later)</option>}
              {requireDoctor && !availableDoctors.length && <option value="" disabled>Select a doctor</option>}
              {(requireDoctor ? availableDoctors : doctors).map((doctor) => (
                <option key={doctor.id} value={doctor.id}>
                  {doctor.title} ({doctor.specialization})
                </option>
              ))}
            </select>
            {requireDoctor && !availableDoctors.length && <small role="status">No available doctors are linked to this hospital. Add a doctor before registering patients.</small>}
          </label>
        </div>

        <label>
          Known Allergies
          <input
            name="allergies"
            value={formData.allergies}
            onChange={handleChange}
            placeholder="e.g. Penicillin, Peanuts, Sulfa drugs"
          />
        </label>

        <label>
          Home Address
          <input
            name="address"
            value={formData.address}
            onChange={handleChange}
            placeholder="e.g. 123 Maple Street, Springfield"
          />
        </label>

        <div className="modal-actions">
          <button type="button" className="cancel-button" onClick={onClose}>Cancel</button>
          <button type="submit" className="soft-button" disabled={submitting || Boolean(duplicate) || (requireDoctor && !formData.doctor_id)}>
            <Icon name="plus" size={16} /> {submitting ? 'Registering...' : 'Register Patient'}
          </button>
        </div>
      </form>
    </div>
  );
}
