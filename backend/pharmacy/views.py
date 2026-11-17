import secrets
import csv
import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal
from datetime import datetime, timedelta
from django.db import models, transaction
from django.db.models import Q, Sum
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from hospital.models import (UserProfile, Patient, Medicine, StockTransaction, Prescription, PrescriptionItem,
                             Pharmacy, PharmacySale, PharmacySaleItem, MedicinePurchase, MedicinePurchaseItem)
from hospital.serializers import MedicineSerializer
from hospital.api.common import json_response, get_request_user, parse_body, record_audit


def pharmacy_dashboard(request):
    today = timezone.localdate()
    all_medicines = Medicine.objects.all()

    total_medicines = all_medicines.count()
    available_stock = all_medicines.aggregate(total=Sum('stock'))['total'] or 0
    low_stock_count = all_medicines.filter(stock__gt=0, stock__lte=models.F('min_threshold')).count()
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

    recent_transactions = StockTransaction.objects.select_related('medicine', 'user').order_by('-created_at')[:8]
    sales_today = PharmacySale.objects.filter(created_at__date=today)
    revenue_today = sales_today.aggregate(total=Sum('total'))['total'] or Decimal('0.00')
    sales_count = sales_today.count()
    recent_sales = list(sales_today.select_related('created_by').order_by('-created_at')[:8])
    sales_by_category = list(PharmacySaleItem.objects.filter(sale__created_at__date=today)
                             .values('medicine__category').annotate(units=Sum('quantity')).order_by('-units')[:6])
    week_sales = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        total = PharmacySale.objects.filter(created_at__date=day).aggregate(total=Sum('total'))['total'] or Decimal('0.00')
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
        'recent_transactions': [t.to_dict() for t in recent_transactions],
        'revenue_today': float(revenue_today), 'sales_today': sales_count,
        'average_bill': float(revenue_today / sales_count) if sales_count else 0,
        'recent_sales': [{'id': sale.id, 'reference': sale.reference, 'total': float(sale.total),
                          'payment_method': sale.payment_method, 'cashier': sale.created_by.title,
                          'created_at': sale.created_at.strftime('%I:%M %p'),
                          'items': [{'name': row.medicine.name, 'quantity': row.quantity} for row in sale.items.select_related('medicine')]} for sale in recent_sales],
        'sales_by_category': [{'category': row['medicine__category'], 'units': row['units']} for row in sales_by_category],
        'weekly_revenue': week_sales,
    })


