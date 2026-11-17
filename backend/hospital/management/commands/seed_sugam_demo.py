"""Safely replace marked/verified demo patients with one synthetic Sugam record."""
from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from hospital.models import (
    LabResult, Medicine, Patient, PatientAllergy, PatientCondition,
    Prescription, PrescriptionItem, Consultation, UserProfile, HospitalOrganization,
)


PATIENT_ID = 'PT-SUGAM-001'
PHONE = '9749402295'
SEED_FIXTURES = {
    'PT-2081': ('Olivia Rhye', '+1 (555) 789-0123'),
    'PT-2079': ('Phoenix Baker', '+1 (555) 890-1234'),
    'PT-2078': ('Lana Steiner', '+1 (555) 901-2345'),
    'PT-2077': ('Demi Wilkinson', '+1 (555) 012-3456'),
    'PT-2075': ('Candice Wu', '+1 (555) 123-7890'),
    'PT-2072': ('Natali Craig', '+1 (555) 234-8901'),
}

CONDITIONS = [
    ('Hypertension', date(2025, 1, 14)),
    ('Hypothyroidism', date(2025, 3, 10)),
    ('Type 2 Diabetes Mellitus', date(2025, 4, 16)),
    ('Dyslipidemia', date(2025, 6, 20)),
]

VISITS = [
    (date(2025, 1, 14), 'Hypertension', 'Follow-up for elevated blood pressure.', 'Blood pressure 152/96 mmHg at initial synthetic visit.', {'bp': '152/96', 'pulse': '82'}),
    (date(2025, 3, 10), 'Hypothyroidism', 'Review of abnormal thyroid laboratory results.', 'Synthetic TSH and Free T4 results documented; no allergy history entered.', {'bp': '146/92', 'pulse': '78'}),
    (date(2025, 4, 16), 'Type 2 Diabetes Mellitus', 'Review of elevated fasting glucose and HbA1c.', 'Synthetic laboratory results documented for longitudinal demonstration.', {'bp': '144/90', 'pulse': '80'}),
    (date(2025, 6, 20), 'Dyslipidemia', 'Review of elevated cholesterol and triglycerides.', 'Synthetic lipid results documented for longitudinal demonstration.', {'bp': '140/88', 'pulse': '76'}),
    (date(2025, 9, 18), 'Chronic condition follow-up', 'Follow-up of blood pressure, thyroid, glucose, and lipids.', 'Measurements improved from earlier synthetic results; glucose and lipid values remain above the listed reference ranges.', {'bp': '138/86', 'pulse': '74'}),
    (date(2026, 2, 10), 'Chronic condition follow-up', 'Longitudinal review of chronic condition measurements.', 'TSH and Free T4 are within the listed ranges. HbA1c, fasting glucose, LDL, and triglycerides remain above their listed reference ranges.', {'bp': '132/82', 'pulse': '72'}),
    (date(2026, 10, 20), 'Chronic condition follow-up', 'Most recent synthetic review of measurements and laboratory trends.', 'Blood pressure is lower than at the initial visit. Thyroid values remain within listed ranges; HbA1c, fasting glucose, LDL, and triglycerides remain above listed reference ranges.', {'bp': '128/80', 'pulse': '70'}),
]

