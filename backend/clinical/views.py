from datetime import datetime, timedelta
import secrets
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from hospital.models import (UserProfile, Patient, DoctorAssignment, Appointment, PatientCareSession, Consultation, Medicine, Prescription, PrescriptionItem, PatientConsent, MedicalReport, HospitalOrganization)
from hospital.serializers import PatientRegistrationSerializer, AppointmentInputSerializer, AppointmentUpdateInputSerializer, ConsultationInputSerializer, PrescriptionInputSerializer
from hospital.api.common import json_response, get_request_user, parse_body, patient_accessible_by_doctor, patient_has_active_doctor_session, record_audit, patient_payload, receptionist_hospital


def patient_by_identifier(identifier):
    """Resolve either the public patient code or the database integer ID."""
    query = Q(patient_id=str(identifier))
    if str(identifier).isdigit():
        query |= Q(id=int(identifier))
    return Patient.objects.filter(query).first()


def doctor_patient_directory_payload(patient):
    last_visit = patient.appointments.order_by('-date', '-created_at').first()
    return {
        'id': patient.patient_id,
        'pk': patient.id,
        'name': patient.name,
        'initials': patient.initials,
        'tone': patient.tone,
        'age': patient.age,
        'gender': patient.gender,
        'lastVisit': f"{last_visit.date.strftime('%b %d, %Y')} · {last_visit.time}" if last_visit else 'None',
        'assigned_doctor': patient.assigned_doctor.to_dict() if patient.assigned_doctor else None,
    }


def resolve_prescription_medicine(request, patient, item):
    medicine_id = item.get('medicine_id')
    if medicine_id:
        medicine = Medicine.objects.filter(id=medicine_id).first()
        if medicine:
            return medicine
    name = str(item.get('medicine_name') or '').strip()
    if not name:
        return None
    medicine = Medicine.objects.filter(name__iexact=name).first()
    if medicine:
        return medicine
    medicine = Medicine.objects.create(
        name=name,
        category='General',
        description='Added from a physician prescription entry. Verify and stock before dispensing.',
        dosage_form='Unspecified',
        stock=0,
        min_threshold=0,
        unit_price=0,
        expiry_date=timezone.localdate() + timedelta(days=365),
    )
    record_audit(request, 'ADD_PRESCRIPTION_MEDICINE', 'Medicine', medicine.id, patient)
    return medicine


def reception_overview(request):
    hospital = receptionist_hospital(get_request_user(request))
    if not hospital:
        return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
    today = timezone.localdate()
    appointments = Appointment.objects.filter(patient__hospital=hospital)
    patients = Patient.objects.filter(hospital=hospital)
    return json_response({
        'total_patients': patients.count(),
        'scheduled_today': appointments.filter(date=today).count(),
        'upcoming_appointments': appointments.filter(date__gt=today, status__in=['Scheduled', 'Confirmed']).count(),
        'completed': appointments.filter(status='Completed').count(),
        'cancelled': appointments.filter(status='Cancelled').count(),
        'checked_in': appointments.filter(date=today, status='In Progress').count(),
        'recent_patients': [patient_payload(p, get_request_user(request)) for p in patients.order_by('-created_at')[:5]],
    })


