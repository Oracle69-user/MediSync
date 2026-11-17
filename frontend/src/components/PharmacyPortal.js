import React, { useEffect, useState } from 'react';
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
  onFulfillPrescription, onDeliverPrescriptionItem, onRefresh, purchases = [],
  notify, onCreateSale, onImportRows, onCreatePurchase, section = 'Dashboard', onNavigate,
}) {
  const subTab = ({ Dashboard: 'dashboard', POS: 'pos', Inventory: 'inventory', Purchase: 'purchase', Prescriptions: 'prescriptions', 'Stock movements': 'movements', 'Excel import': 'import' })[section] || 'dashboard';
  const [cart, setCart] = useState([]);
  const [posSearch, setPosSearch] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [discount, setDiscount] = useState('0');
  const [receipt, setReceipt] = useState(null);
  const [importFile, setImportFile] = useState(null);
  const [cashierError, setCashierError] = useState('');
  const [importMessage, setImportMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [supplier, setSupplier] = useState('');
  const [purchaseLines, setPurchaseLines] = useState([{ medicine_id: '', quantity: 1, unit_cost: 0 }]);
  const [purchaseError, setPurchaseError] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [deliveringItemId, setDeliveringItemId] = useState(null);
  const [deliveryError, setDeliveryError] = useState('');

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

  useEffect(() => {
    if (section === 'Prescriptions' && onRefresh) onRefresh().catch(() => {});
  }, [section, onRefresh]);

  const deliverItem = async (prescription, item) => {
    setDeliveringItemId(item.id);
    setDeliveryError('');
    try {
      await onDeliverPrescriptionItem(prescription.id, item.id);
      notify(`${item.medicine_name} delivered and stock updated`);
    } catch (error) {
      setDeliveryError(error.message || 'Could not deliver this item.');
    } finally {
      setDeliveringItemId(null);
    }
  };

  const categories = ['All', 'Antibiotics', 'Cardiovascular', 'Diabetes', 'Allergy', 'Analgesics', 'Respiratory'];
  const addToCart = (medicine) => setCart((rows) => { const found = rows.find((row) => row.medicine_id === medicine.id); if (Number(found?.quantity) >= medicine.stock) { notify(`Only ${medicine.stock} units of ${medicine.name} are in stock.`); return rows; } return found ? rows.map((row) => row.medicine_id === medicine.id ? { ...row, quantity: Number(row.quantity) + 1 } : row) : [...rows, { medicine_id: medicine.id, name: medicine.name, unit_price: Number(medicine.unit_price), quantity: 1 }]; });
  const cartSubtotal = cart.reduce((sum, row) => sum + row.unit_price * Number(row.quantity || 0), 0);
  const discountValue = Number(discount) || 0;
  const cartTotal = Math.max(0, cartSubtotal - discountValue);
  const purchaseTotal = purchaseLines.reduce((sum, row) => sum + Number(row.quantity || 0) * Number(row.unit_cost || 0), 0);
  const sellableMedicines = medicines.filter((item) => item.stock > 0 && !item.is_expired);
  const matchingSaleMedicines = sellableMedicines.filter((item) => `${item.name} ${item.category} ${item.strength}`.toLowerCase().includes(posSearch.toLowerCase()));
  const quantityIsValid = cart.length > 0 && cart.every((row) => Number.isInteger(Number(row.quantity)) && Number(row.quantity) > 0 && Number(row.quantity) <= (medicines.find((item) => item.id === row.medicine_id)?.stock || 0));
  const checkout = async () => {
    setBusy(true); setCashierError('');
    try {
      const bill = await onCreateSale({ payment_method: 'Cash', customer_name: customerName, discount: discountValue,
        items: cart.map(({ medicine_id, quantity }) => ({ medicine_id, quantity: Number(quantity) })) });
      setReceipt(bill); setCart([]); setCustomerName(''); setDiscount('0');
      notify(`Bill ${bill.reference} created · Rs. ${Number(bill.total).toFixed(2)}`);
    } catch (error) { setCashierError(error.message || 'Sale could not be completed.'); }
    finally { setBusy(false); }
  };
  const chooseImportFile = (file) => {
    if (!file) return;
    if (!/\.(xlsx|csv)$/i.test(file.name)) { setImportMessage('Choose an .xlsx or .csv spreadsheet.'); return; }
    if (file.size > 10 * 1024 * 1024) { setImportMessage('Spreadsheet must be smaller than 10 MB.'); return; }
    setImportMessage(''); setImportFile(file);
  };
  const submitImport = async () => {
    if (!importFile) return;
    setBusy(true); setImportMessage('');
    try {
      const result = await onImportRows(importFile);
      setImportMessage(`Imported ${result.created} new medicines and updated ${result.updated}.${result.errors?.length ? ` ${result.errors.length} rows need correction.` : ''}`);
      setImportFile(null);
    } catch (error) { setImportMessage(error.message || 'Spreadsheet import failed.'); }
    finally { setBusy(false); }
  };
  const submitPurchase = async () => { setBusy(true); setPurchaseError(''); try { const result = await onCreatePurchase({ supplier, items: purchaseLines.map(({ medicine_id, quantity, unit_cost }) => ({ medicine_id, quantity: Number(quantity), unit_cost: Number(unit_cost) })) }); setSupplier(''); setPurchaseLines([{ medicine_id: '', quantity: 1, unit_cost: 0 }]); notify(`Purchase ${result.reference} received · Rs. ${Number(result.total || 0).toFixed(2)}`); } catch (error) { setPurchaseError(error.message); } finally { setBusy(false); } };

  return (
    <>
      {subTab === 'dashboard' && <div>
      {/* Pharmacy Dispensary Banner */}
      <section className="reception-banner pharmacy-banner">
        <span className="stat-icon mint"><Icon name="pill" /></span>
        <div>
          <span className="section-kicker">PHARMACY INVENTORY</span>
          <h3>Pharmacy operations</h3>
          <p>Manage stock, monitor doctor prescriptions, track expiries, and dispense medications safely.</p>
        </div>
        <span className="availability"><i /> Live inventory</span>
      </section>

      {/* Real-Time Database Inventory Metrics */}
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
          <div className="stat-number">Rs. {Number(dashboard?.average_bill || 0).toFixed(0)}</div>
          <div className="stat-label">Average bill</div>
        </article>

        <article className="stat-card">
          <div className="stat-top">
            <span className="stat-icon lilac"><Icon name="check" /></span>
            <span className="trend">Stock</span>
          </div>
          <div className="stat-number">{dashboard?.low_stock_count ?? 0}</div>
          <div className="stat-label">Low stock items <span>{dashboard?.low_stock_count ? 'action needed' : 'all clear'}</span></div>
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
            onClick={() => { onNavigate('Inventory'); setStatusFilter('Expired'); }}
          >
            Review Expired
          </button>
        </div>
      )}

      </div>}

      {subTab === 'dashboard' && <section className="ims-chart-grid">
        <article className="panel ims-chart-panel"><div className="panel-heading"><div><span className="section-kicker">LAST 7 DAYS</span><h3>Revenue trend</h3></div></div>{(dashboard?.weekly_revenue || []).some((day) => day.revenue > 0) ? <div className="ims-bars">{(dashboard?.weekly_revenue || []).map((day) => { const max = Math.max(1, ...(dashboard?.weekly_revenue || []).map((item) => item.revenue)); return <div className="ims-bar-column" key={day.date}><small>Rs. {Number(day.revenue).toFixed(0)}</small><i style={{height:`${Math.max(5,(day.revenue/max)*100)}%`}} /><span>{new Date(`${day.date}T00:00:00`).toLocaleDateString(undefined,{day:'numeric',month:'short'})}</span></div>; })}</div> : <div className="ims-chart-empty"><strong>No POS sales this week</strong><span>Revenue trend will appear after your first completed checkout.</span></div>}</article>
        <article className="panel ims-chart-panel"><div className="panel-heading"><div><span className="section-kicker">TODAY</span><h3>Sales by category</h3></div></div>{dashboard?.sales_by_category?.length ? dashboard.sales_by_category.map((item) => <div className="ims-category-row" key={item.category}><span>{item.category}</span><strong>{item.units} units</strong></div>) : <EmptyState message="No POS sales today. Category totals will appear after checkout." />}</article>
      </section>}
      {subTab === 'dashboard' && <section className="ims-overview-grid">
        <article className="panel ims-overview-panel"><div className="panel-heading"><div><span className="section-kicker">SALES · TODAY</span><h3>Recent sales</h3></div><span className="count-badge">{dashboard?.sales_today || 0} bills</span></div>{dashboard?.recent_sales?.length ? dashboard.recent_sales.slice(0,5).map((sale) => <div className="ims-sale-row" key={sale.id}><div><strong>{sale.reference}</strong><small>{sale.cashier} · {sale.created_at}</small></div><b>Rs. {Number(sale.total).toFixed(2)}</b></div>) : <EmptyState message="No sales recorded yet." />}</article>
        <article className="panel ims-overview-panel"><div className="panel-heading"><div><span className="section-kicker">REORDER ALERT</span><h3>Low stock medicines</h3></div><button className="soft-button" onClick={() => { onNavigate('Inventory'); setStatusFilter('Low stock'); }}>View all</button></div>{medicines.filter((item) => item.stock <= item.min_threshold).slice(0,6).map((item) => <div className="ims-sale-row" key={item.id}><div><strong>{item.name}</strong><small>{item.supplier || 'Supplier not set'}</small></div><b className="ims-stock-alert">{item.stock} / {item.min_threshold}</b></div>)}{!medicines.some((item) => item.stock <= item.min_threshold) && <EmptyState message="No low stock medicines." />}</article>
      </section>}
      {subTab === 'pos' && <section className="panel data-panel ims-pos">
        <div className="panel-heading"><div><span className="section-kicker">POINT OF SALE</span><h3>New cash sale</h3></div><input aria-label="Search sale medicines" placeholder="Search medicines…" value={posSearch} onChange={(event) => setPosSearch(event.target.value)} /></div>
        <div className="ims-pos-layout"><div className="ims-pos-products">{matchingSaleMedicines.map((item) => <button type="button" className="ims-product-card" key={item.id} onClick={() => addToCart(item)}><span><strong>{item.name}</strong><small>{item.stock} in stock</small></span><b>Rs. {Number(item.unit_price).toFixed(2)}</b></button>)}{!matchingSaleMedicines.length && (sellableMedicines.length ? <EmptyState message="No medicines match this search." /> : <div className="ims-pos-empty"><strong>No sellable medicines yet</strong><span>Add medicine and stock it before starting a sale.</span><button type="button" className="soft-button" onClick={() => onNavigate('Inventory')}>Open inventory</button></div>)}</div>
          <div className="ims-cart"><h4>Current bill</h4>{cart.map((row) => <div className="ims-cart-line" key={row.medicine_id}><div className="ims-cart-med"><strong>{row.name}</strong><small>Rs. {row.unit_price.toFixed(2)} each · Rs. {(row.unit_price * row.quantity).toFixed(2)}</small></div><label>Qty<input aria-label={`Quantity of ${row.name}`} type="number" min="1" max={medicines.find((item) => item.id === row.medicine_id)?.stock || 1} step="1" value={row.quantity} onChange={(event) => setCart((rows) => rows.map((item) => item.medicine_id === row.medicine_id ? { ...item, quantity: event.target.value } : item))} /></label><button type="button" className="icon-button" aria-label={`Remove ${row.name}`} onClick={() => setCart((rows) => rows.filter((item) => item.medicine_id !== row.medicine_id))}>×</button></div>)}{!cart.length && <p className="muted-cell">Choose a medicine to start a bill.</p>}
            <label className="ims-cart-field">Customer (optional)<input aria-label="Customer name" value={customerName} onChange={(event) => setCustomerName(event.target.value)} placeholder="Walk-in customer" /></label><label className="ims-cart-field">Discount (Rs.)<input aria-label="Sale discount" type="number" min="0" max={cartSubtotal} step="0.01" value={discount} onChange={(event) => setDiscount(event.target.value)} /></label>
            <div className="ims-cart-total"><span>Subtotal</span><strong>Rs. {cartSubtotal.toFixed(2)}</strong></div><div className="ims-cart-total ims-discount-total"><span>Discount</span><strong>− Rs. {discountValue.toFixed(2)}</strong></div><div className="ims-cart-total ims-grand-total"><span>Total due · Cash</span><strong>Rs. {cartTotal.toFixed(2)}</strong></div>{cashierError && <p role="alert" className="ims-error">{cashierError}</p>}{cart.length > 0 && !quantityIsValid && <p className="ims-cart-hint">Enter a whole quantity within the available stock for each medicine.</p>}<button className="primary-button" type="button" disabled={!quantityIsValid || discountValue > cartSubtotal || discountValue < 0 || busy} onClick={checkout}>{busy ? 'Processing…' : 'Complete cash sale and create bill'}</button>
          </div></div>
        {receipt && <div className="ims-receipt-backdrop" role="presentation"><section className="ims-receipt-modal" role="dialog" aria-modal="true" aria-labelledby="bill-title"><div className="ims-receipt-actions"><button type="button" className="soft-button" onClick={() => window.print()}>Print bill</button><button type="button" className="icon-button" aria-label="Close bill" onClick={() => setReceipt(null)}>×</button></div><div className="ims-receipt"><span className="section-kicker">MEDISYNC PHARMACY</span><h3 id="bill-title">Cash sale bill</h3><p><b>Bill:</b> {receipt.reference}</p><p><b>Date:</b> {receipt.created_at}</p><p><b>Cashier:</b> {receipt.cashier}</p><p><b>Customer:</b> {receipt.customer_name || 'Walk-in customer'}</p><hr />{receipt.items?.map((item) => <div className="ims-receipt-row" key={item.medicine_id}><span>{item.name} × {item.quantity}</span><b>Rs. {(Number(item.unit_price) * Number(item.quantity)).toFixed(2)}</b></div>)}<hr /><div className="ims-receipt-row"><span>Subtotal</span><b>Rs. {Number(receipt.subtotal).toFixed(2)}</b></div><div className="ims-receipt-row"><span>Discount</span><b>− Rs. {Number(receipt.discount).toFixed(2)}</b></div><div className="ims-receipt-row ims-receipt-due"><span>Total paid · Cash</span><b>Rs. {Number(receipt.total).toFixed(2)}</b></div></div></section></div>}
      </section>}
      {subTab === 'purchase' && <section className="ims-purchase-layout"><section className="panel data-panel ims-purchase-panel"><div className="panel-heading"><div><span className="section-kicker">SUPPLIER RECEIVING</span><h3>Receive a purchase</h3></div></div><label>Supplier<input aria-label="Purchase supplier" value={supplier} onChange={(event) => setSupplier(event.target.value)} placeholder="Supplier name" /></label>{medicines.length ? <><div className="ims-purchase-table-header"><span>Medicine</span><span>Quantity</span><span>Unit cost</span></div><div className="ims-purchase-lines">{purchaseLines.map((line, index) => <div className="ims-purchase-line" key={index}><select aria-label={`Purchase medicine ${index + 1}`} value={line.medicine_id} onChange={(event) => setPurchaseLines((rows) => rows.map((row, rowIndex) => rowIndex === index ? { ...row, medicine_id: Number(event.target.value) } : row))}><option value="">Choose medicine</option>{medicines.map((medicine) => <option key={medicine.id} value={medicine.id}>{medicine.name}</option>)}</select><input aria-label={`Purchase quantity ${index + 1}`} type="number" min="1" step="1" value={line.quantity} onChange={(event) => setPurchaseLines((rows) => rows.map((row, rowIndex) => rowIndex === index ? { ...row, quantity: event.target.value } : row))} /><input aria-label={`Purchase unit cost ${index + 1}`} type="number" min="0" step="0.01" value={line.unit_cost} onChange={(event) => setPurchaseLines((rows) => rows.map((row, rowIndex) => rowIndex === index ? { ...row, unit_cost: event.target.value } : row))} /></div>)}</div><button type="button" className="soft-button" onClick={() => setPurchaseLines((rows) => [...rows, { medicine_id: '', quantity: 1, unit_cost: 0 }])}>＋ Add purchase line</button><div className="ims-purchase-total"><span>Purchase total</span><strong>Rs. {purchaseTotal.toFixed(2)}</strong></div></> : <div className="ims-pos-empty"><strong>Inventory is empty</strong><span>Add a medicine before recording a supplier delivery.</span><button type="button" className="soft-button" onClick={onOpenAddMedicine}>Add medication</button></div>}{purchaseError && <p role="alert" className="ims-error">{purchaseError}</p>}<button type="button" className="primary-button" disabled={busy || !supplier.trim() || !purchaseLines.length || !medicines.length || purchaseLines.some((line) => !Number.isInteger(Number(line.quantity)) || Number(line.quantity) < 1 || !line.medicine_id)} onClick={submitPurchase}>{busy ? 'Receiving…' : 'Receive stock and record purchase'}</button></section><section className="panel data-panel ims-purchase-history"><div className="panel-heading"><div><span className="section-kicker">RECEIVING HISTORY</span><h3>Recent purchases</h3></div></div>{purchases.length ? purchases.map((purchase) => <article className="ims-purchase-record" key={purchase.id}><div><strong>{purchase.reference}</strong><small>{purchase.supplier} · {purchase.received_at}</small></div><b>Rs. {Number(purchase.total).toFixed(2)}</b><small>{purchase.items?.map((item) => `${item.name || item.medicine_name} × ${item.quantity}`).join(' · ')}</small></article>) : <EmptyState message="Received purchases will appear here." />}</section></section>}
      {subTab === 'import' && <section className="panel data-panel ims-import-panel"><span className="section-kicker">BULK CATALOG UPDATE</span><h3>Import medicines and stock</h3><p>Upload a spreadsheet to add medicines or update their stock. Existing medicine names receive the imported stock quantity.</p><div className="ims-import-fields"><b>Required column</b><span>name</span><b>Optional columns</b><span>category, strength, dosage_form, stock, min_threshold, unit_price, expiry_date, batch_number, supplier</span><small>Accepts .xlsx or .csv · Maximum file size 10 MB</small></div><label className="ims-import-drop" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); chooseImportFile(event.dataTransfer.files?.[0]); }}><Icon name="download" size={22} /><strong>{importFile ? importFile.name : 'Drop your spreadsheet here'}</strong><span>{importFile ? `${(importFile.size / 1024).toFixed(1)} KB · ready to import` : 'or choose an Excel workbook or CSV file'}</span><input aria-label="Spreadsheet file" type="file" accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv" disabled={busy} onChange={(event) => { chooseImportFile(event.target.files?.[0]); event.currentTarget.value = ''; }} /></label><div className="ims-import-actions"><button type="button" className="primary-button" disabled={!importFile || busy} onClick={submitImport}>{busy ? 'Importing…' : 'Import spreadsheet'}</button>{importFile && <button type="button" className="soft-button" disabled={busy} onClick={() => { setImportFile(null); setImportMessage(''); }}>Remove file</button>}<a href="data:text/csv;charset=utf-8,name%2Ccategory%2Cstrength%2Cdosage_form%2Cstock%2Cmin_threshold%2Cunit_price%2Cexpiry_date%2Cbatch_number%2Csupplier%0AParacetamol%2CAnalgesics%2C500mg%2CTablets%2C100%2C20%2C2.50%2C2027-12-31%2CBATCH-1%2CSupplier" download="medisync-inventory-template.csv">Download template CSV</a></div>{importMessage && <p role="status" className="ims-import-message">{importMessage}</p>}</section>}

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

          {deliveryError && <p role="alert" className="ims-error">{deliveryError}</p>}
          <div className="history-timeline" style={{ marginTop: 14 }}>
            {filteredPrescriptions.length ? (
              filteredPrescriptions.map((p) => {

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
                            <label className="ims-deliver-toggle"><input type="checkbox" checked={Number(item.quantity_dispensed) >= Number(item.quantity_prescribed)} disabled={Number(item.quantity_dispensed) >= Number(item.quantity_prescribed) || deliveringItemId === item.id || !item.is_available || !['Pending', 'Partially Dispensed'].includes(p.status)} onChange={(event) => { if (event.target.checked) deliverItem(p, item); }} />Deliver item and deduct stock</label>
                            {!item.is_available && <small className="ims-error">Insufficient stock or medicine unavailable.</small>}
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
