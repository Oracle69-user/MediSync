from datetime import timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import Department, StaffProfile, Patient, LabTest, Medicine, MedicineBatch, Ward, Room, Bed, Appointment, LabRequest, Invoice

class ConnectedHospitalWorkflowTests(TestCase):
    def setUp(self):
        self.client=APIClient()
        self.department=Department.objects.create(name='General Medicine',code='GEN')
        self.staff={}
        for role in ['admin','receptionist','doctor','nurse','pharmacist','lab_tech','billing','patient']:
            user=User.objects.create_user(role,password='HospitalDemo!2026')
            self.staff[role]=(user,StaffProfile.objects.create(user=user,role=role,display_name=role.title(),department=self.department))
        self.patient_user=self.staff['patient'][0]
        self.patient_profile=self.staff['patient'][1]
        self.patient_profile.display_name='Test Patient';self.patient_profile.save(update_fields=['display_name'])
        self.patient=Patient.objects.create(user=self.patient_user,patient_id='PT-TEST-1001',full_name='Test Patient',gender='other')
        Patient.objects.create(patient_id='PT-TEST-1002',full_name='Other Person',gender='other',allergies='Sensitive detail')
        self.test=LabTest.objects.create(name='CBC',category='Hematology',price=Decimal('400.00'))
        self.medicine=Medicine.objects.create(name='Demo medicine',category='General',unit_price=Decimal('8.00'))
        MedicineBatch.objects.create(medicine=self.medicine,batch_number='B-1',expiry_date=timezone.localdate()+timedelta(days=30),quantity_received=10,quantity_available=10,purchase_price=Decimal('3.00'),selling_price=Decimal('8.00'))
        ward=Ward.objects.create(name='General ward')
        room=Room.objects.create(ward=ward,room_number='101')
        self.bed=Bed.objects.create(room=room,bed_number='A')

    def as_role(self,role):
        self.client.force_authenticate(user=self.staff[role][0])

    def test_reception_consult_lab_pharmacy_billing_and_admission_workflow(self):
        self.as_role('receptionist')
        patient_response=self.client.post('/api/patients/',{'full_name':'New Patient','gender':'female','phone':'9800000000'},format='json')
        self.assertEqual(patient_response.status_code,201,patient_response.data)
        patient_id=patient_response.data['id']
        appointment=self.client.post('/api/appointments/',{'patient':patient_id,'doctor':self.staff['doctor'][1].id,'starts_at':(timezone.now()+timedelta(days=1)).isoformat(),'reason':'Review'},format='json')
        self.assertEqual(appointment.status_code,201,appointment.data)
        self.as_role('doctor')
        started=self.client.post(f"/api/appointments/{appointment.data['id']}/start/",{},format='json')
        self.assertEqual(started.status_code,200,started.data)
        consult=self.client.post('/api/consultations/',{'patient':patient_id,'appointment':appointment.data['id'],'diagnosis':'Seasonal allergy','prescription':{'items':[{'medicine':self.medicine.id,'dosage':'1 tablet','frequency':'daily','duration':'5 days','quantity':2}]},'lab_requests':[{'test':self.test.id}]},format='json')
        self.assertEqual(consult.status_code,201,consult.data)
        self.assertEqual(LabRequest.objects.filter(patient_id=patient_id).count(),1)
        self.as_role('lab_tech')
        lab=LabRequest.objects.get(patient_id=patient_id)
        self.assertEqual(self.client.post(f'/api/lab-requests/{lab.id}/status/',{'status':'sample_collected'},format='json').status_code,200)
        self.assertEqual(self.client.post(f'/api/lab-requests/{lab.id}/status/',{'status':'processing'},format='json').status_code,200)
        result=self.client.post(f'/api/lab-requests/{lab.id}/result/',{'result_text':'CBC within expected range.'},format='json')
        self.assertEqual(result.status_code,201,result.data)
        self.assertEqual(self.client.post(f'/api/lab-requests/{lab.id}/verify/',{},format='json').status_code,200)
        self.as_role('pharmacist')
        prescription=self.client.get('/api/prescriptions/').data['results'][0]
        dispensed=self.client.post(f"/api/prescriptions/{prescription['id']}/dispense/",{},format='json')
        self.assertEqual(dispensed.status_code,200,dispensed.data)
        self.medicine.refresh_from_db()
        self.assertEqual(self.medicine.quantity_available,8)
        self.assertTrue(Invoice.objects.filter(patient_id=patient_id,total=Decimal('400.00')).exists())
        self.as_role('billing')
        invoice=Invoice.objects.filter(patient_id=patient_id,total=Decimal('16.00')).first()
        self.assertIsNotNone(invoice)
        paid=self.client.post('/api/payments/receive/',{'invoice':invoice.id,'amount':'16.00','method':'cash'},format='json')
        self.assertEqual(paid.status_code,201,paid.data)
        self.as_role('receptionist')
        admitted=self.client.post('/api/admissions/',{'patient':patient_id,'attending_doctor':self.staff['doctor'][1].id,'bed':self.bed.id,'reason':'Observation'},format='json')
        self.assertEqual(admitted.status_code,201,admitted.data)
        self.bed.refresh_from_db(); self.assertEqual(self.bed.status,'occupied')
        self.as_role('nurse')
        discharged=self.client.post(f"/api/admissions/{admitted.data['id']}/discharge/",{'summary':'Stable'},format='json')
        self.assertEqual(discharged.status_code,200,discharged.data)
        self.bed.refresh_from_db(); self.assertEqual(self.bed.status,'available')

    def test_patient_records_and_other_patients_are_scope_limited(self):
        self.as_role('patient')
        rows=self.client.get('/api/patients/').data['results']
        self.assertEqual([row['patient_id'] for row in rows],['PT-TEST-1001'])
        self.assertEqual(self.client.post('/api/patients/',{'full_name':'Extra','gender':'other'},format='json').status_code,403)
        self.as_role('pharmacist')
        response=self.client.get('/api/patients/').data['results'][0]
        self.assertNotIn('allergies',response)
        self.assertNotIn('medical_history',response)

    def test_clinical_text_is_encrypted_in_the_database(self):
        self.patient.allergies='Sensitive allergy'; self.patient.save(update_fields=['allergies'])
        with connection.cursor() as cursor:
            cursor.execute('SELECT allergies FROM hms_patient WHERE id = %s',[self.patient.pk])
            stored=cursor.fetchone()[0]
        self.assertTrue(stored.startswith('hms:enc:v1:'))
        self.assertNotIn('Sensitive allergy',stored)

    def test_invoice_rejects_malformed_line_items_without_server_error(self):
        self.as_role('billing')
        missing_description = self.client.post('/api/invoices/', {
            'patient': self.patient.id,
            'items': [{'quantity': 1, 'unit_price': '10.00'}],
        }, format='json')
        malformed_item = self.client.post('/api/invoices/', {
            'patient': self.patient.id,
            'items': [None],
        }, format='json')
        self.assertEqual(missing_description.status_code, 400, missing_description.data)
        self.assertEqual(malformed_item.status_code, 400, malformed_item.data)
