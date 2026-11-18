from django.contrib.auth.models import User
from django.db import transaction
from datetime import timedelta
from rest_framework import serializers
from django.utils import timezone
from .models import *

class StaffSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username')
    email = serializers.EmailField(source='user.email', required=False, allow_blank=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    password = serializers.CharField(write_only=True, required=False, min_length=10)
    class Meta:
        model = StaffProfile
        fields = ['id','username','email','display_name','role','department','department_name','phone','is_active','specialization','license_number','password']
    @transaction.atomic
    def create(self, validated_data):
        user_data = validated_data.pop('user', {})
        password = validated_data.pop('password', None)
        if not password: raise serializers.ValidationError({'password':'A password of at least 10 characters is required.'})
        user = User.objects.create_user(username=user_data['username'], email=user_data.get('email',''), password=password)
        return StaffProfile.objects.create(user=user, **validated_data)
    @transaction.atomic
    def update(self, instance, validated_data):
        user_data = validated_data.pop('user', {})
        password = validated_data.pop('password', None)
        for key,value in validated_data.items(): setattr(instance,key,value)
        if user_data.get('email') is not None: instance.user.email=user_data['email']; instance.user.save(update_fields=['email'])
        if password: instance.user.set_password(password); instance.user.save(update_fields=['password'])
        instance.save(); return instance

class PatientSerializer(serializers.ModelSerializer):
    age = serializers.IntegerField(read_only=True)
    class Meta:
        model = Patient
        fields = '__all__'
        read_only_fields = ['patient_id','user','created_at','updated_at']
    def get_fields(self):
        fields=super().get_fields()
        role=getattr(getattr(self.context.get('request'),'user',None),'hms_profile',None)
        role=role.role if role else None
        if role in ('pharmacist','billing','lab_tech'):
            allowed={'id','patient_id','full_name','phone','email','created_at'}
            return {key:value for key,value in fields.items() if key in allowed}
        if role=='receptionist':
            fields.pop('allergies',None); fields.pop('medical_history',None)
        if role=='patient':
            for key in ('allergies','medical_history','blood_group','patient_id','user'):
                if key in fields: fields[key].read_only=True
        return fields

class DoctorScheduleSerializer(serializers.ModelSerializer):
    doctor_name = serializers.CharField(source='doctor.display_name', read_only=True)
    department_name = serializers.CharField(source='doctor.department.name', read_only=True)
    class Meta: model=DoctorSchedule; fields='__all__'

class AppointmentSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source='patient.full_name', read_only=True)
    doctor_name = serializers.CharField(source='doctor.display_name', read_only=True)
    patient_identifier = serializers.CharField(source='patient.patient_id', read_only=True)
    class Meta:
        model=Appointment; fields='__all__'; read_only_fields=['appointment_id','token_number','checked_in_at','created_at','updated_at']
    def validate(self, attrs):
        doctor=attrs.get('doctor',getattr(self.instance,'doctor',None)); starts=attrs.get('starts_at',getattr(self.instance,'starts_at',None))
        patient=attrs.get('patient',getattr(self.instance,'patient',None))
        if doctor and (doctor.role!='doctor' or not doctor.is_active): raise serializers.ValidationError({'doctor':'Choose an active doctor.'})
        if patient and patient.user and self.context['request'].user.hms_profile.role=='patient' and patient.user_id!=self.context['request'].user.id:
            raise serializers.ValidationError({'patient':'You can only book for your own patient record.'})
        if doctor and starts:
            matching=DoctorSchedule.objects.filter(doctor=doctor,weekday=starts.weekday(),is_available=True,start_time__lte=starts.time(),end_time__gt=starts.time())
            if DoctorSchedule.objects.filter(doctor=doctor).exists() and not matching.exists():
                raise serializers.ValidationError({'starts_at':'The doctor is not scheduled at this time.'})
            slot_minutes=matching.first().slot_minutes if matching.exists() else 30
            conflicts=Appointment.objects.filter(doctor=doctor,starts_at__lt=starts+timedelta(minutes=slot_minutes),starts_at__gt=starts-timedelta(minutes=slot_minutes)).exclude(status__in=['cancelled','no_show'])
            if self.instance: conflicts=conflicts.exclude(pk=self.instance.pk)
            if conflicts.exists(): raise serializers.ValidationError({'starts_at':'This doctor already has an appointment at that time.'})
        return attrs

