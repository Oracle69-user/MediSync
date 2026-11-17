import secrets
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta

class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('receptionist', 'Receptionist'),
        ('doctor', 'Doctor'),
        ('pharmacist', 'Pharmacy Staff'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='receptionist')
    title = models.CharField(max_length=150) # e.g. Dr. Emily Morgan
    specialization = models.CharField(max_length=100, blank=True, default='General Practice')
    department = models.CharField(max_length=100, blank=True, default='General Medicine')
    phone = models.CharField(max_length=30, blank=True)
    avatar_initials = models.CharField(max_length=5, blank=True, default='EM')
    avatar_tone = models.CharField(max_length=20, blank=True, default='green') # green, rose, peach, lavender, blue, yellow
    is_available = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.title} ({self.get_role_display()})"

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.user.username,
            'title': self.title,
            'role': self.role,
            'specialization': self.specialization,
            'department': self.department,
            'phone': self.phone,
            'avatar_initials': self.avatar_initials,
            'avatar_tone': self.avatar_tone,
            'is_available': self.is_available,
        }


class AuthToken(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='auth_tokens')
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def generate(cls, user):
        token_key = secrets.token_hex(32)
        return cls.objects.create(key=token_key, user=user)


class Patient(models.Model):
    patient_id = models.CharField(max_length=20, unique=True) # e.g. PT-2081
    name = models.CharField(max_length=150)
    initials = models.CharField(max_length=5, blank=True)
    tone = models.CharField(max_length=20, default='green')
    age = models.IntegerField()
    gender = models.CharField(max_length=20) # Female, Male, Other
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    condition = models.CharField(max_length=200, blank=True) # Primary complaint/condition
    blood_group = models.CharField(max_length=10, blank=True)
    emergency_contact = models.CharField(max_length=100, blank=True)
    allergies = models.TextField(blank=True)
    assigned_doctor = models.ForeignKey(
        UserProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_patients'
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.initials and self.name:
            parts = self.name.strip().split()
            self.initials = ''.join([p[0].upper() for p in parts[:2]])
        super().save(*args, **kwargs)

    def to_dict(self):
        last_visit_obj = self.appointments.order_by('-date', '-created_at').first()
        last_visit_str = "None"
        if last_visit_obj:
            last_visit_str = f"{last_visit_obj.date.strftime('%b %d, %Y')} · {last_visit_obj.time}"
        elif self.created_at:
            last_visit_str = self.created_at.strftime('%b %d, %Y')

        return {
            'id': self.patient_id,
            'pk': self.id,
            'name': self.name,
            'initials': self.initials,
            'tone': self.tone,
            'age': self.age,
            'gender': self.gender,
            'phone': self.phone,
            'email': self.email,
            'address': self.address,
            'condition': self.condition,
            'blood_group': self.blood_group,
            'emergency_contact': self.emergency_contact,
            'allergies': self.allergies,
            'lastVisit': last_visit_str,
            'assigned_doctor': self.assigned_doctor.to_dict() if self.assigned_doctor else None,
            'assigned_at': self.assigned_at.isoformat() if self.assigned_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class DoctorAssignment(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='assignment_history')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='patient_assignments')
    assigned_by = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='assignments_made')
    status = models.CharField(max_length=30, default='Active') # Active, Reassigned, Completed
    notes = models.TextField(blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    def to_dict(self):
        return {
            'id': self.id,
            'patient_id': self.patient.patient_id,
            'patient_name': self.patient.name,
            'doctor': self.doctor.to_dict(),
            'assigned_by': self.assigned_by.title if self.assigned_by else None,
            'status': self.status,
            'notes': self.notes,
            'assigned_at': self.assigned_at.isoformat(),
        }


class Appointment(models.Model):
    STATUS_CHOICES = [
        ('Waiting', 'Waiting'),
        ('In progress', 'In progress'),
        ('Confirmed', 'Confirmed'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='appointments')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='appointments')
    date = models.DateField(default=timezone.now)
    time = models.CharField(max_length=20) # e.g. "09:40 AM"
    detail = models.CharField(max_length=200, blank=True)
    visit_type = models.CharField(max_length=50, default='Consultation')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='Confirmed')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def to_dict(self):
        return {
            'id': self.id,
            'patient': self.patient.name,
            'patient_id': self.patient.patient_id,
            'patient_pk': self.patient.id,
            'initials': self.patient.initials,
            'tone': self.patient.tone,
            'doctor': self.doctor.title,
            'doctor_id': self.doctor.id,
            'date': self.date.strftime('%Y-%m-%d'),
            'time': self.time,
            'detail': self.detail or f"{self.visit_type} · {self.doctor.specialization}",
            'visit_type': self.visit_type,
            'status': self.status,
            'notes': self.notes,
            'created_at': self.created_at.isoformat(),
        }


class Consultation(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='consultations')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='consultations')
    appointment = models.ForeignKey(Appointment, null=True, blank=True, on_delete=models.SET_NULL, related_name='consultations')
    consultation_date = models.DateTimeField(default=timezone.now)
    symptoms = models.TextField(blank=True)
    diagnosis = models.TextField()
    treatment = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    vitals = models.JSONField(default=dict, blank=True) # e.g. {"bp": "120/80", "pulse": "72", "temp": "98.6"}
    created_at = models.DateTimeField(auto_now_add=True)

    def to_dict(self):
        return {
            'id': self.id,
            'patient_id': self.patient.patient_id,
            'patient_name': self.patient.name,
            'doctor': self.doctor.title,
            'doctor_id': self.doctor.id,
            'doctor_specialization': self.doctor.specialization,
            'consultation_date': self.consultation_date.isoformat(),
            'formatted_date': self.consultation_date.strftime('%b %d, %Y, %I:%M %p'),
            'symptoms': self.symptoms,
            'diagnosis': self.diagnosis,
            'treatment': self.treatment,
            'notes': self.notes,
            'vitals': self.vitals,
            'prescriptions': [p.to_dict() for p in self.prescriptions.all()],
            'created_at': self.created_at.isoformat(),
        }