@csrf_exempt
def pharmacy_sales(request):
    if request.method == 'GET':
        sales = PharmacySale.objects.select_related('created_by').prefetch_related('items__medicine').order_by('-created_at')[:100]
        return json_response([{'id': sale.id, 'reference': sale.reference, 'subtotal': float(sale.subtotal),
                               'discount': float(sale.discount), 'total': float(sale.total),
                               'customer_name': sale.customer_name,
                               'payment_method': sale.payment_method, 'cashier': sale.created_by.title,
                               'created_at': sale.created_at.isoformat(),
                               'items': [{'medicine_id': row.medicine_id, 'name': row.medicine.name,
                                          'quantity': row.quantity, 'unit_price': float(row.unit_price)} for row in sale.items.all()]}
                              for sale in sales])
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
            resolved = []
            quantities_by_id = {}
            for row in rows:
                quantity = int(row.get('quantity', 0))
                if quantity <= 0:
                    return json_response({'error': 'Sale quantities must be positive whole numbers.'}, status=400)
                medicine = Medicine.objects.select_for_update().filter(id=row.get('medicine_id')).first()
                if medicine is None:
                    return json_response({'error': 'A selected medicine no longer exists.'}, status=400)
                resolved.append((medicine, quantity))
                quantities_by_id[medicine.id] = quantities_by_id.get(medicine.id, 0) + quantity
            for medicine, quantity in resolved:
                if medicine.is_expired or medicine.stock < quantities_by_id[medicine.id]:
                    return json_response({'error': f'Insufficient or expired stock for {medicine.name}.'}, status=400)
            subtotal = sum((medicine.unit_price * quantity for medicine, quantity in resolved), Decimal('0.00')).quantize(Decimal('0.01'))
            if discount < 0 or discount > subtotal:
                return json_response({'error': 'Discount must be between zero and the sale subtotal.'}, status=400)
            sale = PharmacySale.objects.create(reference=f"POS-{timezone.now():%y%m%d}-{secrets.token_hex(3).upper()}",
                                               payment_method=payment_method, customer_name=customer_name,
                                               subtotal=subtotal, discount=discount, total=subtotal - discount,
                                               created_by=user)
            for medicine, quantity in resolved:
                medicine.stock -= quantity
                medicine.save(update_fields=['stock', 'updated_at'])
                PharmacySaleItem.objects.create(sale=sale, medicine=medicine, quantity=quantity, unit_price=medicine.unit_price)
                StockTransaction.objects.create(medicine=medicine, transaction_type='SALE', quantity_changed=-quantity,
                                                balance_after=medicine.stock, reference=sale.reference, user=user, notes='Point of sale')
        return json_response({'id': sale.id, 'reference': sale.reference, 'subtotal': float(sale.subtotal),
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
        status = request.GET.get('status') # 'low', 'expired', 'out', 'in'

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
            qs = qs.filter(stock__gt=0, stock__lte=models.F('min_threshold'), expiry_date__gte=today)
        elif status == 'expired':
            qs = qs.filter(expiry_date__lt=today)
        elif status == 'out':
            qs = qs.filter(stock__lte=0)
        elif status == 'nearing':
            qs = qs.filter(expiry_date__gte=today, expiry_date__lte=today + timedelta(days=30))

        qs = qs.order_by('name')
        return json_response([m.to_dict() for m in qs])

    elif request.method == 'POST':
        req_user = get_request_user(request)
        if req_user and req_user.role not in ['pharmacist']:
            return json_response({'error': 'Permission denied: Only pharmacy staff can manage medicines'}, status=403)

        serializer = MedicineSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data
        name = data.get('name', '').strip()
        if not name:
            return json_response({'error': 'Medicine name is required'}, status=400)

        expiry_date = data.get('expiry_date') or timezone.localdate() + timedelta(days=365)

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
                user=req_user if req_user else None,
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
        return json_response(data)

    elif request.method in ['PUT', 'PATCH']:
        req_user = get_request_user(request)
        if req_user and req_user.role not in ['pharmacist']:
            return json_response({'error': 'Permission denied: Only pharmacy staff can edit medicines'}, status=403)

        data = parse_body(request)
        try:
            if 'stock' in data and int(data['stock']) != medicine.stock:
                return json_response({'error': 'Use the stock adjustment endpoint to change inventory quantities.'}, status=400)
        except (TypeError, ValueError):
            return json_response({'error': {'stock': ['Enter a whole number.']}}, status=400)
        serializer = MedicineSerializer(instance=medicine, data=data, partial=request.method == 'PATCH')
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        medicine = serializer.save()
        return json_response(medicine.to_dict())

    elif request.method == 'DELETE':
        req_user = get_request_user(request)
        if req_user and req_user.role not in ['pharmacist']:
            return json_response({'error': 'Permission denied: Only pharmacy staff can delete medicines'}, status=403)

        # Check if active prescription items exist
        linked_items = PrescriptionItem.objects.filter(medicine=medicine).count()
        if linked_items > 0:
            return json_response({'error': f'Cannot delete {medicine.name}: it is linked to {linked_items} prescription item(s).'}, status=400)

        medicine.delete()
        return json_response({'message': f'Medicine deleted successfully'})

    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH', 'DELETE'])


@csrf_exempt
def medicine_stock_update(request, med_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if req_user and req_user.role not in ['pharmacist']:
        return json_response({'error': 'Permission denied: Only pharmacy staff can adjust stock'}, status=403)

    data = parse_body(request)
    action = str(data.get('action', 'ADD')).upper() # ADD or DEDUCT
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
                return json_response({'error': f'Insufficient stock. Current stock is {medicine.stock}, cannot deduct {qty}.'}, status=400)
            medicine.stock -= qty
            change = -qty
            ttype = 'ADJUSTMENT'
        else:
            return json_response({'error': 'Invalid action. Must be ADD or DEDUCT'}, status=400)

        medicine.save()

        tx = StockTransaction.objects.create(
            medicine=medicine,
            transaction_type=ttype,
            quantity_changed=change,
            balance_after=medicine.stock,
            reference=data.get('reference', 'Manual Stock Adjustment'),
            user=req_user if req_user else None,
            notes=data.get('notes', f'Manual {action.lower()} of {qty} units')
        )

    return json_response({
        'message': f'Successfully updated stock for {medicine.name}',
        'medicine': medicine.to_dict(),
        'transaction': tx.to_dict()
    })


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
    for prescription in prescriptions:
        record_audit(request, 'READ_PRESCRIPTION_FOR_DISPENSING', 'Prescription', prescription.id, prescription.patient)
    return json_response([p.to_dict() for p in prescriptions])


@csrf_exempt
def pharmacy_fulfill_prescription(request, rx_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if req_user and req_user.role not in ['pharmacist']:
        return json_response({'error': 'Permission denied: Only pharmacy staff can dispense prescriptions'}, status=403)

    pharmacist = req_user if (req_user and req_user.role == 'pharmacist') else UserProfile.objects.filter(role='pharmacist').first()

    with transaction.atomic():
        prescription = Prescription.objects.select_for_update().filter(id=rx_id).first()
        if not prescription:
            return json_response({'error': 'Prescription not found'}, status=404)

        if prescription.status != 'Pending':
            return json_response({'error': f'Only pending prescriptions can be dispensed. Current status: {prescription.status}.'}, status=400)

        items = prescription.items.select_related('medicine').all()
        if not items.exists():
            return json_response({'error': 'Prescription contains no medicine items'}, status=400)
        locked_medicines = {
            medicine.id: medicine
            for medicine in Medicine.objects.select_for_update().filter(id__in=items.values_list('medicine_id', flat=True))
        }

        # Pre-check all items for stock availability
        insufficient = []
        for item in items:
            med = locked_medicines[item.medicine_id]
            item.medicine = med
            needed = item.quantity_prescribed - item.quantity_dispensed
            if med.is_expired:
                insufficient.append(f"{med.name} (Expired: {med.expiry_date})")
                continue
            if med.stock < needed:
                insufficient.append(f"{med.name} (Required: {needed}, In Stock: {med.stock})")

        if insufficient:
            return json_response({
                'error': f"Cannot dispense: Insufficient stock for {', '.join(insufficient)}",
                'insufficient_medicines': insufficient
            }, status=400)

        # Deduct stock and log stock transaction
        for item in items:
            med = locked_medicines[item.medicine_id]
            qty_to_dispense = item.quantity_prescribed - item.quantity_dispensed
            med.stock -= qty_to_dispense
            med.save()

            item.quantity_dispensed += qty_to_dispense
            item.save()

            StockTransaction.objects.create(
                medicine=med,
                transaction_type='DISPENSED',
                quantity_changed=-qty_to_dispense,
                balance_after=med.stock,
                reference=f"Prescription {prescription.prescription_number}",
                user=pharmacist if pharmacist else None,
                notes=f"Dispensed for patient {prescription.patient.name}"
            )

        prescription.status = 'Dispensed'
        prescription.dispensed_at = timezone.now()
        prescription.dispensed_by = pharmacist
        prescription.save()
        record_audit(request, 'DISPENSE_PRESCRIPTION', 'Prescription', prescription.id, prescription.patient)

    return json_response({
        'message': f"Prescription {prescription.prescription_number} fulfilled and dispensed successfully.",
        'prescription': prescription.to_dict()
    })


@csrf_exempt
def pharmacy_dispense_prescription_item(request, rx_id, item_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    pharmacist = get_request_user(request)
    with transaction.atomic():
        prescription = Prescription.objects.select_for_update().filter(id=rx_id).first()
        item = PrescriptionItem.objects.select_for_update().select_related('medicine').filter(
            id=item_id, prescription_id=rx_id
        ).first()
        if not prescription or not item:
            return json_response({'error': 'Prescription item not found.'}, status=404)
        if prescription.status not in ['Pending', 'Partially Dispensed']:
            return json_response({'error': 'Only active, undelivered prescriptions can be checked off.'}, status=400)
        needed = item.quantity_prescribed - item.quantity_dispensed
        if needed <= 0:
            return json_response({'error': 'This prescription item has already been delivered.'}, status=400)
        medicine = Medicine.objects.select_for_update().get(id=item.medicine_id)
        if medicine.is_expired:
            return json_response({'error': f'{medicine.name} is expired and cannot be delivered.'}, status=400)
        if medicine.stock < needed:
            return json_response({'error': f'Insufficient stock for {medicine.name}. Required {needed}, available {medicine.stock}.'}, status=400)
        medicine.stock -= needed
        medicine.save(update_fields=['stock', 'updated_at'])
        item.quantity_dispensed += needed
        item.save(update_fields=['quantity_dispensed'])
        StockTransaction.objects.create(
            medicine=medicine, transaction_type='DISPENSED', quantity_changed=-needed,
            balance_after=medicine.stock, reference=f'Prescription {prescription.prescription_number}',
            user=pharmacist, notes=f'Delivered to patient {prescription.patient.name}',
        )
        all_delivered = not prescription.items.filter(quantity_dispensed__lt=models.F('quantity_prescribed')).exists()
        prescription.status = 'Dispensed' if all_delivered else 'Partially Dispensed'
        if all_delivered:
            prescription.dispensed_at = timezone.now()
            prescription.dispensed_by = pharmacist
            prescription.save(update_fields=['status', 'dispensed_at', 'dispensed_by', 'updated_at'])
        else:
            prescription.save(update_fields=['status', 'updated_at'])
        record_audit(request, 'DELIVER_PRESCRIPTION_ITEM', 'PrescriptionItem', item.id, prescription.patient)
    item.refresh_from_db()
    return json_response({'message': f'{medicine.name} delivered.', 'prescription': prescription.to_dict(), 'item': item.to_dict()})
