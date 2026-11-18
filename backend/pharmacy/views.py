"""
Pharmacy Portal API Views
=========================
Implements:
  - Dashboard stats (real-time from DB)
  - Medicine CRUD with stock-transaction ledger
  - MedicineBatch CRUD with FIFO/FEFO selection
  - Supplier CRUD
  - Prescription queue + atomic FIFO fulfillment
  - Inventory Alert list + resolve
  - Stock movement log
"""
import secrets
import csv
import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from django.http import HttpResponse
from decimal import Decimal
from datetime import timedelta

from django.core.management import call_command
from django.db import models, transaction
from django.db.models import F, Q, Sum
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from hospital.models import (
    UserProfile, Medicine, MedicineBatch, StockTransaction,
    Prescription, PrescriptionItem, Supplier, InventoryAlert, ReorderRule,
    MedicineOrder, MedicineOrderItem, MedicinePurchase, MedicinePurchaseItem,
    Patient, Pharmacy
)
from hospital.serializers import MedicineSerializer
from hospital.api.common import json_response, get_request_user, parse_body, record_audit


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _require_pharmacist(request):
    """Return (profile, None) on success or (None, error_response) on failure."""
    req_user = get_request_user(request)
    if not req_user:
        return None, json_response({'error': 'Authentication required.'}, status=401)
    if req_user.role != 'pharmacist':
        return None, json_response({'error': 'Permission denied: pharmacy staff only.'}, status=403)
    return req_user, None


def _active_pharmacy():
    pharmacy = Pharmacy.objects.filter(is_active=True).first()
    if pharmacy:
        return pharmacy
    pharmacy, _ = Pharmacy.objects.get_or_create(
        license_number='MEDISYNC-MAIN',
        defaults={'name': 'MediSync Main Pharmacy', 'is_active': True},
    )
    if not pharmacy.is_active:
        pharmacy.is_active = True
        pharmacy.save(update_fields=['is_active'])
    return pharmacy


def _get_fifo_batches(medicine_id, quantity_needed, today):
    """
    FEFO (First-Expired-First-Out) batch selection.
    Returns list of (MedicineBatch, qty_to_take) or raises ValueError.
    """
    batches = MedicineBatch.objects.select_for_update().filter(
        medicine_id=medicine_id,
        status='active',
        expiry_date__gte=today,
        quantity_on_hand__gt=0,
    ).order_by('expiry_date', 'created_at')  # FEFO

    result = []
    remaining = quantity_needed
    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.quantity_on_hand, remaining)
        result.append((batch, take))
        remaining -= take

    if remaining > 0:
        available = quantity_needed - remaining
        raise ValueError(
            f'Only {available} of {quantity_needed} units available from non-expired batches.'
        )
    return result


def _trigger_stock_alerts(medicine):
    """Create low-stock / out-of-stock alert if needed after a dispense."""
    stock = medicine.stock
    threshold = medicine.min_threshold
    if stock <= 0:
        alert_type, severity = 'OUT_OF_STOCK', 'CRITICAL'
        msg = f"{medicine.name} is OUT OF STOCK. Reorder immediately."
    elif stock <= threshold:
        alert_type, severity = 'LOW_STOCK', 'WARNING'
        msg = f"{medicine.name} low: {stock} units remaining (min threshold: {threshold})."
    else:
        return  # Healthy stock

    InventoryAlert.objects.get_or_create(
        alert_type=alert_type,
        medicine=medicine,
        is_resolved=False,
        defaults={'severity': severity, 'message': msg, 'threshold_value': stock},
    )


# ─────────────────────────────────────────────────────────────────────────────
# Dashboard
# ─────────────────────────────────────────────────────────────────────────────

def pharmacy_dashboard(request):
    today = timezone.localdate()
    all_medicines = Medicine.objects.all()

    total_medicines = all_medicines.count()
    available_stock = all_medicines.aggregate(total=Sum('stock'))['total'] or 0
    low_stock_count = all_medicines.filter(stock__gt=0, stock__lte=F('min_threshold')).count()
    out_of_stock_count = all_medicines.filter(stock__lte=0).count()
    expired_count = all_medicines.filter(expiry_date__lt=today).count()
    nearing_expiry_count = all_medicines.filter(
        expiry_date__gte=today,
        expiry_date__lte=today + timedelta(days=30)
    ).count()

    pending_prescriptions = Prescription.objects.filter(status='Pending').count()
    dispensed_today = Prescription.objects.filter(
        status='Dispensed',
        dispensed_at__date=today
    ).count()

    # Unresolved alerts summary
    active_alerts = InventoryAlert.objects.filter(is_resolved=False)
    critical_alerts = active_alerts.filter(severity='CRITICAL').count()
    warning_alerts = active_alerts.filter(severity='WARNING').count()

    recent_transactions = StockTransaction.objects.select_related('medicine', 'user').order_by('-created_at')[:8]
    sales_today = MedicineOrder.objects.filter(created_at__date=today, status__in=['Paid', 'Fulfilled'])
    revenue_today = sales_today.aggregate(total=Sum('total'))['total'] or Decimal('0.00')
    sales_count = sales_today.count()
    recent_sales = list(sales_today.select_related('cashier', 'patient').order_by('-created_at')[:8])
    sales_by_category = list(MedicineOrderItem.objects.filter(order__created_at__date=today, order__status__in=['Paid', 'Fulfilled'])
                             .values('medicine__category').annotate(units=Sum('quantity')).order_by('-units')[:6])
    week_sales = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        total = MedicineOrder.objects.filter(created_at__date=day, status__in=['Paid', 'Fulfilled']).aggregate(total=Sum('total'))['total'] or Decimal('0.00')
        week_sales.append({'date': day.isoformat(), 'revenue': float(total)})

    return json_response({
        'total_medicines': total_medicines,
        'available_stock': available_stock,
        'low_stock_count': low_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'expired_count': expired_count,
        'nearing_expiry_count': nearing_expiry_count,
        'pending_prescriptions': pending_prescriptions,
        'dispensed_today': dispensed_today,
        'active_alerts': active_alerts.count(),
        'critical_alerts': critical_alerts,
        'warning_alerts': warning_alerts,
        'recent_transactions': [t.to_dict() for t in recent_transactions],
        'revenue_today': float(revenue_today), 'sales_today': sales_count,
        'average_bill': float(revenue_today / sales_count) if sales_count else 0,
        'recent_sales': [{'id': sale.id, 'reference': sale.bill_number, 'total': float(sale.total),
                          'payment_method': sale.payment_method, 'cashier': sale.cashier.title if sale.cashier else '',
                          'created_at': sale.created_at.strftime('%I:%M %p'),
                          'items': [{'name': row.medicine.name, 'quantity': row.quantity} for row in sale.items.select_related('medicine')]} for sale in recent_sales],
        'sales_by_category': [{'category': row['medicine__category'], 'units': row['units']} for row in sales_by_category],
        'weekly_revenue': week_sales,
    })


def pharmacy_pos_inventory(request):
    """Only active, sellable inventory should be exposed to the POS catalog."""
    today = timezone.localdate()
    qs = Medicine.objects.filter(stock__gt=0, expiry_date__gte=today).order_by('name')
    return json_response([m.to_dict() for m in qs])