@csrf_exempt
@transaction.atomic
def patients_list_create(request):
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        doctor_id = request.GET.get('doctor_id')

        qs = Patient.objects.all().select_related('assigned_doctor')
        req_user = get_request_user(request)
        if req_user and req_user.role == 'receptionist':
            hospital = receptionist_hospital(req_user)
            if not hospital:
                return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
            qs = qs.filter(hospital=hospital)
        if req_user and req_user.role == 'doctor':
            qs = qs.filter(
                Q(assigned_doctor=req_user)
                | (Q(consents__granted_to=req_user, consents__revoked_at__isnull=True)
                   & (Q(consents__expires_at__isnull=True) | Q(consents__expires_at__gt=timezone.now())))
            ).distinct()
        elif req_user and req_user.role == 'patient':
            qs = qs.filter(user=req_user.user)
        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(patient_id__icontains=q) |
                Q(phone__icontains=q)
            )
        if doctor_id:
            qs = qs.filter(assigned_doctor_id=doctor_id)

        qs = qs.order_by('-created_at')
        if req_user and req_user.role == 'doctor':
            return json_response([doctor_patient_directory_payload(patient) for patient in qs])
        return json_response([patient_payload(p, req_user) for p in qs])

    elif request.method == 'POST':
        req_user = get_request_user(request)
        if not req_user or req_user.role != 'receptionist':
            return json_response({'error': 'Permission denied: Only receptionists can register patients'}, status=403)
        hospital = receptionist_hospital(req_user)
        if not hospital:
            return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)

        serializer = PatientRegistrationSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data
        name = data['name'].strip()

        contact_match = Q()
        has_contact = False
        if data.get('phone'):
            contact_match |= Q(phone__iexact=data['phone'].strip())
            has_contact = True
        if data.get('email'):
            contact_match |= Q(email__iexact=data['email'].strip())
            has_contact = True
        duplicates = Patient.objects.filter(hospital=hospital, name__iexact=name)
        if has_contact:
            duplicates = duplicates.filter(contact_match)
        else:
            duplicates = duplicates.filter(age=data.get('age'), gender=data.get('gender'))
        existing = duplicates.first()
        if existing:
            return json_response({'error': f"A matching patient already exists ({existing.patient_id}). Search the patient directory and use that record."}, status=409)

        # Generate unique patient ID: PT-XXXX
        last_patient = Patient.objects.order_by('-id').first()
        next_num = 2082 if not last_patient else (2080 + last_patient.id + 1)
        patient_id = f"PT-{next_num}"
        while Patient.objects.filter(patient_id=patient_id).exists():
            next_num += 1
            patient_id = f"PT-{next_num}"

        doctor = None
        doc_id = data.get('doctor_id') or data.get('assigned_doctor_id')
        if doc_id:
            doctor = hospital.doctors.filter(id=doc_id, role='doctor').first()
            if not doctor:
                return json_response({'error': 'Choose a doctor registered with your hospital.'}, status=400)

        tones = ['rose', 'peach', 'lavender', 'blue', 'green', 'yellow']
        tone = data.get('tone') or tones[next_num % len(tones)]

        patient = Patient.objects.create(
            patient_id=patient_id,
            hospital=hospital,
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
    patient = patient_by_identifier(patient_id)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    req_user = get_request_user(request)
    if req_user and req_user.role == 'receptionist':
        hospital = receptionist_hospital(req_user)
        if not hospital or patient.hospital_id != hospital.id:
            return json_response({'error': 'Patient record not found.'}, status=404)

    if request.method == 'GET':
        if req_user and req_user.role == 'doctor' and not patient_accessible_by_doctor(patient, req_user):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        if req_user and req_user.role == 'doctor' and not patient_has_active_doctor_session(patient, req_user):
            return json_response({'error': 'Start a patient session before viewing clinical details.'}, status=409)
        if req_user and req_user.role == 'patient' and patient.user_id != req_user.user_id:
            return json_response({'error': 'Patient record not found.'}, status=404)
        if req_user and req_user.role in ['doctor', 'patient']:
            record_audit(request, 'READ_PATIENT_RECORD', 'Patient', patient.patient_id, patient)
        data = patient_payload(patient, req_user)
        data['assignment_history'] = [a.to_dict() for a in patient.assignment_history.order_by('-assigned_at')]
        return json_response(data)

    elif request.method in ['PUT', 'PATCH']:
        if not req_user or req_user.role not in ['receptionist', 'doctor', 'patient']:
            return json_response({'error': 'Permission denied: Cannot modify patient information'}, status=403)
        if req_user.role == 'doctor' and not patient_accessible_by_doctor(patient, req_user):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        if req_user.role == 'doctor' and not patient_has_active_doctor_session(patient, req_user):
            return json_response({'error': 'Start a patient session before changing clinical details.'}, status=409)
        if req_user.role == 'patient' and patient.user_id != req_user.user_id:
            return json_response({'error': 'Patient record not found.'}, status=404)

        data = parse_body(request)
        serializer = PatientRegistrationSerializer(data=data, partial=True)
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        editable = ['name', 'age', 'gender', 'phone', 'email', 'address'] if req_user.role == 'patient' else ['name', 'age', 'gender', 'phone', 'email', 'address', 'condition', 'blood_group', 'emergency_contact', 'allergies']
        for field, value in serializer.validated_data.items():
            if field in editable:
                setattr(patient, field, value)
        patient.save()
        record_audit(request, 'UPDATE_PATIENT_RECORD', 'Patient', patient.patient_id, patient)
        return json_response(patient_payload(patient, req_user))

    return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH'])


@csrf_exempt
def patient_assign_doctor(request, patient_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if not req_user or req_user.role != 'receptionist':
        return json_response({'error': 'Permission denied: Only receptionists can assign doctors'}, status=403)
    hospital = receptionist_hospital(req_user)
    if not hospital:
        return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)

    patient = patient_by_identifier(patient_id)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)
    if patient.hospital_id != hospital.id:
        return json_response({'error': 'Patient record not found.'}, status=404)

    data = parse_body(request)
    doctor_id = data.get('doctor_id')
    notes = data.get('notes', 'Assigned from Reception Portal')

    if not doctor_id:
        return json_response({'error': 'Doctor ID is required for assignment'}, status=400)

    doctor = hospital.doctors.filter(id=doctor_id, role='doctor').first()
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
        'patient': patient_payload(patient, req_user),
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
        req_user = get_request_user(request)
        if req_user and req_user.role == 'doctor':
            qs = qs.filter(doctor=req_user)
        elif req_user and req_user.role == 'receptionist':
            hospital = receptionist_hospital(req_user)
            if not hospital:
                return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
            qs = qs.filter(patient__hospital=hospital)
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
        serializer = AppointmentInputSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data
        req_user = get_request_user(request)
        if not req_user or req_user.role not in ['doctor', 'receptionist']:
            return json_response({'error': 'Permission denied.'}, status=403)
        patient_id_val = data['patient_id']
        time_val = data['time'].strftime('%I:%M %p')
        hospital = receptionist_hospital(req_user) if req_user.role == 'receptionist' else None
        if req_user.role == 'receptionist' and not hospital:
            return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
        patients_qs = Patient.objects.all()
        if hospital:
            patients_qs = patients_qs.filter(hospital=hospital)
        patient = patients_qs.filter(patient_id=patient_id_val).first()
        if not patient:
            return json_response({'error': 'Patient not found in this hospital. Search or register the patient first.'}, status=404)

        # Doctor
        doctor = None
        doc_id = data.get('doctor_id')
        if req_user.role == 'doctor':
            doctor = req_user
            if not patient_accessible_by_doctor(patient, doctor):
                return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
        else:
            doctor = hospital.doctors.filter(id=doc_id, role='doctor', is_available=True).first() if doc_id else None
            if not doctor:
                return json_response({'error': 'Select an available doctor registered with this hospital.'}, status=400)

        reason = data.get('reason', 'Consultation').strip()
        detail = data.get('detail') or f"{reason} · {doctor.specialization}"

        appointment = Appointment.objects.create(
            patient=patient,
            doctor=doctor,
            date=data['date'],
            time=time_val,
            visit_type=reason,
            detail=detail,
            status='Scheduled',
            priority=data.get('priority', 'Normal'),
            notes=data.get('notes', ''),
        )
        record_audit(request, 'BOOK_APPOINTMENT', 'Appointment', appointment.appointment_code, patient)
        return json_response(appointment.to_dict(), status=201)

    return HttpResponseNotAllowed(['GET', 'POST'])