LAB_PANELS = [
    (date(2025, 3, 10), [
        ('TSH', '8.2', 'mIU/L', '0.4–4.0', 'High'),
        ('Free T4', '0.7', 'ng/dL', '0.8–1.8', 'Low'),
    ]),
    (date(2025, 4, 16), [
        ('HbA1c', '7.8', '%', '<5.7', 'High'),
        ('Fasting blood glucose', '158', 'mg/dL', '70–99', 'High'),
    ]),
    (date(2025, 6, 20), [
        ('Total cholesterol', '248', 'mg/dL', '<200', 'High'),
        ('LDL', '160', 'mg/dL', '<100', 'High'),
        ('HDL', '38', 'mg/dL', '>40', 'Low'),
        ('Triglycerides', '230', 'mg/dL', '<150', 'High'),
    ]),
    (date(2025, 9, 18), [
        ('TSH', '4.8', 'mIU/L', '0.4–4.0', 'High'),
        ('Free T4', '0.9', 'ng/dL', '0.8–1.8', 'Normal'),
        ('HbA1c', '7.1', '%', '<5.7', 'High'),
        ('Fasting blood glucose', '142', 'mg/dL', '70–99', 'High'),
        ('Total cholesterol', '218', 'mg/dL', '<200', 'High'),
        ('LDL', '138', 'mg/dL', '<100', 'High'),
        ('HDL', '40', 'mg/dL', '>40', 'Low'),
        ('Triglycerides', '210', 'mg/dL', '<150', 'High'),
    ]),
    (date(2026, 2, 10), [
        ('TSH', '3.6', 'mIU/L', '0.4–4.0', 'Normal'),
        ('Free T4', '1.0', 'ng/dL', '0.8–1.8', 'Normal'),
        ('HbA1c', '6.9', '%', '<5.7', 'High'),
        ('Fasting blood glucose', '129', 'mg/dL', '70–99', 'High'),
        ('Total cholesterol', '208', 'mg/dL', '<200', 'High'),
        ('LDL', '125', 'mg/dL', '<100', 'High'),
        ('HDL', '41', 'mg/dL', '>40', 'Normal'),
        ('Triglycerides', '190', 'mg/dL', '<150', 'High'),
    ]),
    (date(2026, 10, 20), [
        ('TSH', '2.9', 'mIU/L', '0.4–4.0', 'Normal'),
        ('Free T4', '1.1', 'ng/dL', '0.8–1.8', 'Normal'),
        ('HbA1c', '6.7', '%', '<5.7', 'High'),
        ('Fasting blood glucose', '122', 'mg/dL', '70–99', 'High'),
        ('Total cholesterol', '198', 'mg/dL', '<200', 'Normal'),
        ('LDL', '118', 'mg/dL', '<100', 'High'),
        ('HDL', '43', 'mg/dL', '>40', 'Normal'),
        ('Triglycerides', '180', 'mg/dL', '<150', 'High'),
    ]),
]

MEDICATIONS = [
    ('Amlodipine', 'Cardiovascular', '5 mg', 'Once daily', date(2025, 1, 14), 'Hypertension'),
    ('Levothyroxine', 'Thyroid', '50 mcg', 'Once daily', date(2025, 3, 10), 'Hypothyroidism'),
    ('Metformin', 'Diabetes', '500 mg', 'Twice daily', date(2025, 4, 16), 'Type 2 diabetes'),
    ('Atorvastatin', 'Cardiovascular', '10 mg', 'Once daily', date(2025, 6, 20), 'Dyslipidemia'),
]


