from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
import os

from hospital.models import (
    UserProfile, Patient, DoctorAssignment, Appointment,
    Consultation, Medicine, StockTransaction, Prescription, PrescriptionItem
)

class Command(BaseCommand):
    help = 'Seeds initial realistic healthcare management system database records'

    def handle(self, *args, **options):
        seed_password = os.environ.get('MEDISYNC_SEED_PASSWORD')
        if not seed_password or len(seed_password) < 12:
            raise CommandError('Set MEDISYNC_SEED_PASSWORD to a unique password of at least 12 characters before seeding demo staff.')
        self.stdout.write("Seeding healthcare database...")

        # 1. Seed Users & Profiles
        users_meta = [
            {
                'username': 'dr.morgan',
                'role': 'doctor',
                'title': 'Dr. Emily Morgan',
                'specialization': 'General practitioner',
                'department': 'General Medicine',
                'phone': '+1 (555) 234-5678',
                'avatar_initials': 'EM',
                'avatar_tone': 'green',
                'is_available': True,
            },
            {
                'username': 'dr.vance',
                'role': 'doctor',
                'title': 'Dr. Marcus Vance',
                'specialization': 'Cardiology Specialist',
                'department': 'Cardiology',
                'phone': '+1 (555) 345-6789',
                'avatar_initials': 'MV',
                'avatar_tone': 'blue',
                'is_available': True,
            },
            {
                'username': 'receptionist.alex',
                'role': 'receptionist',
                'title': 'Alex Rivera',
                'specialization': 'Front Desk Coordinator',
                'department': 'Reception & Patient Services',
                'phone': '+1 (555) 123-4567',
                'avatar_initials': 'AR',
                'avatar_tone': 'peach',
                'is_available': True,
            },
            {
                'username': 'pharma.sam',
                'role': 'pharmacist',
                'title': 'Sam Chen',
                'specialization': 'Chief Pharmacist',
                'department': 'Dispensary & Inventory',
                'phone': '+1 (555) 456-7890',
                'avatar_initials': 'SC',
                'avatar_tone': 'lavender',
                'is_available': True,
            },
        ]

        profiles = {}
        for u in users_meta:
            user_obj, _ = User.objects.get_or_create(username=u['username'], defaults={'email': f"{u['username']}@greenvalleymed.com"})
            user_obj.set_password(seed_password)
            user_obj.save()

            profile, _ = UserProfile.objects.update_or_create(
                user=user_obj,
                defaults={
                    'role': u['role'],
                    'title': u['title'],
                    'specialization': u['specialization'],
                    'department': u['department'],
                    'phone': u['phone'],
                    'avatar_initials': u['avatar_initials'],
                    'avatar_tone': u['avatar_tone'],
                    'is_available': u['is_available'],
                }
            )
            profiles[u['username']] = profile

        doc_morgan = profiles['dr.morgan']
        doc_vance = profiles['dr.vance']
        alex = profiles['receptionist.alex']
        sam = profiles['pharma.sam']

        # 2. Seed Medicines
        today = timezone.now().date()
        medicines_data = [
            {
                'name': 'Amoxicillin',
                'category': 'Antibiotics',
                'detail': '500mg · Capsules',
                'description': 'Broad-spectrum penicillin antibiotic used for bacterial infections.',
                'dosage_form': 'Capsules',
                'strength': '500mg',
                'stock': 240,
                'min_threshold': 40,
                'unit_price': Decimal('12.50'),
                'expiry_date': today + timedelta(days=480),
                'batch_number': 'B-AMX92',
                'supplier': 'Pfizer Healthcare',
            },
            {
                'name': 'Metformin',
                'category': 'Diabetes',
                'detail': '850mg · Tablets',
                'description': 'Oral antidiabetic medication for managing Type 2 diabetes.',
                'dosage_form': 'Tablets',
                'strength': '850mg',
                'stock': 184,
                'min_threshold': 40,
                'unit_price': Decimal('8.25'),
                'expiry_date': today + timedelta(days=620),
                'batch_number': 'B-MTF14',
                'supplier': 'Merck Pharmaceuticals',
            },
            {
                'name': 'Lisinopril',
                'category': 'Cardiovascular',
                'detail': '10mg · Tablets',
                'description': 'ACE inhibitor used to treat high blood pressure and heart failure.',
                'dosage_form': 'Tablets',
                'strength': '10mg',
                'stock': 32, # Low stock!
                'min_threshold': 40,
                'unit_price': Decimal('14.00'),
                'expiry_date': today + timedelta(days=360),
                'batch_number': 'B-LSN48',
                'supplier': 'Novartis Health',
            },
            {
                'name': 'Cetirizine',
                'category': 'Allergy',
                'detail': '10mg · Tablets',
                'description': 'Second-generation antihistamine used to relieve allergy symptoms.',
                'dosage_form': 'Tablets',
                'strength': '10mg',
                'stock': 156,
                'min_threshold': 40,
                'unit_price': Decimal('6.75'),
                'expiry_date': today + timedelta(days=510),
                'batch_number': 'B-CTZ05',
                'supplier': 'Bayer Healthcare',
            },
            {
                'name': 'Atorvastatin',
                'category': 'Cardiovascular',
                'detail': '20mg · Tablets',
                'description': 'Statin medication used to prevent cardiovascular disease and treat abnormal lipid levels.',
                'dosage_form': 'Tablets',
                'strength': '20mg',
                'stock': 18, # Low stock!
                'min_threshold': 40,
                'unit_price': Decimal('19.50'),
                'expiry_date': today + timedelta(days=400),
                'batch_number': 'B-ATV89',
                'supplier': 'Pfizer Healthcare',
            },
            {
                'name': 'Ciprofloxacin',
                'category': 'Antibiotics',
                'detail': '500mg · Tablets',
                'description': 'Fluoroquinolone antibiotic for serious bacterial infections.',
                'dosage_form': 'Tablets',
                'strength': '500mg',
                'stock': 0, # Out of stock!
                'min_threshold': 30,
                'unit_price': Decimal('16.00'),
                'expiry_date': today + timedelta(days=280),
                'batch_number': 'B-CPR11',
                'supplier': 'Sandoz Generic',
            },
            {
                'name': 'Ibuprofen',
                'category': 'Analgesics',
                'detail': '400mg · Tablets',
                'description': 'Nonsteroidal anti-inflammatory drug (NSAID) for pain and inflammation.',
                'dosage_form': 'Tablets',
                'strength': '400mg',
                'stock': 85,
                'min_threshold': 40,
                'unit_price': Decimal('5.50'),
                'expiry_date': today - timedelta(days=15), # Expired!
                'batch_number': 'B-IBP01',
                'supplier': 'Johnson & Johnson',
            },
            {
                'name': 'Azithromycin',
                'category': 'Antibiotics',
                'detail': '250mg · Tablets',
                'description': 'Macrolide antibiotic used for respiratory and ear infections.',
                'dosage_form': 'Tablets',
                'strength': '250mg',
                'stock': 45,
                'min_threshold': 30,
                'unit_price': Decimal('22.00'),
                'expiry_date': today + timedelta(days=18), # Nearing expiry!
                'batch_number': 'B-AZM77',
                'supplier': 'Teva Pharmaceuticals',
            },
        ]

        medicines = {}
        for m in medicines_data:
            med, created = Medicine.objects.update_or_create(
                name=m['name'],
                defaults=m
            )
            medicines[m['name']] = med
            if created and med.stock > 0:
                StockTransaction.objects.create(
                    medicine=med,
                    transaction_type='RESTOCK',
                    quantity_changed=med.stock,
                    balance_after=med.stock,
                    reference='Initial Stock Receipt',
                    user=sam,
                    notes='Opening warehouse balance'
                )

        # 3. Seed Patients
        patients_data = [
            {
                'patient_id': 'PT-2081',
                'name': 'Olivia Rhye',
                'initials': 'OR',
                'tone': 'rose',
                'age': 28,
                'gender': 'Female',
                'phone': '+1 (555) 789-0123',
                'email': 'olivia.rhye@example.com',
                'address': '742 Evergreen Terrace, Springfield',
                'condition': 'Migraine',
                'blood_group': 'O+',
                'emergency_contact': 'James Rhye (+1 555-789-0124)',
                'allergies': 'Penicillin (mild rash)',
                'doctor': doc_morgan,
            },
            {
                'patient_id': 'PT-2079',
                'name': 'Phoenix Baker',
                'initials': 'PB',
                'tone': 'peach',
                'age': 42,
                'gender': 'Male',
                'phone': '+1 (555) 890-1234',
                'email': 'phoenix.baker@example.com',
                'address': '124 Conch Street, Pacific City',
                'condition': 'Hypertension',
                'blood_group': 'A+',
                'emergency_contact': 'Clara Baker (+1 555-890-1235)',
                'allergies': 'None known',
                'doctor': doc_vance,
            },
            {
                'patient_id': 'PT-2078',
                'name': 'Lana Steiner',
                'initials': 'LS',
                'tone': 'lavender',
                'age': 35,
                'gender': 'Female',
                'phone': '+1 (555) 901-2345',
                'email': 'lana.steiner@example.com',
                'address': '456 Elmwood Ave, Riverdale',
                'condition': 'Annual checkup',
                'blood_group': 'B+',
                'emergency_contact': 'Robert Steiner (+1 555-901-2346)',
                'allergies': 'Sulfa drugs',
                'doctor': doc_morgan,
            },
            {
                'patient_id': 'PT-2077',
                'name': 'Demi Wilkinson',
                'initials': 'DW',
                'tone': 'blue',
                'age': 51,
                'gender': 'Female',
                'phone': '+1 (555) 012-3456',
                'email': 'demi.wilkinson@example.com',
                'address': '89 Pinehurst Rd, Lakeview',
                'condition': 'Type 2 diabetes',
                'blood_group': 'AB+',
                'emergency_contact': 'David Wilkinson (+1 555-012-3457)',
                'allergies': 'None known',
                'doctor': doc_morgan,
            },
            {
                'patient_id': 'PT-2075',
                'name': 'Candice Wu',
                'initials': 'CW',
                'tone': 'green',
                'age': 24,
                'gender': 'Female',
                'phone': '+1 (555) 123-7890',
                'email': 'candice.wu@example.com',
                'address': '320 Highland Way, Metro City',
                'condition': 'Seasonal allergies',
                'blood_group': 'O-',
                'emergency_contact': 'Michael Wu (+1 555-123-7891)',
                'allergies': 'Tree pollen, Aspirin',
                'doctor': doc_morgan,
            },
            {
                'patient_id': 'PT-2072',
                'name': 'Natali Craig',
                'initials': 'NC',
                'tone': 'yellow',
                'age': 63,
                'gender': 'Female',
                'phone': '+1 (555) 234-8901',
                'email': 'natali.craig@example.com',
                'address': '512 Cedar Bluff, Oakville',
                'condition': 'Cardiology follow-up',
                'blood_group': 'A-',
                'emergency_contact': 'Thomas Craig (+1 555-234-8902)',
                'allergies': 'Contrast dye',
                'doctor': doc_vance,
            },
        ]

        patients = {}
        for p in patients_data:
            doc = p.pop('doctor')
            patient, created = Patient.objects.update_or_create(
                patient_id=p['patient_id'],
                defaults={
                    **p,
                    'assigned_doctor': doc,
                    'assigned_at': timezone.now() - timedelta(days=10),
                }
            )
            patients[p['patient_id']] = patient

            DoctorAssignment.objects.get_or_create(
                patient=patient,
                doctor=doc,
                defaults={
                    'assigned_by': alex,
                    'status': 'Active',
                    'notes': f"Assigned to {doc.title} during intake consultation."
                }
            )

        # 4. Seed Appointments
        appts_data = [
            {
                'patient': patients['PT-2081'],
                'doctor': doc_morgan,
                'date': today,
                'time': '09:40 AM',
                'detail': 'Follow-up · General medicine',
                'visit_type': 'Follow-up',
                'status': 'In Progress',
            },
            {
                'patient': patients['PT-2079'],
                'doctor': doc_vance,
                'date': today,
                'time': '10:15 AM',
                'detail': 'New patient · Cardiology',
                'visit_type': 'New patient',
                'status': 'Confirmed',
            },
            {
                'patient': patients['PT-2078'],
                'doctor': doc_morgan,
                'date': today,
                'time': '11:00 AM',
                'detail': 'Annual checkup · General medicine',
                'visit_type': 'Annual checkup',
                'status': 'Confirmed',
            },
            {
                'patient': patients['PT-2077'],
                'doctor': doc_morgan,
                'date': today,
                'time': '11:45 AM',
                'detail': 'Follow-up · Endocrinology',
                'visit_type': 'Follow-up',
                'status': 'Scheduled',
            },
        ]

        for ap in appts_data:
            Appointment.objects.update_or_create(
                patient=ap['patient'],
                doctor=ap['doctor'],
                date=ap['date'],
                time=ap['time'],
                defaults=ap
            )

        # 5. Seed Medical History (Consultations)
        # Olivia Rhye consultation
        c1, _ = Consultation.objects.update_or_create(
            patient=patients['PT-2081'],
            doctor=doc_morgan,
            consultation_date=timezone.now() - timedelta(days=14),
            defaults={
                'symptoms': 'Throbbing unilateral headache, photophobia, nausea.',
                'diagnosis': 'Acute Migraine without aura',
                'treatment': 'Hydration therapy, dark room rest, analgesic maintenance.',
                'notes': 'Patient reports headaches trigger under high work stress.',
                'vitals': {'bp': '118/76', 'pulse': '72 bpm', 'temp': '98.4 F', 'weight': '62 kg'},
            }
        )

        # Phoenix Baker consultation
        c2, _ = Consultation.objects.update_or_create(
            patient=patients['PT-2079'],
            doctor=doc_vance,
            consultation_date=timezone.now() - timedelta(days=21),
            defaults={
                'symptoms': 'Occasional morning dizziness, elevated systolic blood pressure.',
                'diagnosis': 'Primary Hypertension (Stage 1)',
                'treatment': 'Low sodium diet, regular aerobic exercise, ACE inhibitor therapy.',
                'notes': 'Cardiovascular exam normal S1/S2. Recommended ambulatory BP monitoring.',
                'vitals': {'bp': '142/92', 'pulse': '80 bpm', 'temp': '98.6 F', 'weight': '84 kg'},
            }
        )

        # Demi Wilkinson consultation
        c3, _ = Consultation.objects.update_or_create(
            patient=patients['PT-2077'],
            doctor=doc_morgan,
            consultation_date=timezone.now() - timedelta(days=35),
            defaults={
                'symptoms': 'Polyuria, mild polydipsia, fatigue after meals.',
                'diagnosis': 'Type 2 Diabetes Mellitus',
                'treatment': 'Glycemic management, dietary carbohydrate restriction.',
                'notes': 'HbA1c level measured at 7.4%. Started on Metformin 850mg.',
                'vitals': {'bp': '126/82', 'pulse': '74 bpm', 'temp': '98.2 F', 'weight': '71 kg'},
            }
        )

        # 6. Seed Prescriptions
        # Pending Prescription 1: Olivia Rhye
        rx1, created1 = Prescription.objects.update_or_create(
            prescription_number='RX-2025-0101',
            defaults={
                'patient': patients['PT-2081'],
                'doctor': doc_morgan,
                'consultation': c1,
                'status': 'Pending',
                'notes': 'Take Amoxicillin with plenty of water. Complete full course.',
            }
        )
        if created1 or not rx1.items.exists():
            PrescriptionItem.objects.create(
                prescription=rx1,
                medicine=medicines['Amoxicillin'],
                dosage='500mg',
                frequency='1 capsule, 3 times daily',
                duration='7 days',
                quantity_prescribed=21,
                quantity_dispensed=0,
                instructions='Take after meals'
            )

        # Pending Prescription 2: Phoenix Baker
        rx2, created2 = Prescription.objects.update_or_create(
            prescription_number='RX-2025-0102',
            defaults={
                'patient': patients['PT-2079'],
                'doctor': doc_vance,
                'consultation': c2,
                'status': 'Pending',
                'notes': 'Take Lisinopril every morning. Monitor BP twice weekly.',
            }
        )
        if created2 or not rx2.items.exists():
            PrescriptionItem.objects.create(
                prescription=rx2,
                medicine=medicines['Lisinopril'],
                dosage='10mg',
                frequency='1 tablet, once daily in morning',
                duration='30 days',
                quantity_prescribed=30,
                quantity_dispensed=0,
                instructions='Take with or without food'
            )

        # Dispensed Prescription 3: Demi Wilkinson
        rx3, created3 = Prescription.objects.update_or_create(
            prescription_number='RX-2025-0098',
            defaults={
                'patient': patients['PT-2077'],
                'doctor': doc_morgan,
                'consultation': c3,
                'status': 'Dispensed',
                'notes': 'Metformin continuous therapy.',
                'dispensed_at': timezone.now() - timedelta(days=2),
                'dispensed_by': sam,
            }
        )
        if created3 or not rx3.items.exists():
            PrescriptionItem.objects.create(
                prescription=rx3,
                medicine=medicines['Metformin'],
                dosage='850mg',
                frequency='1 tablet, twice daily with meals',
                duration='30 days',
                quantity_prescribed=60,
                quantity_dispensed=60,
                instructions='Take with breakfast and dinner'
            )

        # Dispensed Prescription 4: Lana Steiner
        rx4, created4 = Prescription.objects.update_or_create(
            prescription_number='RX-2025-0099',
            defaults={
                'patient': patients['PT-2078'],
                'doctor': doc_morgan,
                'status': 'Dispensed',
                'notes': 'Cetirizine for allergic rhinitis.',
                'dispensed_at': timezone.now() - timedelta(days=1),
                'dispensed_by': sam,
            }
        )
        if created4 or not rx4.items.exists():
            PrescriptionItem.objects.create(
                prescription=rx4,
                medicine=medicines['Cetirizine'],
                dosage='10mg',
                frequency='1 tablet, once daily at night',
                duration='14 days',
                quantity_prescribed=14,
                quantity_dispensed=14,
                instructions='May cause mild drowsiness'
            )

        self.stdout.write(self.style.SUCCESS("Healthcare database seeded successfully!"))
