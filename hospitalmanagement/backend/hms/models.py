import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from .fields import EncryptedTextField

def new_appointment_id(): return f'APT-{uuid.uuid4().hex[:10].upper()}'
def new_prescription_id(): return f'RX-{uuid.uuid4().hex[:10].upper()}'
def new_lab_request_id(): return f'LAB-{uuid.uuid4().hex[:10].upper()}'
def new_admission_id(): return f'ADM-{uuid.uuid4().hex[:10].upper()}'
def new_invoice_id(): return f'INV-{uuid.uuid4().hex[:10].upper()}'
def new_receipt_id(): return f'RCT-{uuid.uuid4().hex[:10].upper()}'
def new_emergency_case_id(): return f'ER-{uuid.uuid4().hex[:10].upper()}'

class Timestamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta: abstract = True

class Department(Timestamped):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=12, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class StaffProfile(Timestamped):
    ROLES = [('admin','Administrator'),('receptionist','Receptionist'),('doctor','Doctor'),('nurse','Nurse'),('pharmacist','Pharmacist'),('lab_tech','Laboratory Technician'),('billing','Billing & Accounts'),('patient','Patient')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hms_profile')
    role = models.CharField(max_length=20, choices=ROLES)
    display_name = models.CharField(max_length=150)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name='staff')
    phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    specialization = models.CharField(max_length=120, blank=True)
    license_number = models.CharField(max_length=80, blank=True)
    def __str__(self): return f'{self.display_name} ({self.role})'

class Patient(Timestamped):
    GENDERS = [('female','Female'),('male','Male'),('other','Other'),('undisclosed','Prefer not to say')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='patient_record')
    patient_id = models.CharField(max_length=20, unique=True, db_index=True)
    full_name = models.CharField(max_length=160)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=GENDERS, default='undisclosed')
    phone = models.CharField(max_length=30, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    address = EncryptedTextField(blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    blood_group = models.CharField(max_length=5, blank=True)
    allergies = EncryptedTextField(blank=True)
    medical_history = EncryptedTextField(blank=True)
    is_active = models.BooleanField(default=True)
    @property
    def age(self):
        if not self.date_of_birth: return None
        today = timezone.localdate()
        return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
    def __str__(self): return f'{self.patient_id} — {self.full_name}'

class DoctorSchedule(Timestamped):
    WEEKDAYS = [(i, name) for i, name in enumerate(['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'])]
    doctor = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='schedules')
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(default=20)
    is_available = models.BooleanField(default=True)
    class Meta: constraints = [models.UniqueConstraint(fields=['doctor','weekday','start_time'], name='unique_doctor_schedule_start')]

class Appointment(Timestamped):
    STATUSES = [('scheduled','Scheduled'),('checked_in','Checked in'),('in_progress','In progress'),('completed','Completed'),('cancelled','Cancelled'),('no_show','No show')]
    PRIORITIES = [('routine','Routine'),('urgent','Urgent'),('emergency','Emergency')]
    appointment_id = models.CharField(max_length=24, unique=True, default=new_appointment_id)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='appointments')
    doctor = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='appointments')
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name='appointments')
    starts_at = models.DateTimeField(db_index=True)
    reason = models.CharField(max_length=220, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default='scheduled', db_index=True)
    priority = models.CharField(max_length=16, choices=PRIORITIES, default='routine')
    token_number = models.PositiveIntegerField(null=True, blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    class Meta: ordering = ['starts_at']; indexes = [models.Index(fields=['doctor','starts_at','status'])]
    def save(self, *args, **kwargs):
        if not self.appointment_id: self.appointment_id = f'APT-{uuid.uuid4().hex[:10].upper()}'
        super().save(*args, **kwargs)

class Consultation(Timestamped):
    appointment = models.OneToOneField(Appointment, null=True, blank=True, on_delete=models.SET_NULL, related_name='consultation')
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='consultations')
    doctor = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='consultations')
    chief_complaint = EncryptedTextField(blank=True)
    symptoms = EncryptedTextField(blank=True)
    observations = EncryptedTextField(blank=True)
    diagnosis = EncryptedTextField()
    treatment_plan = EncryptedTextField(blank=True)
    notes = EncryptedTextField(blank=True)
    completed_at = models.DateTimeField(default=timezone.now)

class Diagnosis(Timestamped):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='diagnoses')
    code = models.CharField(max_length=30, blank=True)
    description = models.CharField(max_length=240)
    is_primary = models.BooleanField(default=False)

