import React, { useState } from 'react';
import { Icon, Status, EmptyState } from './common';

export function PharmacyPortal({
  dashboard,
  medicines = [],
  prescriptions = [],
  query = '',
  onOpenAddMedicine,
  onOpenRestock,
  onOpenEditMedicine,
  onDeleteMedicine,
  onFulfillPrescription,
  notify,
}) {
  const [subTab, setSubTab] = useState('inventory'); // inventory | prescriptions | movements
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [fulfillingId, setFulfillingId] = useState(null);

  const filteredMedicines = medicines.filter((item) => {
    const matchesQuery = `${item.name} ${item.category} ${item.detail} ${item.supplier || ''} ${item.batch_number || ''}`.toLowerCase().includes(query.toLowerCase());
    const matchesCategory = categoryFilter === 'All' || item.category === categoryFilter;
    let matchesStatus = true;
    if (statusFilter === 'Low stock') matchesStatus = item.stock > 0 && item.stock <= item.min_threshold;
    else if (statusFilter === 'Out of stock') matchesStatus = item.stock <= 0;
    else if (statusFilter === 'Expired') matchesStatus = item.is_expired;
    else if (statusFilter === 'Nearing expiry') matchesStatus = item.is_nearing_expiry;

    return matchesQuery && matchesCategory && matchesStatus;
  });

  const filteredPrescriptions = prescriptions.filter((p) =>
    `${p.prescription_number} ${p.patient_name} ${p.doctor_name}`.toLowerCase().includes(query.toLowerCase())
  );

  const handleDispense = async (rx) => {
    setFulfillingId(rx.id);
    try {
      await onFulfillPrescription(rx.id);
      notify(`Prescription ${rx.prescription_number} dispensed successfully`);
    } catch (err) {
      notify(err.message || 'Dispensing failed');
    } finally {
      setFulfillingId(null);
    }
  };

  const categories = ['All', 'Antibiotics', 'Cardiovascular', 'Diabetes', 'Allergy', 'Analgesics', 'Respiratory'];

  return (
    <>
      {/* Pharmacy Dispensary Banner */}
      <section className="reception-banner pharmacy-banner">
        <span className="stat-icon mint"><Icon name="pill" /></span>
        <div>
          <span className="section-kicker">DISPENSARY · MAIN BRANCH</span>
          <h3>Pharmacy overview</h3>
          <p>Manage stock, monitor doctor prescriptions, track expiries, and dispense medications safely.</p>
        </div>
        <span className="availability"><i /> Pharmacy open</span>
      </section>

      {/* Real-Time Database Inventory Metrics */}
      <section className="stat-grid reception-stats" aria-label="Pharmacy inventory metrics">
        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon mint"><Icon name="pill" /></span>
            <span className="trend">Warehouse</span>
          </div>
          <div className="stat-number">{dashboard?.available_stock ?? 0}</div>
          <div className="stat-label">Total units in stock <span>({dashboard?.total_medicines ?? medicines.length} medicines)</span></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon peach"><Icon name="pulse" /></span>
            <span className="warning-note">Attention</span>
          </div>
          <div className="stat-number">{String(dashboard?.low_stock_count ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Low stock items <span>below threshold</span></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon sky"><Icon name="file" /></span>
            <span className="stat-note">Orders</span>
          </div>
          <div className="stat-number">{String(dashboard?.pending_prescriptions ?? prescriptions.filter(p => p.status === 'Pending').length).padStart(2, '0')}</div>
          <div className="stat-label">Pending prescriptions <span>awaiting dispensing</span></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon lilac"><Icon name="check" /></span>
            <span className="trend">Fulfilled</span>
          </div>
          <div className="stat-number">{String(dashboard?.dispensed_today ?? 0).padStart(2, '0')}</div>
          <div className="stat-label">Prescriptions dispensed <span>today</span></div>
        </article>
      </section>

      {/* Expiry / Stock Alert Notice if applicable */}
      {((dashboard?.expired_count || 0) > 0 || (dashboard?.out_of_stock_count || 0) > 0) && (
        <div style={{ background: '#fdf6f5', border: '1px solid #f9deda', borderRadius: 8, padding: '10px 14px', marginBottom: 16, display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11, color: '#b34a42' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Icon name="alertCircle" size={16} />
            <span>
              Inventory Alert: <b>{dashboard?.expired_count || 0} expired</b> product(s) and <b>{dashboard?.out_of_stock_count || 0} out-of-stock</b> item(s) require action.
            </span>
          </div>
          <button
            className="soft-button"
            style={{ height: 26, fontSize: 9, borderColor: '#f9deda' }}
            onClick={() => { setSubTab('inventory'); setStatusFilter('Expired'); }}
          >
            Review Expired
          </button>
        </div>
      )}

      {/* Pharmacy Sub Tabs */}
      <div className="sub-tabs">
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'inventory' ? 'active' : ''}`}
          onClick={() => setSubTab('inventory')}
        >
          Inventory Management ({filteredMedicines.length})
        </button>
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'prescriptions' ? 'active' : ''}`}
          onClick={() => setSubTab('prescriptions')}
        >
          Prescription Fulfillment ({filteredPrescriptions.filter(p => p.status === 'Pending').length} Pending)
        </button>
        <button
          type="button"
          className={`sub-tab-btn ${subTab === 'movements' ? 'active' : ''}`}
          onClick={() => setSubTab('movements')}
        >
          Stock Movement Log ({dashboard?.recent_transactions?.length || 0})
        </button>
      </div>

      {/* TAB 1: INVENTORY MANAGEMENT */}
      {subTab === 'inventory' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">STOCK MANAGEMENT</span>
              <h3>Inventory <span className="count-badge">{filteredMedicines.length} items</span></h3>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="soft-button" onClick={onOpenAddMedicine}>
                <Icon name="plus" size={16} /> Add medication
              </button>
            </div>
          </div>

          {/* Filter Bar */}
          <div className="filter-strip" style={{ flexWrap: 'wrap', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span><Icon name="pill" size={16} /> Filter by category:</span>
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                style={{ height: 28, fontSize: 10, padding: '0 6px', border: '1px solid #dfeae2', borderRadius: 6 }}
              >
                {categories.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>

              <span>Status:</span>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                style={{ height: 28, fontSize: 10, padding: '0 6px', border: '1px solid #dfeae2', borderRadius: 6 }}
              >
                <option value="All">All statuses</option>
                <option value="Low stock">Low stock</option>
                <option value="Out of stock">Out of stock</option>
                <option value="Expired">Expired</option>
                <option value="Nearing expiry">Nearing expiration (30d)</option>
              </select>
            </div>

            <span className="availability"><i /> Live inventory sync</span>
          </div>

          <div className="table-scroll">
            <table className="inventory-table">
              <thead>
                <tr>
                  <th>Medication</th>
                  <th>Category</th>
                  <th>Stock Level</th>
                  <th>Unit Price</th>
                  <th>Batch & Expiry</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredMedicines.map((item) => (
                  <tr key={item.id || item.name}>
                    <td>
                      <div className="medication-name">
                        <span className="medication-icon"><Icon name="pill" size={16} /></span>
                        <div>
                          <strong>{item.name}</strong>
                          <span>{item.detail} · {item.supplier}</span>
                        </div>
                      </div>
                    </td>
                    <td className="muted-cell">{item.category}</td>
                    <td>
                      <span className={`stock-count ${item.stock <= item.min_threshold ? 'stock-low' : ''}`}>
                        {item.stock} units
                      </span>
                    </td>
                    <td>{item.price || `$${item.unit_price}`}</td>
                    <td className="muted-cell" style={{ fontSize: 9 }}>
                      {item.batch_number}<br />
                      <span style={{ color: item.is_expired ? '#c0392b' : item.is_nearing_expiry ? '#b17c42' : 'inherit' }}>
                        Exp: {item.expiry_date}
                      </span>
                    </td>
                    <td>
                      <Status>{item.status}</Status>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <button
                          className="soft-button"
                          style={{ height: 26, fontSize: 9, padding: '0 7px' }}
                          onClick={() => onOpenRestock(item)}
                          title="Restock or deduct stock"
                        >
                          Restock
                        </button>
                        <button
                          className="icon-button"
                          aria-label={`Edit ${item.name}`}
                          onClick={() => onOpenEditMedicine(item)}
                          title="Edit Medicine Details"
                        >
                          <Icon name="edit" size={14} />
                        </button>
                        <button
                          className="icon-button"
                          aria-label={`Delete ${item.name}`}
                          onClick={() => onDeleteMedicine(item.id)}
                          style={{ color: '#bd5959' }}
                          title="Remove from Catalog"
                        >
                          <Icon name="trash" size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!filteredMedicines.length && <EmptyState message="No medication matches your search or filters." />}
          </div>
        </section>
      )}

      {/* TAB 2: PRESCRIPTION FULFILLMENT */}
      {subTab === 'prescriptions' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">CLINICAL DISPENSARY ORDERS</span>
              <h3>Prescriptions from doctors</h3>
            </div>
          </div>

          <div className="history-timeline" style={{ marginTop: 14 }}>
            {filteredPrescriptions.length ? (
              filteredPrescriptions.map((p) => {
                const isPending = p.status === 'Pending';
                const hasUnavailable = p.items?.some(i => !i.is_available);

                return (
                  <article className="history-card" key={p.id}>
                    <div className="history-header">
                      <div>
                        <strong>{p.prescription_number} — {p.patient_name}</strong>
                        <div style={{ fontSize: 10, color: 'var(--ink-soft)', marginTop: 2 }}>
                          Issued by <b>{p.doctor_name}</b> ({p.doctor_specialization}) · {p.formatted_date || p.created_at}
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <Status>{p.status}</Status>
                        {isPending && (
                          <button
                            className="soft-button"
                            style={{ height: 28, fontSize: 10, background: hasUnavailable ? '#fef8f7' : '#edf5ef', borderColor: hasUnavailable ? '#f5c6cb' : '#c9dfd0' }}
                            disabled={fulfillingId === p.id || hasUnavailable}
                            onClick={() => handleDispense(p)}
                          >
                            <Icon name="check" size={14} /> {fulfillingId === p.id ? 'Dispensing...' : (hasUnavailable ? 'Low Stock Warning' : 'Dispense Prescription')}
                          </button>
                        )}
                      </div>
                    </div>

                    {p.notes && <p style={{ fontSize: 10, margin: '6px 0', color: 'var(--ink-soft)' }}><strong>Instructions: </strong>{p.notes}</p>}

                    <div style={{ marginTop: 10 }}>
                      <span style={{ fontSize: 9, fontWeight: 700, color: 'var(--ink-faint)', textTransform: 'uppercase' }}>
                        Prescribed Medication Items:
                      </span>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 8, marginTop: 6 }}>
                        {p.items?.map((item) => (
                          <div key={item.id} style={{ background: '#f8faf8', border: '1px solid #edf1ed', borderRadius: 6, padding: '8px 10px', fontSize: 10 }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                              <strong style={{ color: 'var(--ink)' }}>{item.medicine_name}</strong>
                              <span style={{ color: item.is_available ? '#4f9869' : '#c0392b', fontWeight: 600 }}>
                                Stock: {item.current_stock}
                              </span>
                            </div>
                            <div style={{ color: 'var(--ink-soft)', marginTop: 2 }}>
                              {item.dosage} · {item.frequency} · {item.duration}
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4, paddingTop: 4, borderTop: '1px solid #f0f3f0' }}>
                              <span>Prescribed: <b>{item.quantity_prescribed} units</b></span>
                              <span>Dispensed: <b>{item.quantity_dispensed} units</b></span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {p.dispensed_at && (
                      <div style={{ marginTop: 8, fontSize: 9, color: 'var(--ink-faint)' }}>
                        Fulfilled on {new Date(p.dispensed_at).toLocaleString()} by {p.dispensed_by || 'Pharmacy Staff'}
                      </div>
                    )}
                  </article>
                );
              })
            ) : (
              <EmptyState message="No prescriptions found." />
            )}
          </div>
        </section>
      )}

      {/* TAB 3: STOCK MOVEMENTS AUDIT LOG */}
      {subTab === 'movements' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">TRACEABILITY & AUDIT</span>
              <h3>Stock movement history</h3>
            </div>
          </div>

          <div className="table-scroll" style={{ marginTop: 12 }}>
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Medication</th>
                  <th>Transaction Type</th>
                  <th>Quantity Changed</th>
                  <th>Balance After</th>
                  <th>Reference</th>
                  <th>Staff</th>
                </tr>
              </thead>
              <tbody>
                {(dashboard?.recent_transactions || []).map((t) => (
                  <tr key={t.id}>
                    <td className="muted-cell">{t.created_at}</td>
                    <td><strong>{t.medicine_name}</strong></td>
                    <td>
                      <span className={`badge ${t.transaction_type === 'RESTOCK' ? 'badge-mint' : t.transaction_type === 'DISPENSED' ? 'badge-peach' : 'badge-rose'}`}>
                        {t.transaction_type}
                      </span>
                    </td>
                    <td style={{ fontWeight: 700, color: t.quantity_changed > 0 ? '#4f9869' : '#b34a42' }}>
                      {t.quantity_changed > 0 ? `+${t.quantity_changed}` : t.quantity_changed}
                    </td>
                    <td>{t.balance_after} units</td>
                    <td className="muted-cell">{t.reference || t.notes || 'N/A'}</td>
                    <td>{t.user}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!dashboard?.recent_transactions?.length && (
              <EmptyState message="No stock transaction history recorded yet." />
            )}
          </div>
        </section>
      )}
    </>
  );
}
