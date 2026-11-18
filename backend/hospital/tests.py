from decimal import Decimal
from datetime import timedelta
from io import BytesIO
import zipfile

from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.utils import timezone
from django.db import connection
from django.core.management import call_command
from unittest.mock import patch
from tempfile import TemporaryDirectory
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    UserProfile, Patient, Appointment, Consultation, Medicine,
    StockTransaction, Prescription, PrescriptionItem, PatientConsent, MedicineOrder,
    HospitalOrganization, MedicalReport, MedicineBatch, PatientCondition, LabResult, Pharmacy,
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
        self.pharmacy = Pharmacy.objects.create(name='Test Pharmacy', license_number='TEST-PHARMACY')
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
        self.assertTrue(Patient.objects.filter(patient_id=registered.json()['id'], hospital=self.hospital, assigned_doctor=self.doc).exists())
        doctor_patients = self.client.get('/api/doctor/assigned-patients/', **self.auth(self.doc_token))
        self.assertEqual(doctor_patients.status_code, 200)
        self.assertTrue(any(item['id'] == registered.json()['id'] for item in doctor_patients.json()))
        created = self.client.post('/api/appointments/', {
            'patient_id': registered.json()['id'], 'doctor_id': self.doc.id,
            'date': timezone.localdate().isoformat(), 'time': '10:00', 'reason': 'Follow-up'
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
        accepted = self.client.patch(f'/api/appointments/{appt_id}/status/', {'status': 'Confirmed'}, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.json()['status'], 'Confirmed')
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
        self.client.post(f'/api/doctor/patients/{patient_id}/sessions/', {}, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(len(self.client.get(f'/api/doctor/patients/{patient_id}/history/', **self.auth(self.doc_token)).json()['consultations']), 1)

    def test_receptionist_responses_and_updates_exclude_clinical_fields(self):
        self.patient.phone = '9749402295'
        self.patient.allergies = 'Sensitive allergy detail'
        self.patient.condition = 'Sensitive diagnosis'
        self.patient.save()
        appointment = Appointment.objects.create(
            patient=self.patient, doctor=self.doc, date=timezone.localdate(), time='09:00 AM',
            notes='Sensitive clinical appointment note',
        )
        listed = self.client.get('/api/patients/?q=9749402295', **self.auth(self.rec_token))
        detail = self.client.get(f'/api/patients/{self.patient.patient_id}/', **self.auth(self.rec_token))
        appointments = self.client.get('/api/appointments/', **self.auth(self.rec_token))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()[0]['id'], self.patient.patient_id)
        self.assertNotIn('allergies', listed.json()[0])
        self.assertNotIn('allergies', detail.json())
        self.assertNotIn('Sensitive diagnosis', str(listed.json()))
        self.assertNotIn('Sensitive clinical appointment note', str(appointments.json()))
        self.assertNotIn('notes', next(row for row in appointments.json() if row['id'] == appointment.id))
        changed = self.client.patch(
            f'/api/patients/{self.patient.patient_id}/', {'condition': 'Reception edit'},
            content_type='application/json', **self.auth(self.rec_token),
        )
        self.assertEqual(changed.status_code, 200)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.condition, 'Sensitive diagnosis')

    @patch('clinical.rag._post_json', return_value={'message': {'content': '{}'}})
    def test_structured_summary_and_prescription_survive_completed_session(self, _ollama):
        PatientCondition.objects.create(patient=self.patient, name='Hypertension', status='Active')
        LabResult.objects.create(
            patient=self.patient, analyte='HbA1c', value='7.1', unit='%',
            reference_range='<5.7', flag='High', measured_at=timezone.now(),
        )
        summary_response = self.client.post(
            '/api/records/summary/', {'patient_id': self.patient.patient_id},
            content_type='application/json', **self.auth(self.doc_token),
        )
        self.assertEqual(summary_response.status_code, 200)
        summary = summary_response.json()['summary']
        self.assertTrue(summary['requires_doctor_review'])
        self.assertTrue(any('HbA1c' in row['text'] for row in summary['important_lab_findings']))
        self.assertTrue(summary['important_lab_findings'][0]['source_references'])

        appointment = Appointment.objects.create(
            patient=self.patient, doctor=self.doc, date=timezone.localdate(), time='09:00 AM', status='In Progress',
            started_at=timezone.now(),
        )
        saved = self.client.post('/api/doctor/consultations/', {
            'patient_id': self.patient.patient_id, 'appointment_id': appointment.id,
            'diagnosis': 'Follow-up', 'prescriptions': [{'medicine_id': self.med_amox.id, 'duration': '7 days'}],
        }, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(saved.status_code, 201)
        item = PrescriptionItem.objects.get(prescription__patient=self.patient)
        self.assertEqual(item.lifecycle_status, 'Active')
        self.assertTrue(item.is_current if hasattr(item, 'is_current') else item.start_date <= timezone.localdate())
        self.assertEqual(item.prescription.consultation_id, saved.json()['id'])
        self.assertEqual(saved.json()['appointment']['status'], 'Completed')
        self.assertEqual(PrescriptionItem.objects.get(pk=item.pk).prescription.consultation_id, saved.json()['id'])
        other_user = User.objects.create_user('dr.followup', password='doctor-password-2')
        other = UserProfile.objects.create(user=other_user, role='doctor', title='Dr. Follow-up')
        self.hospital.doctors.add(other)
        self.patient.consents.create(granted_to=other, purpose='Follow-up consultation')
        other_token = str(RefreshToken.for_user(other_user).access_token)
        other_session = self.client.post(
            f'/api/doctor/patients/{self.patient.patient_id}/sessions/', {},
            content_type='application/json', **self.auth(other_token),
        )
        self.assertEqual(other_session.status_code, 201)
        next_history = self.client.get(
            f'/api/doctor/patients/{self.patient.patient_id}/history/', **self.auth(other_token)
        )
        self.assertEqual(next_history.status_code, 200)
        self.assertTrue(any(row['name'] == 'Amoxicillin' for row in next_history.json()['active_medications']))

    @patch('clinical.views._index_legacy_consultations')
    @patch('clinical.rag._post_json', return_value={'message': {'content': '{}'}})
    def test_sugam_seed_reception_search_and_synthetic_marker(self, _ollama, _index):
        call_command('seed_sugam_demo', apply=True, verbosity=0)
        patient = Patient.objects.get(patient_id='PT-SUGAM-001')
        self.assertTrue(patient.is_synthetic)
        self.assertEqual(Patient.objects.filter(is_synthetic=True).count(), 1)
        receptionist_search = self.client.get('/api/patients/?q=9749402295', **self.auth(self.rec_token))
        self.assertEqual(receptionist_search.status_code, 200)
        self.assertEqual(receptionist_search.json()[0]['id'], 'PT-SUGAM-001')
        self.assertNotIn('condition', receptionist_search.json()[0])
        assignment = self.client.post(
            f'/api/patients/{patient.patient_id}/assign-doctor/', {'doctor_id': self.doc.id},
            content_type='application/json', **self.auth(self.rec_token),
        )
        self.assertEqual(assignment.status_code, 200)
        accepted = self.client.patch(
            f"/api/appointments/{assignment.json()['appointment']['id']}/status/", {'status': 'Confirmed'},
            content_type='application/json', **self.auth(self.doc_token),
        )
        self.assertEqual(accepted.status_code, 200)
        session = self.client.post(
            f'/api/doctor/patients/{patient.patient_id}/sessions/', {},
            content_type='application/json', **self.auth(self.doc_token),
        )
        self.assertEqual(session.status_code, 201)
        history = self.client.get(
            f'/api/doctor/patients/{patient.patient_id}/history/', **self.auth(self.doc_token)
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()['active_medications']), 4)
        summary_response = self.client.post(
            '/api/records/summary/', {'patient_id': patient.patient_id},
            content_type='application/json', **self.auth(self.doc_token),
        )
        self.assertEqual(summary_response.status_code, 200)
        self.assertEqual(len(summary_response.json()['summary']['active_conditions']), 4)
        self.assertTrue(summary_response.json()['summary']['is_synthetic'])
        self.assertTrue(summary_response.json()['summary']['brief_summary']['text'])
        self.assertTrue(summary_response.json()['summary']['brief_summary']['source_references'])

    @patch('clinical.views.embed_texts', return_value=[[0.1, 0.2, 0.3]])
    def test_uploaded_report_is_encrypted_and_doctor_authorized(self, _embed):
        content = b'Clinical Note: Follow-up report for authorized doctor review.'
        with TemporaryDirectory() as private_dir, patch.dict('os.environ', {'MEDISYNC_PRIVATE_DOCUMENTS_DIR': private_dir}):
            uploaded = SimpleUploadedFile('follow-up.txt', content, content_type='text/plain')
            ingested = self.client.post('/api/records/ingest/', {
                'patient_id': self.patient.patient_id, 'record_date': timezone.localdate().isoformat(),
                'document_type': 'Clinical note', 'file': uploaded,
            }, **self.auth(self.doc_token))
            self.assertEqual(ingested.status_code, 201, ingested.content)
            report = MedicalReport.objects.get(id=ingested.json()['report_id'])
            stored = open(f'{private_dir}/{report.storage_key}', 'rb').read()
            self.assertNotIn(content, stored)
            downloaded = self.client.get(f'/api/doctor/reports/{report.id}/document/', **self.auth(self.doc_token))
            self.assertEqual(downloaded.status_code, 200)
            self.assertEqual(downloaded.content, content)
            other_user = User.objects.create_user('dr.noaccess', password='doctor-password-2')
            UserProfile.objects.create(user=other_user, role='doctor', title='Dr. No Access')
            other_token = str(RefreshToken.for_user(other_user).access_token)
            denied = self.client.get(f'/api/doctor/reports/{report.id}/document/', **self.auth(other_token))
            self.assertEqual(denied.status_code, 403)

    @patch('clinical.views.embed_texts', return_value=[[1.0, 0.0]])
    @patch(
        'clinical.rag._post_json',
        return_value={'message': {'content': '{}'}},
    )
    def test_prior_report_is_retrieved_into_doctor_summary(self, _ollama, _embed):
        content = b'Past Medical History:\nAsthma diagnosed in 2021 with intermittent wheezing reported.'
        with TemporaryDirectory() as private_dir, patch.dict('os.environ', {'MEDISYNC_PRIVATE_DOCUMENTS_DIR': private_dir}):
            uploaded = SimpleUploadedFile('history.txt', content, content_type='text/plain')
            ingested = self.client.post('/api/records/ingest/', {
                'patient_id': self.patient.patient_id,
                'record_date': '2021-05-10',
                'document_type': 'Past medical history',
                'file': uploaded,
            }, **self.auth(self.doc_token))
            self.assertEqual(ingested.status_code, 201, ingested.content)

            summarized = self.client.post(
                '/api/records/summary/', {'patient_id': self.patient.patient_id},
                content_type='application/json', **self.auth(self.doc_token),
            )
            self.assertEqual(summarized.status_code, 200, summarized.content)
            payload = summarized.json()
            finding = payload['summary']['relevant_medical_history'][0]
            self.assertIn('asthma', finding['text'].lower())
            self.assertIn('record excerpt', finding['text'].lower())
            source = next(row for row in payload['sources'] if row['id'] == finding['source_references'][0])
            self.assertEqual(source['document_type'], 'Past medical history')
            self.assertIn('Asthma diagnosed in 2021', source['excerpt'])
            self.assertTrue(payload['summary']['requires_doctor_review'])

    def test_consultation_history_and_encryption_at_rest(self):
        session = self.client.post(f'/api/doctor/patients/{self.patient.patient_id}/sessions/', {}, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(session.status_code, 201)
        response = self.client.post('/api/doctor/consultations/', {
            'patient_id': self.patient.patient_id, 'session_id': session.json()['id'], 'diagnosis': 'Bacterial bronchitis', 'symptoms': 'Cough and fever',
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
        patient_token = str(RefreshToken.for_user(patient_user).access_token)
        Patient.objects.create(patient_id='PT-OTHER-OWNER', name='Other Owner', age=39, gender='Other')
        own_records = self.client.get('/api/patients/', **self.auth(patient_token))
        self.assertEqual(own_records.status_code, 200)
        self.assertEqual([row['id'] for row in own_records.json()], [self.patient.patient_id])
        other_user = User.objects.create_user('dr.other', password='doctor-password-2')
        other = UserProfile.objects.create(user=other_user, role='doctor', title='Dr. Other')
        other_token = str(RefreshToken.for_user(other_user).access_token)
        endpoint = f'/api/doctor/patients/{self.patient.patient_id}/history/'
        self.assertEqual(self.client.get(endpoint, **self.auth(other_token)).status_code, 403)
        grant = self.client.post(f'/api/patients/{self.patient.patient_id}/consents/', {
            'doctor_id': other.id, 'purpose': 'Referral'
        }, content_type='application/json', **self.auth(patient_token))
        self.assertEqual(grant.status_code, 201)
        other_session = self.client.post(f'/api/doctor/patients/{self.patient.patient_id}/sessions/', {}, content_type='application/json', **self.auth(other_token))
        self.assertEqual(other_session.status_code, 201)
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
    def test_recently_added_pharmacy_medicine_links_to_doctor_prescription_and_active_history(self):
        session = self.client.post(
            f'/api/doctor/patients/{self.patient.patient_id}/sessions/', {},
            content_type='application/json', **self.auth(self.doc_token),
        )
        self.assertEqual(session.status_code, 201)
        created = self.client.post('/api/medicines/', {
            'name': 'Recently Added Medicine', 'category': 'Allergy', 'stock': 12,
            'min_threshold': 2, 'unit_price': '4.25',
            'expiry_date': (timezone.localdate() + timedelta(days=180)).isoformat(),
        }, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(created.status_code, 201, created.content)
        doctor_catalog = self.client.get('/api/medicines/', **self.auth(self.doc_token))
        self.assertTrue(any(row['id'] == created.json()['id'] for row in doctor_catalog.json()))

        consultation = self.client.post('/api/doctor/consultations/', {
            'patient_id': self.patient.patient_id, 'session_id': session.json()['id'],
            'diagnosis': 'Seasonal allergy', 'prescriptions': [{
                'medicine_name': 'Recently Added Medicine', 'dosage': '10 mg',
                'frequency': 'Once daily', 'duration': '5 days', 'quantity': 5,
            }],
        }, content_type='application/json', **self.auth(self.doc_token))
        self.assertEqual(consultation.status_code, 201, consultation.content)
        item = PrescriptionItem.objects.get(prescription__consultation_id=consultation.json()['id'])
        self.assertEqual(item.medicine_id, created.json()['id'])
        self.assertEqual(item.lifecycle_status, 'Active')
        pharmacy_queue = self.client.get('/api/pharmacy/prescriptions/', **self.auth(self.pharma_token))
        self.assertTrue(any(row['id'] == item.prescription_id for row in pharmacy_queue.json()))
        history = self.client.get(
            f'/api/doctor/patients/{self.patient.patient_id}/history/', **self.auth(self.doc_token)
        )
        self.assertEqual(history.status_code, 200)
        self.assertTrue(any(row['name'] == 'Recently Added Medicine' for row in history.json()['active_medications']))

    def test_pharmacy_pos_sale_and_spreadsheet_import_are_persisted(self):
        sold = self.client.post('/api/pharmacy/sales/', {
            'payment_method': 'Cash',
            'customer_name': 'Walk-in Customer',
            'discount': '5.00',
            'items': [{'medicine_id': self.med_amox.id, 'quantity': 2}],
        }, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(sold.status_code, 201, sold.content)
        self.assertEqual(Decimal(str(sold.json()['subtotal'])), Decimal('25.00'))
        self.assertEqual(Decimal(str(sold.json()['discount'])), Decimal('5.00'))
        self.assertEqual(Decimal(str(sold.json()['total'])), Decimal('20.00'))
        self.assertEqual(sold.json()['customer_name'], 'Walk-in Customer')
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 98)
        self.assertTrue(StockTransaction.objects.filter(medicine=self.med_amox, reference=sold.json()['reference']).exists())
        dashboard = self.client.get('/api/pharmacy/dashboard/', **self.auth(self.pharma_token)).json()
        self.assertEqual(dashboard['sales_today'], 1)
        self.assertEqual(Decimal(str(dashboard['revenue_today'])), Decimal('20.00'))

        imported = self.client.post('/api/pharmacy/import/', {'rows': [
            {'name': 'Amoxicillin', 'stock': 10},
            {'name': 'Imported Vitamin', 'category': 'General', 'stock': 20, 'unit_price': '3.50',
             'expiry_date': (timezone.now().date() + timedelta(days=400)).isoformat()},
        ]}, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(imported.status_code, 200, imported.content)
        self.assertEqual(imported.json()['updated'], 1)
        self.assertEqual(imported.json()['created'], 1)
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 108)
        self.assertTrue(Medicine.objects.filter(name='Imported Vitamin', stock=20).exists())

        purchase = self.client.post('/api/pharmacy/purchases/', {
            'supplier': 'Northwind Medical',
            'items': [{'medicine_id': self.med_amox.id, 'quantity': 12, 'unit_cost': '8.25'}],
        }, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(purchase.status_code, 201, purchase.content)
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 120)
        self.assertEqual(self.med_amox.unit_price, Decimal('12.50'))
        self.assertTrue(StockTransaction.objects.filter(medicine=self.med_amox, reference=purchase.json()['reference']).exists())

        workbook = BytesIO()
        with zipfile.ZipFile(workbook, 'w') as archive:
            archive.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Inventory" sheetId="1" r:id="rId1"/></sheets></workbook>')
            archive.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"/></Relationships>')
            archive.writestr('xl/worksheets/sheet1.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>name</t></is></c><c r="B1" t="inlineStr"><is><t>stock</t></is></c><c r="C1" t="inlineStr"><is><t>unit_price</t></is></c><c r="D1" t="inlineStr"><is><t>expiry_date</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>XLSX Medicine</t></is></c><c r="B2"><v>8</v></c><c r="C2"><v>4.25</v></c><c r="D2" t="inlineStr"><is><t>2027-12-31</t></is></c></row></sheetData></worksheet>')
        upload = SimpleUploadedFile('inventory.xlsx', workbook.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        xlsx_import = self.client.post('/api/pharmacy/import/', {'file': upload}, **self.auth(self.pharma_token))
        self.assertEqual(xlsx_import.status_code, 200, xlsx_import.content)
        self.assertTrue(Medicine.objects.filter(name='XLSX Medicine', stock=8).exists())

    def test_pos_sale_consumes_unexpired_batches_in_fefo_order(self):
        today = timezone.localdate()
        earlier = MedicineBatch.objects.create(
            medicine=self.med_amox, batch_number='POS-EARLY', expiry_date=today + timedelta(days=20),
            quantity_received=3, quantity_on_hand=3, unit_cost=Decimal('5.00'), selling_price=Decimal('12.50'),
        )
        later = MedicineBatch.objects.create(
            medicine=self.med_amox, batch_number='POS-LATE', expiry_date=today + timedelta(days=60),
            quantity_received=5, quantity_on_hand=5, unit_cost=Decimal('5.50'), selling_price=Decimal('12.50'),
        )
        expired = MedicineBatch.objects.create(
            medicine=self.med_amox, batch_number='POS-EXPIRED', expiry_date=today - timedelta(days=1),
            quantity_received=4, quantity_on_hand=4, unit_cost=Decimal('4.00'), selling_price=Decimal('12.50'),
        )
        sold = self.client.post('/api/pharmacy/sales/', {
            'payment_method': 'Cash',
            'items': [
                {'medicine_id': self.med_amox.id, 'quantity': 2},
                {'medicine_id': self.med_amox.id, 'quantity': 2},
            ],
        }, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(sold.status_code, 201, sold.content)
        earlier.refresh_from_db()
        later.refresh_from_db()
        expired.refresh_from_db()
        self.assertEqual((earlier.quantity_on_hand, later.quantity_on_hand, expired.quantity_on_hand), (0, 4, 4))
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 96)

    def test_frontend_checkout_and_import_stock_routes_persist_backend_changes(self):
        checkout = self.client.post('/api/pharmacy/checkout/', {
            'payment_method': 'Cash', 'customer_name': 'Frontend Customer',
            'discount': '2.00', 'tax_rate': '0',
            'items': [{'medicine_id': self.med_amox.id, 'quantity': 3}],
        }, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(checkout.status_code, 201, checkout.content)
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 97)
        self.assertTrue(MedicineOrder.objects.filter(bill_number=checkout.json()['bill_number'], total=Decimal('35.50')).exists())
        self.assertTrue(StockTransaction.objects.filter(reference=checkout.json()['bill_number'], quantity_changed=-3).exists())
        dashboard = self.client.get('/api/pharmacy/dashboard/', **self.auth(self.pharma_token)).json()
        self.assertEqual(dashboard['sales_today'], 1)
        self.assertEqual(Decimal(str(dashboard['revenue_today'])), Decimal('35.50'))

        uploaded = SimpleUploadedFile(
            'opening-stock.csv',
            b'medicineName,genericName,batchNumber,expiryDate,category,purchasePrice,sellingPrice,quantity,minStockLevel,supplierName\nNew Frontend Medicine,Generic X,FE-1,2027-12-31,General,2.00,4.00,7,2,Northwind\n',
            content_type='text/csv',
        )
        imported = self.client.post('/api/pharmacy/import-stock/', {'file': uploaded}, **self.auth(self.pharma_token))
        self.assertEqual(imported.status_code, 201, imported.content)
        self.assertTrue(Medicine.objects.filter(name='New Frontend Medicine', stock=7).exists())

    def test_pharmacy_can_deliver_prescription_items_individually(self):
        prescription = Prescription.objects.create(prescription_number='RX-DELIVER-1', patient=self.patient, doctor=self.doc)
        first = PrescriptionItem.objects.create(prescription=prescription, medicine=self.med_amox, dosage='500 mg', frequency='Daily', duration='5 days', quantity_prescribed=5)
        second_medicine = Medicine.objects.create(name='Cetirizine', category='Allergy', stock=20, min_threshold=2, unit_price=Decimal('3.00'), expiry_date=timezone.localdate() + timedelta(days=100))
        PrescriptionItem.objects.create(prescription=prescription, medicine=second_medicine, dosage='10 mg', frequency='Daily', duration='5 days', quantity_prescribed=5)
        response = self.client.post(f'/api/pharmacy/prescriptions/{prescription.id}/items/{first.id}/deliver/', {}, content_type='application/json', **self.auth(self.pharma_token))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['prescription']['status'], 'Partially Dispensed')
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 95)
        self.assertEqual(response.json()['item']['quantity_dispensed'], 5)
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
        pharmacist_login = self.client.post('/api/auth/login/', {
            'username': 'pharma.sam', 'password': 'test123', 'role': 'pharmacist'
        }, content_type='application/json')
        self.assertEqual(pharmacist_login.status_code, 200)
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
        self.assertEqual(self.client.get('/api/pharmacy/dashboard/', **self.auth(pharmacist_login.json()['access'])).status_code, 200)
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