class Prescription(Timestamped):
    STATUSES = [('pending','Pending'),('partially_dispensed','Partially dispensed'),('dispensed','Dispensed'),('cancelled','Cancelled')]
    prescription_id = models.CharField(max_length=24, unique=True, default=new_prescription_id)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='prescriptions')
    doctor = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='prescriptions')
    consultation = models.ForeignKey(Consultation, null=True, blank=True, on_delete=models.SET_NULL, related_name='prescriptions')
    status = models.CharField(max_length=24, choices=STATUSES, default='pending', db_index=True)
    notes = models.TextField(blank=True)
    dispensed_at = models.DateTimeField(null=True, blank=True)
    dispensed_by = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='dispensed_prescriptions')
    class Meta: ordering=['-created_at']
    def save(self, *args, **kwargs):
        if not self.prescription_id: self.prescription_id = f'RX-{uuid.uuid4().hex[:10].upper()}'
        super().save(*args, **kwargs)

class Supplier(Timestamped):
    name = models.CharField(max_length=180, unique=True)
    contact_person = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class Medicine(Timestamped):
    name = models.CharField(max_length=160, db_index=True)
    generic_name = models.CharField(max_length=160, blank=True)
    brand_name = models.CharField(max_length=160, blank=True)
    category = models.CharField(max_length=100)
    manufacturer = models.CharField(max_length=160, blank=True)
    reorder_level = models.PositiveIntegerField(default=10)
    unit_price = models.DecimalField(max_digits=11, decimal_places=2, default=0)
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name='medicines')
    is_active = models.BooleanField(default=True)
    @property
    def quantity_available(self): return self.batches.filter(expiry_date__gte=timezone.localdate(), status='active').aggregate(total=models.Sum('quantity_available'))['total'] or 0
    def __str__(self): return self.name

class MedicineBatch(Timestamped):
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='batches')
    batch_number = models.CharField(max_length=100)
    expiry_date = models.DateField(db_index=True)
    quantity_received = models.PositiveIntegerField()
    quantity_available = models.PositiveIntegerField()
    purchase_price = models.DecimalField(max_digits=11, decimal_places=2)
    selling_price = models.DecimalField(max_digits=11, decimal_places=2)
    status = models.CharField(max_length=16, choices=[('active','Active'),('quarantine','Quarantine'),('expired','Expired'),('depleted','Depleted')], default='active')
    class Meta: constraints = [models.UniqueConstraint(fields=['medicine','batch_number'], name='unique_medicine_batch')]

class PrescriptionItem(Timestamped):
    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='prescription_items')
    dosage = models.CharField(max_length=120)
    frequency = models.CharField(max_length=120)
    duration = models.CharField(max_length=120)
    quantity_prescribed = models.PositiveIntegerField()
    quantity_dispensed = models.PositiveIntegerField(default=0)
    instructions = models.TextField(blank=True)

class InventoryTransaction(Timestamped):
    TYPES = [('purchase','Purchase'),('dispense','Dispense'),('adjustment','Adjustment'),('expired','Expired removal'),('return','Return')]
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='transactions')
    batch = models.ForeignKey(MedicineBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name='transactions')
    transaction_type = models.CharField(max_length=20, choices=TYPES)
    quantity_change = models.IntegerField()
    balance_after = models.PositiveIntegerField()
    reference = models.CharField(max_length=100, blank=True)
    performed_by = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL)

class LabTest(Timestamped):
    name = models.CharField(max_length=140, unique=True)
    category = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=11, decimal_places=2, default=0)
    turnaround_hours = models.PositiveSmallIntegerField(default=24)
    is_active = models.BooleanField(default=True)

class LabRequest(Timestamped):
    STATUSES = [('requested','Requested'),('sample_collected','Sample collected'),('processing','Processing'),('completed','Completed'),('verified','Verified'),('cancelled','Cancelled')]
    request_id = models.CharField(max_length=24, unique=True, default=new_lab_request_id)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='lab_requests')
    test = models.ForeignKey(LabTest, on_delete=models.PROTECT, related_name='requests')
    doctor = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='lab_requests')
    consultation = models.ForeignKey(Consultation, null=True, blank=True, on_delete=models.SET_NULL, related_name='lab_requests')
    status = models.CharField(max_length=20, choices=STATUSES, default='requested', db_index=True)
    priority = models.CharField(max_length=16, choices=[('routine','Routine'),('urgent','Urgent')], default='routine')
    sample_collected_at = models.DateTimeField(null=True, blank=True)
    class Meta: ordering = ['priority','created_at']

class LabResult(Timestamped):
    request = models.OneToOneField(LabRequest, on_delete=models.CASCADE, related_name='result')
    result_text = EncryptedTextField()
    document = models.FileField(upload_to='lab-results/%Y/%m/', null=True, blank=True)
    entered_by = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='entered_lab_results')
    verified_by = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='verified_lab_results')
    verified_at = models.DateTimeField(null=True, blank=True)

class Ward(Timestamped):
    name = models.CharField(max_length=100, unique=True)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL)
    ward_type = models.CharField(max_length=60, default='General')
    is_active = models.BooleanField(default=True)

class Room(Timestamped):
    ward = models.ForeignKey(Ward, on_delete=models.PROTECT, related_name='rooms')
    room_number = models.CharField(max_length=30)
    class Meta: constraints = [models.UniqueConstraint(fields=['ward','room_number'], name='unique_ward_room')]

