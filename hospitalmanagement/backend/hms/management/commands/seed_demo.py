from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone
from hms.models import Department, StaffProfile, DoctorSchedule, Ward, Room, Bed, Supplier, Medicine, MedicineBatch, LabTest, HospitalService, Patient, Appointment

class Command(BaseCommand):
    help='Create fictional development accounts and demo workflows for the isolated HMS.'
    def handle(self,*args,**options):
        departments={}
        for name,code in [('Administration','ADM'),('General Medicine','GEN'),('Nursing','NUR'),('Pharmacy','PHA'),('Laboratory','LAB'),('Accounts','ACC')]:
            departments[name],_=Department.objects.get_or_create(code=code,defaults={'name':name})
        accounts=[('admin','admin','Asha Admin','Administration'),('reception','receptionist','Rina Reception','Administration'),('doctor','doctor','Dr. Dev Shah','General Medicine'),('nurse','nurse','Nima Nurse','Nursing'),('pharmacist','pharmacist','Pema Pharmacy','Pharmacy'),('labtech','lab_tech','Laxmi Lab','Laboratory'),('billing','billing','Bikash Billing','Accounts')]
        profiles={}
        for username,role,name,dept in accounts:
            user,_=User.objects.get_or_create(username=username)
            user.set_password('HospitalDemo!2026'); user.email=f'{username}@example.test'; user.save()
            profiles[role],_=StaffProfile.objects.update_or_create(user=user,defaults={'role':role,'display_name':name,'department':departments[dept],'is_active':True})
        for weekday in range(5):
            DoctorSchedule.objects.get_or_create(doctor=profiles['doctor'],weekday=weekday,start_time='09:00',defaults={'end_time':'17:00','slot_minutes':20})
        ward,_=Ward.objects.get_or_create(name='General Ward',defaults={'department':departments['General Medicine']})
        room,_=Room.objects.get_or_create(ward=ward,room_number='101')
        for n in range(1,7): Bed.objects.get_or_create(room=room,bed_number=f'{n:02d}')
        supplier,_=Supplier.objects.get_or_create(name='MediSupply Nepal',defaults={'phone':'01-555-0100'})
        medicine,_=Medicine.objects.get_or_create(name='Paracetamol 500 mg',category='Analgesic',defaults={'generic_name':'Paracetamol','brand_name':'Aceta','manufacturer':'Demo manufacturer','reorder_level':20,'unit_price':Decimal('5.00'),'supplier':supplier})
        MedicineBatch.objects.get_or_create(medicine=medicine,batch_number='DEMO-PARA-01',defaults={'expiry_date':date.today()+timedelta(days=420),'quantity_received':200,'quantity_available':200,'purchase_price':Decimal('2.00'),'selling_price':Decimal('5.00')})
        LabTest.objects.get_or_create(name='Complete blood count (CBC)',defaults={'category':'Hematology','price':Decimal('600.00'),'turnaround_hours':8})
        HospitalService.objects.get_or_create(name='Consultation',defaults={'department':departments['General Medicine'],'price':Decimal('500.00')})
        HospitalService.objects.get_or_create(name='Room and bed daily',defaults={'department':departments['General Medicine'],'price':Decimal('2400.00')})
        patient_user,_=User.objects.get_or_create(username='patient')
        patient_user.set_password('HospitalDemo!2026'); patient_user.email='patient@example.test'; patient_user.save()
        StaffProfile.objects.update_or_create(user=patient_user,defaults={'role':'patient','display_name':'Samira Demo'})
        patient,_=Patient.objects.get_or_create(patient_id='PT-DEMO-1001',defaults={'user':patient_user,'full_name':'Samira Demo','date_of_birth':date(1994,5,12),'gender':'female','phone':'9800000001','email':'patient@example.test','blood_group':'O+'})
        starts=(timezone.now()+timedelta(days=1)).replace(hour=10,minute=0,second=0,microsecond=0)
        Appointment.objects.get_or_create(appointment_id='APT-DEMO-1001',defaults={'patient':patient,'doctor':profiles['doctor'],'department':departments['General Medicine'],'starts_at':starts,'reason':'Routine review'})
        self.stdout.write(self.style.SUCCESS('Fictional development demo data is ready.'))
