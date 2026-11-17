import React, { useState } from 'react';
import { Icon } from './common';

export function AddMedicineModal({ onClose, onAdd, initialMedicine = null }) {
  const isEditing = Boolean(initialMedicine);
  const [formData, setFormData] = useState({
    name: initialMedicine?.name || '',
    category: initialMedicine?.category || 'Antibiotics',
    dosage_form: initialMedicine?.dosage_form || 'Tablets',
    strength: initialMedicine?.strength || '500mg',
    stock: initialMedicine?.stock !== undefined ? initialMedicine.stock : 100,
    min_threshold: initialMedicine?.min_threshold || 40,
    unit_price: initialMedicine?.unit_price ? String(initialMedicine.unit_price) : '10.00',
    expiry_date: initialMedicine?.expiry_date || new Date(Date.now() + 365*24*60*60*1000).toISOString().split('T')[0],
    batch_number: initialMedicine?.batch_number || `B-${Math.random().toString(36).substring(2, 6).toUpperCase()}`,
    supplier: initialMedicine?.supplier || 'Standard Pharma Corp',
    description: initialMedicine?.description || '',
  });

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      setError('Medication name is required.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await onAdd({
        ...formData,
        stock: parseInt(formData.stock, 10) || 0,
        min_threshold: parseInt(formData.min_threshold, 10) || 40,
        unit_price: parseFloat(formData.unit_price) || 0,
        detail: `${formData.strength} · ${formData.dosage_form}`,
      });
      onClose();
    } catch (err) {
      setError(err.message || 'Failed to save medication.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="appointment-modal modal-lg" onSubmit={handleSubmit}>
        <div className="modal-heading">
          <div>
            <span className="section-kicker">PHARMACY INVENTORY</span>
            <h2>{isEditing ? 'Edit Medication' : 'Add New Medication'}</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>

        {error && <div style={{ background: '#fdeded', color: '#c0392b', padding: '8px 12px', borderRadius: 6, fontSize: 11, marginBottom: 14 }}>{error}</div>}

        <label>
          Medication Trade Name *
          <input
            name="name"
            value={formData.name}
            onChange={handleChange}
            placeholder="e.g. Amoxicillin, Metformin, Lisinopril"
            required
            autoFocus
          />
        </label>

        <div className="form-row">
          <label>
            Therapeutic Category *
            <select name="category" value={formData.category} onChange={handleChange}>
              <option>Antibiotics</option>
              <option>Cardiovascular</option>
              <option>Diabetes</option>
              <option>Allergy</option>
              <option>Analgesics</option>
              <option>Respiratory</option>
              <option>Gastrointestinal</option>
              <option>General</option>
            </select>
          </label>
          <label>
            Dosage Form
            <select name="dosage_form" value={formData.dosage_form} onChange={handleChange}>
              <option>Tablets</option>
              <option>Capsules</option>
              <option>Syrup</option>
              <option>Injection</option>
              <option>Ointment</option>
            </select>
          </label>
        </div>

        <div className="form-row">
          <label>
            Strength
            <input
              name="strength"
              value={formData.strength}
              onChange={handleChange}
              placeholder="e.g. 500mg, 10mg, 850mg"
            />
          </label>
          <label>
            Unit Price ($) *
            <input
              type="number"
              step="0.01"
              name="unit_price"
              value={formData.unit_price}
              onChange={handleChange}
              placeholder="12.50"
              required
            />
          </label>
        </div>

        <div className="form-row">
          <label>
            {isEditing ? 'Current Stock' : 'Initial Stock Quantity'} *
            <input
              type="number"
              name="stock"
              value={formData.stock}
              onChange={handleChange}
              min="0"
              required
            />
          </label>
          <label>
            Low Stock Threshold *
            <input
              type="number"
              name="min_threshold"
              value={formData.min_threshold}
              onChange={handleChange}
              min="1"
              required
            />
          </label>
        </div>

        <div className="form-row">
          <label>
            Expiry Date *
            <input
              type="date"
              name="expiry_date"
              value={formData.expiry_date}
              onChange={handleChange}
              required
            />
          </label>
          <label>
            Batch Number
            <input
              name="batch_number"
              value={formData.batch_number}
              onChange={handleChange}
              placeholder="e.g. B-AMX92"
            />
          </label>
        </div>

        <label>
          Pharmaceutical Supplier
          <input
            name="supplier"
            value={formData.supplier}
            onChange={handleChange}
            placeholder="e.g. Pfizer Healthcare, Novartis, Merck"
          />
        </label>

        <label>
          Clinical Description
          <textarea
            name="description"
            value={formData.description}
            onChange={handleChange}
            placeholder="Description of pharmacological action, indications, and storage conditions"
          />
        </label>

        <div className="modal-actions">
          <button type="button" className="cancel-button" onClick={onClose}>Cancel</button>
          <button type="submit" className="soft-button" disabled={submitting}>
            <Icon name="check" size={15} /> {submitting ? 'Saving...' : (isEditing ? 'Update Medication' : 'Add to Inventory')}
          </button>
        </div>
      </form>
    </div>
  );
}
