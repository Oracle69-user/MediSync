from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from .fields import EncryptedTextField

class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('receptionist', 'Receptionist'),
        ('doctor', 'Doctor'),
        ('pharmacist', 'Pharmacy Staff'),
        ('patient', 'Patient'),
        ('hospital', 'Hospital'),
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
        data = {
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
        if self.role == 'patient':
            patient_record = getattr(self.user, 'patient_record', None)
            data['patient_id'] = patient_record.patient_id if patient_record else None
        return data


class Patient(models.Model):
    user = models.OneToOneField(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='patient_record')
    patient_id = models.CharField(max_length=20, unique=True) # e.g. PT-2081
    name = models.CharField(max_length=150)
    initials = models.CharField(max_length=5, blank=True)
    tone = models.CharField(max_length=20, default='green')
    age = models.IntegerField()
    gender = models.CharField(max_length=20) # Female, Male, Other
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = EncryptedTextField(blank=True)
    condition = EncryptedTextField(blank=True) # Latest reported condition; encrypted at rest
    blood_group = models.CharField(max_length=10, blank=True)
    emergency_contact = EncryptedTextField(blank=True)
    allergies = EncryptedTextField(blank=True)
    is_synthetic = models.BooleanField(default=False, db_index=True)
    assigned_doctor = models.ForeignKey(
        UserProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_patients'
    )
    hospital = models.ForeignKey('HospitalOrganization', null=True, blank=True, on_delete=models.SET_NULL, related_name='patients')
    assigned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(age__gte=0, age__lte=130), name='patient_age_valid')]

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
            'is_synthetic': self.is_synthetic,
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
            'is_synthetic': self.patient.is_synthetic,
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
        ('Requested', 'Requested'),
        ('Scheduled', 'Scheduled'),
        ('Confirmed', 'Confirmed'),
        ('In Progress', 'In Progress'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
        ('No Show', 'No Show'),
    ]
    PRIORITY_CHOICES = [('Normal', 'Normal'), ('Urgent', 'Urgent')]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='appointments')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='appointments')
    date = models.DateField(default=timezone.now)
    time = models.CharField(max_length=20) # e.g. "09:40 AM"
    detail = models.CharField(max_length=200, blank=True)
    visit_type = models.CharField(max_length=50, default='Consultation')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='Scheduled')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='Normal')
    notes = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def appointment_code(self):
        return f"APT-{self.pk:06d}" if self.pk else None

    def to_dict(self):
        return {
            'id': self.id,
            'is_synthetic': self.patient.is_synthetic,
            'appointment_id': self.appointment_code,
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
            'priority': self.priority,
            'notes': self.notes,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'created_at': self.created_at.isoformat(),
        }


class PatientCareSession(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='care_sessions')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='care_sessions')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['patient', 'doctor'], condition=models.Q(ended_at__isnull=True),
            name='uniq_open_care_session_patient_doctor',
        )]

    def to_dict(self):
        return {
            'id': self.id,
            'patient_id': self.patient.patient_id,
            'doctor_id': self.doctor_id,
            'started_at': self.started_at.isoformat(),
            'ended_at': self.ended_at.isoformat() if self.ended_at else None,
        }