def pharmacy_customers(request):
    """Minimal customer picker fields for POS; do not expose clinical details."""
    return json_response([{'id': p.id, 'patient_id': p.patient_id, 'name': p.name} for p in Patient.objects.only('id','patient_id','name').order_by('name')[:500]])


def pharmacy_commerce(request):
    """Return persisted pharmacy orders, purchase receipts, customers, and cash totals."""
    req_user, err = _require_pharmacist(request)
    if err:
        return err
    orders = MedicineOrder.objects.select_related('patient', 'prescription').prefetch_related('items__medicine').order_by('-created_at')[:100]
    purchases = MedicinePurchase.objects.select_related('created_by').prefetch_related('items__medicine').order_by('-created_at')[:100]
    order_data = []
    for order in orders:
        amount = sum((item.unit_price * item.quantity for item in order.items.all()), Decimal('0'))
        order_data.append({'id': order.id, 'invoice': order.bill_number or f'INV-{order.id:05d}', 'customer': order.customer_name or (order.patient.name if order.patient_id else 'Walk-in customer'), 'payment_method':order.payment_method, 'amount': float(order.total or amount), 'status': order.status, 'created_at': order.created_at.isoformat(), 'items': [{'name': i.medicine.name, 'quantity': i.quantity, 'unit_price': float(i.unit_price)} for i in order.items.all()]})
    purchase_data = []
    for purchase in purchases:
        purchase_data.append({'id': purchase.id, 'reference': purchase.reference, 'supplier': purchase.supplier, 'status': purchase.status, 'created_at': purchase.created_at.isoformat(), 'total': float(sum((item.unit_cost * item.quantity for item in purchase.items.all()), Decimal('0'))), 'items': [{'name': i.medicine.name, 'quantity': i.quantity, 'unit_cost': float(i.unit_cost)} for i in purchase.items.all()]})
    today = timezone.localdate()
    today_orders = [o for o in order_data if timezone.localtime(next(x.created_at for x in orders if x.id == o['id'])).date() == today]
    return json_response({'orders': order_data, 'purchases': purchase_data, 'customer_count': Patient.objects.count(), 'today_sales': sum(o['amount'] for o in today_orders if o['status'] in ['Paid', 'Fulfilled']), 'today_bills': len(today_orders), 'cash_drawer': sum(o['amount'] for o in today_orders if o['status'] == 'Paid' and next(x.payment_method for x in orders if x.id == o['id']) == 'Cash'), 'monthly_sales': sum(o['amount'] for o in order_data if o['status'] in ['Paid', 'Fulfilled'])})


IMPORT_HEADERS = ['medicineName','genericName','batchNumber','expiryDate','category','purchasePrice','sellingPrice','quantity','minStockLevel','supplierName']


