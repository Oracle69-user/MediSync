import React, { useMemo, useState } from 'react';
import { Icon } from './common';

const money = (n) => `Rs. ${Number(n || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function PharmacyCheckout({ medicines = [], patients = [], inventoryLoading = false, inventoryError = '', onSubmit, onClose }) {
  const [term, setTerm] = useState('');
  const [category, setCategory] = useState('All');
  const [cart, setCart] = useState([]);
  const [customer, setCustomer] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [method, setMethod] = useState('Cash');
  const [discount, setDiscount] = useState('0');
  const [tax, setTax] = useState('0');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const categories = useMemo(() => ['All', ...new Set(medicines.map((m) => m.category).filter(Boolean))], [medicines]);
  const products = useMemo(() => medicines.filter((m) => m.stock > 0 && (category === 'All' || m.category === category) && `${m.name} ${m.category} ${m.detail || ''} ${m.batch_number || ''}`.toLowerCase().includes(term.toLowerCase())), [medicines, category, term]);
  const subtotal = cart.reduce((sum, item) => sum + Number(item.unit_price) * item.quantity, 0);
  const discountValue = Math.min(subtotal, Math.max(0, Number(discount) || 0));
  const taxValue = Math.max(0, (subtotal - discountValue) * (Number(tax) || 0) / 100);
  const total = subtotal - discountValue + taxValue;
  const itemCount = cart.reduce((sum, item) => sum + item.quantity, 0);

  const add = (medicine) => setCart((old) => {
    const found = old.find((item) => item.id === medicine.id);
    if (found) return old.map((item) => item.id === medicine.id ? { ...item, quantity: Math.min(medicine.stock, item.quantity + 1) } : item);
    return [...old, { ...medicine, quantity: 1 }];
  });
  const changeQuantity = (id, value) => setCart((old) => old.map((item) => item.id === id ? { ...item, quantity: Math.max(1, Math.min(item.stock, Number(value) || 1)) } : item));
  const submit = async () => {
    setBusy(true); setError('');
    try { await onSubmit({ customer_id: customer || null, customer_name: customerName.trim(), items: cart.map(({ id, quantity }) => ({ medicine_id: id, quantity })), payment_method: method, discount: discountValue, tax_rate: Number(tax) || 0 }); }
    catch (e) { setError(e.message || 'Could not complete this sale.'); }
    finally { setBusy(false); }
  };

  return <div className="modal-backdrop pos-backdrop" role="presentation">
    <section className="pharm-checkout" role="dialog" aria-modal="true" aria-labelledby="pos-title">
      <header className="pos-header"><div className="pos-heading-icon"><Icon name="pill" size={19}/></div><div><span className="section-kicker">MEROPHARMA · POINT OF SALE</span><h2 id="pos-title">New sale</h2></div><span className="pos-live"><i/> Inventory live</span><button type="button" className="icon-button pos-close" aria-label="Close checkout" onClick={onClose}>×</button></header>
      <div className="pos-body">
        <main className="pos-catalog"><div className="pos-catalog-head"><div><h3>Choose medicines</h3><p>{medicines.filter((m) => m.stock > 0).length} products available</p></div></div>
          <label className="pos-search"><Icon name="search" size={16}/><input autoFocus value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Search name, category or batch…"/><kbd>⌕</kbd></label>
          <div className="pos-categories">{categories.map((item) => <button type="button" className={category === item ? 'active' : ''} key={item} onClick={() => setCategory(item)}>{item}</button>)}</div>
          <div className="pos-products">{inventoryLoading ? <div className="pos-empty"><strong>Loading current inventory…</strong></div> : inventoryError ? <div className="pos-empty pos-inventory-error"><strong>Inventory could not load</strong><span>{inventoryError}</span></div> : products.map((medicine) => { const cartItem = cart.find((item) => item.id === medicine.id); return <article className="pos-product" key={medicine.id}><div className="pos-product-icon"><Icon name="pill" size={18}/></div><div className="pos-product-info"><strong>{medicine.name}</strong><span>{medicine.detail || medicine.category}</span><small>{medicine.stock} in stock · {medicine.batch_number || 'No batch'}</small></div><div className="pos-product-buy"><b>{money(medicine.unit_price)}</b><button aria-label={`Add ${medicine.name}`} onClick={() => add(medicine)}>{cartItem ? `Added · ${cartItem.quantity}` : '+ Add'}</button></div></article>; })}{!inventoryLoading && !inventoryError && !products.length && <div className="pos-empty"><Icon name="search" size={22}/><strong>No available medicines found</strong><span>{medicines.length ? 'Try another search or category.' : 'No unexpired inventory currently has stock.'}</span></div>}</div>
        </main>
        <aside className="pos-order"><div className="pos-order-title"><div><h3>Current order</h3><p>{itemCount} {itemCount === 1 ? 'item' : 'items'}</p></div><button type="button" disabled={!cart.length} onClick={() => setCart([])}>Clear</button></div>
          <div className="pos-customer-fields"><label className="pos-field">Customer name <span className="pos-optional">Optional · walk-in</span><input value={customerName} onChange={(e) => { setCustomerName(e.target.value); setCustomer(''); }} placeholder="Type a name or leave blank" list="pos-customer-suggestions"/><datalist id="pos-customer-suggestions">{patients.map((p) => <option key={p.id} value={p.name}/>)}</datalist></label><label className="pos-field">Registered account <span className="pos-optional">Optional</span><select value={customer} onChange={(e) => { setCustomer(e.target.value); const p=patients.find((x)=>String(x.id)===e.target.value); if(p)setCustomerName(p.name); }}><option value="">Walk-in / no account</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.id}</option>)}</select></label></div>
          <div className="pos-cart">{cart.map((item) => <article className="pos-cart-item" key={item.id}><div className="pos-cart-main"><strong>{item.name}</strong><span>{money(item.unit_price)} each</span><b>{money(Number(item.unit_price) * item.quantity)}</b></div><div className="pos-qty"><button aria-label={`Decrease ${item.name}`} disabled={item.quantity <= 1} onClick={() => changeQuantity(item.id, item.quantity - 1)}>−</button><input aria-label={`Quantity of ${item.name}`} type="number" min="1" max={item.stock} value={item.quantity} onChange={(e) => changeQuantity(item.id, e.target.value)}/><button aria-label={`Increase ${item.name}`} disabled={item.quantity >= item.stock} onClick={() => changeQuantity(item.id, item.quantity + 1)}>+</button><button className="pos-remove" aria-label={`Remove ${item.name}`} onClick={() => setCart((old) => old.filter((x) => x.id !== item.id))}>×</button></div></article>)}{!cart.length && <div className="pos-cart-empty"><span>＋</span><strong>Your order is empty</strong><small>Add medicines from the inventory list.</small></div>}</div>
          <div className="pos-adjustments"><label>Discount <div><span>Rs.</span><input aria-label="Sale discount" type="number" min="0" max={subtotal} value={discount} onChange={(e) => setDiscount(e.target.value)}/></div></label><label>Tax <div><input aria-label="Tax percentage" type="number" min="0" value={tax} onChange={(e) => setTax(e.target.value)}/><span>%</span></div></label></div>
          <div className="pos-payment"><span>Payment method</span><div>{['Cash','Card','Online','Credit/Due'].map((value) => <button type="button" className={method === value ? 'selected' : ''} key={value} onClick={() => setMethod(value)}>{value}</button>)}</div></div>
          <div className="pos-totals"><div><span>Subtotal · {itemCount} items</span><b>{money(subtotal)}</b></div><div><span>Discount</span><b>− {money(discountValue)}</b></div><div><span>Tax ({Number(tax) || 0}%)</span><b>{money(taxValue)}</b></div><div className="pos-grand"><strong>Total due</strong><strong>{money(total)}</strong></div></div>
          {error && <div className="pos-error" role="alert">{error}</div>}
          <button type="button" aria-label="Complete sale and create bill" className="pos-submit" disabled={busy || !cart.length} onClick={submit}>{busy ? 'Processing sale…' : <>Complete sale <span>{money(total)}</span></>}</button>
          <small className="pos-secure">Stock is rechecked before the sale is saved.</small>
        </aside>
      </div>
    </section>
  </div>;
}
