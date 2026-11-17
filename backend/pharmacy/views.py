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
    Prescription, PrescriptionItem, Supplier, InventoryAlert, ReorderRule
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


def _get_fifo_batches(medicine_id, quantity_needed, today):
    """
    FEFO (First-Expired-First-Out) batch selection.
    Returns list of (MedicineBatch, qty_to_take) or raises ValueError.
    """
    batches = MedicineBatch.objects.select_for_update().filter(
        medicine_id=medicine_id,
        status='active',
        expiry_date__gt=today,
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
    today = timezone.now().date()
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
    })


# ─────────────────────────────────────────────────────────────────────────────
# Medicine CRUD
# ─────────────────────────────────────────────────────────────────────────────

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

        today = timezone.now().date()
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

        for item in items:
            med = locked_medicines[item.medicine_id]
            needed = item.quantity_prescribed - item.quantity_dispensed
            if needed <= 0:
                continue

            if med.is_expired:
                insufficient.append(f"{med.name} (expired: {med.expiry_date})")
                continue

            # Try FIFO batch selection first
            has_batches = MedicineBatch.objects.filter(
                medicine=med, status='active', expiry_date__gt=today, quantity_on_hand__gt=0
            ).exists()

            if has_batches:
                try:
                    fifo_plans[item.medicine_id] = _get_fifo_batches(med.id, needed, today)
                except ValueError as exc:
                    insufficient.append(f"{med.name} ({exc})")
            else:
                # Fallback: flat Medicine.stock
                if med.stock < needed:
                    insufficient.append(f"{med.name} (required: {needed}, in stock: {med.stock})")
                else:
                    fifo_plans[item.medicine_id] = None  # signal: use flat stock

        if insufficient:
            return json_response({
                'error': f"Cannot dispense. Insufficient stock: {', '.join(insufficient)}",
                'insufficient_medicines': insufficient
            }, status=400)

        # Execute dispense
        for item in items:
            med = locked_medicines[item.medicine_id]
            needed = item.quantity_prescribed - item.quantity_dispensed
            if needed <= 0:
                continue

            plan = fifo_plans.get(item.medicine_id)

            if plan is not None:
                # FIFO batch deduction
                for batch, qty_take in plan:
                    batch.quantity_on_hand -= qty_take
                    if batch.quantity_on_hand == 0:
                        batch.status = 'depleted'
                    batch.save(update_fields=['quantity_on_hand', 'status'])

                    # Also keep flat stock in sync
                    Medicine.objects.filter(pk=med.pk).update(stock=F('stock') - qty_take)

                    StockTransaction.objects.create(
                        medicine=med, transaction_type='DISPENSED',
                        quantity_changed=-qty_take,
                        balance_after=med.stock - qty_take,  # approximate; refreshed below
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

            item.quantity_dispensed += needed
            item.save(update_fields=['quantity_dispensed'])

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