class Consultation(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='consultations')
    doctor = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='consultations')
    appointment = models.ForeignKey(Appointment, null=True, blank=True, on_delete=models.SET_NULL, related_name='consultations')
    consultation_date = models.DateTimeField(default=timezone.now)
    symptoms = EncryptedTextField(blank=True)
    diagnosis = EncryptedTextField()
    treatment = EncryptedTextField(blank=True)
    notes = EncryptedTextField(blank=True)
    vitals = models.JSONField(default=dict, blank=True) # e.g. {"bp": "120/80", "pulse": "72", "temp": "98.6"}
    created_at = models.DateTimeField(auto_now_add=True)

    def to_dict(self):
        return {
            'id': self.id,
            'is_synthetic': self.patient.is_synthetic,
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
    pharmacy = models.ForeignKey('Pharmacy', null=True, blank=True, on_delete=models.PROTECT, related_name='inventory')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(stock__gte=0), name='medicine_stock_nonnegative'),
            models.CheckConstraint(condition=models.Q(min_threshold__gte=0), name='medicine_threshold_nonnegative'),
            models.CheckConstraint(condition=models.Q(unit_price__gte=0), name='medicine_price_nonnegative'),
        ]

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
        ('SALE', 'Point of Sale'),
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
            'is_synthetic': self.patient.is_synthetic,
            'prescription_number': self.prescription_number,
            'patient_id': self.patient.patient_id,
            'patient_name': self.patient.name,
            'patient_initials': self.patient.initials,
            'patient_tone': self.patient.tone,
            'doctor_name': self.doctor.title,
            'doctor_id': self.doctor_id,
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
    LIFECYCLE_CHOICES = [
        ('Active', 'Active'),
        ('Discontinued', 'Discontinued'),
        ('Expired', 'Expired'),
        ('Historical', 'Historical'),
    ]

    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='prescription_items')
    dosage = models.CharField(max_length=100) # e.g. "500mg"
    frequency = models.CharField(max_length=100) # e.g. "1 capsule, 3 times daily"
    duration = models.CharField(max_length=100) # e.g. "7 days"
    quantity_prescribed = models.PositiveIntegerField(default=1)
    quantity_dispensed = models.PositiveIntegerField(default=0)
    instructions = models.TextField(blank=True)
    lifecycle_status = models.CharField(max_length=20, choices=LIFECYCLE_CHOICES, default='Historical')
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity_prescribed__gt=0), name='rx_item_quantity_positive'),
            models.CheckConstraint(condition=models.Q(quantity_dispensed__lte=models.F('quantity_prescribed')), name='rx_item_dispensed_within_prescribed'),
        ]

    def to_dict(self):
        from django.utils import timezone
        lifecycle = self.lifecycle_status
        if lifecycle == 'Active' and self.end_date and self.end_date < timezone.localdate():
            lifecycle = 'Expired'
        return {
            'id': self.id,
            'is_synthetic': self.prescription.patient.is_synthetic,
            'medicine_id': self.medicine.id,
            'medicine_name': self.medicine.name,
            'medicine_category': self.medicine.category,
            'dosage': self.dosage,
            'frequency': self.frequency,
            'duration': self.duration,
            'lifecycle_status': lifecycle,
            'start_date': self.start_date.isoformat() if self.start_date else None,
            'end_date': self.end_date.isoformat() if self.end_date else None,
            'is_current': lifecycle == 'Active' and (self.start_date is None or self.start_date <= timezone.localdate()),
            'quantity_prescribed': self.quantity_prescribed,
            'quantity_dispensed': self.quantity_dispensed,
            'instructions': self.instructions,
            'current_stock': self.medicine.stock,
            'is_available': self.medicine.stock >= max(0, self.quantity_prescribed - self.quantity_dispensed),
        }


class Pharmacy(models.Model):
    name = models.CharField(max_length=150)
    license_number = models.CharField(max_length=80, unique=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class HospitalOrganization(models.Model):
    """Organization identity attached to a hospital-role account."""
    profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE, related_name='hospital_organization')
    doctors = models.ManyToManyField(UserProfile, blank=True, related_name='hospitals')
    receptionists = models.ManyToManyField(UserProfile, blank=True, related_name='reception_hospitals')
    name = models.CharField(max_length=180)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class PatientConsent(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='consents')
    granted_to = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='patient_consents')
    purpose = models.CharField(max_length=250)
    granted_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['patient', 'granted_to', 'purpose'], condition=models.Q(revoked_at__isnull=True), name='uniq_active_patient_consent')]

    @property
    def is_active(self):
        return self.revoked_at is None and (self.expires_at is None or self.expires_at > timezone.now())


class MedicalReport(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='reports')
    uploaded_by = models.ForeignKey(UserProfile, on_delete=models.PROTECT, related_name='uploaded_reports')
    title = models.CharField(max_length=180)
    report_type = models.CharField(max_length=80)
    storage_key = models.CharField(max_length=500)
    recorded_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)


