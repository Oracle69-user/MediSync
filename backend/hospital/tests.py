import json
from decimal import Decimal
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta

from .models import (
    UserProfile, Patient, DoctorAssignment, Appointment,
    Consultation, Medicine, StockTransaction, Prescription, PrescriptionItem, AuthToken
)

class HospitalSystemTests(TestCase):
    def setUp(self):
        self.client = Client()
        today = timezone.now().date()

        # Users
        u_doc = User.objects.create_user('dr.test', 'dr@test.com', 'pass')
        self.doc = UserProfile.objects.create(
            user=u_doc, role='doctor', title='Dr. Emily Morgan',
            specialization='General Practice', department='General Medicine'
        )
        self.doc_token = AuthToken.generate(u_doc).key

        u_rec = User.objects.create_user('rec.test', 'rec@test.com', 'pass')
        self.rec = UserProfile.objects.create(
            user=u_rec, role='receptionist', title='Alex Rivera',
            department='Front Desk'
        )
        self.rec_token = AuthToken.generate(u_rec).key

        u_pharma = User.objects.create_user('pharma.test', 'ph@test.com', 'pass')
        self.pharma = UserProfile.objects.create(
            user=u_pharma, role='pharmacist', title='Sam Chen',
            department='Pharmacy'
        )
        self.pharma_token = AuthToken.generate(u_pharma).key

        # Medicines
        self.med_amox = Medicine.objects.create(
            name='Amoxicillin', category='Antibiotics', detail='500mg · Capsules',
            stock=100, min_threshold=30, unit_price=Decimal('12.50'),
            expiry_date=today + timedelta(days=200), batch_number='B-01'
        )
        self.med_low = Medicine.objects.create(
            name='Lisinopril', category='Cardiovascular', detail='10mg · Tablets',
            stock=10, min_threshold=20, unit_price=Decimal('15.00'),
            expiry_date=today + timedelta(days=150), batch_number='B-02'
        )

        # Patient
        self.patient = Patient.objects.create(
            patient_id='PT-9001', name='John Doe', age=45, gender='Male',
            condition='Hypertension', assigned_doctor=self.doc
        )

    def test_reception_patient_registration_and_doctor_assignment(self):
        # Register new patient
        res = self.client.post(
            '/api/patients/',
            json.dumps({
                'name': 'Jane Smith',
                'age': 32,
                'gender': 'Female',
                'condition': 'Asthma',
                'doctor_id': self.doc.id
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.rec_token}'
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['name'], 'Jane Smith')
        self.assertEqual(data['assigned_doctor']['title'], 'Dr. Emily Morgan')

        # Reassign to another doctor (or same doctor with notes)
        res_assign = self.client.post(
            f"/api/patients/{data['id']}/assign-doctor/",
            json.dumps({'doctor_id': self.doc.id, 'notes': 'Routine reassignment'}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.rec_token}'
        )
        self.assertEqual(res_assign.status_code, 200)
        self.assertIn('Successfully assigned', res_assign.json()['message'])

    def test_appointment_creation_and_status_update(self):
        res = self.client.post(
            '/api/appointments/',
            json.dumps({
                'patient_id': self.patient.patient_id,
                'doctor_id': self.doc.id,
                'date': timezone.now().date().strftime('%Y-%m-%d'),
                'time': '10:00 AM',
                'reason': 'Follow-up'
            }),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 201)
        appt_id = res.json()['id']

        # Update status
        res_patch = self.client.patch(
            f'/api/appointments/{appt_id}/status/',
            json.dumps({'status': 'Completed'}),
            content_type='application/json'
        )
        self.assertEqual(res_patch.status_code, 200)
        self.assertEqual(res_patch.json()['status'], 'Completed')

    def test_doctor_consultation_and_medical_history(self):
        # Doctor conducts consultation with prescription
        res = self.client.post(
            '/api/doctor/consultations/',
            json.dumps({
                'patient_id': self.patient.patient_id,
                'diagnosis': 'Bacterial Bronchitis',
                'treatment': 'Rest and hydration',
                'symptoms': 'Cough and mild fever',
                'vitals': {'bp': '120/80', 'pulse': '74 bpm'},
                'prescriptions': [
                    {
                        'medicine_id': self.med_amox.id,
                        'dosage': '500mg',
                        'frequency': '3 times daily',
                        'duration': '7 days',
                        'quantity': 21
                    }
                ]
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.doc_token}'
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['diagnosis'], 'Bacterial Bronchitis')
        self.assertIn('prescription', data)

        # Retrieve medical history
        res_hist = self.client.get(f'/api/doctor/patients/{self.patient.patient_id}/history/')
        self.assertEqual(res_hist.status_code, 200)
        hist_data = res_hist.json()
        self.assertTrue(len(hist_data['consultations']) >= 1)
        self.assertTrue(len(hist_data['prescriptions']) >= 1)
        self.assertEqual(hist_data['consultations'][0]['diagnosis'], 'Bacterial Bronchitis')

    def test_pharmacy_inventory_and_prescription_fulfillment(self):
        # Create a pending prescription
        rx = Prescription.objects.create(
            prescription_number='RX-TEST-001',
            patient=self.patient,
            doctor=self.doc,
            status='Pending'
        )
        PrescriptionItem.objects.create(
            prescription=rx,
            medicine=self.med_amox,
            dosage='500mg',
            frequency='Twice daily',
            duration='5 days',
            quantity_prescribed=10
        )

        initial_stock = self.med_amox.stock

        # Fulfill prescription
        res = self.client.post(
            f'/api/pharmacy/prescriptions/{rx.id}/fulfill/',
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.pharma_token}'
        )
        self.assertEqual(res.status_code, 200)
        self.med_amox.refresh_from_db()
        rx.refresh_from_db()

        # Stock deducted correctly
        self.assertEqual(self.med_amox.stock, initial_stock - 10)
        self.assertEqual(rx.status, 'Dispensed')

        # Prevent double dispensing
        res_double = self.client.post(
            f'/api/pharmacy/prescriptions/{rx.id}/fulfill/',
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.pharma_token}'
        )
        self.assertEqual(res_double.status_code, 400)
        self.assertIn('already been dispensed', res_double.json()['error'])

    def test_pharmacy_stock_adjustment_and_prevent_negative(self):
        # Add stock
        res_add = self.client.post(
            f'/api/medicines/{self.med_amox.id}/stock/',
            json.dumps({'action': 'ADD', 'quantity': 25}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.pharma_token}'
        )
        self.assertEqual(res_add.status_code, 200)
        self.med_amox.refresh_from_db()
        self.assertEqual(self.med_amox.stock, 125)

        # Attempt to deduct more than available
        res_deduct = self.client.post(
            f'/api/medicines/{self.med_amox.id}/stock/',
            json.dumps({'action': 'DEDUCT', 'quantity': 999}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.pharma_token}'
        )
        self.assertEqual(res_deduct.status_code, 400)
        self.assertIn('Insufficient stock', res_deduct.json()['error'])

    def test_rbac_restrictions(self):
        # Pharmacist attempting to register patient -> 403 Forbidden
        res = self.client.post(
            '/api/patients/',
            json.dumps({'name': 'Disallowed Patient', 'age': 40, 'gender': 'Male'}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.pharma_token}'
        )
        self.assertEqual(res.status_code, 403)

        # Receptionist attempting to fulfill prescription -> 403 Forbidden
        rx = Prescription.objects.create(
            prescription_number='RX-TEST-002',
            patient=self.patient,
            doctor=self.doc,
            status='Pending'
        )
        res_rx = self.client.post(
            f'/api/pharmacy/prescriptions/{rx.id}/fulfill/',
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.rec_token}'
        )
        self.assertEqual(res_rx.status_code, 403)