@csrf_exempt
def appointment_update_status(request, appt_id):
    if request.method not in ['PATCH', 'PUT']:
        return HttpResponseNotAllowed(['PATCH', 'PUT'])

    appointment = Appointment.objects.filter(id=appt_id).first()
    if not appointment:
        return json_response({'error': 'Appointment not found'}, status=404)

    req_user = get_request_user(request)
    serializer = AppointmentUpdateInputSerializer(data=parse_body(request), partial=True)
    if not serializer.is_valid() or not serializer.validated_data:
        return json_response({'error': serializer.errors or 'Provide appointment changes.'}, status=400)
    changes = serializer.validated_data
    if req_user.role == 'doctor':
        if appointment.doctor_id != req_user.id:
            return json_response({'error': 'You cannot update another doctor’s appointment.'}, status=403)
        if set(changes) != {'status'} or changes['status'] != 'In Progress':
            return json_response({'error': 'Doctors may only start an eligible appointment. Complete it by saving the consultation workspace.'}, status=400)
        if appointment.status not in ['Scheduled', 'Confirmed']:
            return json_response({'error': 'This appointment cannot be started in its current status.'}, status=409)
        appointment.status = 'In Progress'
    elif req_user.role == 'receptionist':
        hospital = receptionist_hospital(req_user)
        if not hospital or appointment.patient.hospital_id != hospital.id:
            return json_response({'error': 'Appointment not found in this hospital.'}, status=404)
        if appointment.status in ['Completed', 'Cancelled', 'No Show']:
            return json_response({'error': 'This appointment is no longer editable.'}, status=409)
        new_status = changes.pop('status', None)
        if new_status and new_status not in ['Scheduled', 'Confirmed', 'Cancelled', 'No Show']:
            return json_response({'error': 'Receptionists may schedule, confirm, cancel, or mark a no-show.'}, status=400)
        if 'doctor_id' in changes:
            doctor = hospital.doctors.filter(id=changes.pop('doctor_id'), role='doctor', is_available=True).first()
            if not doctor:
                return json_response({'error': 'Select an available doctor registered with this hospital.'}, status=400)
            appointment.doctor = doctor
        if 'date' in changes:
            appointment.date = changes.pop('date')
        if 'time' in changes:
            appointment.time = changes.pop('time').strftime('%I:%M %p')
        if 'reason' in changes:
            appointment.visit_type = changes.pop('reason')
            appointment.detail = f"{appointment.visit_type} · {appointment.doctor.specialization}"
        for field, value in changes.items():
            setattr(appointment, field, value)
        if new_status:
            appointment.status = new_status
    else:
        return json_response({'error': 'Permission denied.'}, status=403)
    appointment.save()
    record_audit(request, 'UPDATE_APPOINTMENT_STATUS', 'Appointment', appointment.appointment_code, appointment.patient)

    return json_response(appointment.to_dict())


