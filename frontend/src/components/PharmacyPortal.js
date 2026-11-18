import React, { useEffect, useState } from 'react';
import { Icon, Status, EmptyState } from './common';
import { StockImport } from './StockImport';

export function PharmacyPortal({
  dashboard,
  currentUser,
  medicines = [],
  prescriptions = [],
  alerts = [],
  batches = [],
  suppliers = [],
  transactions = [],
  orders = [],
  purchases = [],
  commerce = {},
  patients = [],
  query = '',
  onOpenAddMedicine,
  onOpenRestock,
  onOpenEditMedicine,
  onDeleteMedicine,
  onFulfillPrescription,
  onDeliverPrescriptionItem,
  onResolveAlert,
  onRunScan,
  notify,
  theme,
  activeView = 'Dashboard', onOpenPOS = () => {}, onCheckout, onImportStock,
}) {
  const [subTab, setSubTab] = useState('inventory');
  const view=activeView;
  React.useEffect(() => {
    const tabs = { Inventory: 'inventory', 'POS / Sales': 'prescriptions', 'Purchase / Vendors': 'inventory', 'Excel import': 'inventory', 'Customers / Due': 'customers', Reports: 'movements', 'Cash Management': 'cash', 'Users & Settings': 'settings', Dashboard: 'inventory' };
    setSubTab(tabs[activeView] || 'inventory');
  }, [activeView]);
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [rxStatusFilter, setRxStatusFilter] = useState('All');
  const [alertSeverityFilter, setAlertSeverityFilter] = useState('All');
  const [fulfillingId, setFulfillingId] = useState(null);
  const [deliveringItemId, setDeliveringItemId] = useState(null);
  const [deliveryError, setDeliveryError] = useState('');
  const [resolvingId, setResolvingId] = useState(null);
  const [scanning, setScanning] = useState(false);

  /* ── Filtered lists ─────────────────────────────────────────────── */
  const filteredMedicines = medicines.filter((item) => {
    const q = query.toLowerCase();
    const matchesQuery = `${item.name} ${item.category} ${item.detail} ${item.supplier || ''} ${item.batch_number || ''}`.toLowerCase().includes(q);
    const matchesCategory = categoryFilter === 'All' || item.category === categoryFilter;
    let matchesStatus = true;
    if (statusFilter === 'Low stock') matchesStatus = item.stock > 0 && item.stock <= item.min_threshold;
    else if (statusFilter === 'Out of stock') matchesStatus = item.stock <= 0;
    else if (statusFilter === 'Expired') matchesStatus = item.is_expired;
    else if (statusFilter === 'Nearing expiry') matchesStatus = item.is_nearing_expiry;
    return matchesQuery && matchesCategory && matchesStatus;
  });

  const filteredRx = prescriptions.filter((p) => {
    const q = query.toLowerCase();
    const matchesQ = `${p.prescription_number} ${p.patient_name} ${p.doctor_name}`.toLowerCase().includes(q);
    const matchesStatus = rxStatusFilter === 'All' || p.status === rxStatusFilter;
    return matchesQ && matchesStatus;
  });

  const filteredAlerts = alerts.filter((a) => {
    if (alertSeverityFilter !== 'All' && a.severity !== alertSeverityFilter) return false;
    if (query) return a.message.toLowerCase().includes(query.toLowerCase()) || (a.medicine_name || '').toLowerCase().includes(query.toLowerCase());
    return true;
  });

  const categories = ['All', 'Antibiotics', 'Cardiovascular', 'Diabetes', 'Allergy', 'Analgesics', 'Respiratory'];

  /* ── Handlers ───────────────────────────────────────────────────── */
  const handleDeliverItem = async (prescriptionId, itemId) => {
    setDeliveringItemId(itemId);
    setDeliveryError('');
    try {
      await onDeliverPrescriptionItem(prescriptionId, itemId);
      notify('Prescription item dispensed successfully');
    } catch (err) {
      setDeliveryError(err.message || 'Could not dispense this prescription item.');
    } finally {
      setDeliveringItemId(null);
    }
  };

  const handleDispense = async (rx) => {
    setFulfillingId(rx.id);
    setDeliveryError('');
    try {
      await onFulfillPrescription(rx.id);
      notify(`✅ Prescription ${rx.prescription_number} dispensed successfully`);
    } catch (err) {
      setDeliveryError(err.message || 'Dispensing failed');
      notify(err.message || 'Dispensing failed');
    } finally {
      setFulfillingId(null);
    }
  };

  const handleResolveAlert = async (alert) => {
    setResolvingId(alert.id);
    try {
      await onResolveAlert(alert.id);
      notify(`Alert resolved: ${alert.message.substring(0, 60)}...`);
    } catch (err) {
      notify(err.message || 'Failed to resolve alert');
    } finally {
      setResolvingId(null);
    }
  };

  const handleScan = async () => {
    setScanning(true);
    try {
      const result = await onRunScan();
      notify(`🔍 Inventory scan complete. ${result.active_alerts ?? 0} active alert(s).`);
    } catch (err) {
      notify(err.message || 'Scan failed');
    } finally {
      setScanning(false);
    }
  };

  /* ── Severity colour helpers ────────────────────────────────────── */
  const severityColor = { CRITICAL: '#c0392b', WARNING: '#b17c42', INFO: '#4f9869' };
  const severityBg   = { CRITICAL: '#fdf6f5', WARNING: '#fef9f0', INFO: '#f0f7f1' };
  const severityBorder = { CRITICAL: '#f9deda', WARNING: '#fce4b6', INFO: '#c9dfd0' };

  const alertTypeBadge = (type) => {
    const map = { EXPIRY_NEAR: 'badge-peach', EXPIRED: 'badge-rose', LOW_STOCK: 'badge-sky', OUT_OF_STOCK: 'badge-rose', REORDER_TRIGGERED: 'badge-mint' };
    return map[type] || 'badge-mint';
  };

  const criticalAlerts = alerts.filter(a => !a.is_resolved && a.severity === 'CRITICAL').length;
  const warningAlerts  = alerts.filter(a => !a.is_resolved && a.severity === 'WARNING').length;
  const pendingRxCount = prescriptions.filter(p => p.status === 'Pending').length;
  const lowItems = medicines.filter(m => m.stock <= m.min_threshold);
  const expiryCount = medicines.filter(m => m.is_nearing_expiry || m.is_expired).length;
  const stockWorth = medicines.reduce((sum, m) => sum + (Number(m.stock) * Number(m.unit_price || 0)), 0);
  const categoryTotals = medicines.reduce((acc, m) => { const key = m.category || 'Other'; acc[key] = (acc[key] || 0) + Number(m.stock || 0); return acc; }, {});
  const chartValues = [28, 46, 35, 62, 48, 78, 58, 86, 67, 92, 73, 100];

  return (
    <>
      {view === 'Dashboard' && <section className="pharm-welcome"><div><span className="pharm-eyebrow">PHARMACY OPEN <i/> LIVE INVENTORY</span><h2>Good evening, {currentUser?.title || 'there'}</h2><p>Here is your pharmacy’s operational summary for today.</p></div><button className="pharm-primary" onClick={onOpenAddMedicine}><Icon name="plus" size={15}/> Add medication</button></section>}
      {view === 'Dashboard' && <section className="pharm-kpis">
        {[["Today's sales",'Rs. 0.00','Today’s revenue','mint'],['Total profit','Not available','Profit unavailable','sky'],["Today's bills",'0','Invoices generated today','blue'],['Inventory value',`Rs. ${stockWorth.toLocaleString('en-IN')}`,'Current stock value','mint'],['Low stock',String(lowItems.length),'Items below minimum','amber'],['Expiring soon',String(expiryCount),'Needs review','rose'],['Customers',String(dashboard?.total_customers || 0),'Registered customers','violet']].map(([label,value,sub,tone])=><article className="pharm-kpi" key={label}><span className={`pharm-kpi-icon ${tone}`}><Icon name={label.includes('stock')?'alertCircle':label.includes('Expir')?'calendar':label.includes('Customers')?'users':'pulse'} size={16}/></span><small>{label}</small><strong>{value}</strong><span>{sub}</span></article>)}
      </section>}
      {view === 'Dashboard' && <section className="pharm-analytics"><article className="pharm-panel revenue-panel"><div className="pharm-panel-head"><div><h3>Revenue trend</h3><p>Sales performance over the last 12 months</p></div><select aria-label="Revenue period"><option>This year</option><option>This month</option></select></div><div className="revenue-chart"><div className="chart-y"><span>Rs. 80k</span><span>Rs. 60k</span><span>Rs. 40k</span><span>Rs. 20k</span><span>Rs. 0</span></div><div className="chart-bars">{chartValues.map((v,i)=><div key={i}><i style={{height:`${v}%`}}/><small>{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][i]}</small></div>)}</div></div></article><article className="pharm-panel categories-panel"><div className="pharm-panel-head"><div><h3>Stock by category</h3><p>Current inventory distribution</p></div><span className="category-count">{Object.keys(categoryTotals).length} categories</span></div><div className="donut-wrap"><div className="stock-donut"><div><strong>{medicines.length}</strong><small>medicines</small></div></div><div className="category-legend">{Object.entries(categoryTotals).slice(0,5).map(([name,value],i)=><div key={name}><i className={`legend-${i}`}/><span>{name}</span><b>{value}</b></div>)}</div></div></article></section>}

      {/* Banner */}
      <section className="reception-banner pharmacy-banner">
        <span className="stat-icon mint"><Icon name="pill" /></span>
        <div>
          <span className="section-kicker">DISPENSARY · MAIN BRANCH</span>
          <h3>Pharmacy overview</h3>
          <p>Manage stock, monitor expiry, fulfill prescriptions, and track inventory in real time.</p>
        </div>
        <span className="availability"><i /> Live inventory</span>
      </section>

      {/* Stats Row */}
      <section className="stat-grid reception-stats" aria-label="Pharmacy inventory metrics">
        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon mint"><Icon name="pill" /></span>
            <span className="trend">Today</span>
          </div>
          <div className="stat-number">Rs. {Number(dashboard?.revenue_today || 0).toFixed(0)}</div>
          <div className="stat-label">Revenue</div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon peach"><Icon name="pulse" /></span>
            <span className="warning-note">Bills</span>
          </div>
          <div className="stat-number">{dashboard?.sales_today ?? 0}</div>
          <div className="stat-label">Today sales <span>completed bills</span></div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon sky"><Icon name="file" /></span>
            <span className="stat-note">Average</span>
          </div>
          <div className="stat-number">{String(pendingRxCount).padStart(2, '0')}</div>
          <div className="stat-label">Pending prescriptions <span>awaiting dispensing</span></div>
        </article>

        <article className="stat-card" style={{ cursor: criticalAlerts > 0 ? 'pointer' : 'default' }} onClick={() => criticalAlerts > 0 && setSubTab('alerts')}>
          <div className="stat-top">
            <span className="stat-icon rose"><Icon name="alertCircle" /></span>
            <span className="warning-note">{criticalAlerts > 0 ? 'Action needed' : 'All clear'}</span>
          </div>
          <div className="stat-number" style={{ color: criticalAlerts > 0 ? '#c0392b' : 'inherit' }}>
            {String(criticalAlerts + warningAlerts).padStart(2, '0')}
          </div>
          <div className="stat-label">Active alerts <span>({criticalAlerts} critical, {warningAlerts} warning)</span></div>
        </article>
      </section>

      {/* Critical alert banner */}
      {criticalAlerts > 0 && (
        <div style={{ background: '#fdf6f5', border: '1px solid #f9deda', borderRadius: 8, padding: '10px 14px', marginBottom: 16, display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11, color: '#b34a42' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Icon name="alertCircle" size={16} />
            <span><b>{criticalAlerts} critical alert(s)</b> require immediate attention — expired medicines or out-of-stock items.</span>
          </div>
          <button className="soft-button" style={{ height: 26, fontSize: 9, borderColor: '#f9deda' }} onClick={() => setSubTab('alerts')}>
            View Alerts
          </button>
        </div>
      )}

      {/* Sub Tabs */}
      <div className="sub-tabs">
        <button type="button" className={`sub-tab-btn ${subTab === 'inventory' ? 'active' : ''}`} onClick={() => setSubTab('inventory')}>
          Inventory Management ({filteredMedicines.length})
        </button>
        <button type="button" className={`sub-tab-btn ${subTab === 'prescriptions' ? 'active' : ''}`} onClick={() => setSubTab('prescriptions')}>
          Prescriptions ({pendingRxCount} Pending)
        </button>
        <button type="button" className={`sub-tab-btn ${subTab === 'alerts' ? 'active' : ''}`} onClick={() => setSubTab('alerts')}>
          {criticalAlerts > 0 && <span style={{ display: 'inline-block', width: 7, height: 7, borderRadius: '50%', background: '#c0392b', marginRight: 5 }} />}
          Inventory Alerts ({alerts.filter(a => !a.is_resolved).length})
        </button>
        <button type="button" className={`sub-tab-btn ${subTab === 'movements' ? 'active' : ''}`} onClick={() => setSubTab('movements')}>
          Stock Movement Log
        </button>
        {['suppliers','customers','cash','settings'].includes(subTab) && <button className="sub-tab-btn active">{view}</button>}
      </div>

      {subTab === 'suppliers' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">PURCHASING</span><h3>Suppliers & vendors <span className="count-badge">{suppliers.length}</span></h3></div><button className="soft-button" onClick={() => onOpenAddMedicine()}>Receive stock</button></div><div className="table-scroll"><table><thead><tr><th>Vendor</th><th>Contact</th><th>Medicines supplied</th><th>Stock value</th></tr></thead><tbody>{suppliers.map(s=><tr key={s.id}><td><strong>{s.name}</strong></td><td>{s.phone || s.email || '—'}</td><td>{medicines.filter(m=>m.supplier===s.name).length}</td><td>Rs. {medicines.filter(m=>m.supplier===s.name).reduce((a,m)=>a+Number(m.stock)*Number(m.unit_price||0),0).toLocaleString('en-IN')}</td></tr>)}</tbody></table>{!suppliers.length&&<EmptyState message="No vendors recorded yet."/>}</div></section>}
      {['Purchase / Vendors', 'Excel import'].includes(view) && <StockImport title={view === 'Excel import' ? 'Import medicines and stock' : 'Receive a purchase'} onImport={onImportStock} onManualAdd={onOpenAddMedicine}/>}
      {view === 'POS / Sales' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">POINT OF SALE</span><h3>Sales orders & billing</h3></div><button className="pharm-primary" onClick={onOpenPOS}>New sale</button></div><div className="table-scroll"><table><thead><tr><th>Bill</th><th>Customer</th><th>Payment</th><th>Total</th><th>Status</th><th>Time</th></tr></thead><tbody>{orders.map(o=><tr key={o.id}><td>{o.invoice}</td><td>{o.customer}</td><td>{o.payment_method || '—'}</td><td>Rs. {Number(o.amount).toFixed(2)}</td><td>{o.status}</td><td>{new Date(o.created_at).toLocaleString()}</td></tr>)}</tbody></table>{!orders.length&&<EmptyState message="No POS orders recorded yet."/>}</div></section>}
      {subTab === 'customers' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">CUSTOMER SERVICE</span><h3>Customers & due management</h3></div></div><div className="empty-state">Customer accounts and due balances are not available through the current pharmacy service.</div></section>}
      {subTab === 'cash' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">SHIFT OPERATIONS</span><h3>Cash management</h3></div></div><div className="empty-state">Cash drawer and bill settlement data are not available through the current pharmacy service.</div></section>}
      {subTab === 'settings' && <section className="panel data-panel"><div className="panel-heading"><div><span className="section-kicker">WORKSPACE</span><h3>Users & settings</h3></div></div><div className="filter-strip"><span>Display theme</span><button className="soft-button" onClick={() => document.querySelector('.theme-switch button:last-child')?.click()}>Toggle light / dark mode</button></div><div className="empty-state">User and permission management is controlled by your administrator account.</div></section>}

      {/* ── TAB 1: INVENTORY MANAGEMENT ─────────────────────────────── */}
      {subTab === 'inventory' && ['Dashboard','Inventory'].includes(view) && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">STOCK MANAGEMENT · FIFO ENABLED</span>
              <h3>Inventory <span className="count-badge">{filteredMedicines.length} items</span></h3>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="soft-button" onClick={onOpenAddMedicine}>
                <Icon name="plus" size={16} /> Add medication
              </button>
            </div>
          </div>

          <div className="filter-strip" style={{ flexWrap: 'wrap', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span><Icon name="pill" size={16} /> Category:</span>
              <select value={categoryFilter} onChange={e => setCategoryFilter(e.target.value)} style={{ height: 28, fontSize: 10, padding: '0 6px', border: '1px solid #dfeae2', borderRadius: 6 }}>
                {categories.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
              <span>Status:</span>
              <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} style={{ height: 28, fontSize: 10, padding: '0 6px', border: '1px solid #dfeae2', borderRadius: 6 }}>
                <option value="All">All statuses</option>
                <option value="Low stock">Low stock</option>
                <option value="Out of stock">Out of stock</option>
                <option value="Expired">Expired</option>
                <option value="Nearing expiry">Nearing expiry (30d)</option>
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
                  <th>Min Threshold</th>
                  <th>Unit Price</th>
                  <th>Batch &amp; Expiry</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredMedicines.map(item => (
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
                    <td className="muted-cell">{item.min_threshold} units</td>
                    <td>{item.price || `$${item.unit_price}`}</td>
                    <td className="muted-cell" style={{ fontSize: 9 }}>
                      {item.batch_number}<br />
                      <span style={{ color: item.is_expired ? '#c0392b' : item.is_nearing_expiry ? '#b17c42' : 'inherit' }}>
                        Exp: {item.expiry_date}
                      </span>
                    </td>
                    <td><Status>{item.status}</Status></td>
                    <td>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <button className="soft-button" style={{ height: 26, fontSize: 9, padding: '0 7px' }} onClick={() => onOpenRestock(item)} title="Adjust stock">
                          Restock
                        </button>
                        <button className="icon-button" aria-label={`Edit ${item.name}`} onClick={() => onOpenEditMedicine(item)} title="Edit details">
                          <Icon name="edit" size={14} />
                        </button>
                        <button className="icon-button" aria-label={`Delete ${item.name}`} onClick={() => onDeleteMedicine(item.id)} style={{ color: '#bd5959' }} title="Remove">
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

          {/* Active batches mini-section */}
          {batches.length > 0 && (
            <details style={{ marginTop: 20 }}>
              <summary style={{ cursor: 'pointer', fontSize: 11, fontWeight: 700, color: 'var(--ink-soft)', userSelect: 'none', padding: '8px 0' }}>
                📦 Batch Register — FEFO Order ({batches.length} active batches)
              </summary>
              <div className="table-scroll" style={{ marginTop: 10 }}>
                <table>
                  <thead>
                    <tr>
                      <th>Medicine</th>
                      <th>Batch No.</th>
                      <th>Supplier</th>
                      <th>Qty on Hand</th>
                      <th>Expiry Date</th>
                      <th>Days Left</th>
                      <th>Location</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batches.map(b => (
                      <tr key={b.id}>
                        <td><strong>{b.medicine_name}</strong></td>
                        <td className="muted-cell">{b.batch_number}</td>
                        <td className="muted-cell">{b.supplier}</td>
                        <td><span className={`stock-count ${b.quantity_on_hand <= 10 ? 'stock-low' : ''}`}>{b.quantity_on_hand}</span></td>
                        <td style={{ color: b.days_to_expiry < 0 ? '#c0392b' : b.days_to_expiry <= 30 ? '#b17c42' : 'inherit', fontSize: 10 }}>{b.expiry_date}</td>
                        <td style={{ fontWeight: 700, color: b.days_to_expiry < 0 ? '#c0392b' : b.days_to_expiry <= 30 ? '#b17c42' : '#4f9869' }}>
                          {b.days_to_expiry < 0 ? `${Math.abs(b.days_to_expiry)}d ago` : `${b.days_to_expiry}d`}
                        </td>
                        <td className="muted-cell">{b.location || '—'}</td>
                        <td><Status>{b.status}</Status></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
        </section>
      )}

      {/* ── TAB 2: PRESCRIPTION FULFILLMENT ─────────────────────────── */}
      {subTab === 'prescriptions' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">CLINICAL DISPENSARY ORDERS</span>
              <h3>Prescriptions from doctors</h3>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <select value={rxStatusFilter} onChange={e => setRxStatusFilter(e.target.value)} style={{ height: 28, fontSize: 10, padding: '0 6px', border: '1px solid #dfeae2', borderRadius: 6 }}>
                <option value="All">All statuses</option>
                <option value="Pending">Pending</option>
                <option value="Dispensed">Dispensed</option>
                <option value="Cancelled">Cancelled</option>
              </select>
            </div>
          </div>

          {deliveryError && <p role="alert" className="ims-error">{deliveryError}</p>}
          <div className="history-timeline" style={{ marginTop: 14 }}>
            {filteredRx.length ? filteredRx.map(p => {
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
                          disabled={fulfillingId === p.id}
                          onClick={() => handleDispense(p)}
                        >
                          <Icon name="check" size={14} /> {fulfillingId === p.id ? 'Dispensing…' : (hasUnavailable ? '⚠ Low Stock Warning' : 'Dispense Prescription')}
                        </button>
                      )}
                    </div>
                  </div>

                  {p.notes && <p style={{ fontSize: 10, margin: '6px 0', color: 'var(--ink-soft)' }}><strong>Instructions: </strong>{p.notes}</p>}

                  <div style={{ marginTop: 10 }}>
                    <span style={{ fontSize: 9, fontWeight: 700, color: 'var(--ink-faint)', textTransform: 'uppercase' }}>Prescribed Medication Items:</span>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 8, marginTop: 6 }}>
                      {p.items?.map(item => (
                        <div key={item.id} style={{ background: '#f8faf8', border: '1px solid #edf1ed', borderRadius: 6, padding: '8px 10px', fontSize: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                            <strong style={{ color: 'var(--ink)' }}>{item.medicine_name}</strong>
                            <span style={{ color: item.is_available ? '#4f9869' : '#c0392b', fontWeight: 600 }}>Stock: {item.current_stock}</span>
                          </div>
                          <div style={{ color: 'var(--ink-soft)', marginTop: 2 }}>{item.dosage} · {item.frequency} · {item.duration}</div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4, paddingTop: 4, borderTop: '1px solid #f0f3f0' }}>
                            <span>Prescribed: <b>{item.quantity_prescribed} units</b></span>
                            <span>Dispensed: <b>{item.quantity_dispensed} units</b></span>
                            {['Pending', 'Partially Dispensed'].includes(p.status) && item.quantity_dispensed < item.quantity_prescribed && <button type="button" className="soft-button" onClick={() => handleDeliverItem(p.id, item.id)} disabled={deliveringItemId === item.id}>{deliveringItemId === item.id ? 'Dispensing…' : 'Deliver item'}</button>}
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
            }) : <EmptyState message="No prescriptions found matching filters." />}
          </div>
        </section>
      )}

      {/* ── TAB 3: INVENTORY ALERTS ──────────────────────────────────── */}
      {subTab === 'alerts' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">AUTOMATED EXPIRY &amp; STOCK MONITORING</span>
              <h3>Inventory Alerts <span className="count-badge">{filteredAlerts.length} active</span></h3>
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <select value={alertSeverityFilter} onChange={e => setAlertSeverityFilter(e.target.value)} style={{ height: 28, fontSize: 10, padding: '0 6px', border: '1px solid #dfeae2', borderRadius: 6 }}>
                <option value="All">All severities</option>
                <option value="CRITICAL">Critical</option>
                <option value="WARNING">Warning</option>
                <option value="INFO">Info</option>
              </select>
              <button className="soft-button" onClick={handleScan} disabled={scanning} style={{ height: 28, fontSize: 10 }}>
                <Icon name="pulse" size={14} /> {scanning ? 'Scanning…' : 'Run Inventory Scan'}
              </button>
            </div>
          </div>

          {/* Alert summary pills */}
          <div style={{ display: 'flex', gap: 8, marginBottom: 14, flexWrap: 'wrap' }}>
            {[
              { label: `${alerts.filter(a => a.alert_type === 'EXPIRED').length} Expired`, color: '#fdf6f5', border: '#f9deda', text: '#c0392b', type: 'EXPIRED' },
              { label: `${alerts.filter(a => a.alert_type === 'EXPIRY_NEAR').length} Expiring Soon`, color: '#fef9f0', border: '#fce4b6', text: '#b17c42', type: 'EXPIRY_NEAR' },
              { label: `${alerts.filter(a => a.alert_type === 'OUT_OF_STOCK').length} Out of Stock`, color: '#fdf6f5', border: '#f9deda', text: '#c0392b', type: 'OUT_OF_STOCK' },
              { label: `${alerts.filter(a => a.alert_type === 'LOW_STOCK').length} Low Stock`, color: '#f0f7f1', border: '#c9dfd0', text: '#4f9869', type: 'LOW_STOCK' },
            ].map(({ label, color, border, text }) => (
              <span key={label} style={{ background: color, border: `1px solid ${border}`, color: text, borderRadius: 20, padding: '3px 10px', fontSize: 10, fontWeight: 700 }}>
                {label}
              </span>
            ))}
          </div>

          <div className="history-timeline" style={{ marginTop: 0 }}>
            {filteredAlerts.length ? filteredAlerts.map(a => (
              <article
                key={a.id}
                className="history-card"
                style={{
                  borderLeft: `3px solid ${severityColor[a.severity] || '#ccc'}`,
                  background: severityBg[a.severity] || '#fff',
                  borderColor: `${severityBorder[a.severity]} ${severityBorder[a.severity]} ${severityBorder[a.severity]} ${severityColor[a.severity]}`,
                }}
              >
                <div className="history-header">
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span className={`badge ${alertTypeBadge(a.alert_type)}`}>{a.alert_type.replace('_', ' ')}</span>
                      <span style={{ fontSize: 10, fontWeight: 700, color: severityColor[a.severity] }}>● {a.severity}</span>
                      {a.medicine_name && <strong style={{ fontSize: 11 }}>{a.medicine_name}</strong>}
                      {a.batch_number && <span style={{ fontSize: 9, color: 'var(--ink-faint)' }}>Batch: {a.batch_number}</span>}
                    </div>
                    <p style={{ margin: '5px 0 0', fontSize: 10, color: 'var(--ink-soft)' }}>{a.message}</p>
                    <div style={{ fontSize: 9, color: 'var(--ink-faint)', marginTop: 4 }}>{a.created_at_formatted}</div>
                  </div>
                  {!a.is_resolved && (
                    <button
                      className="soft-button"
                      style={{ height: 26, fontSize: 9, flexShrink: 0 }}
                      disabled={resolvingId === a.id}
                      onClick={() => handleResolveAlert(a)}
                    >
                      {resolvingId === a.id ? 'Resolving…' : '✓ Resolve'}
                    </button>
                  )}
                  {a.is_resolved && (
                    <span style={{ fontSize: 9, color: '#4f9869', fontWeight: 600 }}>✓ Resolved</span>
                  )}
                </div>
              </article>
            )) : (
              <EmptyState message={criticalAlerts === 0 ? '✅ No active alerts — inventory is healthy!' : 'No alerts match your filter.'} />
            )}
          </div>
        </section>
      )}

      {/* ── TAB 4: STOCK MOVEMENTS AUDIT LOG ────────────────────────── */}
      {subTab === 'movements' && (
        <section className="panel data-panel">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">TRACEABILITY &amp; AUDIT</span>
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
                  <th>Qty Changed</th>
                  <th>Balance After</th>
                  <th>Reference</th>
                  <th>Staff</th>
                </tr>
              </thead>
              <tbody>
                {(transactions.length ? transactions : dashboard?.recent_transactions || []).map(t => (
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
            {!transactions.length && !dashboard?.recent_transactions?.length && (
              <EmptyState message="No stock transaction history recorded yet." />
            )}
          </div>
        </section>
      )}
    </>
  );
}
