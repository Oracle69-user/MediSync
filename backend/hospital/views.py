import json
from decimal import Decimal
from django.db import transaction
from django.db.models import Sum, Q, Count
from django.http import JsonResponse, HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from datetime import timedelta, datetime

from .models import (
    UserProfile, AuthToken, Patient, DoctorAssignment,
    Appointment, Consultation, Medicine, StockTransaction,
    Prescription, PrescriptionItem
)
from django.contrib.auth.models import User

def json_response(data, status=200):
    return JsonResponse(data, safe=False, status=status, json_dumps_params={'indent': 2})

def get_request_user(request):
    if hasattr(request, 'hospital_user') and request.hospital_user:
        return request.hospital_user
    # Fallback to first doctor or create default
    default_doc = UserProfile.objects.filter(role='doctor').first()
    if default_doc:
        return default_doc
    return UserProfile.objects.first()

def parse_body(request):
    if request.body:
        try:
            return json.loads(request.body.decode('utf-8'))
        except Exception:
            return {}
    return {}

# ==========================================
# AUTHENTICATION & USERS
# ==========================================

@csrf_exempt
def auth_login(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    
    data = parse_body(request)
    role = data.get('role')
    username = data.get('username')
    password = data.get('password')

    user = None
    if username and password:
        from django.contrib.auth import authenticate
        user = authenticate(username=username, password=password)
        if not user:
            u = User.objects.filter(username=username).first()
            if u and u.check_password(password):
                user = u
            else:
                return json_response({'error': 'Invalid username or password.'}, status=401)
    elif username:
        user = User.objects.filter(username=username).first()
    elif role:
        profile = UserProfile.objects.filter(role=role).first()
        if profile:
            user = profile.user
    
    if not user:
        profile = UserProfile.objects.first()
        if profile:
            user = profile.user

    if not user or not hasattr(user, 'profile'):
        return json_response({'error': 'User profile not found.'}, status=404)

    token = AuthToken.generate(user)
    return json_response({
        'token': token.key,
        'user': user.profile.to_dict()
    })

def auth_me(request):
    user = get_request_user(request)
    if not user:
        return json_response({'error': 'Not authenticated'}, status=401)
    return json_response(user.to_dict())

def list_users(request):
    role = request.GET.get('role')
    qs = UserProfile.objects.all()
    if role:
        qs = qs.filter(role=role)
    return json_response([u.to_dict() for u in qs])

def list_doctors(request):
    doctors = UserProfile.objects.filter(role='doctor')
    result = []
    for doc in doctors:
        d = doc.to_dict()
        d['assigned_patients_count'] = doc.assigned_patients.count()
        today_appts = doc.appointments.filter(date=timezone.now().date()).count()
        d['today_appointments_count'] = today_appts
        result.append(d)
    return json_response(result)


# ==========================================
# RECEPTION PORTAL
# ==========================================

def reception_overview(request):
    today = timezone.now().date()
    total_patients = Patient.objects.count()
    today_appointments = Appointment.objects.filter(date=today)
    checked_in = today_appointments.filter(status='In progress').count()
    waiting = today_appointments.filter(status='Waiting').count()
    completed = today_appointments.filter(status='Completed').count()
    scheduled = today_appointments.count()

    return json_response({
        'total_patients': total_patients,
        'checked_in': checked_in,
        'waiting': waiting,
        'completed': completed,
        'scheduled_today': scheduled,
        'avg_wait_time': '12 min',
    })

@csrf_exempt
def patients_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        doctor_id = request.GET.get('doctor_id')
        condition = request.GET.get('condition')

        qs = Patient.objects.all().select_related('assigned_doctor')
        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(patient_id__icontains=q) |
                Q(condition__icontains=q) |
                Q(phone__icontains=q)
            )
        if doctor_id:
            qs = qs.filter(assigned_doctor_id=doctor_id)
        if condition:
            qs = qs.filter(condition__icontains=condition)

        qs = qs.order_by('-created_at')
        return json_response([p.to_dict() for p in qs])

    elif request.method == 'POST':
        # Receptionist or admin role check
        req_user = get_request_user(request)
        if req_user and req_user.role not in ['receptionist', 'doctor']:
            return json_response({'error': 'Permission denied: Only receptionists can register patients'}, status=403)

        data = parse_body(request)
        name = data.get('name', '').strip()
        if not name:
            return json_response({'error': 'Patient name is required'}, status=400)

        # Generate unique patient ID: PT-XXXX
        last_patient = Patient.objects.order_by('-id').first()
        next_num = 2082 if not last_patient else (2080 + last_patient.id + 1)
        patient_id = data.get('patient_id') or f"PT-{next_num}"

        doctor = None
        doc_id = data.get('doctor_id') or data.get('assigned_doctor_id')
        if doc_id:
            doctor = UserProfile.objects.filter(id=doc_id, role='doctor').first()

        tones = ['rose', 'peach', 'lavender', 'blue', 'green', 'yellow']
        tone = data.get('tone') or tones[next_num % len(tones)]

        patient = Patient.objects.create(
            patient_id=patient_id,
            name=name,
            tone=tone,
            age=int(data.get('age', 30)),
            gender=data.get('gender', 'Other'),
            phone=data.get('phone', ''),
            email=data.get('email', ''),
            address=data.get('address', ''),
            condition=data.get('condition', 'General checkup'),
            blood_group=data.get('blood_group', ''),
            emergency_contact=data.get('emergency_contact', ''),
            allergies=data.get('allergies', ''),
            assigned_doctor=doctor,
            assigned_at=timezone.now() if doctor else None,
        )

        if doctor:
            DoctorAssignment.objects.create(
                patient=patient,
                doctor=doctor,
                assigned_by=req_user if req_user else None,
                status='Active',
                notes='Initial assignment on registration'
            )

        return json_response(patient.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def patient_detail(request, patient_id):
    patient = Patient.objects.filter(Q(patient_id=patient_id) | Q(id__iexact=patient_id if patient_id.isdigit() else 0)).first()
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    if request.method == 'GET':
        data = patient.to_dict()
        data['assignment_history'] = [a.to_dict() for a in patient.assignment_history.order_by('-assigned_at')]
        return json_response(data)

    elif request.method in ['PUT', 'PATCH']:
        req_user = get_request_user(request)
        if req_user and req_user.role not in ['receptionist', 'doctor']:
            return json_response({'error': 'Permission denied: Cannot modify patient information'}, status=403)

        data = parse_body(request)
        for field in ['name', 'age', 'gender', 'phone', 'email', 'address', 'condition', 'blood_group', 'emergency_contact', 'allergies']:
            if field in data:
                val = data[field]
                if field == 'age':
                    val = int(val)
                setattr(patient, field, val)
        patient.save()
        return json_response(patient.to_dict())

    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH'])


@csrf_exempt
def patient_assign_doctor(request, patient_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if req_user and req_user.role not in ['receptionist', 'doctor']:
        return json_response({'error': 'Permission denied: Only receptionists can assign doctors'}, status=403)

    patient = Patient.objects.filter(Q(patient_id=patient_id) | Q(id__iexact=patient_id if patient_id.isdigit() else 0)).first()
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    data = parse_body(request)
    doctor_id = data.get('doctor_id')
    notes = data.get('notes', 'Assigned from Reception Portal')

    if not doctor_id:
        return json_response({'error': 'Doctor ID is required for assignment'}, status=400)

    doctor = UserProfile.objects.filter(id=doctor_id, role='doctor').first()
    if not doctor:
        return json_response({'error': 'Selected doctor not found or is not registered as a doctor'}, status=404)

    # Previous active assignments mark as Reassigned
    patient.assignment_history.filter(status='Active').update(status='Reassigned')

    # Update patient
    patient.assigned_doctor = doctor
    patient.assigned_at = timezone.now()
    patient.save()

    # Record persistent assignment in database
    assignment = DoctorAssignment.objects.create(
        patient=patient,
        doctor=doctor,
        assigned_by=req_user if req_user else None,
        status='Active',
        notes=notes
    )

    return json_response({
        'message': f"Successfully assigned {patient.name} to {doctor.title}",
        'patient': patient.to_dict(),
        'assignment': assignment.to_dict()
    })


@csrf_exempt
def appointments_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        doctor_id = request.GET.get('doctor_id')
        patient_id = request.GET.get('patient_id')
        date_str = request.GET.get('date')

        qs = Appointment.objects.all().select_related('patient', 'doctor')
        if q:
            qs = qs.filter(
                Q(patient__name__icontains=q) |
                Q(detail__icontains=q) |
                Q(doctor__title__icontains=q)
            )
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if patient_id:
            qs = qs.filter(patient__patient_id=patient_id)
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                qs = qs.filter(date=target_date)
            except ValueError:
                pass

        qs = qs.order_by('-date', 'time')
        return json_response([a.to_dict() for a in qs])

    elif request.method == 'POST':
        data = parse_body(request)
        patient_name = data.get('patient', '').strip()
        patient_id_val = data.get('patient_id')
        time_val = data.get('time', '').strip()

        if not patient_name and not patient_id_val:
            return json_response({'error': 'Patient name or ID is required'}, status=400)
        if not time_val:
            return json_response({'error': 'Appointment time is required'}, status=400)

        # Find or create patient
        patient = None
        if patient_id_val:
            patient = Patient.objects.filter(patient_id=patient_id_val).first()
        if not patient and patient_name:
            patient = Patient.objects.filter(name__iexact=patient_name).first()

        if not patient:
            # Register patient automatically if new
            last_p = Patient.objects.order_by('-id').first()
            p_id = f"PT-{2080 + (last_p.id + 1 if last_p else 1)}"
            patient = Patient.objects.create(
                patient_id=p_id,
                name=patient_name,
                age=30,
                gender='Female',
                condition=data.get('reason', 'General medicine')
            )

        # Doctor
        doctor = None
        doc_id = data.get('doctor_id')
        if doc_id:
            doctor = UserProfile.objects.filter(id=doc_id, role='doctor').first()
        if not doctor and patient.assigned_doctor:
            doctor = patient.assigned_doctor
        if not doctor:
            doctor = UserProfile.objects.filter(role='doctor').first()

        # Format time e.g. 14:30 -> 02:30 PM
        time_formatted = time_val
        try:
            if ':' in time_val and len(time_val) <= 5:
                dt = datetime.strptime(time_val, '%H:%M')
                time_formatted = dt.strftime('%I:%M %p')
        except Exception:
            pass

        appt_date = timezone.now().date()
        if data.get('date'):
            try:
                appt_date = datetime.strptime(data['date'], '%Y-%m-%d').date()
            except ValueError:
                pass

        reason = data.get('reason', 'Consultation')
        detail = data.get('detail') or f"{reason} · {doctor.specialization if doctor else 'General medicine'}"

        appointment = Appointment.objects.create(
            patient=patient,
            doctor=doctor,
            date=appt_date,
            time=time_formatted,
            visit_type=reason,
            detail=detail,
            status=data.get('status', 'Confirmed'),
            notes=data.get('notes', '')
        )

        return json_response(appointment.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def appointment_update_status(request, appt_id):
    if request.method not in ['PATCH', 'PUT']:
        return HttpResponseNotAllowed(['PATCH', 'PUT'])

    appointment = Appointment.objects.filter(id=appt_id).first()
    if not appointment:
        return json_response({'error': 'Appointment not found'}, status=404)

    data = parse_body(request)
    new_status = data.get('status')
    if new_status:
        appointment.status = new_status
        appointment.save()

    return json_response(appointment.to_dict())


# ==========================================
# DOCTOR PORTAL
# ==========================================

def doctor_dashboard(request):
    req_user = get_request_user(request)
    # If not a doctor, use first doctor
    doctor = req_user if (req_user and req_user.role == 'doctor') else UserProfile.objects.filter(role='doctor').first()
    if not doctor:
        return json_response({'error': 'Doctor profile not found'}, status=404)

    today = timezone.now().date()
    assigned_patients = doctor.assigned_patients.all()
    total_assigned = assigned_patients.count()

    today_appointments = doctor.appointments.filter(date=today)
    upcoming_appointments = doctor.appointments.filter(
        Q(date__gt=today) | Q(date=today, status__in=['Waiting', 'In progress', 'Confirmed'])
    ).order_by('date', 'time')[:6]

    recent_consultations = doctor.conducted_consultations.order_by('-consultation_date')[:5]

    return json_response({
        'doctor': doctor.to_dict(),
        'total_assigned_patients': total_assigned,
        'today_appointments_count': today_appointments.count(),
        'upcoming_appointments': [a.to_dict() for a in upcoming_appointments],
        'recent_consultations': [c.to_dict() for c in recent_consultations],
        'avg_consultation_time': '18 min',
        'satisfaction_rate': '94.8%',
    })

def doctor_assigned_patients(request):
    req_user = get_request_user(request)
    doctor = req_user if (req_user and req_user.role == 'doctor') else UserProfile.objects.filter(role='doctor').first()

    q = request.GET.get('q', '').strip()
    qs = doctor.assigned_patients.all() if doctor else Patient.objects.all()

    if q:
        qs = qs.filter(
            Q(name__icontains=q) |
            Q(patient_id__icontains=q) |
            Q(condition__icontains=q)
        )
    return json_response([p.to_dict() for p in qs.order_by('-assigned_at', '-created_at')])

def doctor_patient_history(request, patient_id):
    patient = Patient.objects.filter(Q(patient_id=patient_id) | Q(id__iexact=patient_id if patient_id.isdigit() else 0)).first()
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    consultations = patient.consultations.order_by('-consultation_date')
    prescriptions = patient.prescriptions.order_by('-created_at')
    appointments = patient.appointments.order_by('-date', '-created_at')

    return json_response({
        'patient': patient.to_dict(),
        'consultations': [c.to_dict() for c in consultations],
        'prescriptions': [p.to_dict() for p in prescriptions],
        'appointments': [a.to_dict() for a in appointments],
    })

@csrf_exempt
def doctor_create_consultation(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if req_user and req_user.role not in ['doctor', 'receptionist']:
        return json_response({'error': 'Permission denied: Only doctors can create consultation records'}, status=403)

    doctor = req_user if (req_user and req_user.role == 'doctor') else UserProfile.objects.filter(role='doctor').first()
    data = parse_body(request)

    patient_id_val = data.get('patient_id')
    patient = Patient.objects.filter(Q(patient_id=patient_id_val) | Q(id__iexact=patient_id_val if str(patient_id_val).isdigit() else 0)).first()
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    diagnosis = data.get('diagnosis', '').strip()
    if not diagnosis:
        return json_response({'error': 'Diagnosis is required'}, status=400)

    appointment = None
    if data.get('appointment_id'):
        appointment = Appointment.objects.filter(id=data['appointment_id']).first()
        if appointment:
            appointment.status = 'Completed'
            appointment.save()

    # Update patient condition to latest diagnosis
    patient.condition = diagnosis
    patient.save()

    # Create consultation record (historical, never overwrites)
    consultation = Consultation.objects.create(
        patient=patient,
        doctor=doctor,
        appointment=appointment,
        symptoms=data.get('symptoms', ''),
        diagnosis=diagnosis,
        treatment=data.get('treatment', ''),
        notes=data.get('notes', ''),
        vitals=data.get('vitals', {}),
    )

    # If prescriptions attached, create them
    prescribed_items = data.get('prescriptions', [])
    created_prescription = None
    if prescribed_items:
        last_rx = Prescription.objects.order_by('-id').first()
        rx_num = f"RX-2025-{str(last_rx.id + 1 if last_rx else 101).zfill(4)}"

        created_prescription = Prescription.objects.create(
            prescription_number=rx_num,
            patient=patient,
            doctor=doctor,
            consultation=consultation,
            notes=data.get('prescription_notes', 'Follow dosage instructions carefully.'),
            status='Pending'
        )

        for item in prescribed_items:
            med_id = item.get('medicine_id')
            medicine = Medicine.objects.filter(id=med_id).first() if med_id else None
            if not medicine and item.get('medicine_name'):
                medicine = Medicine.objects.filter(name__iexact=item['medicine_name']).first()

            if medicine:
                PrescriptionItem.objects.create(
                    prescription=created_prescription,
                    medicine=medicine,
                    dosage=item.get('dosage', '1 tablet'),
                    frequency=item.get('frequency', 'Once daily'),
                    duration=item.get('duration', '7 days'),
                    quantity_prescribed=int(item.get('quantity', 10)),
                    instructions=item.get('instructions', '')
                )

    result = consultation.to_dict()
    if created_prescription:
        result['prescription'] = created_prescription.to_dict()
    return json_response(result, status=201)


@csrf_exempt
def doctor_prescriptions_list_create(request):
    if request.method == 'GET':
        patient_id = request.GET.get('patient_id')
        doctor_id = request.GET.get('doctor_id')
        status = request.GET.get('status')

        qs = Prescription.objects.all().select_related('patient', 'doctor')
        if patient_id:
            qs = qs.filter(patient__patient_id=patient_id)
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if status:
            qs = qs.filter(status=status)

        return json_response([p.to_dict() for p in qs.order_by('-created_at')])

    elif request.method == 'POST':
        req_user = get_request_user(request)
        doctor = req_user if (req_user and req_user.role == 'doctor') else UserProfile.objects.filter(role='doctor').first()
        data = parse_body(request)

        patient_id_val = data.get('patient_id')
        patient = Patient.objects.filter(Q(patient_id=patient_id_val) | Q(id__iexact=patient_id_val if str(patient_id_val).isdigit() else 0)).first()
        if not patient:
            return json_response({'error': 'Patient not found'}, status=404)

        items_data = data.get('items', [])
        if not items_data:
            return json_response({'error': 'At least one medicine item is required for a prescription'}, status=400)

        last_rx = Prescription.objects.order_by('-id').first()
        rx_num = f"RX-2025-{str(last_rx.id + 1 if last_rx else 101).zfill(4)}"

        rx = Prescription.objects.create(
            prescription_number=rx_num,
            patient=patient,
            doctor=doctor,
            notes=data.get('notes', ''),
            status='Pending'
        )

        for item in items_data:
            med_id = item.get('medicine_id')
            medicine = Medicine.objects.filter(id=med_id).first() if med_id else None
            if not medicine and item.get('medicine_name'):
                medicine = Medicine.objects.filter(name__iexact=item['medicine_name']).first()
            if medicine:
                PrescriptionItem.objects.create(
                    prescription=rx,
                    medicine=medicine,
                    dosage=item.get('dosage', '1 tablet'),
                    frequency=item.get('frequency', 'Once daily'),
                    duration=item.get('duration', '7 days'),
                    quantity_prescribed=int(item.get('quantity_prescribed', 10)),
                    instructions=item.get('instructions', '')
                )

        return json_response(rx.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


# ==========================================
# PHARMACY PORTAL – INVENTORY MANAGEMENT
# ==========================================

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

        data = parse_body(request)
        name = data.get('name', '').strip()
        if not name:
            return json_response({'error': 'Medicine name is required'}, status=400)

        expiry_str = data.get('expiry_date')
        if not expiry_str:
            expiry_date = timezone.now().date() + timedelta(days=365)
        else:
            try:
                expiry_date = datetime.strptime(expiry_str, '%Y-%m-%d').date()
            except ValueError:
                expiry_date = timezone.now().date() + timedelta(days=365)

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
        for field in ['name', 'category', 'detail', 'description', 'dosage_form', 'strength', 'min_threshold', 'supplier', 'batch_number']:
            if field in data:
                setattr(medicine, field, data[field])
        if 'unit_price' in data:
            medicine.unit_price = Decimal(str(data['unit_price']).replace('$', ''))
        if 'expiry_date' in data:
            try:
                medicine.expiry_date = datetime.strptime(data['expiry_date'], '%Y-%m-%d').date()
            except ValueError:
                pass
        medicine.save()
        return json_response(medicine.to_dict())

    elif request.method == 'DELETE':
        req_user = get_request_user(request)
        if req_user and req_user.role not in ['pharmacist']:
            return json_response({'error': 'Permission denied: Only pharmacy staff can delete medicines'}, status=403)

        # Check if active prescription items exist
        active_items = PrescriptionItem.objects.filter(medicine=medicine, prescription__status='Pending').count()
        if active_items > 0:
            return json_response({'error': f'Cannot delete {medicine.name}: currently prescribed in {active_items} pending prescription(s)'}, status=400)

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

    medicine = Medicine.objects.filter(id=med_id).first()
    if not medicine:
        return json_response({'error': 'Medicine not found'}, status=404)

    data = parse_body(request)
    action = data.get('action', 'ADD').upper() # ADD or DEDUCT
    qty = int(data.get('quantity', 0))

    if qty <= 0:
        return json_response({'error': 'Quantity must be greater than zero'}, status=400)

    with transaction.atomic():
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

    return json_response([p.to_dict() for p in qs.order_by('-created_at')])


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

        if prescription.status == 'Dispensed':
            return json_response({'error': 'Prescription has already been dispensed. Cannot dispense twice.'}, status=400)

        items = prescription.items.select_related('medicine').all()
        if not items.exists():
            return json_response({'error': 'Prescription contains no medicine items'}, status=400)

        # Pre-check all items for stock availability
        insufficient = []
        for item in items:
            med = item.medicine
            needed = item.quantity_prescribed - item.quantity_dispensed
            if med.stock < needed:
                insufficient.append(f"{med.name} (Required: {needed}, In Stock: {med.stock})")

        if insufficient:
            return json_response({
                'error': f"Cannot dispense: Insufficient stock for {', '.join(insufficient)}",
                'insufficient_medicines': insufficient
            }, status=400)

        # Deduct stock and log stock transaction
        for item in items:
            med = item.medicine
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

    return json_response({
        'message': f"Prescription {prescription.prescription_number} fulfilled and dispensed successfully.",
        'prescription': prescription.to_dict()
    })