def doctor_dashboard(request):
    req_user = get_request_user(request)
    doctor = req_user
    if not doctor:
        return json_response({'error': 'Doctor profile not found'}, status=404)

    today = timezone.now().date()
    assigned_patients = doctor.assigned_patients.all()
    total_assigned = assigned_patients.count()

    today_appointments = doctor.appointments.filter(date=today)
    upcoming_appointments = doctor.appointments.filter(
        Q(date__gt=today) | Q(date=today, status__in=['Scheduled', 'Confirmed', 'In Progress'])
    ).order_by('date', 'time')[:6]

    recent_consultations = doctor.consultations.filter(
        Q(patient__care_sessions__doctor=doctor, patient__care_sessions__ended_at__isnull=True)
        | Q(appointment__doctor=doctor, appointment__status='In Progress')
    ).distinct().order_by('-consultation_date')[:5]

    return json_response({
        'doctor': doctor.to_dict(),
        'total_assigned_patients': total_assigned,
        'today_appointments_count': today_appointments.count(),
        'total_consultations_count': doctor.consultations.count(),
        'pending_prescriptions_count': Prescription.objects.filter(doctor=doctor, status='Pending').count(),
        'upcoming_appointments': [a.to_dict() for a in upcoming_appointments],
        'recent_consultations': [c.to_dict() for c in recent_consultations],
    })