def import_template(request):
    response = HttpResponse(','.join(IMPORT_HEADERS) + '\n', content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="medisync-stock-template.csv"'
    return response


@csrf_exempt
def import_stock(request):
    pharmacist, err = _require_pharmacist(request)
    if err: return err
    uploaded = request.FILES.get('file')
    if not uploaded: return json_response({'error':'Choose an .xlsx, .xls, or .csv file.'}, status=400)
    name = uploaded.name.lower()
    try:
        if name.endswith('.csv'):
            rows = list(csv.reader(io.StringIO(uploaded.read().decode('utf-8-sig'))))
        elif name.endswith('.xlsx'):
            from openpyxl import load_workbook
            rows = list(load_workbook(uploaded, read_only=True, data_only=True).active.values)
        elif name.endswith('.xls'):
            import xlrd
            book = xlrd.open_workbook(file_contents=uploaded.read())
            rows = list(book.sheet_by_index(0).get_rows())
            rows = [[c.value for c in row] for row in rows]
        else: return json_response({'error':'Only .xlsx, .xls, and .csv files are supported.'}, status=400)
    except Exception as exc:
        return json_response({'error':f'Could not read file: {exc}'}, status=400)
    if not rows or [str(v).strip() for v in rows[0]] != IMPORT_HEADERS:
        return json_response({'error':'Header row must exactly match the supplied template.', 'expected_headers':IMPORT_HEADERS}, status=400)
    errors, parsed = [], []
    for row_num, raw in enumerate(rows[1:], 2):
        row = dict(zip(IMPORT_HEADERS, list(raw) + [''] * (10-len(raw))))
        try:
            required = ['medicineName','batchNumber','expiryDate','category','purchasePrice','sellingPrice','quantity','minStockLevel']
            missing = [key for key in required if str(row[key]).strip() == '']
            if missing: raise ValueError('Missing required: ' + ', '.join(missing))
            expiry = row['expiryDate']
            if isinstance(expiry, datetime): expiry = expiry.date()
            elif not hasattr(expiry, 'isoformat'): expiry = datetime.strptime(str(expiry).strip(), '%Y-%m-%d').date()
            purchase, selling = Decimal(str(row['purchasePrice'])), Decimal(str(row['sellingPrice']))
            qty, minimum = int(row['quantity']), int(row['minStockLevel'])
            if not purchase.is_finite() or not selling.is_finite() or purchase < 0 or selling < 0 or qty <= 0 or minimum < 0: raise ValueError('Prices must be finite and nonnegative; quantity positive; minimum nonnegative.')
            parsed.append((row_num,row,expiry,purchase,selling,qty,minimum))
        except Exception as exc: errors.append({'row':row_num,'error':str(exc)})
    if errors: return json_response({'imported':0,'errors':errors}, status=400)
    pharmacy = _active_pharmacy()
    reference = f'XLS-{timezone.now():%Y%m%d%H%M%S}-{secrets.token_hex(3).upper()}'
    with transaction.atomic():
        purchase_record = MedicinePurchase.objects.create(pharmacy=pharmacy,created_by=pharmacist,reference=reference,supplier='Excel stock import',status='Received',received_at=timezone.now())
        for _,r,expiry,cost,price,qty,minimum in parsed:
            med = Medicine.objects.filter(name__iexact=str(r['medicineName']).strip(), batch_number=str(r['batchNumber']).strip()).first()
            if med:
                med.stock += qty; med.unit_price=price; med.expiry_date=expiry; med.category=str(r['category']).strip(); med.min_threshold=minimum; med.supplier=str(r['supplierName']).strip(); med.detail=str(r['genericName']).strip(); med.save()
            else:
                med = Medicine.objects.create(name=str(r['medicineName']).strip(),category=str(r['category']).strip(),detail=str(r['genericName']).strip(),batch_number=str(r['batchNumber']).strip(),expiry_date=expiry,unit_price=price,stock=qty,min_threshold=minimum,supplier=str(r['supplierName']).strip())
            MedicinePurchaseItem.objects.create(purchase=purchase_record,medicine=med,quantity=qty,unit_cost=cost)
            StockTransaction.objects.create(medicine=med,transaction_type='RESTOCK',quantity_changed=qty,balance_after=med.stock,user=pharmacist,reference=reference,notes='Imported from standardized stock file')
    record_audit(request,'IMPORT_STOCK','MedicinePurchase',reference)
    return json_response({'reference':reference,'imported':len(parsed),'errors':[]}, status=201)


def pharmacy_checkout(request):
    staff, err = _require_pharmacist(request)
    if err: return err
    if request.method != 'POST': return HttpResponseNotAllowed(['POST'])
    data = parse_body(request)
    lines = data.get('items') or []
    if not isinstance(lines, list) or any(not isinstance(line, dict) for line in lines):
        return json_response({'error':'Cart items must be a list of medicine quantities.'},status=400)
    try:
        patient = Patient.objects.filter(id=data.get('customer_id')).first() if data.get('customer_id') else None
    except (TypeError, ValueError):
        return json_response({'error':'Select a valid customer account.'},status=400)
    method = data.get('payment_method')
    if method not in ['Cash','Card','Online','Credit/Due']: return json_response({'error':'Invalid payment method.'},status=400)
    if not lines: return json_response({'error':'Cart is empty.'},status=400)
    pharmacy=_active_pharmacy()
    try:
        discount=Decimal(str(data.get('discount',0))); tax_rate=Decimal(str(data.get('tax_rate',0)))
        if not discount.is_finite() or not tax_rate.is_finite() or discount < 0 or tax_rate < 0: raise ValueError()
    except Exception: return json_response({'error':'Discount and tax must be nonnegative numbers.'},status=400)
    with transaction.atomic():
        invoice=MedicineOrder.objects.create(patient=patient,customer_name=str(data.get('customer_name','')).strip()[:150],pharmacy=pharmacy,status='Pending',bill_number=f'MS-{timezone.now():%Y%m%d}-{secrets.token_hex(4).upper()}',payment_method=method,cashier=staff)
        subtotal=Decimal('0'); profit=Decimal('0'); today=timezone.now().date()
        try:
            for line in lines:
                med=Medicine.objects.select_for_update().filter(id=line.get('medicine_id')).first()
                qty=int(line.get('quantity',0))
                if not med or qty < 1 or med.stock < qty: raise ValueError(f'{getattr(med,"name","Medicine")} has insufficient available stock.')
                batches=list(MedicineBatch.objects.select_for_update().filter(medicine=med,status='active',expiry_date__gte=today,quantity_on_hand__gt=0).order_by('expiry_date'))
                remaining=qty; weighted_cost=Decimal('0')
                for batch in batches:
                    take=min(remaining,batch.quantity_on_hand)
                    if take:
                        batch.quantity_on_hand-=take
                        if not batch.quantity_on_hand: batch.status='depleted'
                        batch.save(update_fields=['quantity_on_hand','status'])
                        weighted_cost += batch.unit_cost*take; remaining-=take
                    if not remaining: break
                if remaining: weighted_cost += Decimal(str(med.unit_price))*remaining
                med.stock-=qty; med.save(update_fields=['stock','updated_at'])
                unit=Decimal(str(med.unit_price)); line_total=unit*qty
                subtotal+=line_total; profit+=line_total-weighted_cost
                MedicineOrderItem.objects.create(order=invoice,medicine=med,quantity=qty,unit_price=unit,purchase_price=(weighted_cost/qty).quantize(Decimal('.01')))
                StockTransaction.objects.create(medicine=med,transaction_type='DISPENSED',quantity_changed=-qty,balance_after=med.stock,user=staff,reference=invoice.bill_number,notes='POS sale')
                _trigger_stock_alerts(med)
            discount=min(discount,subtotal); taxable=subtotal-discount; tax=(taxable*tax_rate/100).quantize(Decimal('.01')); total=taxable+tax
            invoice.subtotal=subtotal; invoice.discount=discount; invoice.tax=tax; invoice.total=total; invoice.due_amount=total if method=='Credit/Due' else Decimal('0'); invoice.status='Pending' if method=='Credit/Due' else 'Paid'; invoice.save()
        except (ValueError,TypeError,ArithmeticError) as exc:
            transaction.set_rollback(True)
            return json_response({'error':str(exc)},status=400)
    record_audit(request,'POS_CHECKOUT','MedicineOrder',invoice.bill_number,patient)
    return json_response({'bill_number':invoice.bill_number,'created_at':invoice.created_at.isoformat(),'customer':invoice.customer_name or (patient.name if patient else 'Walk-in customer'),'payment_method':method,'status':invoice.status,'subtotal':float(subtotal),'discount':float(discount),'tax':float(tax),'total':float(total),'profit':float(profit),'items':[{'name':i.medicine.name,'quantity':i.quantity,'unit_price':float(i.unit_price),'line_total':float(i.unit_price*i.quantity)} for i in invoice.items.select_related('medicine')]},status=201)


# ─────────────────────────────────────────────────────────────────────────────
# Medicine CRUD
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
def pharmacy_sales(request):
    if request.method == 'GET':
        orders = MedicineOrder.objects.select_related('cashier', 'patient').prefetch_related('items__medicine').filter(status__in=['Paid', 'Fulfilled']).order_by('-created_at')[:100]
        return json_response([{'id': order.id, 'reference': order.bill_number, 'subtotal': float(order.subtotal),
                               'discount': float(order.discount), 'total': float(order.total),
                               'customer_name': order.customer_name or (order.patient.name if order.patient_id else ''),
                               'payment_method': order.payment_method, 'cashier': order.cashier.title if order.cashier else '',
                               'created_at': order.created_at.isoformat(),
                               'items': [{'medicine_id': row.medicine_id, 'name': row.medicine.name,
                                          'quantity': row.quantity, 'unit_price': float(row.unit_price)} for row in order.items.all()]}
                              for order in orders])
    if request.method != 'POST':
        return HttpResponseNotAllowed(['GET', 'POST'])
    user = get_request_user(request)
    data = parse_body(request)
    rows = data.get('items') or []
    if not rows:
        return json_response({'error': 'Add at least one item to the sale.'}, status=400)
    try:
        payment_method = str(data.get('payment_method') or 'Cash').strip()[:30]
        customer_name = str(data.get('customer_name') or '').strip()[:150]
        discount = Decimal(str(data.get('discount') or '0')).quantize(Decimal('0.01'))
        with transaction.atomic():
            medicines_by_id = {}
            quantities_by_id = {}
            for row in rows:
                quantity = int(row.get('quantity', 0))
                if quantity <= 0:
                    return json_response({'error': 'Sale quantities must be positive whole numbers.'}, status=400)
                medicine = Medicine.objects.select_for_update().filter(id=row.get('medicine_id')).first()
                if medicine is None:
                    return json_response({'error': 'A selected medicine no longer exists.'}, status=400)
                medicines_by_id.setdefault(medicine.id, medicine)
                quantities_by_id[medicine.id] = quantities_by_id.get(medicine.id, 0) + quantity
            resolved = [
                (medicine, quantities_by_id[medicine_id])
                for medicine_id, medicine in medicines_by_id.items()
            ]
            tracked_medicine_ids = set(MedicineBatch.objects.filter(
                medicine_id__in=quantities_by_id,
            ).values_list('medicine_id', flat=True).distinct())
            for medicine, quantity in resolved:
                if (medicine.is_expired and medicine.id not in tracked_medicine_ids) or medicine.stock < quantities_by_id[medicine.id]:
                    return json_response({'error': f'Insufficient or expired stock for {medicine.name}.'}, status=400)
            # Batch-managed inventory must be consumed through the same FEFO ledger as
            # prescription dispensing. Legacy medicines without batches keep using the
            # aggregate stock counter until they are converted to batch tracking.
            batch_plans = {}
            today = timezone.localdate()
            for medicine_id, quantity in quantities_by_id.items():
                if medicine_id not in tracked_medicine_ids:
                    continue
                batches = list(MedicineBatch.objects.select_for_update().filter(
                    medicine_id=medicine_id,
                    status='active',
                    expiry_date__gte=today,
                    quantity_on_hand__gt=0,
                ).order_by('expiry_date', 'created_at'))
                if sum(batch.quantity_on_hand for batch in batches) < quantity:
                    medicine = next(item for item, _ in resolved if item.id == medicine_id)
                    return json_response({'error': f'Insufficient unexpired batch stock for {medicine.name}.'}, status=400)
                remaining = quantity
                plan = []
                for batch in batches:
                    take = min(batch.quantity_on_hand, remaining)
                    if take:
                        plan.append((batch, take))
                        remaining -= take
                    if not remaining:
                        break
                batch_plans[medicine_id] = plan
            subtotal = sum((medicine.unit_price * quantity for medicine, quantity in resolved), Decimal('0.00')).quantize(Decimal('0.01'))
            if discount < 0 or discount > subtotal:
                return json_response({'error': 'Discount must be between zero and the sale subtotal.'}, status=400)
            pharmacy = _active_pharmacy()
            sale = MedicineOrder.objects.create(bill_number=f"POS-{timezone.now():%y%m%d}-{secrets.token_hex(3).upper()}",
                                                pharmacy=pharmacy, status='Paid', payment_method=payment_method,
                                                customer_name=customer_name, subtotal=subtotal, discount=discount,
                                                total=subtotal - discount, cashier=user)
            for medicine, quantity in resolved:
                for batch, take in batch_plans.pop(medicine.id, []):
                    batch.quantity_on_hand -= take
                    if batch.quantity_on_hand == 0:
                        batch.status = 'depleted'
                    batch.save(update_fields=['quantity_on_hand', 'status'])
                medicine.stock -= quantity
                medicine.save(update_fields=['stock', 'updated_at'])
                MedicineOrderItem.objects.create(order=sale, medicine=medicine, quantity=quantity, unit_price=medicine.unit_price)
                StockTransaction.objects.create(medicine=medicine, transaction_type='SALE', quantity_changed=-quantity,
                                                balance_after=medicine.stock, reference=sale.bill_number, user=user, notes='Point of sale')
        return json_response({'id': sale.id, 'reference': sale.bill_number, 'subtotal': float(sale.subtotal),
                              'discount': float(sale.discount), 'total': float(sale.total),
                              'customer_name': sale.customer_name, 'payment_method': payment_method,
                              'cashier': user.title, 'created_at': sale.created_at.isoformat(),
                              'items': [{'name': row.medicine.name, 'quantity': row.quantity,
                                         'unit_price': float(row.unit_price)} for row in sale.items.select_related('medicine')]}, status=201)
    except (TypeError, ValueError, AttributeError, ArithmeticError):
        return json_response({'error': 'Sale items must include a medicine and a whole-number quantity.'}, status=400)


def _spreadsheet_rows(upload):
    """Read a CSV or the first worksheet of an XLSX using only the standard library."""
    filename = str(getattr(upload, 'name', '')).lower()
    raw = upload.read()
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError('Spreadsheet must be smaller than 10 MB.')
    if filename.endswith('.csv'):
        text = raw.decode('utf-8-sig')
        return list(csv.DictReader(io.StringIO(text)))
    if not filename.endswith('.xlsx'):
        raise ValueError('Choose an .xlsx or .csv spreadsheet.')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 50 * 1024 * 1024:
                raise ValueError('Uncompressed spreadsheet is too large.')
            ns = {'main': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
                  'rel': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
                  'pkg': 'http://schemas.openxmlformats.org/package/2006/relationships'}
            shared = []
            if 'xl/sharedStrings.xml' in archive.namelist():
                root = ET.fromstring(archive.read('xl/sharedStrings.xml'))
                shared = [''.join(node.text or '' for node in item.findall('.//main:t', ns))
                          for item in root.findall('main:si', ns)]
            workbook = ET.fromstring(archive.read('xl/workbook.xml'))
            first_sheet = workbook.find('main:sheets/main:sheet', ns)
            if first_sheet is None:
                raise ValueError('Workbook does not contain a worksheet.')
            relation_id = first_sheet.attrib.get(f"{{{ns['rel']}}}id")
            rels = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
            relation = next((item for item in rels.findall('pkg:Relationship', ns)
                             if item.attrib.get('Id') == relation_id), None)
            if relation is None:
                raise ValueError('Workbook worksheet reference is invalid.')
            worksheet_path = posixpath.normpath(posixpath.join('xl', relation.attrib['Target'])).lstrip('/')
            sheet = ET.fromstring(archive.read(worksheet_path))
            matrix = []
            for row_node in sheet.findall('.//main:sheetData/main:row', ns):
                values = []
                for cell in row_node.findall('main:c', ns):
                    reference = cell.attrib.get('r', '')
                    letters = re.match(r'[A-Z]+', reference)
                    column = 0
                    if letters:
                        for char in letters.group(0):
                            column = column * 26 + ord(char) - 64
                        column -= 1
                    while len(values) <= column:
                        values.append('')
                    cell_type = cell.attrib.get('t')
                    value_node = cell.find('main:v', ns)
                    if cell_type == 'inlineStr':
                        value = ''.join(node.text or '' for node in cell.findall('.//main:t', ns))
                    elif value_node is None:
                        value = ''
                    elif cell_type == 's':
                        value = shared[int(value_node.text)]
                    else:
                        value = value_node.text or ''
                    values[column] = value
                matrix.append(values)
    except (KeyError, zipfile.BadZipFile, ET.ParseError, IndexError) as exc:
        raise ValueError('This spreadsheet could not be read. Save it as a valid .xlsx file and retry.') from exc
    if not matrix:
        return []
    headers = [str(value).strip() for value in matrix[0]]
    normalized = []
    for values in matrix[1:]:
        row = {headers[index]: values[index] if index < len(values) else ''
               for index in range(len(headers)) if headers[index]}
        normalized.append(row)
    return normalized


@csrf_exempt
def pharmacy_bulk_import(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    user = get_request_user(request)
    data = parse_body(request)
    uploaded_file = data.get('file') if isinstance(data, dict) else None
    try:
        rows = _spreadsheet_rows(uploaded_file) if uploaded_file else (data.get('rows') or [])
    except (UnicodeDecodeError, ValueError) as exc:
        return json_response({'error': str(exc)}, status=400)
    if rows and isinstance(rows[0], dict):
        normalized_rows = []
        for row in rows:
            normalized = {str(key).strip().lower().replace(' ', '_').replace('-', '_'): value
                          for key, value in row.items()}
            for alias in ('medicine_name', 'medicinename', 'medicine'):
                if 'name' not in normalized and alias in normalized:
                    normalized['name'] = normalized[alias]
            for alias, field in (('dosageform', 'dosage_form'), ('minthreshold', 'min_threshold'),
                                 ('unitprice', 'unit_price'), ('expirydate', 'expiry_date'),
                                 ('batchnumber', 'batch_number')):
                if field not in normalized and alias in normalized:
                    normalized[field] = normalized[alias]
            if 'stock' not in normalized and 'quantity' in normalized:
                normalized['stock'] = normalized['quantity']
            expiry = normalized.get('expiry_date')
            try:
                excel_day = float(expiry)
                if excel_day > 20000:
                    normalized['expiry_date'] = (datetime(1899, 12, 30) + timedelta(days=excel_day)).date().isoformat()
            except (TypeError, ValueError):
                pass
            for count_field in ('stock', 'min_threshold'):
                value = normalized.get(count_field)
                if value not in (None, ''):
                    try:
                        normalized[count_field] = int(float(value))
                    except (TypeError, ValueError):
                        pass
            normalized_rows.append(normalized)
        rows = normalized_rows
    if not rows or len(rows) > 1000:
        return json_response({'error': 'Import between 1 and 1000 spreadsheet rows.'}, status=400)
    created = updated = 0
    errors = []
    with transaction.atomic():
        for index, row in enumerate(rows, start=2):
            name = str(row.get('name') or '').strip()
            try:
                if not name:
                    raise ValueError('Medicine name is required')
                stock = int(row.get('stock', 0) or 0)
                if stock < 0:
                    raise ValueError('Stock cannot be negative')
                existing = Medicine.objects.filter(name__iexact=name).first()
                if existing:
                    old_stock = existing.stock
                    existing.stock += stock
                    for field in ('category', 'strength', 'dosage_form', 'supplier', 'batch_number', 'expiry_date', 'min_threshold', 'unit_price'):
                        if row.get(field) not in (None, ''):
                            setattr(existing, field, row[field])
                    existing.save()
                    updated += 1
                    delta = stock
                else:
                    payload = dict(row)
                    payload['name'] = name
                    payload['stock'] = stock
                    payload.setdefault('category', 'General')
                    payload.setdefault('expiry_date', (timezone.localdate() + timedelta(days=365)).isoformat())
                    serializer = MedicineSerializer(data=payload)
                    if not serializer.is_valid():
                        raise ValueError(str(serializer.errors))
                    existing = serializer.save()
                    updated_stock = stock
                    created += 1
                    delta = updated_stock
                if delta > 0:
                    StockTransaction.objects.create(medicine=existing, transaction_type='RESTOCK', quantity_changed=delta,
                                                    balance_after=existing.stock, reference='Spreadsheet import', user=user,
                                                    notes='Imported from spreadsheet')
            except (TypeError, ValueError) as exc:
                errors.append({'row': index, 'name': name, 'error': str(exc)})
    return json_response({'created': created, 'updated': updated, 'errors': errors}, status=200 if not errors else 207)


@csrf_exempt
def pharmacy_purchases(request):
    if request.method == 'GET':
        purchases = MedicinePurchase.objects.select_related('created_by').prefetch_related('items__medicine').order_by('-created_at')[:100]
        return json_response([{'id': purchase.id, 'reference': purchase.reference, 'supplier': purchase.supplier,
                               'total': float(sum((item.quantity * item.unit_cost for item in purchase.items.all()), Decimal('0.00'))),
                               'status': purchase.status, 'created_at': purchase.created_at.isoformat(),
                               'received_at': purchase.received_at.isoformat() if purchase.received_at else None,
                               'items': [{'medicine_id': item.medicine_id, 'name': item.medicine.name,
                                          'quantity': item.quantity, 'unit_cost': float(item.unit_cost)}
                                         for item in purchase.items.all()]} for purchase in purchases])
    if request.method != 'POST':
        return HttpResponseNotAllowed(['GET', 'POST'])
    user = get_request_user(request)
    data = parse_body(request)
    supplier = str(data.get('supplier') or '').strip()
    rows = data.get('items') or []
    if not supplier or not rows:
        return json_response({'error': 'Supplier and at least one purchase item are required.'}, status=400)
    try:
        with transaction.atomic():
            pharmacy, _ = Pharmacy.objects.get_or_create(license_number='MEDISYNC-MAIN', defaults={'name': 'MediSync Main Pharmacy'})
            purchase = MedicinePurchase.objects.create(
                pharmacy=pharmacy, created_by=user,
                reference=f"PO-{timezone.now():%y%m%d}-{secrets.token_hex(3).upper()}",
                supplier=supplier, status='Received', received_at=timezone.now(),
            )
            for row in rows:
                quantity = int(row.get('quantity', 0))
                cost = Decimal(str(row.get('unit_cost', 0)))
                medicine = Medicine.objects.select_for_update().filter(id=row.get('medicine_id')).first()
                if not medicine or quantity <= 0 or cost < 0:
                    raise ValueError('Each purchase line needs a medicine, positive quantity, and nonnegative unit cost.')
                medicine.stock += quantity
                medicine.supplier = supplier
                medicine.save(update_fields=['stock', 'supplier', 'updated_at'])
                MedicinePurchaseItem.objects.create(purchase=purchase, medicine=medicine, quantity=quantity, unit_cost=cost)
                StockTransaction.objects.create(medicine=medicine, transaction_type='RESTOCK', quantity_changed=quantity,
                                                balance_after=medicine.stock, reference=purchase.reference, user=user,
                                                notes=f'Received purchase from {supplier}')
        return json_response({'id': purchase.id, 'reference': purchase.reference, 'supplier': supplier,
                              'status': purchase.status,
                              'total': float(sum((item.quantity * item.unit_cost for item in purchase.items.all()), Decimal('0.00'))),
                              'items': [{'name': item.medicine.name, 'quantity': item.quantity,
                                         'unit_cost': float(item.unit_cost)} for item in purchase.items.select_related('medicine')]}, status=201)
    except (TypeError, ValueError, ArithmeticError) as exc:
        return json_response({'error': str(exc) or 'Invalid purchase details.'}, status=400)


@csrf_exempt
def medicines_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        category = request.GET.get('category')
        status = request.GET.get('status')

        qs = Medicine.objects.all()
        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(category__icontains=q) |
                Q(detail__icontains=q) |
                Q(supplier__icontains=q) |
                Q(batch_number__icontains=q)
            )
        if category and category != 'All':
            qs = qs.filter(category=category)

        today = timezone.localdate()
        if status == 'low':
            qs = qs.filter(stock__gt=0, stock__lte=F('min_threshold'), expiry_date__gte=today)
        elif status == 'expired':
            qs = qs.filter(expiry_date__lt=today)
        elif status == 'out':
            qs = qs.filter(stock__lte=0)
        elif status == 'nearing':
            qs = qs.filter(expiry_date__gte=today, expiry_date__lte=today + timedelta(days=30))

        return json_response([m.to_dict() for m in qs.order_by('name')])

    elif request.method == 'POST':
        req_user, err = _require_pharmacist(request)
        if err:
            return err

        serializer = MedicineSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data
        name = data.get('name', '').strip()
        if not name:
            return json_response({'error': 'Medicine name is required'}, status=400)

        expiry_date = data.get('expiry_date') or timezone.now().date() + timedelta(days=365)
        stock = int(data.get('stock', 0))
        unit_price = Decimal(str(data.get('unit_price', '0.00')).replace('$', ''))

        medicine = Medicine.objects.create(
            name=name,
            category=data.get('category', 'General'),
            detail=data.get('detail', ''),
            description=data.get('description', ''),
            dosage_form=data.get('dosage_form', 'Tablets'),
            strength=data.get('strength', ''),
            stock=stock,
            min_threshold=int(data.get('min_threshold', 40)),
            unit_price=unit_price,
            expiry_date=expiry_date,
            batch_number=data.get('batch_number', f"B-{secrets.token_hex(3).upper()}"),
            supplier=data.get('supplier', 'Standard Health Pharma'),
        )

        if stock > 0:
            StockTransaction.objects.create(
                medicine=medicine,
                transaction_type='RESTOCK',
                quantity_changed=stock,
                balance_after=stock,
                reference='Initial Stock',
                user=req_user,
                notes='Initial stock added on medicine creation'
            )

        return json_response(medicine.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def medicine_detail(request, med_id):
    medicine = Medicine.objects.filter(id=med_id).first()
    if not medicine:
        return json_response({'error': 'Medicine not found'}, status=404)

    if request.method == 'GET':
        data = medicine.to_dict()
        data['transactions'] = [t.to_dict() for t in medicine.transactions.order_by('-created_at')[:10]]
        data['batches'] = [b.to_dict() for b in medicine.batches.filter(status='active').order_by('expiry_date')]
        return json_response(data)

    elif request.method in ['PUT', 'PATCH']:
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        body = parse_body(request)
        try:
            if 'stock' in body and int(body['stock']) != medicine.stock:
                return json_response({'error': 'Use the stock adjustment endpoint to change quantities.'}, status=400)
        except (TypeError, ValueError):
            return json_response({'error': {'stock': ['Enter a whole number.']}}, status=400)
        serializer = MedicineSerializer(instance=medicine, data=body, partial=request.method == 'PATCH')
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        medicine = serializer.save()
        return json_response(medicine.to_dict())

    elif request.method == 'DELETE':
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        linked = PrescriptionItem.objects.filter(medicine=medicine).count()
        if linked > 0:
            return json_response({'error': f'Cannot delete: linked to {linked} prescription item(s).'}, status=400)
        medicine.delete()
        return json_response({'message': 'Medicine deleted successfully'})

    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH', 'DELETE'])


@csrf_exempt
def medicine_stock_update(request, med_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    req_user, err = _require_pharmacist(request)
    if err:
        return err

    data = parse_body(request)
    action = str(data.get('action', 'ADD')).upper()
    try:
        qty = int(data.get('quantity', 0))
    except (TypeError, ValueError):
        return json_response({'error': {'quantity': ['Enter a whole number.']}}, status=400)
    if qty <= 0:
        return json_response({'error': 'Quantity must be greater than zero'}, status=400)

    with transaction.atomic():
        medicine = Medicine.objects.select_for_update().filter(id=med_id).first()
        if not medicine:
            return json_response({'error': 'Medicine not found'}, status=404)
        if action == 'ADD':
            medicine.stock += qty
            change = qty
            ttype = 'RESTOCK'
        elif action == 'DEDUCT':
            if medicine.stock < qty:
                return json_response(
                    {'error': f'Insufficient stock: {medicine.stock} available, cannot deduct {qty}.'}, status=400
                )
            medicine.stock -= qty
            change = -qty
            ttype = 'ADJUSTMENT'
        else:
            return json_response({'error': 'Invalid action. Use ADD or DEDUCT.'}, status=400)

        medicine.save()
        tx = StockTransaction.objects.create(
            medicine=medicine, transaction_type=ttype, quantity_changed=change,
            balance_after=medicine.stock, reference=data.get('reference', 'Manual Stock Adjustment'),
            user=req_user, notes=data.get('notes', f'Manual {action.lower()} of {qty} units')
        )
        if action == 'ADD':
            # Resolve any out-of-stock alerts on restock
            InventoryAlert.objects.filter(
                medicine=medicine, alert_type='OUT_OF_STOCK', is_resolved=False
            ).update(is_resolved=True, resolved_at=timezone.now(), resolved_by=req_user)
        else:
            _trigger_stock_alerts(medicine)

    return json_response({
        'message': f'Successfully updated stock for {medicine.name}',
        'medicine': medicine.to_dict(),
        'transaction': tx.to_dict()
    })


# ─────────────────────────────────────────────────────────────────────────────
# Batch Management
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
def batches_list_create(request):
    """GET all batches (optionally filtered by ?medicine_id=), POST to receive a new batch."""
    if request.method == 'GET':
        medicine_id = request.GET.get('medicine_id')
        status = request.GET.get('status', 'active')
        qs = MedicineBatch.objects.select_related('medicine', 'supplier')
        if medicine_id:
            qs = qs.filter(medicine_id=medicine_id)
        if status and status != 'all':
            qs = qs.filter(status=status)
        return json_response([b.to_dict() for b in qs.order_by('expiry_date')])

    elif request.method == 'POST':
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        data = parse_body(request)
        medicine_id = data.get('medicine_id')
        medicine = Medicine.objects.filter(id=medicine_id).first()
        if not medicine:
            return json_response({'error': 'Medicine not found.'}, status=404)
        try:
            qty = int(data.get('quantity_received', 0))
            unit_cost = Decimal(str(data.get('unit_cost', medicine.unit_price)))
            selling_price = Decimal(str(data.get('selling_price', medicine.unit_price)))
        except (TypeError, ValueError, Exception):
            return json_response({'error': 'Invalid quantity or price value.'}, status=400)
        if qty <= 0:
            return json_response({'error': 'Quantity must be positive.'}, status=400)

        expiry_str = data.get('expiry_date')
        if not expiry_str:
            return json_response({'error': 'expiry_date is required.'}, status=400)
        try:
            from datetime import date
            expiry_date = date.fromisoformat(expiry_str)
        except ValueError:
            return json_response({'error': 'Invalid expiry_date format (use YYYY-MM-DD).'}, status=400)

        supplier_id = data.get('supplier_id')
        supplier = Supplier.objects.filter(id=supplier_id).first() if supplier_id else None

        with transaction.atomic():
            batch = MedicineBatch.objects.create(
                medicine=medicine,
                supplier=supplier,
                batch_number=data.get('batch_number', f"B-{secrets.token_hex(3).upper()}"),
                barcode=data.get('barcode', ''),
                expiry_date=expiry_date,
                quantity_received=qty,
                quantity_on_hand=qty,
                unit_cost=unit_cost,
                selling_price=selling_price,
                location=data.get('location', ''),
            )
            # Also update the flat Medicine.stock for backward compatibility
            medicine.stock = F('stock') + qty
            medicine.save(update_fields=['stock'])
            medicine.refresh_from_db()
            StockTransaction.objects.create(
                medicine=medicine, transaction_type='RESTOCK', quantity_changed=qty,
                balance_after=medicine.stock,
                reference=f"Batch {batch.batch_number} received",
                user=req_user, notes=data.get('notes', f'Batch {batch.batch_number} received')
            )
            # Resolve any out-of-stock alerts
            InventoryAlert.objects.filter(
                medicine=medicine, alert_type='OUT_OF_STOCK', is_resolved=False
            ).update(is_resolved=True, resolved_at=timezone.now(), resolved_by=req_user)

        return json_response({'batch': batch.to_dict(), 'medicine': medicine.to_dict()}, status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def batch_detail(request, batch_id):
    batch = MedicineBatch.objects.filter(id=batch_id).first()
    if not batch:
        return json_response({'error': 'Batch not found.'}, status=404)
    if request.method == 'GET':
        return json_response(batch.to_dict())
    elif request.method in ['PUT', 'PATCH']:
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        data = parse_body(request)
        if 'status' in data:
            batch.status = data['status']
        if 'location' in data:
            batch.location = data['location']
        if 'selling_price' in data:
            batch.selling_price = Decimal(str(data['selling_price']))
        batch.save()
        return json_response(batch.to_dict())
    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH'])


# ─────────────────────────────────────────────────────────────────────────────
# Supplier CRUD
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
def suppliers_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        qs = Supplier.objects.filter(is_active=True)
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(contact_person__icontains=q))
        return json_response([s.to_dict() for s in qs.order_by('name')])

    elif request.method == 'POST':
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        data = parse_body(request)
        name = data.get('name', '').strip()
        if not name:
            return json_response({'error': 'Supplier name is required.'}, status=400)
        supplier = Supplier.objects.create(
            name=name,
            contact_person=data.get('contact_person', ''),
            email=data.get('email', ''),
            phone=data.get('phone', ''),
            address=data.get('address', ''),
            lead_time_days=int(data.get('lead_time_days', 7)),
        )
        return json_response(supplier.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def supplier_detail(request, supplier_id):
    supplier = Supplier.objects.filter(id=supplier_id).first()
    if not supplier:
        return json_response({'error': 'Supplier not found.'}, status=404)
    if request.method == 'GET':
        d = supplier.to_dict()
        d['batches_count'] = supplier.batches.count()
        return json_response(d)
    elif request.method in ['PUT', 'PATCH']:
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        data = parse_body(request)
        for field in ['name', 'contact_person', 'email', 'phone', 'address']:
            if field in data:
                setattr(supplier, field, data[field])
        if 'lead_time_days' in data:
            supplier.lead_time_days = int(data['lead_time_days'])
        supplier.save()
        return json_response(supplier.to_dict())
    elif request.method == 'DELETE':
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        supplier.is_active = False
        supplier.save()
        return json_response({'message': f'{supplier.name} deactivated.'})
    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH', 'DELETE'])


# ─────────────────────────────────────────────────────────────────────────────
# Inventory Alerts
# ─────────────────────────────────────────────────────────────────────────────

def inventory_alerts_list(request):
    resolved = request.GET.get('resolved', 'false').lower() == 'true'
    severity = request.GET.get('severity')
    alert_type = request.GET.get('type')

    qs = InventoryAlert.objects.select_related('medicine', 'batch').filter(is_resolved=resolved)
    if severity:
        qs = qs.filter(severity=severity.upper())
    if alert_type:
        qs = qs.filter(alert_type=alert_type.upper())

    return json_response([a.to_dict() for a in qs.order_by('-created_at')[:100]])


@csrf_exempt
def inventory_alert_resolve(request, alert_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    req_user, err = _require_pharmacist(request)
    if err:
        return err
    alert = InventoryAlert.objects.filter(id=alert_id).first()
    if not alert:
        return json_response({'error': 'Alert not found.'}, status=404)
    if alert.is_resolved:
        return json_response({'error': 'Alert already resolved.'}, status=400)
    alert.is_resolved = True
    alert.resolved_by = req_user
    alert.resolved_at = timezone.now()
    alert.save()
    return json_response({'message': 'Alert resolved.', 'alert': alert.to_dict()})


@csrf_exempt
def run_inventory_scan(request):
    """POST to trigger the expiry + stock scan immediately."""
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    req_user, err = _require_pharmacist(request)
    if err:
        return err
    try:
        call_command('scan_inventory')
        active_alerts = InventoryAlert.objects.filter(is_resolved=False).count()
        return json_response({'message': 'Inventory scan completed.', 'active_alerts': active_alerts})
    except Exception as exc:
        return json_response({'error': f'Scan failed: {exc}'}, status=500)


# ─────────────────────────────────────────────────────────────────────────────
# Prescriptions + Atomic FIFO Fulfillment
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
def pharmacy_prescriptions_list(request):
    status = request.GET.get('status')
    q = request.GET.get('q', '').strip()

    qs = Prescription.objects.all().select_related('patient', 'doctor')
    if status and status != 'All':
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(
            Q(prescription_number__icontains=q) |
            Q(patient__name__icontains=q) |
            Q(doctor__title__icontains=q)
        )

    prescriptions = list(qs.order_by('-created_at'))
    for p in prescriptions:
        record_audit(request, 'READ_PRESCRIPTION_FOR_DISPENSING', 'Prescription', p.id, p.patient)
    return json_response([p.to_dict() for p in prescriptions])


@csrf_exempt
def pharmacy_fulfill_prescription(request, rx_id):
    """
    Atomically fulfill a prescription using FIFO (FEFO) batch selection.
    Falls back to flat Medicine.stock deduction if no batches exist for a drug.
    """
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user, err = _require_pharmacist(request)
    if err:
        return err
    pharmacist = req_user

    today = timezone.now().date()

    with transaction.atomic():
        prescription = Prescription.objects.select_for_update().filter(id=rx_id).first()
        if not prescription:
            return json_response({'error': 'Prescription not found.'}, status=404)
        if prescription.status != 'Pending':
            return json_response(
                {'error': f'Only Pending prescriptions can be dispensed. Current: {prescription.status}.'},
                status=400
            )

        items = prescription.items.select_related('medicine').all()
        if not items.exists():
            return json_response({'error': 'Prescription has no medicine items.'}, status=400)

        # Lock all medicines first to prevent race conditions
        locked_medicines = {
            m.id: m for m in
            Medicine.objects.select_for_update().filter(
                id__in=items.values_list('medicine_id', flat=True)
            )
        }

        # Pre-flight stock check — collect all failures before rejecting
        insufficient = []
        fifo_plans = {}  # medicine_id -> [(batch, qty)] or None for flat deduction
        planned_batch_remaining = {}
        planned_flat_remaining = {}

        needed_by_medicine = {}
        for item in items:
            needed_by_medicine[item.medicine_id] = needed_by_medicine.get(item.medicine_id, 0) + max(
                item.quantity_prescribed - item.quantity_dispensed, 0
            )

        for medicine_id, needed in needed_by_medicine.items():
            if needed <= 0:
                continue
            med = locked_medicines[medicine_id]

            if med.is_expired:
                insufficient.append(f"{med.name} (expired: {med.expiry_date})")
                continue

            # Try FIFO batch selection first
            has_batches = MedicineBatch.objects.filter(
                medicine=med, status='active', expiry_date__gte=today, quantity_on_hand__gt=0
            ).exists()

            if has_batches:
                try:
                    fifo_plans[medicine_id] = _get_fifo_batches(med.id, needed, today)
                except ValueError as exc:
                    insufficient.append(f"{med.name} ({exc})")
            else:
                # Fallback: flat Medicine.stock
                available = planned_flat_remaining.get(med.id, med.stock)
                if available < needed:
                    insufficient.append(f"{med.name} (required: {needed}, in stock: {available})")
                else:
                    planned_flat_remaining[med.id] = available - needed
                    fifo_plans[medicine_id] = None  # signal: use flat stock

        if insufficient:
            return json_response({
                'error': f"Cannot dispense. Insufficient stock: {', '.join(insufficient)}",
                'insufficient_medicines': insufficient
            }, status=400)

        # Execute dispense
        for medicine_id, needed in needed_by_medicine.items():
            if needed <= 0:
                continue

            med = locked_medicines[medicine_id]
            plan = fifo_plans.get(medicine_id)

            if plan is not None:
                # FIFO batch deduction
                for batch, qty_take in plan:
                    batch.quantity_on_hand -= qty_take
                    if batch.quantity_on_hand == 0:
                        batch.status = 'depleted'
                    batch.save(update_fields=['quantity_on_hand', 'status'])

                    # Also keep flat stock in sync and record the running balance.
                    Medicine.objects.filter(pk=med.pk).update(stock=F('stock') - qty_take)
                    med.stock -= qty_take

                    StockTransaction.objects.create(
                        medicine=med, transaction_type='DISPENSED',
                        quantity_changed=-qty_take,
                        balance_after=med.stock,
                        reference=f"Prescription {prescription.prescription_number}",
                        user=pharmacist,
                        notes=f"FIFO batch {batch.batch_number} → patient {prescription.patient.name}"
                    )
            else:
                # Flat stock deduction
                med.stock -= needed
                med.save(update_fields=['stock'])
                StockTransaction.objects.create(
                    medicine=med, transaction_type='DISPENSED',
                    quantity_changed=-needed, balance_after=med.stock,
                    reference=f"Prescription {prescription.prescription_number}",
                    user=pharmacist,
                    notes=f"Dispensed to patient {prescription.patient.name}"
                )

            remaining = needed
            for item in items.filter(medicine_id=medicine_id):
                item_needed = min(item.quantity_prescribed - item.quantity_dispensed, remaining)
                if item_needed > 0:
                    item.quantity_dispensed += item_needed
                    item.save(update_fields=['quantity_dispensed'])
                    remaining -= item_needed

            # Post-dispense stock alert
            med.refresh_from_db()
            _trigger_stock_alerts(med)

        prescription.status = 'Dispensed'
        prescription.dispensed_at = timezone.now()
        prescription.dispensed_by = pharmacist
        prescription.save()
        record_audit(request, 'DISPENSE_PRESCRIPTION', 'Prescription', prescription.id, prescription.patient)

    return json_response({
        'message': f"Prescription {prescription.prescription_number} fulfilled successfully.",
        'prescription': prescription.to_dict()
    })


@csrf_exempt
def pharmacy_deliver_prescription_item(request, rx_id, item_id):
    """Dispense one prescription line and keep its parent status in sync."""
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    pharmacist, err = _require_pharmacist(request)
    if err:
        return err
    today = timezone.localdate()
    with transaction.atomic():
        prescription = Prescription.objects.select_for_update().filter(pk=rx_id).first()
        item = PrescriptionItem.objects.select_for_update().select_related('medicine').filter(
            pk=item_id, prescription_id=rx_id,
        ).first()
        if not prescription or not item:
            return json_response({'error': 'Prescription item not found.'}, status=404)
        if prescription.status in ('Dispensed', 'Cancelled'):
            return json_response({'error': f"Cannot dispense a {prescription.status.lower()} prescription."}, status=400)
        remaining = item.quantity_prescribed - item.quantity_dispensed
        if remaining <= 0:
            return json_response({'error': 'This prescription item is already fully dispensed.'}, status=400)
        medicine = Medicine.objects.select_for_update().filter(pk=item.medicine_id).first()
        if medicine.is_expired:
            return json_response({'error': f'{medicine.name} is expired.'}, status=400)
        has_batches = MedicineBatch.objects.filter(
            medicine=medicine, status='active', expiry_date__gte=today, quantity_on_hand__gt=0,
        ).exists()
        try:
            plan = _get_fifo_batches(medicine.id, remaining, today) if has_batches else None
        except ValueError as exc:
            return json_response({'error': str(exc)}, status=400)
        if plan is None and medicine.stock < remaining:
            return json_response({'error': f'Insufficient stock for {medicine.name}.'}, status=400)
        if plan:
            for batch, quantity in plan:
                batch.quantity_on_hand -= quantity
                if batch.quantity_on_hand == 0:
                    batch.status = 'depleted'
                batch.save(update_fields=['quantity_on_hand', 'status'])
                medicine.stock -= quantity
                StockTransaction.objects.create(
                    medicine=medicine, transaction_type='DISPENSED', quantity_changed=-quantity,
                    balance_after=medicine.stock, reference=f'Prescription {prescription.prescription_number}',
                    user=pharmacist, notes=f'Batch {batch.batch_number} dispensed to {prescription.patient.name}',
                )
            medicine.save(update_fields=['stock', 'updated_at'])
        else:
            medicine.stock -= remaining
            medicine.save(update_fields=['stock', 'updated_at'])
            StockTransaction.objects.create(
                medicine=medicine, transaction_type='DISPENSED', quantity_changed=-remaining,
                balance_after=medicine.stock, reference=f'Prescription {prescription.prescription_number}',
                user=pharmacist, notes=f'Dispensed to {prescription.patient.name}',
            )
        item.quantity_dispensed += remaining
        item.save(update_fields=['quantity_dispensed'])
        remaining_items = prescription.items.filter(quantity_dispensed__lt=models.F('quantity_prescribed')).exists()
        prescription.status = 'Partially Dispensed' if remaining_items else 'Dispensed'
        if not remaining_items:
            prescription.dispensed_at = timezone.now()
            prescription.dispensed_by = pharmacist
        prescription.save(update_fields=['status', 'dispensed_at', 'dispensed_by', 'updated_at'])
        _trigger_stock_alerts(medicine)
        record_audit(request, 'DISPENSE_PRESCRIPTION_ITEM', 'PrescriptionItem', item.id, prescription.patient)
    return json_response({'message': 'Prescription item dispensed.', 'item': item.to_dict(), 'prescription': prescription.to_dict()})


# ─────────────────────────────────────────────────────────────────────────────
# Stock Transactions Log
# ─────────────────────────────────────────────────────────────────────────────

def stock_transactions_list(request):
    medicine_id = request.GET.get('medicine_id')
    tx_type = request.GET.get('type')
    limit = min(int(request.GET.get('limit', 50)), 200)

    qs = StockTransaction.objects.select_related('medicine', 'user').order_by('-created_at')
    if medicine_id:
        qs = qs.filter(medicine_id=medicine_id)
    if tx_type:
        qs = qs.filter(transaction_type=tx_type.upper())
    return json_response([t.to_dict() for t in qs[:limit]])


# ─────────────────────────────────────────────────────────────────────────────
# Reorder Rules
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
def reorder_rules_list_create(request):
    if request.method == 'GET':
        return json_response([r.to_dict() for r in ReorderRule.objects.select_related('medicine', 'preferred_supplier')])

    elif request.method == 'POST':
        req_user, err = _require_pharmacist(request)
        if err:
            return err
        data = parse_body(request)
        medicine = Medicine.objects.filter(id=data.get('medicine_id')).first()
        if not medicine:
            return json_response({'error': 'Medicine not found.'}, status=404)
        rule, _ = ReorderRule.objects.update_or_create(
            medicine=medicine,
            defaults={
                'minimum_stock': int(data.get('minimum_stock', medicine.min_threshold)),
                'reorder_quantity': int(data.get('reorder_quantity', 100)),
                'auto_generate_po': bool(data.get('auto_generate_po', False)),
                'is_active': True,
            }
        )
        return json_response(rule.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])
