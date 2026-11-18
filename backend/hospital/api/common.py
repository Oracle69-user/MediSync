import json

from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from hospital.models import Appointment, AuditLog, HospitalOrganization, PatientConsent, UserProfile


def json_response(data, status=200):
    return JsonResponse(data, safe=False, status=status, json_dumps_params={'indent': 2})


def get_request_user(request):
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        return getattr(user, 'profile', None)
    return None


def parse_body(request):
    if hasattr(request, 'data'):
        try:
            payload = request.data
            if isinstance(payload, dict):
                return payload
        except Exception:
            pass
    if request.body:
        try:
            return json.loads(request.body.decode('utf-8'))
        except Exception:
            return {}
    return {}


def patient_accessible_by_doctor(patient, profile):
    return bool(
        patient.assigned_doctor_id == profile.id
        or patient.appointments.filter(doctor=profile).exclude(status__in=['Cancelled', 'No Show']).exists()
        or PatientConsent.objects.filter(patient=patient, granted_to=profile, revoked_at__isnull=True)
          .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).exists()
    )


def patient_assigned_or_consented_for_doctor(patient, profile):
    """Require an explicit receptionist assignment or current patient consent to start care."""
    return bool(
        patient.assigned_doctor_id == profile.id
        or PatientConsent.objects.filter(patient=patient, granted_to=profile, revoked_at__isnull=True)
          .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).exists()
    )


def patient_has_active_doctor_session(patient, profile):
    return bool(
        patient.care_sessions.filter(doctor=profile, ended_at__isnull=True).exists()
        or Appointment.objects.filter(patient=patient, doctor=profile, status='In Progress').exists()
    )


def receptionist_hospital(profile):
    if not profile or profile.role != 'receptionist':
        return None
    return HospitalOrganization.objects.filter(receptionists=profile).first()


def record_audit(request, action, resource_type, resource_id='', patient=None):
    profile = get_request_user(request)
    if profile:
        AuditLog.objects.create(
            actor=profile, patient=patient, action=action, resource_type=resource_type,
            resource_id=str(resource_id), ip_address=request.META.get('REMOTE_ADDR')
        )


def patient_payload(patient, profile):
    payload = patient.to_dict()
    if profile and profile.role == 'receptionist':
        pending = patient.assignment_history.filter(status='Pending').select_related('doctor').order_by('-assigned_at').first()
        payload['pending_doctor'] = pending.doctor.title if pending else None
        for field in ('address', 'condition', 'blood_group', 'emergency_contact', 'allergies'):
            payload.pop(field, None)
    return payload


def assignment_payload(assignment, profile):
    payload = assignment.to_dict()
    if profile and profile.role == 'receptionist':
        payload.pop('notes', None)
    return payload


def appointment_payload(appointment, profile):
    payload = appointment.to_dict()
    if profile and profile.role == 'receptionist':
        # Reception needs scheduling data only; free-text appointment notes can
        # contain clinical details and stay out of every receptionist response.
        payload.pop('notes', None)
    return payload