def doctor_assigned_patients(request):
    req_user = get_request_user(request)
    doctor = req_user

    q = request.GET.get('q', '').strip()
    qs = Patient.objects.filter(
        Q(assigned_doctor=doctor)
        | (Q(consents__granted_to=doctor, consents__revoked_at__isnull=True)
           & (Q(consents__expires_at__isnull=True) | Q(consents__expires_at__gt=timezone.now())))
    ).distinct() if doctor else Patient.objects.none()

    if q:
        qs = qs.filter(
            Q(name__icontains=q) |
            Q(patient_id__icontains=q)
        )
    return json_response([doctor_patient_directory_payload(patient) for patient in qs.order_by('-assigned_at', '-created_at')])


@csrf_exempt
@transaction.atomic
def doctor_patient_session_start(request, patient_id):
    doctor = get_request_user(request)
    patient = Patient.objects.filter(patient_id=patient_id).first()
    if not patient:
        return json_response({'error': 'Patient not found.'}, status=404)
    if not patient_accessible_by_doctor(patient, doctor):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
    if request.method == 'GET':
        session = PatientCareSession.objects.filter(patient=patient, doctor=doctor).order_by('-started_at').first()
        if not session:
            return json_response({'patient_id': patient.patient_id, 'status': 'Pending'})
        return json_response({**session.to_dict(), 'status': 'Ended' if session.ended_at else 'Active'})
    if request.method != 'POST':
        return HttpResponseNotAllowed(['GET', 'POST'])
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    session = PatientCareSession.objects.filter(patient=patient, doctor=doctor, ended_at__isnull=True).first()
    created = session is None
    if created:
        session = PatientCareSession.objects.create(patient=patient, doctor=doctor)
    record_audit(request, 'START_PATIENT_SESSION', 'PatientCareSession', session.id, patient)
    return json_response(session.to_dict(), status=201 if created else 200)


def _active_patient_session(request, patient_id, session_id):
    doctor = get_request_user(request)
    session = PatientCareSession.objects.select_related('patient', 'doctor').filter(
        id=session_id, patient__patient_id=patient_id, doctor=doctor, ended_at__isnull=True,
    ).first()
    if not session:
        return None, json_response({'error': 'This patient session has ended or is not available.'}, status=409)
    if not patient_accessible_by_doctor(session.patient, doctor):
        return None, json_response({'error': 'Patient access is no longer authorized.'}, status=403)
    return session, None


def doctor_patient_session_records(request, patient_id, session_id):
    if request.method != 'GET':
        return HttpResponseNotAllowed(['GET'])
    session, error = _active_patient_session(request, patient_id, session_id)
    if error:
        return error
    patient = session.patient
    record_audit(request, 'READ_SESSION_PATIENT_RECORD', 'Patient', patient.patient_id, patient)
    return json_response({
        'session': session.to_dict(),
        'patient': patient.to_dict(),
        'consultations': [item.to_dict() for item in patient.consultations.order_by('-consultation_date')],
        'prescriptions': [item.to_dict() for item in patient.prescriptions.order_by('-created_at')],
        'appointments': [item.to_dict() for item in patient.appointments.order_by('-date', '-created_at')],
        'reports': [{'id': item.id, 'title': item.title, 'report_type': item.report_type,
                     'recorded_at': item.recorded_at.isoformat(), 'uploaded_by': item.uploaded_by.title}
                    for item in patient.reports.order_by('-recorded_at')],
    })


@csrf_exempt
def doctor_patient_session_end(request, session_id):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    doctor = get_request_user(request)
    session = PatientCareSession.objects.filter(id=session_id, doctor=doctor).first()
    if not session:
        return json_response({'error': 'Patient session not found.'}, status=404)
    if session.ended_at is None:
        session.ended_at = timezone.now()
        session.save(update_fields=['ended_at'])
        record_audit(request, 'END_PATIENT_SESSION', 'PatientCareSession', session.id, session.patient)
    return json_response(session.to_dict())


