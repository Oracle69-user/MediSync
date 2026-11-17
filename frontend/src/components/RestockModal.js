import React, { useState } from 'react';
import { Icon } from './common';

export function RestockModal({ medicine, onClose, onUpdate }) {
  const [action, setAction] = useState('ADD'); // ADD or DEDUCT
  const [quantity, setQuantity] = useState(50);
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!medicine) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!quantity || quantity <= 0) {
      setError('Quantity must be greater than zero.');
      return;
    }
    if (action === 'DEDUCT' && quantity > medicine.stock) {
      setError(`Cannot deduct ${quantity} units: current stock is only ${medicine.stock}.`);
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await onUpdate(medicine.id, action, quantity, notes, reference || (action === 'ADD' ? 'Restock Receipt' : 'Inventory Deduction'));
      onClose();
    } catch (err) {
      setError(err.message || 'Failed to update stock.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="appointment-modal" onSubmit={handleSubmit}>
        <div className="modal-heading">
          <div>
            <span className="section-kicker">INVENTORY ADJUSTMENT</span>
            <h2>Update Stock: {medicine.name}</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>

        {error && <div style={{ background: '#fdeded', color: '#c0392b', padding: '8px 12px', borderRadius: 6, fontSize: 11, marginBottom: 14 }}>{error}</div>}

        <div style={{ background: '#f8faf8', border: '1px solid #eef2ee', borderRadius: 8, padding: '10px 14px', marginBottom: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
            <span style={{ color: 'var(--ink-soft)' }}>Current Inventory Balance:</span>
            <strong style={{ color: 'var(--ink)' }}>{medicine.stock} units</strong>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, color: 'var(--ink-faint)', marginTop: 4 }}>
            <span>Category: {medicine.category}</span>
            <span>Batch: {medicine.batch_number}</span>
          </div>
        </div>

        <div className="form-row">
          <label>
            Action Type *
            <select value={action} onChange={(e) => setAction(e.target.value)}>
              <option value="ADD">Restock / Add Quantity (+)</option>
              <option value="DEDUCT">Deduct / Shrinkage (-)</option>
            </select>
          </label>
          <label>
            Units to {action === 'ADD' ? 'Add' : 'Deduct'} *
            <input
              type="number"
              min="1"
              value={quantity}
              onChange={(e) => setQuantity(parseInt(e.target.value, 10) || 0)}
              required
              autoFocus
            />
          </label>
        </div>

        <label>
          Transaction Reference
          <input
            value={reference}
            onChange={(e) => setReference(e.target.value)}
            placeholder={action === 'ADD' ? 'e.g. Purchase Order #PO-8821' : 'e.g. Shrinkage Report #SR-102'}
          />
        </label>

        <label>
          Internal Reason / Audit Notes
          <input
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. Received weekly shipment from supplier"
          />
        </label>

        <div className="modal-actions">
          <button type="button" className="cancel-button" onClick={onClose}>Cancel</button>
          <button type="submit" className="soft-button" disabled={submitting}>
            <Icon name="check" size={15} /> {submitting ? 'Updating...' : `Confirm ${action === 'ADD' ? 'Restock' : 'Deduction'}`}
          </button>
        </div>
      </form>
    </div>
  );
}
