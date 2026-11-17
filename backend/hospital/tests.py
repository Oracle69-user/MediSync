from decimal import Decimal
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.utils import timezone
from django.db import connection
from django.core.management import call_command
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    UserProfile, Patient, Appointment, Consultation, Medicine,
    StockTransaction, Prescription, PrescriptionItem, PatientConsent,
    HospitalOrganization, MedicalReport, MedicineBatch,
)


class HospitalSystemTests(TestCase):
    def setUp(self):
        self.client = Client()
        today = timezone.now().date()
        self.doc_user = User.objects.create_user('dr.test', password='doctor-password-1')
        self.doc = UserProfile.objects.create(user=self.doc_user, role='doctor', title='Dr. Saroj Thapa', specialization='General Practice')
        self.doc_token = str(RefreshToken.for_user(self.doc_user).access_token)
        self.rec_user = User.objects.create_user('rec.test', password='reception-password-1')
        self.rec = UserProfile.objects.create(user=self.rec_user, role='receptionist', title='Alex Rivera')
        hospital_user = User.objects.create_user('hospital.test', password='hospital-password-1')
        hospital_profile = UserProfile.objects.create(user=hospital_user, role='hospital', title='Test Hospital')
        self.hospital = HospitalOrganization.objects.create(profile=hospital_profile, name='Test Hospital')
        self.hospital.doctors.add(self.doc)
        self.hospital.receptionists.add(self.rec)
        self.rec_token = str(RefreshToken.for_user(self.rec_user).access_token)
        self.pharma_user = User.objects.create_user('pharma.test', password='pharmacy-password-1')
        self.pharma = UserProfile.objects.create(user=self.pharma_user, role='pharmacist', title='Sam Chen')
        self.pharma_token = str(RefreshToken.for_user(self.pharma_user).access_token)
        self.med_amox = Medicine.objects.create(
            name='Amoxicillin', category='Antibiotics', detail='500mg · Capsules', stock=100,
            min_threshold=30, unit_price=Decimal('12.50'), expiry_date=today + timedelta(days=200), batch_number='B-01'
        )
        self.patient = Patient.objects.create(
            patient_id='PT-9001', name='John Doe', age=45, gender='Male', condition='Hypertension', assigned_doctor=self.doc, hospital=self.hospital
        )

    def auth(self, token):
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    def test_login_and_patient_registration_issue_jwt(self):
        missing = self.client.post('/api/auth/login/', {'username': 'dr.test'}, content_type='application/json')
        self.assertEqual(missing.status_code, 400)
        wrong = self.client.post('/api/auth/login/', {'username': 'dr.test', 'password': 'wrong'}, content_type='application/json')
        self.assertEqual(wrong.status_code, 401)
        login = self.client.post('/api/auth/login/', {'username': 'dr.test', 'password': 'doctor-password-1'}, content_type='application/json')
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()['token'])
        registration = self.client.post('/api/auth/register/', {
            'username': 'patient.test', 'password': 'patient-password-1', 'name': 'Patient Test', 'age': 29, 'gender': 'Other'
        }, content_type='application/json')
        self.assertEqual(registration.status_code, 201)
        self.assertEqual(registration.json()['user']['role'], 'patient')
        self.assertTrue(registration.json()['patient_id'])

    def test_unauthenticated_requests_and_role_restrictions(self):
        self.assertEqual(self.client.get('/api/patients/').status_code, 401)
        pharmacist_cannot_register = self.client.post(
            '/api/patients/', {'name': 'Blocked', 'age': 40, 'gender': 'Male'}, content_type='application/json', **self.auth(self.pharma_token)
        )
        self.assertEqual(pharmacist_cannot_register.status_code, 403)
        receptionist_cannot_dispense = self.client.post('/api/pharmacy/prescriptions/100/fulfill/', **self.auth(self.rec_token))
        self.assertEqual(receptionist_cannot_dispense.status_code, 403)

    def test_patient_registration_assignment_and_appointment(self):
        registered = self.client.post('/api/patients/', {
            'name': 'Jane Smith', 'age': 32, 'gender': 'Female', 'condition': 'Asthma', 'doctor_id': self.doc.id
        }, content_type='application/json', **self.auth(self.rec_token))
        self.assertEqual(registered.status_code, 201)
        self.assertEqual(registered.json()['assigned_doctor']['title'], self.doc.title)
        created = self.client.post('/api/appointments/', {
            'patient_id': registered.json()['id'], 'doctor_id': self.doc.id,
            'date': timezone.now().date().isoformat(), 'time': '10:00', 'reason': 'Follow-up'
        }, content_type='application/json', **self.auth(self.rec_token))
        self.assertEqual(created.status_code, 201)
        changed = self.client.patch(f"/api/appointments/{created.json()['id']}/status/", {'status': 'Cancelled'}, content_type='application/json', **self.auth(self.rec_token))
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()['status'], 'Cancelled')
        invalid = self.client.patch(f"/api/appointments/{created.json()['id']}/status/", {'status': 'Made up'}, content_type='application/json', **self.auth(self.rec_token))
        self.assertEqual(invalid.status_code, 400)

    def test_receptionist_to_doctor_appointment_workflow(self):
        registered = self.client.post('/api/patients/', {
            'name': 'Ram Sharma', 'age': 38, 'gender': 'Male', 'phone': '9800000001', 'address': 'Kathmandu'
        }, content_type='application/json', **self.auth(self.rec_token))
        self.assertEqual(registered.status_code, 201)
        patient_id = registered.json()['id']
        self.assertTrue(patient_id.startswith('PT-'))
        appointment = self.client.post('/api/appointments/', {
            'patient_id': patient_id, 'doctor_id': self.doc.id,
            'date': (timezone.localdate() + timedelta(days=1)).isoformat(), 'time': '10:30',
            'reason': 'Consultation', 'notes': 'New patient', 'priority': 'Normal'
        }, content_type='application/json', **self.auth(self.rec_token))
        self.assertEqual(appointment.status_code, 201)
        self.assertTrue(appointment.json()['appointment_id'].startswith('APT-'))
        self.assertEqual(appointment.json()['status'], 'Scheduled')
        appt_id = appointment.json()['id']
        doctor_list = self.client.get('/api/appointments/', **self.auth(self.doc_token))
        self.assertTrue(any(item['id'] == appt_id for item in doctor_list.json()))
        started = self.client.patch(f'/api/appointments/{appt_id}/status/', {'status': 'In Progress'}, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(started.status_code, 200)
        history = self.client.get(f'/api/doctor/patients/{patient_id}/history/', **self.auth(self.doc_token))
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()['patient']['name'], 'Ram Sharma')
        saved = self.client.post('/api/doctor/consultations/', {
            'patient_id': patient_id, 'appointment_id': appt_id, 'diagnosis': 'Seasonal allergy',
            'symptoms': 'Sneezing', 'notes': 'Stable', 'prescriptions': [{'medicine_id': self.med_amox.id, 'quantity': 5}]
        }, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(saved.json()['appointment']['status'], 'Completed')
        self.assertIsNotNone(saved.json()['appointment']['completed_at'])
        receptionist_list = self.client.get('/api/appointments/', **self.auth(self.rec_token))
        row = next(item for item in receptionist_list.json() if item['id'] == appt_id)
        self.assertEqual(row['status'], 'Completed')
        self.assertEqual(len(self.client.get(f'/api/doctor/patients/{patient_id}/history/', **self.auth(self.doc_token)).json()['consultations']), 1)

    def test_consultation_history_and_encryption_at_rest(self):
        response = self.client.post('/api/doctor/consultations/', {
            'patient_id': self.patient.patient_id, 'diagnosis': 'Bacterial bronchitis', 'symptoms': 'Cough and fever',
            'treatment': 'Rest and fluids', 'prescriptions': [{'medicine_id': self.med_amox.id, 'quantity': 14}]
        }, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(response.status_code, 201)
        self.assertIn('prescription', response.json())
        self.patient.refresh_from_db()
        self.assertTrue(self.patient.address == '')
        consultation = Consultation.objects.get(patient=self.patient)
        self.assertIn('Bacterial bronchitis', consultation.diagnosis)
        with connection.cursor() as cursor:
            cursor.execute('SELECT diagnosis FROM hospital_consultation WHERE id = %s', [consultation.pk])
            stored = cursor.fetchone()[0]
        self.assertTrue(stored.startswith('enc:v1:'))
        history = self.client.get(f'/api/doctor/patients/{self.patient.patient_id}/history/', **self.auth(self.doc_token))
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()['consultations'][0]['diagnosis'], 'Bacterial bronchitis')

    def test_patient_consent_grants_and_revokes_doctor_history_access(self):
        patient_user = User.objects.create_user('patient.owner', password='patient-password-1')
        UserProfile.objects.create(user=patient_user, role='patient', title=self.patient.name)
        self.patient.user = patient_user
        self.patient.save()
        other_user = User.objects.create_user('dr.other', password='doctor-password-2')
        other = UserProfile.objects.create(user=other_user, role='doctor', title='Dr. Other')
        other_token = str(RefreshToken.for_user(other_user).access_token)
        endpoint = f'/api/doctor/patients/{self.patient.patient_id}/history/'
        self.assertEqual(self.client.get(endpoint, **self.auth(other_token)).status_code, 403)
        patient_token = str(RefreshToken.for_user(patient_user).access_token)
        grant = self.client.post(f'/api/patients/{self.patient.patient_id}/consents/', {
            'doctor_id': other.id, 'purpose': 'Referral'
        }, content_type='application/json', **self.auth(patient_token))
        self.assertEqual(grant.status_code, 201)
        self.assertEqual(self.client.get(endpoint, **self.auth(other_token)).status_code, 200)
        revoked = self.client.delete(f"/api/patients/{self.patient.patient_id}/consents/{grant.json()['id']}/", **self.auth(patient_token))
        self.assertEqual(revoked.status_code, 200)
        self.assertEqual(self.client.get(endpoint, **self.auth(other_token)).status_code, 403)

    def test_inventory_adjustment_and_atomic_prescription_fulfillment(self):
        prescription = Prescription.objects.create(prescription_number='RX-TEST-001', patient=self.patient, doctor=self.doc)
        PrescriptionItem.objects.create(
            prescription=prescription, medicine=self.med_amox, dosage='500mg', frequency='Twice daily', duration='5 days', quantity_prescribed=10
        )
        response = self.client.post(f'/api/pharmacy/prescriptions/{prescription.id}/fulfill/', **self.auth(self.pharma_token))
        self.assertEqual(response.status_code, 200)
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 90)
        duplicate = self.client.post(f'/api/pharmacy/prescriptions/{prescription.id}/fulfill/', **self.auth(self.pharma_token))
        self.assertEqual(duplicate.status_code, 400)
        restock = self.client.post(f'/api/medicines/{self.med_amox.id}/stock/', {'action': 'ADD', 'quantity': 25}, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(restock.status_code, 200)
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 115)
        self.assertTrue(StockTransaction.objects.filter(medicine=self.med_amox).exists())

    def test_prescription_fulfillment_combines_duplicate_medicine_lines_and_tracks_batch_balances(self):
        today = timezone.localdate()
        first_batch = MedicineBatch.objects.create(
            medicine=self.med_amox, batch_number='B-FIRST', expiry_date=today + timedelta(days=1),
            quantity_received=5, quantity_on_hand=5, unit_cost=Decimal('7.00'), selling_price=Decimal('12.50'),
        )
        second_batch = MedicineBatch.objects.create(
            medicine=self.med_amox, batch_number='B-SECOND', expiry_date=today + timedelta(days=2),
            quantity_received=8, quantity_on_hand=8, unit_cost=Decimal('7.00'), selling_price=Decimal('12.50'),
        )
        prescription = Prescription.objects.create(
            prescription_number='RX-DUPLICATE-MED', patient=self.patient, doctor=self.doc,
        )
        for quantity in (7, 6):
            PrescriptionItem.objects.create(
                prescription=prescription, medicine=self.med_amox, dosage='500mg',
                frequency='Twice daily', duration='5 days', quantity_prescribed=quantity,
            )

        response = self.client.post(
            f'/api/pharmacy/prescriptions/{prescription.id}/fulfill/', **self.auth(self.pharma_token)
        )

        self.assertEqual(response.status_code, 200)
        first_batch.refresh_from_db()
        second_batch.refresh_from_db()
        self.med_amox.refresh_from_db()
        self.assertEqual((first_batch.quantity_on_hand, second_batch.quantity_on_hand), (0, 0))
        self.assertEqual(self.med_amox.stock, 87)
        self.assertEqual(list(StockTransaction.objects.filter(reference='Prescription RX-DUPLICATE-MED').values_list('balance_after', flat=True)), [95, 87])

    def test_demo_accounts_authenticate_and_open_role_scoped_dashboards(self):
        call_command('seed_demo_accounts', verbosity=0)
        doctor_login = self.client.post('/api/auth/login/', {
            'username': 'saroj.thapa', 'password': 'test123', 'role': 'doctor'
        }, content_type='application/json')
        hospital_login = self.client.post('/api/auth/login/', {
            'username': 'suju', 'password': 'test123', 'role': 'hospital'
        }, content_type='application/json')
        receptionist_login = self.client.post('/api/auth/login/', {
            'username': 'receptionist.alex', 'password': 'test123', 'role': 'receptionist'
        }, content_type='application/json')
        self.assertEqual(doctor_login.status_code, 200)
        self.assertEqual(doctor_login.json()['user']['title'], 'Saroj Thapa')
        self.assertEqual(hospital_login.status_code, 200)
        self.assertEqual(receptionist_login.status_code, 200)
        self.assertEqual(hospital_login.json()['user']['title'], 'Suju Hospital')
        self.assertEqual(self.client.post('/api/auth/login/', {
            'username': 'suju', 'password': 'test123', 'role': 'doctor'
        }, content_type='application/json').status_code, 403)
        doctor_token = doctor_login.json()['access']
        hospital_token = hospital_login.json()['access']
        receptionist_token = receptionist_login.json()['access']
        self.assertEqual(self.client.get('/api/doctor/dashboard/', **self.auth(doctor_token)).status_code, 200)
        self.assertEqual(self.client.get('/api/hospital/dashboard/', **self.auth(hospital_token)).status_code, 200)
        self.assertEqual(self.client.get('/api/reception/overview/', **self.auth(receptionist_token)).status_code, 200)
        profile_update = self.client.patch('/api/hospital/profile/', {
            'name': 'Suju General Hospital', 'address': 'Central Road', 'phone': '555-0100'
        }, content_type='application/json', **self.auth(hospital_token))
        self.assertEqual(profile_update.status_code, 200)
        self.assertEqual(profile_update.json()['name'], 'Suju General Hospital')
        self.assertEqual(self.client.get('/api/hospital/dashboard/', **self.auth(doctor_token)).status_code, 403)
        self.assertEqual(self.client.get('/api/doctor/dashboard/', **self.auth(hospital_token)).status_code, 403)
        organization = HospitalOrganization.objects.get(profile__user__username='suju')
        self.patient.hospital = organization
        self.patient.save(update_fields=['hospital'])
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.hospital.name, 'Suju General Hospital')
        record_response = self.client.get(f'/api/hospital/patients/{self.patient.patient_id}/records/', **self.auth(hospital_token))
        self.assertEqual(record_response.status_code, 200)

    def test_hospital_patient_registration_and_record_isolation(self):
        call_command('seed_demo_accounts', verbosity=0)
        hospital_user = User.objects.get(username='suju')
        hospital_token = str(RefreshToken.for_user(hospital_user).access_token)
        hospital = HospitalOrganization.objects.get(profile__user=hospital_user)
        doctor = hospital.doctors.first()
        created = self.client.post('/api/hospital/patients/', {
            'name': 'Hospital New Patient', 'age': 34, 'gender': 'Other', 'condition': 'Review', 'doctor_id': doctor.id,
        }, content_type='application/json', **self.auth(hospital_token))
        self.assertEqual(created.status_code, 201)
        self.assertTrue(Patient.objects.filter(patient_id=created.json()['id'], hospital=hospital, assigned_doctor=doctor).exists())
        outside_profile = UserProfile.objects.create(
            user=User.objects.create_user('other.hospital', password='hospital-password-1'),
            role='hospital', title='Other Hospital'
        )
        other_hospital = HospitalOrganization.objects.create(profile=outside_profile, name='Other Hospital')
        outsider = Patient.objects.create(patient_id='PT-OUTSIDE', name='Outside Patient', age=27, gender='Other', hospital=other_hospital)
        denied = self.client.get(f'/api/hospital/patients/{outsider.patient_id}/records/', **self.auth(hospital_token))
        self.assertEqual(denied.status_code, 404)