def doctor_patient_history(request, patient_id):
    patient = patient_by_identifier(patient_id)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)

    req_user = get_request_user(request)
    if req_user.role == 'doctor' and not patient_accessible_by_doctor(patient, req_user):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)
    if req_user.role == 'doctor' and not patient_has_active_doctor_session(patient, req_user):
        return json_response({'error': 'Start a patient session before viewing clinical history.'}, status=409)
    if req_user.role == 'patient' and patient.user_id != req_user.user_id:
        return json_response({'error': 'Patient record not found.'}, status=404)
    record_audit(request, 'READ_MEDICAL_HISTORY', 'Patient', patient.patient_id, patient)

    consultations = patient.consultations.order_by('-consultation_date')
    prescriptions = patient.prescriptions.order_by('-created_at')
    appointments = patient.appointments.order_by('-date', '-created_at')
    reports = patient.reports.order_by('-recorded_at')

    return json_response({
        'patient': patient.to_dict(),
        'consultations': [c.to_dict() for c in consultations],
        'prescriptions': [p.to_dict() for p in prescriptions],
        'appointments': [a.to_dict() for a in appointments],
        'reports': [{'id': r.id, 'title': r.title, 'report_type': r.report_type, 'recorded_at': r.recorded_at.isoformat(), 'uploaded_by': r.uploaded_by.title} for r in reports],
    })


def doctor_reports(request):
    doctor = get_request_user(request)
    accessible = Patient.objects.filter(
        Q(assigned_doctor=doctor)
        | (Q(consents__granted_to=doctor, consents__revoked_at__isnull=True)
           & (Q(consents__expires_at__isnull=True) | Q(consents__expires_at__gt=timezone.now())))
    ).filter(
        Q(care_sessions__doctor=doctor, care_sessions__ended_at__isnull=True)
        | Q(appointments__doctor=doctor, appointments__status='In Progress')
    ).distinct()
    reports = MedicalReport.objects.filter(patient__in=accessible).select_related('patient', 'uploaded_by').order_by('-recorded_at')
    query = request.GET.get('q', '').strip()
    if query:
        reports = reports.filter(Q(patient__name__icontains=query) | Q(title__icontains=query) | Q(report_type__icontains=query))
    result = []
    for report in reports:
        record_audit(request, 'READ_MEDICAL_REPORT', 'MedicalReport', report.id, report.patient)
        result.append({'id': report.id, 'patient_id': report.patient.patient_id, 'patient_name': report.patient.name, 'title': report.title, 'report_type': report.report_type, 'recorded_at': report.recorded_at.isoformat(), 'uploaded_by': report.uploaded_by.title})
    return json_response(result)


@csrf_exempt
def patient_consents(request, patient_id):
    profile = get_request_user(request)
    patient = Patient.objects.filter(patient_id=patient_id, user=profile.user).first()
    if not patient:
        return json_response({'error': 'Patient record not found.'}, status=404)
    if request.method == 'GET':
        consents = patient.consents.select_related('granted_to').order_by('-granted_at')
        return json_response([{
            'id': consent.id, 'doctor': consent.granted_to.to_dict(), 'purpose': consent.purpose,
            'granted_at': consent.granted_at.isoformat(), 'expires_at': consent.expires_at.isoformat() if consent.expires_at else None,
            'revoked_at': consent.revoked_at.isoformat() if consent.revoked_at else None,
        } for consent in consents])
    data = parse_body(request)
    doctor = UserProfile.objects.filter(id=data.get('doctor_id'), role='doctor').first()
    purpose = str(data.get('purpose', '')).strip()
    if not doctor or not purpose:
        return json_response({'error': 'A valid doctor and consent purpose are required.'}, status=400)
    expires_at = None
    if data.get('expires_at'):
        try:
            expires_at = datetime.fromisoformat(data['expires_at'].replace('Z', '+00:00'))
            if timezone.is_naive(expires_at):
                expires_at = timezone.make_aware(expires_at)
        except (ValueError, AttributeError):
            return json_response({'error': 'expires_at must be an ISO-8601 timestamp.'}, status=400)
    with transaction.atomic():
        PatientConsent.objects.filter(
            patient=patient, granted_to=doctor, purpose=purpose,
            revoked_at__isnull=True, expires_at__lte=timezone.now()
        ).update(revoked_at=timezone.now())
        consent, _ = PatientConsent.objects.get_or_create(
            patient=patient, granted_to=doctor, purpose=purpose, revoked_at__isnull=True,
            defaults={'expires_at': expires_at}
        )
    record_audit(request, 'GRANT_PATIENT_CONSENT', 'PatientConsent', consent.id, patient)
    return json_response({'id': consent.id, 'doctor': doctor.to_dict(), 'purpose': consent.purpose, 'expires_at': consent.expires_at.isoformat() if consent.expires_at else None}, status=201)