class Command(BaseCommand):
    help = 'Dry-run by default; with --apply, remove verified demo patients and seed one synthetic Sugam history.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Apply the verified synthetic cleanup and seed Sugam.')

    def handle(self, *args, **options):
        fixtures = self._verified_legacy_fixtures()
        marked = list(Patient.objects.filter(is_synthetic=True).exclude(patient_id=PATIENT_ID))
        candidates = {patient.pk: patient for patient in [*fixtures, *marked]}
        self.stdout.write(f'Verified legacy fixture patients: {len(fixtures)}')
        self.stdout.write(f'Other explicitly marked synthetic patients to remove: {len(marked)}')
        self.stdout.write(f'Total synthetic patient records selected: {len(candidates)}')
        existing = Patient.objects.filter(patient_id=PATIENT_ID).first()
        if existing and (not existing.is_synthetic or existing.phone != PHONE or existing.name != 'Sugam'):
            raise CommandError(f'{PATIENT_ID} is already occupied by a record that does not match the synthetic Sugam fixture; no data was changed.')
        duplicate_phone = Patient.objects.filter(phone=PHONE).exclude(patient_id=PATIENT_ID).first()
        if duplicate_phone:
            raise CommandError('The requested demo phone is already attached to another patient; no data was changed.')
        organization = HospitalOrganization.objects.order_by('id').first()
        if not organization:
            raise CommandError('Create a hospital organization and receptionist assignment before seeding the receptionist demo patient; no data was changed.')
        doctor = organization.doctors.filter(role='doctor').order_by('id').first()
        if not doctor:
            doctor = UserProfile.objects.filter(role='doctor').order_by('id').first()
        if not doctor:
            raise CommandError('Create a doctor account before seeding synthetic consultations; no data was changed.')
        if not options['apply']:
            self.stdout.write(self.style.WARNING('Dry run only. Re-run with --apply to perform this cleanup and create Sugam.'))
            return

        with transaction.atomic():
            for patient in candidates.values():
                if patient.patient_id == PATIENT_ID:
                    continue
                patient.delete()
            patient, _ = Patient.objects.update_or_create(
                patient_id=PATIENT_ID,
                defaults={
                    'name': 'Sugam', 'age': 52, 'gender': 'Male', 'phone': PHONE,
                    'email': '', 'address': '',
                    'condition': 'Synthetic demonstration history; see documented condition records.',
                    'blood_group': '', 'emergency_contact': '', 'allergies': '',
                    'hospital': organization, 'assigned_doctor': None, 'assigned_at': None, 'is_synthetic': True,
                },
            )
            PatientAllergy.objects.filter(patient=patient).delete()
            self._seed_conditions(patient)
            self._seed_visits(patient, doctor)
            self._seed_labs(patient)
            self._seed_medications(patient, doctor)
        self.stdout.write(self.style.SUCCESS('Synthetic data seeded: one patient, Sugam (PT-SUGAM-001).'))

    def _verified_legacy_fixtures(self):
        verified = []
        for patient_id, (name, phone) in SEED_FIXTURES.items():
            patient = Patient.objects.filter(patient_id=patient_id, name=name, phone=phone, user__isnull=True).first()
            if patient:
                verified.append(patient)
        return verified

    @staticmethod
    def _stamp(day):
        value = datetime.combine(day, time(9, 0))
        return timezone.make_aware(value, timezone.get_current_timezone())

    def _seed_conditions(self, patient):
        for name, day in CONDITIONS:
            PatientCondition.objects.update_or_create(
                patient=patient, source_ref=f'synthetic:condition:{name}',
                defaults={'name': name, 'status': 'Active', 'recorded_at': self._stamp(day), 'notes': 'Synthetic demonstration record; not a clinical recommendation.'},
            )

    def _seed_visits(self, patient, doctor):
        for day, diagnosis, symptoms, notes, vitals in VISITS:
            Consultation.objects.update_or_create(
                patient=patient, doctor=doctor, consultation_date=self._stamp(day),
                defaults={
                    'symptoms': symptoms,
                    'diagnosis': diagnosis,
                    'treatment': 'Synthetic historical record only; no treatment recommendation.',
                    'notes': f'[SYNTHETIC DEMO] {notes}',
                    'vitals': vitals,
                },
            )

    def _seed_labs(self, patient):
        for panel_date, values in LAB_PANELS:
            for analyte, value, unit, reference_range, flag in values:
                source_ref = f'synthetic:lab:{analyte.lower().replace(" ", "-")}:{panel_date.isoformat()}'
                LabResult.objects.update_or_create(
                    patient=patient, source_ref=source_ref,
                    defaults={
                        'analyte': analyte, 'value': value, 'unit': unit,
                        'reference_range': reference_range, 'flag': flag,
                        'measured_at': self._stamp(panel_date),
                    },
                )

    def _seed_medications(self, patient, doctor):
        consultations_by_date = {visit.consultation_date.date(): visit for visit in patient.consultations.all()}
        for name, category, strength, frequency, start_date, purpose in MEDICATIONS:
            medicine, _ = Medicine.objects.get_or_create(
                name__iexact=name,
                defaults={
                    'name': name, 'category': category, 'detail': f'{strength} · synthetic demo only',
                    'description': 'Synthetic history catalog item. Do not dispense or treat as a recommendation.',
                    'dosage_form': 'Tablet', 'strength': strength, 'stock': 0,
                    'min_threshold': 0, 'unit_price': 0,
                    'expiry_date': date.today() + timedelta(days=365 * 5),
                    'batch_number': f'SYN-{name[:8].upper()}',
                },
            )
            consultation = consultations_by_date.get(start_date)
            prescription_number = f'RX-SYN-{name[:8].upper()}-001'
            prescription, _ = Prescription.objects.update_or_create(
                prescription_number=prescription_number,
                defaults={
                    'patient': patient, 'doctor': doctor, 'consultation': consultation,
                    'status': 'Dispensed', 'notes': f'[SYNTHETIC DEMO] Historical medication record for {purpose}; not a prescription or treatment recommendation.',
                },
            )
            PrescriptionItem.objects.update_or_create(
                prescription=prescription, medicine=medicine,
                defaults={
                    'dosage': strength, 'frequency': frequency, 'duration': 'Ongoing (synthetic history)',
                    'quantity_prescribed': 1, 'quantity_dispensed': 0,
                    'instructions': '[SYNTHETIC DEMO] For software demonstration only.',
                    'lifecycle_status': 'Active', 'start_date': start_date, 'end_date': None,
                },
            )
