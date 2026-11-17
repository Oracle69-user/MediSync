from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
import os

from hospital.models import (
    UserProfile, Patient, DoctorAssignment, Appointment,
    Consultation, Medicine, StockTransaction, Prescription, PrescriptionItem,
    Supplier, MedicineBatch, ReorderRule, InventoryAlert,
)

class Command(BaseCommand):
    help = 'Seeds initial realistic healthcare management system database records'

    def add_arguments(self, parser):
        parser.add_argument(
            '--legacy-demo-patients', action='store_true',
            help='Also create the older six-patient synthetic fixture set. Omit for the single-patient demo workflow.',
        )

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

        # By default, seed only staff and the pharmacy catalog. The older
        # multi-patient fixture set remains opt-in for backward compatibility.
        if not options.get('legacy_demo_patients'):
            self._seed_suppliers_batches_alerts(medicines, sam, today)
            self.stdout.write(self.style.SUCCESS('Catalog and staff seeded; no legacy synthetic patients were created.'))
            self.stdout.write('Run seed_sugam_demo --apply to create the single Sugam synthetic patient.')
            return

        # 3. Legacy synthetic patients (explicit opt-in only).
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
            p['is_synthetic'] = True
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
        self._seed_suppliers_batches_alerts(medicines, sam, today)

    def _seed_suppliers_batches_alerts(self, medicines, sam, today):
        """Seed Supplier, MedicineBatch, ReorderRule, and InventoryAlert records."""
        # Suppliers
        suppliers_data = [
            {'name': 'Pfizer Healthcare', 'contact_person': 'John Carter', 'email': 'orders@pfizer-pharma.com', 'phone': '+1-800-555-0101', 'lead_time_days': 5},
            {'name': 'Merck Pharmaceuticals', 'contact_person': 'Sarah Lin', 'email': 'supply@merck.com', 'phone': '+1-800-555-0202', 'lead_time_days': 7},
            {'name': 'Novartis Health', 'contact_person': 'Ahmed Patel', 'email': 'orders@novartis.com', 'phone': '+1-800-555-0303', 'lead_time_days': 10},
            {'name': 'Bayer Healthcare', 'contact_person': 'Maya Schmidt', 'email': 'supply@bayer.com', 'phone': '+1-800-555-0404', 'lead_time_days': 6},
            {'name': 'Teva Pharmaceuticals', 'contact_person': 'David Kim', 'email': 'orders@teva.com', 'phone': '+1-800-555-0505', 'lead_time_days': 8},
        ]
        supplier_objs = {}
        for s in suppliers_data:
            obj, _ = Supplier.objects.update_or_create(name=s['name'], defaults=s)
            supplier_objs[s['name']] = obj

        # MedicineBatch — link to seeded medicines
        batch_map = [
            ('Amoxicillin', 'Pfizer Healthcare', 'B-AMX92-A', today + timedelta(days=480), 200, Decimal('9.00'), Decimal('12.50'), 'SHELF-A1'),
            ('Amoxicillin', 'Pfizer Healthcare', 'B-AMX92-B', today + timedelta(days=240), 40, Decimal('9.00'), Decimal('12.50'), 'SHELF-A1'),
            ('Metformin', 'Merck Pharmaceuticals', 'B-MTF14', today + timedelta(days=620), 184, Decimal('5.80'), Decimal('8.25'), 'SHELF-B2'),
            ('Lisinopril', 'Novartis Health', 'B-LSN48', today + timedelta(days=360), 32, Decimal('10.00'), Decimal('14.00'), 'SHELF-C3'),
            ('Cetirizine', 'Bayer Healthcare', 'B-CTZ05', today + timedelta(days=510), 156, Decimal('4.50'), Decimal('6.75'), 'SHELF-D4'),
            ('Atorvastatin', 'Pfizer Healthcare', 'B-ATV89', today + timedelta(days=400), 18, Decimal('14.00'), Decimal('19.50'), 'SHELF-C4'),
            ('Azithromycin', 'Teva Pharmaceuticals', 'B-AZM77', today + timedelta(days=18), 45, Decimal('16.00'), Decimal('22.00'), 'SHELF-A3'),
        ]
        for name, sup_name, bnum, exp, qty, cost, sell, loc in batch_map:
            med = medicines.get(name)
            sup = supplier_objs.get(sup_name)
            if med:
                MedicineBatch.objects.update_or_create(
                    medicine=med, batch_number=bnum,
                    defaults={
                        'supplier': sup, 'expiry_date': exp,
                        'quantity_received': qty, 'quantity_on_hand': qty,
                        'unit_cost': cost, 'selling_price': sell,
                        'location': loc, 'status': 'active',
                    }
                )

        # Mark expired Ibuprofen batch
        ibu = medicines.get('Ibuprofen')
        if ibu:
            MedicineBatch.objects.update_or_create(
                medicine=ibu, batch_number='B-IBP01-EXP',
                defaults={
                    'expiry_date': today - timedelta(days=15),
                    'quantity_received': 85, 'quantity_on_hand': 85,
                    'unit_cost': Decimal('3.50'), 'selling_price': Decimal('5.50'),
                    'location': 'SHELF-E1', 'status': 'expired',
                }
            )

        # ReorderRules
        reorder_data = [
            ('Amoxicillin', supplier_objs['Pfizer Healthcare'], 40, 300),
            ('Metformin', supplier_objs['Merck Pharmaceuticals'], 40, 200),
            ('Lisinopril', supplier_objs['Novartis Health'], 40, 150),
            ('Cetirizine', supplier_objs['Bayer Healthcare'], 40, 200),
            ('Atorvastatin', supplier_objs['Pfizer Healthcare'], 40, 100),
            ('Ciprofloxacin', supplier_objs['Pfizer Healthcare'], 30, 150),
            ('Azithromycin', supplier_objs['Teva Pharmaceuticals'], 30, 100),
        ]
        for name, sup, min_stock, reorder_qty in reorder_data:
            med = medicines.get(name)
            if med:
                ReorderRule.objects.update_or_create(
                    medicine=med,
                    defaults={'preferred_supplier': sup, 'minimum_stock': min_stock, 'reorder_quantity': reorder_qty}
                )

        # Seed sample InventoryAlerts
        low_stock_meds = [
            ('Lisinopril', 'LOW_STOCK', 'WARNING', f'Lisinopril low: 32 units (min: 40). Reorder soon.', 32),
            ('Atorvastatin', 'LOW_STOCK', 'WARNING', f'Atorvastatin critically low: 18 units (min: 40).', 18),
            ('Ciprofloxacin', 'OUT_OF_STOCK', 'CRITICAL', f'Ciprofloxacin is OUT OF STOCK. Order 150 units immediately.', 0),
            ('Azithromycin', 'EXPIRY_NEAR', 'CRITICAL', f'Azithromycin expires in 18 days. 45 units at risk.', 18),
            ('Ibuprofen', 'EXPIRED', 'CRITICAL', f'Ibuprofen batch B-IBP01 EXPIRED 15 days ago. 85 units need removal.', -15),
        ]
        for name, atype, sev, msg, thresh in low_stock_meds:
            med = medicines.get(name)
            if med:
                InventoryAlert.objects.get_or_create(
                    alert_type=atype, medicine=med, is_resolved=False,
                    defaults={'severity': sev, 'message': msg, 'threshold_value': thresh}
                )