@csrf_exempt
def patient_consent_detail(request, patient_id, consent_id):
    profile = get_request_user(request)
    consent = PatientConsent.objects.filter(id=consent_id, patient__patient_id=patient_id, patient__user=profile.user, revoked_at__isnull=True).first()
    if not consent:
        return json_response({'error': 'Active consent not found.'}, status=404)
    consent.revoked_at = timezone.now()
    consent.save(update_fields=['revoked_at'])
    record_audit(request, 'REVOKE_PATIENT_CONSENT', 'PatientConsent', consent.id, consent.patient)
    return json_response({'message': 'Consent revoked.'})


@csrf_exempt
@transaction.atomic
def doctor_create_consultation(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])

    req_user = get_request_user(request)
    if not req_user or req_user.role != 'doctor':
        return json_response({'error': 'Permission denied: Only doctors can create consultation records'}, status=403)

    doctor = req_user
    serializer = ConsultationInputSerializer(data=parse_body(request))
    if not serializer.is_valid():
        return json_response({'error': serializer.errors}, status=400)
    data = serializer.validated_data

    patient_id_val = data.get('patient_id')
    patient = patient_by_identifier(patient_id_val)
    if not patient:
        return json_response({'error': 'Patient not found'}, status=404)
    if not patient_accessible_by_doctor(patient, doctor):
        return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)

    diagnosis = data.get('diagnosis', '').strip()
    if not diagnosis:
        return json_response({'error': 'Diagnosis is required'}, status=400)

    appointment = None
    if data.get('appointment_id'):
        appointment = Appointment.objects.filter(id=data['appointment_id'], doctor=doctor, patient=patient).first()
        if not appointment:
            return json_response({'error': 'Appointment not found for this patient and doctor.'}, status=404)
        if appointment.status != 'In Progress':
            return json_response({'error': 'Start this appointment before completing its consultation.'}, status=409)
    else:
        session = PatientCareSession.objects.filter(
            id=data.get('session_id'), patient=patient, doctor=doctor, ended_at__isnull=True,
        ).first()
        if not session:
            return json_response({'error': 'Start an active patient session before recording a consultation.'}, status=409)

    medication_items = []
    for item in data.get('prescriptions', []):
        medicine = resolve_prescription_medicine(request, patient, item)
        if not medicine:
            return json_response({'error': 'Enter a valid medicine name.'}, status=400)
        medication_items.append((medicine, item))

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
    record_audit(request, 'CREATE_CONSULTATION', 'Consultation', consultation.id, patient)

    # If prescriptions attached, create them
    prescribed_items = data.get('prescriptions', [])
    created_prescription = None
    if prescribed_items:
        rx_num = f"RX-{timezone.now().year}-{secrets.token_hex(5).upper()}"

        created_prescription = Prescription.objects.create(
            prescription_number=rx_num,
            patient=patient,
            doctor=doctor,
            consultation=consultation,
            notes=data.get('prescription_notes', 'Follow dosage instructions carefully.'),
            status='Pending'
        )

        for medicine, item in medication_items:
            PrescriptionItem.objects.create(
                prescription=created_prescription,
                medicine=medicine,
                dosage=item.get('dosage', '1 tablet'),
                frequency=item.get('frequency', 'Once daily'),
                duration=item.get('duration', '7 days'),
                quantity_prescribed=item.get('quantity_prescribed', item.get('quantity', 10)),
                instructions=item.get('instructions', '')
            )

    if appointment:
        appointment.status = 'Completed'
        appointment.completed_at = timezone.now()
        appointment.save(update_fields=['status', 'completed_at', 'updated_at'])
        record_audit(request, 'COMPLETE_APPOINTMENT', 'Appointment', appointment.appointment_code, patient)

    result = consultation.to_dict()
    if appointment:
        result['appointment'] = appointment.to_dict()
    if created_prescription:
        result['prescription'] = created_prescription.to_dict()
    return json_response(result, status=201)


