import secrets
from decimal import Decimal
from datetime import datetime, timedelta
from django.db import models, transaction
from django.db.models import Q, Sum
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from hospital.models import UserProfile, Patient, Medicine, StockTransaction, Prescription, PrescriptionItem
from hospital.serializers import MedicineSerializer
from hospital.api.common import json_response, get_request_user, parse_body, record_audit


def pharmacy_dashboard(request):
    today = timezone.now().date()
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
    })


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

        today = timezone.now().date()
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