class PatientCondition(models.Model):
    STATUS_CHOICES = [('Active', 'Active'), ('Resolved', 'Resolved'), ('Historical', 'Historical')]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='documented_conditions')
    name = EncryptedTextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    notes = EncryptedTextField(blank=True)
    source_ref = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PatientAllergy(models.Model):
    STATUS_CHOICES = [('Active', 'Active'), ('Resolved', 'Resolved'), ('Unknown', 'Unknown')]
    SEVERITY_CHOICES = [('Unknown', 'Unknown'), ('Mild', 'Mild'), ('Moderate', 'Moderate'), ('Severe', 'Severe')]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='documented_allergies')
    substance = EncryptedTextField()
    reaction = EncryptedTextField(blank=True)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='Unknown')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    source_ref = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LabResult(models.Model):
    FLAG_CHOICES = [('Unknown', 'Unknown'), ('Normal', 'Normal'), ('High', 'High'), ('Low', 'Low'), ('Abnormal', 'Abnormal')]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='lab_results')
    analyte = EncryptedTextField()
    value = EncryptedTextField()
    unit = EncryptedTextField(blank=True)
    reference_range = EncryptedTextField(blank=True)
    flag = models.CharField(max_length=20, choices=FLAG_CHOICES, default='Unknown')
    measured_at = models.DateTimeField(db_index=True)
    source_ref = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PatientRecordChunk(models.Model):
    """Encrypted, patient-partitioned RAG source chunk and optional dense vector."""
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='rag_chunks')
    content = EncryptedTextField()
    embedding = EncryptedTextField(blank=True, default='')
    patient_id_tag = models.CharField(max_length=20, db_index=True)
    record_date = models.DateField(db_index=True)
    document_type = models.CharField(max_length=80, db_index=True)
    department = models.CharField(max_length=100, blank=True)
    attending_physician = models.CharField(max_length=150, blank=True)
    source_name = models.CharField(max_length=255, blank=True)
    source_ref = models.CharField(max_length=100, blank=True)
    chunk_index = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(UserProfile, on_delete=models.PROTECT, related_name='rag_chunks_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['patient', 'record_date']), models.Index(fields=['patient', 'document_type'])]


class AuditLog(models.Model):
    actor = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_events')
    patient = models.ForeignKey(Patient, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_events')
    action = models.CharField(max_length=80)
    resource_type = models.CharField(max_length=80)
    resource_id = models.CharField(max_length=80, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class MedicinePurchase(models.Model):
    STATUS_CHOICES = [('Draft', 'Draft'), ('Received', 'Received'), ('Cancelled', 'Cancelled')]
    pharmacy = models.ForeignKey(Pharmacy, on_delete=models.PROTECT, related_name='purchases')
    created_by = models.ForeignKey(UserProfile, on_delete=models.PROTECT, related_name='medicine_purchases')
    reference = models.CharField(max_length=80, unique=True)
    supplier = models.CharField(max_length=150)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Draft')
    created_at = models.DateTimeField(auto_now_add=True)
    received_at = models.DateTimeField(null=True, blank=True)


class MedicinePurchaseItem(models.Model):
    purchase = models.ForeignKey(MedicinePurchase, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='purchase_items')
    quantity = models.PositiveIntegerField()
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)


class MedicineOrder(models.Model):
    STATUS_CHOICES = [('Pending', 'Pending'), ('Paid', 'Paid'), ('Fulfilled', 'Fulfilled'), ('Cancelled', 'Cancelled')]
    patient = models.ForeignKey(Patient, null=True, blank=True, on_delete=models.PROTECT, related_name='medicine_orders')
    customer_name = models.CharField(max_length=150, blank=True)
    pharmacy = models.ForeignKey(Pharmacy, on_delete=models.PROTECT, related_name='orders')
    prescription = models.ForeignKey(Prescription, null=True, blank=True, on_delete=models.PROTECT, related_name='orders')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    bill_number = models.CharField(max_length=40, unique=True, null=True, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    payment_method = models.CharField(max_length=20, default='Cash')
    due_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cashier = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='cashier_orders')
    created_at = models.DateTimeField(auto_now_add=True)


class MedicineOrderItem(models.Model):
    order = models.ForeignKey(MedicineOrder, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='order_items')
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)


class PharmacyPayment(models.Model):
    """Immutable payment entry for settling an order balance."""
    METHOD_CHOICES = [('Cash', 'Cash'), ('Card', 'Card'), ('Online', 'Online')]

    order = models.ForeignKey(MedicineOrder, on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    received_by = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='pharmacy_payments')
    received_at = models.DateTimeField(auto_now_add=True)


# ─────────────────────────────────────────────────────────────────────────────
# Batch-level Inventory, FIFO Dispensing & Smart Alert models
# ─────────────────────────────────────────────────────────────────────────────

class Supplier(models.Model):
    """External medicine supplier / distributor."""
    name = models.CharField(max_length=200)
    contact_person = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    license_number = models.CharField(max_length=80, unique=True, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    lead_time_days = models.SmallIntegerField(default=7)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'contact_person': self.contact_person,
            'email': self.email,
            'phone': self.phone,
            'address': self.address,
            'lead_time_days': self.lead_time_days,
            'is_active': self.is_active,
        }


class MedicineBatch(models.Model):
    """
    One physical batch of a medicine received from a supplier.
    quantity_on_hand is decremented atomically on each dispense.
    Sorted FEFO (earliest expiry first) by default.
    """
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('quarantine', 'Quarantine'),
        ('expired', 'Expired'),
        ('depleted', 'Depleted'),
    ]

    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name='batches')
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name='batches')
    batch_number = models.CharField(max_length=100)
    barcode = models.CharField(max_length=100, blank=True)
    manufacture_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField()
    received_date = models.DateField(auto_now_add=True)
    quantity_received = models.PositiveIntegerField()
    quantity_on_hand = models.PositiveIntegerField()
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    location = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    expiry_alert_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['expiry_date', 'created_at']  # FEFO default

    @property
    def days_to_expiry(self):
        return (self.expiry_date - timezone.now().date()).days

    @property
    def is_expired(self):
        return self.expiry_date < timezone.now().date()

    def __str__(self):
        return f"{self.medicine.name} · {self.batch_number} (qty={self.quantity_on_hand})"

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine.id,
            'medicine_name': self.medicine.name,
            'supplier': self.supplier.name if self.supplier else self.medicine.supplier,
            'batch_number': self.batch_number,
            'barcode': self.barcode,
            'manufacture_date': self.manufacture_date.strftime('%Y-%m-%d') if self.manufacture_date else None,
            'expiry_date': self.expiry_date.strftime('%Y-%m-%d'),
            'received_date': self.received_date.strftime('%Y-%m-%d'),
            'quantity_received': self.quantity_received,
            'quantity_on_hand': self.quantity_on_hand,
            'unit_cost': float(self.unit_cost),
            'selling_price': float(self.selling_price),
            'location': self.location,
            'status': self.status,
            'days_to_expiry': self.days_to_expiry,
            'is_expired': self.is_expired,
            'created_at': self.created_at.isoformat(),
        }


