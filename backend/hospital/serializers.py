from rest_framework import serializers
from decimal import Decimal, InvalidOperation
from .models import Patient, Medicine


class PatientRegistrationSerializer(serializers.ModelSerializer):
    doctor_id = serializers.IntegerField(required=False, allow_null=True)

    def to_internal_value(self, data):
        if data.get('doctor_id') == '':
            data = data.copy()
            data['doctor_id'] = None
        return super().to_internal_value(data)

    class Meta:
        model = Patient
        fields = ('name', 'age', 'gender', 'phone', 'email', 'address', 'condition', 'blood_group', 'emergency_contact', 'allergies', 'doctor_id')

    def validate_age(self, value):
        if value < 0 or value > 130:
            raise serializers.ValidationError('Age must be between 0 and 130.')
        return value


class MedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Medicine
        fields = ('id', 'name', 'category', 'detail', 'description', 'dosage_form', 'strength', 'stock', 'min_threshold', 'unit_price', 'expiry_date', 'batch_number', 'supplier')

    def validate_stock(self, value):
        if value < 0:
            raise serializers.ValidationError('Stock cannot be negative.')
        return value

    def validate_min_threshold(self, value):
        if value < 0:
            raise serializers.ValidationError('Minimum stock threshold cannot be negative.')
        return value

    def validate_unit_price(self, value):
        try:
            price = Decimal(value)
        except (InvalidOperation, TypeError, ValueError):
            raise serializers.ValidationError('Unit price must be a valid nonnegative amount.')
        if not price.is_finite() or price < 0:
            raise serializers.ValidationError('Unit price must be a valid nonnegative amount.')
        return price


class PatientAccountRegistrationSerializer(serializers.Serializer):
    username = serializers.RegexField(r'^[\w.@+-]+$', max_length=150)
    password = serializers.CharField(min_length=10, write_only=True)
    name = serializers.CharField(max_length=150)
    age = serializers.IntegerField(min_value=1, max_value=130)
    gender = serializers.ChoiceField(choices=['Female', 'Male', 'Other'])
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)


class AppointmentInputSerializer(serializers.Serializer):
    patient_id = serializers.CharField()
    doctor_id = serializers.IntegerField(required=False, allow_null=True)
    date = serializers.DateField()
    time = serializers.TimeField()
    reason = serializers.CharField(max_length=50, required=False, default='Consultation')
    detail = serializers.CharField(max_length=200, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=['Normal', 'Urgent'], required=False, default='Normal')

    def validate_date(self, value):
        from django.utils import timezone
        if value < timezone.localdate():
            raise serializers.ValidationError('Appointments cannot be booked in the past.')
        return value


class AppointmentUpdateInputSerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    time = serializers.TimeField(required=False)
    doctor_id = serializers.IntegerField(required=False)
    reason = serializers.CharField(max_length=50, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=['Normal', 'Urgent'], required=False)
    status = serializers.ChoiceField(choices=['Requested', 'Scheduled', 'Confirmed', 'In Progress', 'Completed', 'Cancelled', 'No Show'], required=False)

    def validate_date(self, value):
        from django.utils import timezone
        if value < timezone.localdate():
            raise serializers.ValidationError('Appointments cannot be rescheduled in the past.')
        return value


class PrescriptionItemInputSerializer(serializers.Serializer):
    medicine_id = serializers.CharField(required=False, allow_blank=True)
    medicine_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    dosage = serializers.CharField(max_length=100, required=False, default='1 tablet')
    frequency = serializers.CharField(max_length=100, required=False, default='Once daily')
    duration = serializers.CharField(max_length=100, required=False, default='7 days')
    quantity = serializers.IntegerField(required=False, min_value=1, default=10)
    quantity_prescribed = serializers.IntegerField(required=False, min_value=1)
    instructions = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        medicine_id = str(attrs.get('medicine_id', '')).strip()
        if medicine_id:
            if medicine_id.isdigit():
                attrs['medicine_id'] = int(medicine_id)
            else:
                if not attrs.get('medicine_name'):
                    attrs['medicine_name'] = medicine_id
                attrs.pop('medicine_id', None)
        if attrs.get('medicine_name') is not None:
            attrs['medicine_name'] = attrs['medicine_name'].strip()
        if not attrs.get('medicine_id') and not attrs.get('medicine_name'):
            raise serializers.ValidationError('Enter a medicine name.')
        return attrs


class ConsultationInputSerializer(serializers.Serializer):
    patient_id = serializers.CharField()
    appointment_id = serializers.IntegerField(required=False, allow_null=True)
    session_id = serializers.IntegerField(required=False)
    diagnosis = serializers.CharField()
    symptoms = serializers.CharField(required=False, allow_blank=True)
    treatment = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    vitals = serializers.DictField(required=False, default=dict)
    prescription_notes = serializers.CharField(required=False, allow_blank=True)
    prescriptions = PrescriptionItemInputSerializer(many=True, required=False, default=list)


class PrescriptionInputSerializer(serializers.Serializer):
    patient_id = serializers.CharField()
    session_id = serializers.IntegerField()
    prescription_id = serializers.IntegerField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    items = PrescriptionItemInputSerializer(many=True, allow_empty=False)
