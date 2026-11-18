from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import transaction
import uuid
from django.utils.dateparse import parse_date
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Patient, StaffProfile

class LoginView(APIView):
    permission_classes=[AllowAny]
    def post(self,request):
        user=authenticate(username=request.data.get('username',''),password=request.data.get('password',''))
        if not user or not user.is_active or not hasattr(user,'hms_profile') or not user.hms_profile.is_active:
            return Response({'detail':'Invalid username or password.'},status=401)
        refresh=RefreshToken.for_user(user)
        profile=user.hms_profile
        patient=getattr(user,'patient_record',None)
        return Response({'access':str(refresh.access_token),'refresh':str(refresh),'user':{'id':profile.id,'username':user.username,'name':profile.display_name,'role':profile.role,'department':profile.department.name if profile.department else '', 'patient_id':patient.patient_id if patient else None}})

class LogoutView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request):
        try:
            token=RefreshToken(request.data['refresh'])
            if str(token.get('user_id'))!=str(request.user.id): return Response({'detail':'Refresh token does not belong to this account.'},status=403)
            token.blacklist()
        except Exception:
            return Response({'detail':'Refresh token is invalid or expired.'},status=400)
        return Response({'detail':'Signed out.'})

class MeView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        p=request.user.hms_profile
        patient=getattr(request.user,'patient_record',None)
        return Response({'id':p.id,'username':request.user.username,'name':p.display_name,'role':p.role,'department':p.department.name if p.department else '', 'patient_id':patient.patient_id if patient else None})

class RegisterPatientView(APIView):
    permission_classes=[AllowAny]
    @transaction.atomic
    def post(self,request):
        username=str(request.data.get('username','')).strip()
        password=str(request.data.get('password',''))
        name=str(request.data.get('full_name','')).strip()
        if len(username)<3 or len(password)<10 or not name:
            return Response({'detail':'Name, username (3+ characters), and password (10+ characters) are required.'},status=400)
        if User.objects.filter(username=username).exists(): return Response({'detail':'Username is already in use.'},status=400)
        raw_dob=request.data.get('date_of_birth')
        dob=parse_date(raw_dob) if raw_dob else None
        if raw_dob and not dob: return Response({'date_of_birth':'Use YYYY-MM-DD.'},status=400)
        user=User.objects.create_user(username=username,password=password,email=request.data.get('email',''))
        profile=StaffProfile.objects.create(user=user,role='patient',display_name=name)
        patient=Patient.objects.create(user=user,patient_id=f'PT-{uuid.uuid4().hex[:10].upper()}',full_name=name,date_of_birth=dob,gender=request.data.get('gender','undisclosed'),phone=request.data.get('phone',''),email=request.data.get('email',''))
        refresh=RefreshToken.for_user(user)
        return Response({'access':str(refresh.access_token),'refresh':str(refresh),'user':{'id':profile.id,'username':username,'name':name,'role':'patient','patient_id':patient.patient_id}},status=201)