class PrescriptionItemSerializer(serializers.ModelSerializer):
    medicine_name=serializers.CharField(source='medicine.name',read_only=True)
    class Meta: model=PrescriptionItem; fields='__all__'; read_only_fields=['quantity_dispensed']
class PrescriptionSerializer(serializers.ModelSerializer):
    items=PrescriptionItemSerializer(many=True,read_only=True)
    patient_name=serializers.CharField(source='patient.full_name',read_only=True)
    doctor_name=serializers.CharField(source='doctor.display_name',read_only=True)
    class Meta: model=Prescription; fields='__all__'

class MedicineSerializer(serializers.ModelSerializer):
    quantity_available=serializers.IntegerField(read_only=True)
    supplier_name=serializers.CharField(source='supplier.name',read_only=True)
    class Meta: model=Medicine; fields='__all__'

class LabRequestSerializer(serializers.ModelSerializer):
    patient_name=serializers.CharField(source='patient.full_name',read_only=True)
    test_name=serializers.CharField(source='test.name',read_only=True)
    result=serializers.SerializerMethodField()
    class Meta: model=LabRequest; fields='__all__'; read_only_fields=['request_id','sample_collected_at']
    def get_result(self,obj):
        if not hasattr(obj,'result'): return None
        return {'id':obj.result.id,'result_text':obj.result.result_text,'verified_at':obj.result.verified_at,'document':obj.result.document.url if obj.result.document else None}

class LabResultSerializer(serializers.ModelSerializer):
    class Meta: model=LabResult; fields='__all__'; read_only_fields=['entered_by','verified_by','verified_at']

class AdmissionSerializer(serializers.ModelSerializer):
    patient_name=serializers.CharField(source='patient.full_name',read_only=True)
    bed_label=serializers.CharField(source='bed.bed_number',read_only=True)
    attending_doctor_name=serializers.CharField(source='attending_doctor.display_name',read_only=True)
    class Meta: model=Admission; fields='__all__'; read_only_fields=['admission_id','admitted_at','discharged_at','status']; extra_kwargs={'attending_doctor':{'required':False}}
    def validate_bed(self,value):
        if value.status!='available': raise serializers.ValidationError('This bed is not available.')
        return value

class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta: model=InvoiceItem; fields='__all__'; read_only_fields=['invoice','amount']
class InvoiceSerializer(serializers.ModelSerializer):
    items=InvoiceItemSerializer(many=True,read_only=True)
    payments=serializers.SerializerMethodField()
    patient_name=serializers.CharField(source='patient.full_name',read_only=True)
    balance_due=serializers.DecimalField(max_digits=12,decimal_places=2,read_only=True)
    paid_amount=serializers.DecimalField(max_digits=12,decimal_places=2,read_only=True)
    class Meta: model=Invoice; fields='__all__'; read_only_fields=['invoice_id','status','created_by','subtotal','total','paid_amount','balance_due','payments']
    def get_payments(self,obj): return [{'receipt_id':p.receipt_id,'amount':p.amount,'method':p.method,'paid_at':p.paid_at} for p in obj.payments.all()]

class PaymentSerializer(serializers.ModelSerializer):
    class Meta: model=Payment; fields='__all__'; read_only_fields=['receipt_id','received_by','paid_at']
    def validate(self,attrs):
        invoice=attrs.get('invoice'); amount=attrs.get('amount')
        if invoice and amount and (amount<=0 or amount>invoice.balance_due): raise serializers.ValidationError({'amount':'Payment must be positive and no greater than the remaining balance.'})
        return attrs

def serializer_for(model):
    return type(f'{model.__name__}Serializer',(serializers.ModelSerializer,),{'Meta':type('Meta',(),{'model':model,'fields':'__all__'})})
