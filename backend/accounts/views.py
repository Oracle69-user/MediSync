from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework_simplejwt.tokens import RefreshToken
from hospital.models import Patient, UserProfile
from hospital.serializers import PatientAccountRegistrationSerializer
from hospital.api.common import json_response, get_request_user, parse_body
from hospital.api.common import receptionist_hospital


@csrf_exempt
def auth_login(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    
    data = parse_body(request)
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        return json_response({'error': 'Username and password are required.'}, status=400)
    from django.contrib.auth import authenticate
    user = authenticate(username=username, password=password)
    if not user or not user.is_active:
        return json_response({'error': 'Invalid username or password.'}, status=401)
    try:
        profile = user.profile
    except UserProfile.DoesNotExist:
        return json_response({'error': 'User profile is not configured.'}, status=403)
    requested_role = data.get('role')
    if requested_role and requested_role != profile.role:
        return json_response({'error': 'These credentials do not belong to the selected portal.'}, status=403)
    refresh = RefreshToken.for_user(user)
    return json_response({
        'token': str(refresh.access_token),
        'access': str(refresh.access_token),
        'refresh': str(refresh),
        'user': profile.to_dict()
    })


def auth_me(request):
    user = get_request_user(request)
    if not user:
        return json_response({'error': 'Not authenticated'}, status=401)
    return json_response(user.to_dict())


@csrf_exempt
def auth_logout(request):
    data = parse_body(request)
    try:
        token = RefreshToken(data.get('refresh', ''))
        if str(token.get('user_id')) != str(request.user.id):
            return json_response({'error': 'Refresh token does not belong to this account.'}, status=403)
        token.blacklist()
    except Exception:
        return json_response({'error': 'Invalid or expired refresh token.'}, status=400)
    return json_response({'message': 'Signed out.'})


@csrf_exempt
def patient_register(request):
    data = parse_body(request)
    serializer = PatientAccountRegistrationSerializer(data=data)
    if not serializer.is_valid():
        return json_response({'error': serializer.errors}, status=400)
    data = serializer.validated_data
    username, password, name, age = data['username'], data['password'], data['name'], data['age']
    try:
        validate_password(password, User(username=username, email=data.get('email', '')))
    except ValidationError as exc:
        return json_response({'error': {'password': list(exc.messages)}}, status=400)
    if User.objects.filter(username=username).exists():
        return json_response({'error': 'That username is already in use.'}, status=400)
    try:
        with transaction.atomic():
            account = User.objects.create_user(username=username, password=password, email=data.get('email', ''))
            profile = UserProfile.objects.create(user=account, role='patient', title=name, department='Patient')
            last_patient = Patient.objects.order_by('-id').first()
            next_id = 2082 if not last_patient else 2081 + last_patient.id
            patient = Patient.objects.create(
                user=account, patient_id=f"PT-{next_id}", name=name, age=age,
                gender=data.get('gender', 'Other'), phone=data.get('phone', ''),
                email=data.get('email', ''), address=data.get('address', ''),
            )
    except Exception:
        return json_response({'error': 'Unable to create patient account.'}, status=400)
    refresh = RefreshToken.for_user(account)
    return json_response({'token': str(refresh.access_token), 'refresh': str(refresh), 'user': profile.to_dict(), 'patient_id': patient.patient_id}, status=201)


def list_users(request):
    # This endpoint exists for staff pickers; never expose patient profiles.
    # Receptionists may only see doctors attached to their own hospital.
    actor = get_request_user(request)
    if not actor or actor.role not in {'doctor', 'receptionist'}:
        return json_response({'error': 'Not authorized.'}, status=403)
    qs = UserProfile.objects.filter(role='doctor')
    if actor.role == 'receptionist':
        hospital = receptionist_hospital(actor)
        if not hospital:
            return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
        qs = qs.filter(hospitals=hospital)
    return json_response([u.to_dict() for u in qs])


def list_doctors(request):
    profile = get_request_user(request)
    if profile and profile.role == 'receptionist':
        hospital = receptionist_hospital(profile)
        if not hospital:
            return json_response({'error': 'Receptionist is not assigned to a hospital.'}, status=403)
        doctors = hospital.doctors.filter(role='doctor')
    else:
        doctors = UserProfile.objects.filter(role='doctor')
    result = []
    for doc in doctors:
        d = doc.to_dict()
        d['assigned_patients_count'] = doc.assigned_patients.count()
        today_appts = doc.appointments.filter(date=timezone.now().date()).count()
        d['today_appointments_count'] = today_appts
        result.append(d)
    return json_response(result)