@csrf_exempt
@transaction.atomic
def doctor_prescriptions_list_create(request):
    if request.method == 'GET':
        patient_id = request.GET.get('patient_id')
        doctor_id = request.GET.get('doctor_id')
        status = request.GET.get('status')

        qs = Prescription.objects.filter(doctor=get_request_user(request)).select_related('patient', 'doctor')
        doctor = get_request_user(request)
        qs = qs.filter(
            Q(patient__care_sessions__doctor=doctor, patient__care_sessions__ended_at__isnull=True)
            | Q(patient__appointments__doctor=doctor, patient__appointments__status='In Progress')
        ).distinct()
        if patient_id:
            qs = qs.filter(patient__patient_id=patient_id)
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if status:
            qs = qs.filter(status=status)

        return json_response([p.to_dict() for p in qs.order_by('-created_at')])

    elif request.method == 'POST':
        req_user = get_request_user(request)
        doctor = req_user
        serializer = PrescriptionInputSerializer(data=parse_body(request))
        if not serializer.is_valid():
            return json_response({'error': serializer.errors}, status=400)
        data = serializer.validated_data

        patient_id_val = data.get('patient_id')
        patient = patient_by_identifier(patient_id_val)
        if not patient:
            return json_response({'error': 'Patient not found'}, status=404)
        session, error = _active_patient_session(request, patient.patient_id, data['session_id'])
        if error:
            return error
        if session.patient_id != patient.id:
            return json_response({'error': 'The active session belongs to another patient.'}, status=403)
        if not patient_accessible_by_doctor(patient, doctor):
            return json_response({'error': 'You do not have assigned or consented access to this patient.'}, status=403)

        prescription_id = data.get('prescription_id')
        existing_rx = None
        if prescription_id:
            existing_rx = Prescription.objects.filter(id=prescription_id, patient=patient, doctor=doctor, status='Pending').first()
            if not existing_rx:
                return json_response({'error': 'Only your pending prescriptions can be edited.'}, status=409)
            if existing_rx.items.filter(quantity_dispensed__gt=0).exists():
                return json_response({'error': 'A dispensed prescription cannot be edited.'}, status=409)

        items_data = data.get('items', [])
        resolved_items = []
        for item in items_data:
            medicine = resolve_prescription_medicine(request, patient, item)
            if not medicine:
                return json_response({'error': 'Enter a valid medicine name.'}, status=400)
            resolved_items.append((medicine, item))

        if existing_rx:
            rx = existing_rx
            rx.notes = data.get('notes', rx.notes)
            rx.save(update_fields=['notes', 'updated_at'])
            rx.items.all().delete()
            audit_action = 'UPDATE_PRESCRIPTION'
            response_status = 200
        else:
            rx_num = f"RX-{timezone.now().year}-{secrets.token_hex(5).upper()}"
            rx = Prescription.objects.create(
                prescription_number=rx_num,
                patient=patient,
                doctor=doctor,
                notes=data.get('notes', ''),
                status='Pending'
            )
            audit_action = 'CREATE_PRESCRIPTION'
            response_status = 201
        record_audit(request, audit_action, 'Prescription', rx.id, patient)

        for medicine, item in resolved_items:
            PrescriptionItem.objects.create(
                prescription=rx,
                medicine=medicine,
                dosage=item.get('dosage', '1 tablet'),
                frequency=item.get('frequency', 'Once daily'),
                duration=item.get('duration', '7 days'),
                quantity_prescribed=item.get('quantity_prescribed', item.get('quantity', 10)),
                instructions=item.get('instructions', '')
            )

        return json_response(rx.to_dict(), status=response_status)

    return HttpResponseNotAllowed(['GET', 'POST'])