class Medicine(models.Model):
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=100) # Antibiotics, Cardiovascular, Diabetes, Allergy, Analgesics
    detail = models.CharField(max_length=150, blank=True) # e.g. "500mg · Capsules"
    description = models.TextField(blank=True)
    dosage_form = models.CharField(max_length=50, blank=True, default='Tablets')
    strength = models.CharField(max_length=50, blank=True)
    stock = models.IntegerField(default=0)
    min_threshold = models.IntegerField(default=40)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    expiry_date = models.DateField()
    batch_number = models.CharField(max_length=50, blank=True)
    supplier = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_expired(self):
        return self.expiry_date < timezone.now().date()

    @property
    def is_nearing_expiry(self):
        today = timezone.now().date()
        return today <= self.expiry_date <= today + timedelta(days=30)

    @property
    def status_label(self):
        if self.is_expired:
            return 'Expired'
        if self.stock <= 0:
            return 'Out of stock'
        if self.stock <= self.min_threshold:
            return 'Low stock'
        return 'In stock'

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'detail': self.detail or f"{self.strength} · {self.dosage_form}".strip(' ·'),
            'description': self.description,
            'dosage_form': self.dosage_form,
            'strength': self.strength,
            'stock': self.stock,
            'min_threshold': self.min_threshold,
            'unit_price': float(self.unit_price),
            'price': f"${self.unit_price:.2f}",
            'expiry_date': self.expiry_date.strftime('%Y-%m-%d'),
            'batch_number': self.batch_number,
            'supplier': self.supplier,
            'status': self.status_label,
            'is_expired': self.is_expired,
            'is_nearing_expiry': self.is_nearing_expiry,
            'created_at': self.created_at.isoformat(),
        }


class StockTransaction(models.Model):
    TRANSACTION_TYPES = [
        ('RESTOCK', 'Stock Addition / Restock'),
        ('DISPENSED', 'Prescription Dispensed'),
        ('ADJUSTMENT', 'Inventory Adjustment'),
        ('EXPIRED_REMOVAL', 'Expired Stock Removal'),
    ]

    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=30, choices=TRANSACTION_TYPES)
    quantity_changed = models.IntegerField() # positive for addition, negative for deduction
    balance_after = models.IntegerField()
    reference = models.CharField(max_length=120, blank=True) # e.g. "Prescription RX-2025-001" or "PO-9912"
    user = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine.id,
            'medicine_name': self.medicine.name,
            'transaction_type': self.transaction_type,
            'quantity_changed': self.quantity_changed,
            'balance_after': self.balance_after,
            'reference': self.reference,
            'user': self.user.title if self.user else 'System',
            'notes': self.notes,
            'created_at': self.created_at.strftime('%b %d, %Y, %I:%M %p'),
        }


class Prescription(models.Model):
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Dispensed', 'Dispensed'),
        ('Partially Dispensed', 'Partially Dispensed'),
        ('Cancelled', 'Cancelled'),
    ]

    prescription_number = models.CharField(max_length=30, unique=True)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='prescriptions')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='prescriptions')
    consultation = models.ForeignKey(Consultation, null=True, blank=True, on_delete=models.SET_NULL, related_name='prescriptions')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='Pending')
    notes = models.TextField(blank=True)
    dispensed_at = models.DateTimeField(null=True, blank=True)
    dispensed_by = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='dispensed_prescriptions')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def to_dict(self):
        return {
            'id': self.id,
            'prescription_number': self.prescription_number,
            'patient_id': self.patient.patient_id,
            'patient_name': self.patient.name,
            'patient_initials': self.patient.initials,
            'patient_tone': self.patient.tone,
            'doctor_name': self.doctor.title,
            'doctor_specialization': self.doctor.specialization,
            'consultation_id': self.consultation.id if self.consultation else None,
            'status': self.status,
            'notes': self.notes,
            'items': [item.to_dict() for item in self.items.all()],
            'dispensed_at': self.dispensed_at.isoformat() if self.dispensed_at else None,
            'dispensed_by': self.dispensed_by.title if self.dispensed_by else None,
            'created_at': self.created_at.isoformat(),
            'formatted_date': self.created_at.strftime('%b %d, %Y, %I:%M %p'),
        }


class PrescriptionItem(models.Model):
    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='prescription_items')
    dosage = models.CharField(max_length=100) # e.g. "500mg"
    frequency = models.CharField(max_length=100) # e.g. "1 capsule, 3 times daily"
    duration = models.CharField(max_length=100) # e.g. "7 days"
    quantity_prescribed = models.IntegerField(default=1)
    quantity_dispensed = models.IntegerField(default=0)
    instructions = models.TextField(blank=True)

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine.id,
            'medicine_name': self.medicine.name,
            'medicine_category': self.medicine.category,
            'dosage': self.dosage,
            'frequency': self.frequency,
            'duration': self.duration,
            'quantity_prescribed': self.quantity_prescribed,
            'quantity_dispensed': self.quantity_dispensed,
            'instructions': self.instructions,
            'current_stock': self.medicine.stock,
            'is_available': self.medicine.stock >= self.quantity_prescribed,
        }