class ReorderRule(models.Model):
    """Per-medicine automatic reorder configuration."""
    medicine = models.OneToOneField(Medicine, on_delete=models.CASCADE, related_name='reorder_rule')
    preferred_supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name='reorder_rules')
    minimum_stock = models.PositiveIntegerField(default=20)
    reorder_quantity = models.PositiveIntegerField(default=100)
    auto_generate_po = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine.id,
            'medicine_name': self.medicine.name,
            'preferred_supplier': self.preferred_supplier.name if self.preferred_supplier else None,
            'minimum_stock': self.minimum_stock,
            'reorder_quantity': self.reorder_quantity,
            'auto_generate_po': self.auto_generate_po,
            'is_active': self.is_active,
        }


class InventoryAlert(models.Model):
    """
    System-generated alert for expiry, low stock, out-of-stock, or reorder events.
    Deduplication: one unresolved alert per (medicine, alert_type).
    """
    ALERT_TYPE_CHOICES = [
        ('EXPIRY_NEAR', 'Expiry Near'),
        ('EXPIRED', 'Expired'),
        ('LOW_STOCK', 'Low Stock'),
        ('OUT_OF_STOCK', 'Out of Stock'),
        ('REORDER_TRIGGERED', 'Reorder Triggered'),
    ]
    SEVERITY_CHOICES = [
        ('INFO', 'Info'),
        ('WARNING', 'Warning'),
        ('CRITICAL', 'Critical'),
    ]

    alert_type = models.CharField(max_length=30, choices=ALERT_TYPE_CHOICES)
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default='INFO')
    medicine = models.ForeignKey(Medicine, null=True, blank=True, on_delete=models.CASCADE, related_name='inventory_alerts')
    batch = models.ForeignKey(MedicineBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name='alerts')
    message = models.TextField()
    threshold_value = models.IntegerField(null=True, blank=True)  # days or qty
    is_read = models.BooleanField(default=False)
    is_resolved = models.BooleanField(default=False)
    resolved_by = models.ForeignKey(UserProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='resolved_alerts')
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def to_dict(self):
        return {
            'id': self.id,
            'alert_type': self.alert_type,
            'severity': self.severity,
            'medicine_id': self.medicine.id if self.medicine else None,
            'medicine_name': self.medicine.name if self.medicine else None,
            'batch_id': self.batch.id if self.batch else None,
            'batch_number': self.batch.batch_number if self.batch else None,
            'message': self.message,
            'threshold_value': self.threshold_value,
            'is_read': self.is_read,
            'is_resolved': self.is_resolved,
            'resolved_by': self.resolved_by.title if self.resolved_by else None,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
            'created_at': self.created_at.isoformat(),
            'created_at_formatted': self.created_at.strftime('%b %d, %Y, %I:%M %p'),
        }