class Bed(Timestamped):
    STATUSES = [('available','Available'),('occupied','Occupied'),('maintenance','Maintenance')]
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name='beds')
    bed_number = models.CharField(max_length=30)
    status = models.CharField(max_length=16, choices=STATUSES, default='available', db_index=True)
    class Meta: constraints = [models.UniqueConstraint(fields=['room','bed_number'], name='unique_room_bed')]

class Admission(Timestamped):
    STATUSES = [('admitted','Admitted'),('transferred','Transferred'),('discharged','Discharged')]
    admission_id = models.CharField(max_length=24, unique=True, default=new_admission_id)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='admissions')
    attending_doctor = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='admissions')
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT, related_name='admissions')
    admitted_at = models.DateTimeField(default=timezone.now)
    discharged_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default='admitted', db_index=True)

class NursingNote(Timestamped):
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='nursing_notes')
    admission = models.ForeignKey(Admission, null=True, blank=True, on_delete=models.SET_NULL, related_name='nursing_notes')
    nurse = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='nursing_notes')
    note = EncryptedTextField()

class Vital(Timestamped):
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='vitals')
    admission = models.ForeignKey(Admission, null=True, blank=True, on_delete=models.SET_NULL, related_name='vitals')
    recorded_by = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='vitals')
    blood_pressure = models.CharField(max_length=20, blank=True)
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    pulse_rate = models.PositiveSmallIntegerField(null=True, blank=True)
    respiratory_rate = models.PositiveSmallIntegerField(null=True, blank=True)
    oxygen_saturation = models.PositiveSmallIntegerField(null=True, blank=True)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

class CareTask(Timestamped):
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='care_tasks')
    admission = models.ForeignKey(Admission, null=True, blank=True, on_delete=models.SET_NULL, related_name='care_tasks')
    title = models.CharField(max_length=180)
    details = models.TextField(blank=True)
    due_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='care_tasks')
    completed_at = models.DateTimeField(null=True, blank=True)

class HospitalService(Timestamped):
    name = models.CharField(max_length=160, unique=True)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL)
    price = models.DecimalField(max_digits=11, decimal_places=2)
    is_active = models.BooleanField(default=True)

class Invoice(Timestamped):
    STATUSES = [('unpaid','Unpaid'),('partially_paid','Partially paid'),('paid','Paid'),('void','Void')]
    invoice_id = models.CharField(max_length=24, unique=True, default=new_invoice_id)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='invoices')
    created_by = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='invoices_created')
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUSES, default='unpaid', db_index=True)
    due_at = models.DateField(null=True, blank=True)
    @property
    def paid_amount(self): return self.payments.aggregate(total=models.Sum('amount'))['total'] or 0
    @property
    def balance_due(self): return max(self.total - self.paid_amount, 0)

class InvoiceItem(Timestamped):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    description = models.CharField(max_length=220)
    category = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=11, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    source_type = models.CharField(max_length=30, blank=True)
    source_id = models.CharField(max_length=40, blank=True)

class Payment(Timestamped):
    METHODS = [('cash','Cash'),('card','Card'),('online','Online'),('insurance','Insurance'),('bank_transfer','Bank transfer')]
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='payments')
    receipt_id = models.CharField(max_length=24, unique=True, default=new_receipt_id)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHODS)
    received_by = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='payments_received')
    paid_at = models.DateTimeField(default=timezone.now)

class Discharge(Timestamped):
    admission = models.OneToOneField(Admission, on_delete=models.PROTECT, related_name='discharge')
    discharged_by = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='discharges')
    summary = EncryptedTextField(blank=True)
    follow_up = EncryptedTextField(blank=True)
    discharged_at = models.DateTimeField(default=timezone.now)

class EmergencyCase(Timestamped):
    STATUSES = [('waiting','Waiting'),('triaged','Triaged'),('in_care','In care'),('admitted','Admitted'),('discharged','Discharged')]
    case_id = models.CharField(max_length=24, unique=True, default=new_emergency_case_id)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='emergency_cases')
    priority = models.CharField(max_length=16, choices=[('critical','Critical'),('urgent','Urgent'),('routine','Routine')], default='urgent')
    initial_assessment = EncryptedTextField(blank=True)
    assigned_doctor = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='emergency_cases')
    status = models.CharField(max_length=16, choices=STATUSES, default='waiting')

class Notification(Timestamped):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hms_notifications')
    title = models.CharField(max_length=180)
    message = models.TextField()
    read_at = models.DateTimeField(null=True, blank=True)
    link = models.CharField(max_length=240, blank=True)

class AuditLog(models.Model):
    actor = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_events')
    action = models.CharField(max_length=100, db_index=True)
    resource_type = models.CharField(max_length=100)
    resource_id = models.CharField(max_length=60, blank=True)
    patient = models.ForeignKey(Patient, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_events')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

