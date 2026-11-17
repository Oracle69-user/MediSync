from django.db.models import Q
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from hospital.api.common import get_request_user, json_response, parse_body, patient_payload, record_audit
from hospital.models import Appointment, DoctorAssignment, HospitalOrganization, Patient, UserProfile
from hospital.serializers import PatientRegistrationSerializer


def _organization(request):
    profile = get_request_user(request)
    return getattr(profile, 'hospital_organization', None) if profile else None


def hospital_dashboard(request):
    hospital = _organization(request)
    if not hospital:
        return json_response({'error': 'Hospital profile is not configured.'}, status=404)
    today = timezone.localdate()
    patients = hospital.patients.all()
    appointments = Appointment.objects.filter(patient__hospital=hospital)
    return json_response({
        'name': hospital.name,
        'address': hospital.address,
        'phone': hospital.phone,
        'patient_count': patients.count(),
        'doctor_count': hospital.doctors.filter(role='doctor').count(),
        'appointment_count': appointments.count(),
        'appointments_today': appointments.filter(date=today).count(),
        'medical_record_count': sum(p.consultations.count() + p.reports.count() for p in patients),
    })


@csrf_exempt
def hospital_profile(request):
    hospital = _organization(request)
    if not hospital:
        return json_response({'error': 'Hospital profile is not configured.'}, status=404)
    if request.method == 'GET':
        return json_response({'name': hospital.name, 'address': hospital.address, 'phone': hospital.phone})
    if request.method not in ('PUT', 'PATCH'):
        return HttpResponseNotAllowed(['GET', 'PUT', 'PATCH'])
    data = parse_body(request)
    name = data.get('name', hospital.name)
    address = data.get('address', hospital.address)
    phone = data.get('phone', hospital.phone)
    if not isinstance(name, str) or not name.strip() or len(name) > 180:
        return json_response({'error': {'name': ['Enter an organization name up to 180 characters.']}}, status=400)
    if not isinstance(address, str) or len(address) > 255 or not isinstance(phone, str) or len(phone) > 30:
        return json_response({'error': 'Address or phone number is too long.'}, status=400)
    hospital.name, hospital.address, hospital.phone = name.strip(), address.strip(), phone.strip()
    hospital.save(update_fields=['name', 'address', 'phone'])
    hospital.profile.title = hospital.name
    hospital.profile.phone = hospital.phone
    hospital.profile.save(update_fields=['title', 'phone'])
    return json_response({'name': hospital.name, 'address': hospital.address, 'phone': hospital.phone})


def hospital_doctors(request):
    hospital = _organization(request)
    if not hospital:
        return json_response({'error': 'Hospital profile is not configured.'}, status=404)
    doctors = hospital.doctors.filter(role='doctor').order_by('title')
    return json_response([{**doctor.to_dict(), 'assigned_patients_count': hospital.patients.filter(assigned_doctor=doctor).count(), 'appointments_count': Appointment.objects.filter(patient__hospital=hospital, doctor=doctor).count()} for doctor in doctors])


@csrf_exempt
def hospital_patients(request):
    hospital = _organization(request)
    if not hospital:
        return json_response({'error': 'Hospital profile is not configured.'}, status=404)
    if request.method == 'GET':
        q = request.GET.get('q', '').strip()
        patients = hospital.patients.select_related('assigned_doctor').all()
        if q:
            patients = patients.filter(Q(name__icontains=q) | Q(patient_id__icontains=q) | Q(phone__icontains=q))
        return json_response([patient_payload(patient, get_request_user(request)) for patient in patients.order_by('-created_at')])
    if request.method != 'POST':
        return HttpResponseNotAllowed(['GET', 'POST'])
    serializer = PatientRegistrationSerializer(data=parse_body(request))
    if not serializer.is_valid():
        return json_response({'error': serializer.errors}, status=400)
    data = serializer.validated_data
    doctor = None
    doctor_id = data.get('doctor_id')
    if doctor_id:
        doctor = hospital.doctors.filter(id=doctor_id, role='doctor').first()
        if not doctor:
            return json_response({'error': 'Choose a doctor registered with this hospital.'}, status=400)
    next_number = (Patient.objects.order_by('-id').values_list('id', flat=True).first() or 0) + 2081
    patient_id = f'PT-{next_number}'
    while Patient.objects.filter(patient_id=patient_id).exists():
        next_number += 1
        patient_id = f'PT-{next_number}'
    patient = Patient.objects.create(
        patient_id=patient_id, hospital=hospital, name=data['name'].strip(), age=data['age'],
        gender=data['gender'], phone=data.get('phone', ''), email=data.get('email', ''),
        address=data.get('address', ''), condition=data.get('condition', ''), blood_group=data.get('blood_group', ''),
        emergency_contact=data.get('emergency_contact', ''), allergies=data.get('allergies', ''),
        assigned_doctor=doctor, assigned_at=timezone.now() if doctor else None,
    )
    if doctor:
        DoctorAssignment.objects.create(patient=patient, doctor=doctor, assigned_by=get_request_user(request), status='Active', notes='Registered by hospital')
    return json_response(patient_payload(patient, get_request_user(request)), status=201)


def hospital_appointments(request):
    hospital = _organization(request)
    if not hospital:
        return json_response({'error': 'Hospital profile is not configured.'}, status=404)
    q = request.GET.get('q', '').strip()
    appointments = Appointment.objects.filter(patient__hospital=hospital).select_related('patient', 'doctor')
    if q:
        appointments = appointments.filter(Q(patient__name__icontains=q) | Q(doctor__title__icontains=q) | Q(detail__icontains=q))
    return json_response([item.to_dict() for item in appointments.order_by('-date', 'time')])


def hospital_patient_records(request, patient_id):
    hospital = _organization(request)
    patient = hospital.patients.filter(patient_id=patient_id).first() if hospital else None
    if not patient:
        return json_response({'error': 'Patient record not found for this hospital.'}, status=404)
    record_audit(request, 'READ_HOSPITAL_PATIENT_RECORDS', 'Patient', patient.patient_id, patient)
    return json_response({
        'patient': patient_payload(patient, get_request_user(request)),
        'consultations': [item.to_dict() for item in patient.consultations.order_by('-consultation_date')],
        'prescriptions': [item.to_dict() for item in patient.prescriptions.order_by('-created_at')],
        'reports': [{'id': item.id, 'title': item.title, 'report_type': item.report_type, 'recorded_at': item.recorded_at.isoformat()} for item in patient.reports.order_by('-recorded_at')],
    })
