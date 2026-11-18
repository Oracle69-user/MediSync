from decimal import Decimal
import uuid
from datetime import timedelta
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q, Sum, Count
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import *
from .permissions import RolePermission
from .serializers import *

def audit(request, action_name, obj=None):
    profile=getattr(request.user,'hms_profile',None)
    patient=obj if isinstance(obj,Patient) else getattr(obj,'patient',None)
    AuditLog.objects.create(actor=profile,action=action_name,resource_type=obj.__class__.__name__ if obj else 'Dashboard',resource_id=str(getattr(obj,'pk','')),patient=patient,ip_address=request.META.get('REMOTE_ADDR'))

class StableOrderingMixin:
    """Give paginated lists a deterministic order unless the view defines one."""
    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        return queryset if queryset.ordered else queryset.order_by('pk')

class AuditedViewSet(StableOrderingMixin, viewsets.ModelViewSet):
    permission_classes=[RolePermission]
    def perform_create(self,serializer):
        obj=serializer.save()
        audit(self.request,f'CREATE_{obj.__class__.__name__.upper()}',obj)
    def perform_update(self,serializer):
        obj=serializer.save()
        audit(self.request,f'UPDATE_{obj.__class__.__name__.upper()}',obj)
    def perform_destroy(self,instance):
        audit(self.request,f'DEACTIVATE_{instance.__class__.__name__.upper()}',instance)
        if hasattr(instance,'is_active'): instance.is_active=False; instance.save(update_fields=['is_active','updated_at'])
        else: instance.delete()

class StaffViewSet(AuditedViewSet):
    queryset=StaffProfile.objects.select_related('user','department').all()
    serializer_class=StaffSerializer
    def get_queryset(self): return self.queryset if self.request.user.is_superuser or self.request.user.hms_profile.role=='admin' else self.queryset.none()

class DepartmentViewSet(AuditedViewSet): queryset=Department.objects.all(); serializer_class=serializer_for(Department)
class ServiceViewSet(AuditedViewSet): queryset=HospitalService.objects.select_related('department').all(); serializer_class=serializer_for(HospitalService)
class ScheduleViewSet(AuditedViewSet):
    queryset=DoctorSchedule.objects.select_related('doctor').all(); serializer_class=DoctorScheduleSerializer
    def get_queryset(self):
        qs=super().get_queryset()
        if self.request.user.hms_profile.role=='doctor': return qs.filter(doctor=self.request.user.hms_profile)
        return qs

class PatientViewSet(AuditedViewSet):
    queryset=Patient.objects.select_related('user').all(); serializer_class=PatientSerializer
    def get_queryset(self):
        qs=self.queryset; role=self.request.user.hms_profile.role
        if role=='patient': qs=qs.filter(user=self.request.user)
        elif role=='doctor': qs=qs.filter(Q(appointments__doctor=self.request.user.hms_profile)|Q(consultations__doctor=self.request.user.hms_profile)).distinct()
        elif role=='nurse': qs=qs.filter(admissions__status='admitted').distinct()
        q=self.request.query_params.get('q','').strip()
        if q: qs=qs.filter(Q(patient_id__icontains=q)|Q(full_name__icontains=q)|Q(phone__icontains=q)|Q(email__icontains=q))
        return qs.order_by('-created_at')
    def create(self,request,*args,**kwargs):
        if request.user.hms_profile.role=='patient': return Response({'detail':'Patient accounts cannot create additional patient records.'},status=403)
        return super().create(request,*args,**kwargs)
    def perform_create(self,serializer):
        with transaction.atomic():
            patient_id=f'PT-{uuid.uuid4().hex[:10].upper()}'
            if self.request.user.hms_profile.role=='patient':
                raise ValidationError('Patient accounts cannot create additional patient records.')
            obj=serializer.save(patient_id=patient_id)
            audit(self.request,'REGISTER_PATIENT',obj)
    def update(self,request,*args,**kwargs):
        if request.user.hms_profile.role=='patient':
            allowed={'full_name','date_of_birth','gender','phone','email','address','emergency_contact_name','emergency_contact_phone'}
            if not set(request.data).issubset(allowed): return Response({'detail':'Patients can update contact and demographic details only.'},status=403)
        return super().update(request,*args,**kwargs)

class AppointmentViewSet(AuditedViewSet):
    queryset=Appointment.objects.select_related('patient','doctor','department').all(); serializer_class=AppointmentSerializer
    def get_queryset(self):
        qs=self.queryset; p=self.request.user.hms_profile
        if p.role=='doctor': qs=qs.filter(doctor=p)
        elif p.role=='patient': qs=qs.filter(patient__user=self.request.user)
        elif p.role=='receptionist': pass
        date=self.request.query_params.get('date')
        if date: qs=qs.filter(starts_at__date=date)
        return qs
    def perform_create(self,serializer):
        patient=serializer.validated_data.get('patient')
        if self.request.user.hms_profile.role=='doctor' and serializer.validated_data.get('doctor')!=self.request.user.hms_profile:
            raise ValidationError('Doctors may only book appointments for their own schedule.')
        if self.request.user.hms_profile.role=='patient':
            if not patient or patient.user_id!=self.request.user.id: raise ValidationError('Choose your own patient record.')
        with transaction.atomic():
            date=serializer.validated_data['starts_at'].date()
            current=Appointment.objects.filter(doctor=serializer.validated_data['doctor'],starts_at__date=date).count()
            obj=serializer.save(token_number=current+1)
            audit(self.request,'BOOK_APPOINTMENT',obj)
            Notification.objects.create(recipient=obj.doctor.user,title='New appointment',message=f'{obj.patient.full_name} — {obj.starts_at:%b %d, %I:%M %p}',link='/appointments')
    def update(self,request,*args,**kwargs):
        role=request.user.hms_profile.role
        if role=='doctor': return Response({'detail':'Use the appointment start workflow; doctors cannot edit bookings.'},status=403)
        if role=='patient' and not set(request.data).issubset({'starts_at','reason','notes'}): return Response({'detail':'Patients may reschedule or update visit notes only.'},status=403)
        if role=='receptionist' and not set(request.data).issubset({'patient','doctor','department','starts_at','reason','priority','notes'}): return Response({'detail':'Reception can update booking details only.'},status=403)
        return super().update(request,*args,**kwargs)
    @action(detail=True,methods=['post'])
    def check_in(self,request,pk=None):
        appt=self.get_object()
        if appt.status not in ('scheduled','checked_in'): return Response({'detail':'Appointment cannot be checked in from its current status.'},status=409)
        appt.status='checked_in'; appt.checked_in_at=timezone.now(); appt.save(update_fields=['status','checked_in_at','updated_at']); audit(request,'CHECK_IN',appt)
        return Response(self.get_serializer(appt).data)
    @action(detail=True,methods=['post'])
    def start(self,request,pk=None):
        appt=self.get_object()
        if appt.doctor_id!=request.user.hms_profile.id or appt.status not in ('scheduled','checked_in'): return Response({'detail':'Only the assigned doctor can start a waiting appointment.'},status=409)
        appt.status='in_progress'; appt.save(update_fields=['status','updated_at']); audit(request,'START_APPOINTMENT',appt)
        return Response(self.get_serializer(appt).data)
    @action(detail=True,methods=['post'])
    def cancel(self,request,pk=None):
        appt=self.get_object()
        if appt.status in ('completed','cancelled'): return Response({'detail':'This appointment can no longer be cancelled.'},status=409)
        appt.status='cancelled'; appt.save(update_fields=['status','updated_at']); audit(request,'CANCEL_APPOINTMENT',appt)
        return Response(self.get_serializer(appt).data)

class ConsultationViewSet(AuditedViewSet):
    queryset=Consultation.objects.select_related('patient','doctor','appointment').prefetch_related('diagnoses','prescriptions').all()
    serializer_class=serializer_for(Consultation)
    def get_queryset(self):
        qs=self.queryset; p=self.request.user.hms_profile
        if p.role=='doctor': qs=qs.filter(doctor=p)
        elif p.role=='patient': qs=qs.filter(patient__user=self.request.user)
        return qs
    def create(self,request,*args,**kwargs):
        data=request.data
        patient=Patient.objects.filter(pk=data.get('patient')).first()
        appointment=Appointment.objects.filter(pk=data.get('appointment')).first() if data.get('appointment') else None
        if not patient: return Response({'detail':'Select a valid patient.'},status=400)
        if appointment and (appointment.patient_id!=patient.id or appointment.doctor_id!=request.user.hms_profile.id or appointment.status!='in_progress'):
            return Response({'detail':'The appointment must be in progress with this doctor.'},status=400)
        with transaction.atomic():
            consultation=Consultation.objects.create(appointment=appointment,patient=patient,doctor=request.user.hms_profile,
                chief_complaint=data.get('chief_complaint',''),symptoms=data.get('symptoms',''),observations=data.get('observations',''),diagnosis=data.get('diagnosis','').strip(),treatment_plan=data.get('treatment_plan',''),notes=data.get('notes',''))
            if not consultation.diagnosis: raise ValidationError({'diagnosis':'Diagnosis is required.'})
            for diagnosis in data.get('diagnoses',[]): Diagnosis.objects.create(consultation=consultation,code=diagnosis.get('code',''),description=diagnosis['description'],is_primary=diagnosis.get('is_primary',False))
            rx_data=data.get('prescription')
            if rx_data and rx_data.get('items'):
                rx=Prescription.objects.create(patient=patient,doctor=request.user.hms_profile,consultation=consultation,notes=rx_data.get('notes',''))
                for item in rx_data['items']:
                    PrescriptionItem.objects.create(prescription=rx,medicine_id=item['medicine'],dosage=item['dosage'],frequency=item['frequency'],duration=item['duration'],quantity_prescribed=item['quantity'],instructions=item.get('instructions',''))
                Notification.objects.create(recipient=User.objects.filter(hms_profile__role='pharmacist',hms_profile__is_active=True).first(),title='Prescription received',message=f'{rx.prescription_id} for {patient.full_name}',link='/prescriptions') if User.objects.filter(hms_profile__role='pharmacist',hms_profile__is_active=True).exists() else None
            for lab in data.get('lab_requests',[]):
                test=LabTest.objects.get(pk=lab['test'])
                request_obj=LabRequest.objects.create(patient=patient,test=test,doctor=request.user.hms_profile,consultation=consultation,priority=lab.get('priority','routine'))
                if test.price>0:
                    lab_invoice=Invoice.objects.create(patient=patient,created_by=request.user.hms_profile)
                    InvoiceItem.objects.create(invoice=lab_invoice,description=test.name,category='Laboratory',quantity=1,unit_price=test.price,amount=test.price,source_type='lab_request',source_id=request_obj.request_id)
                    lab_invoice.subtotal=test.price; lab_invoice.total=test.price; lab_invoice.save(update_fields=['subtotal','total','updated_at'])
                for tech in User.objects.filter(hms_profile__role='lab_tech',hms_profile__is_active=True):
                    Notification.objects.create(recipient=tech,title='New laboratory request',message=f'{test.name} requested for {patient.full_name}.',link='/lab-requests')
            if appointment: appointment.status='completed'; appointment.save(update_fields=['status','updated_at'])
            service=HospitalService.objects.filter(name__iexact='Consultation',is_active=True).first()
            if service:
                invoice=Invoice.objects.create(patient=patient,created_by=request.user.hms_profile)
                InvoiceItem.objects.create(invoice=invoice,description=service.name,category='Consultation',quantity=1,unit_price=service.price,amount=service.price,source_type='consultation',source_id=str(consultation.id))
                invoice.subtotal=service.price; invoice.total=service.price; invoice.save(update_fields=['subtotal','total','updated_at'])
            audit(request,'COMPLETE_CONSULTATION',consultation)
        return Response(self.get_serializer(consultation).data,status=201)

class StableReadOnlyModelViewSet(StableOrderingMixin, viewsets.ReadOnlyModelViewSet):
    pass

class PrescriptionViewSet(StableReadOnlyModelViewSet):
    queryset=Prescription.objects.select_related('patient','doctor').prefetch_related('items__medicine').all(); serializer_class=PrescriptionSerializer
    def get_queryset(self):
        qs=self.queryset; p=self.request.user.hms_profile
        if p.role=='doctor': qs=qs.filter(doctor=p)
        elif p.role=='patient': qs=qs.filter(patient__user=self.request.user)
        return qs
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def dispense(self,request,pk=None):
        rx=Prescription.objects.select_for_update().prefetch_related('items__medicine').get(pk=pk)
        if rx.status in ('cancelled','dispensed'): return Response({'detail':'Prescription is already closed.'},status=409)
        items=list(rx.items.select_related('medicine').all())
        if not items: return Response({'detail':'Prescription contains no medicines.'},status=400)
        needed={}
        for item in items: needed[item.medicine_id]=needed.get(item.medicine_id,0)+(item.quantity_prescribed-item.quantity_dispensed)
        plans={}; locked={m.id:m for m in Medicine.objects.select_for_update().filter(id__in=needed)}
        today=timezone.localdate()
        for med_id,qty in needed.items():
            if qty<=0: continue
            batches=list(MedicineBatch.objects.select_for_update().filter(medicine_id=med_id,status='active',expiry_date__gte=today,quantity_available__gt=0).order_by('expiry_date','created_at'))
            if sum(b.quantity_available for b in batches)<qty: return Response({'detail':f'Insufficient unexpired stock for {locked[med_id].name}.'},status=400)
            plan=[]; remaining=qty
            for batch in batches:
                take=min(remaining,batch.quantity_available); plan.append((batch,take)); remaining-=take
                if not remaining: break
            plans[med_id]=plan
        subtotal=Decimal('0')
        invoice=Invoice.objects.create(patient=rx.patient,created_by=request.user.hms_profile)
        for med_id,plan in plans.items():
            med=locked[med_id]; med_qty=0; med_total=Decimal('0')
            for batch,qty in plan:
                batch.quantity_available-=qty
                if not batch.quantity_available: batch.status='depleted'
                batch.save(update_fields=['quantity_available','status','updated_at'])
                med_qty+=qty; cost=batch.selling_price*qty; subtotal+=cost; med_total+=cost
                InventoryTransaction.objects.create(medicine=med,batch=batch,transaction_type='dispense',quantity_change=-qty,balance_after=med.quantity_available,reference=rx.prescription_id,performed_by=request.user.hms_profile)
            InvoiceItem.objects.create(invoice=invoice,description=med.name,category='Pharmacy',quantity=med_qty,unit_price=med_total/med_qty if med_qty else 0,amount=med_total,source_type='prescription',source_id=rx.prescription_id)
        for item in items: item.quantity_dispensed=item.quantity_prescribed; item.save(update_fields=['quantity_dispensed','updated_at'])
        invoice.subtotal=subtotal; invoice.total=subtotal; invoice.save(update_fields=['subtotal','total','updated_at'])
        rx.status='dispensed'; rx.dispensed_at=timezone.now(); rx.dispensed_by=request.user.hms_profile; rx.save(update_fields=['status','dispensed_at','dispensed_by','updated_at'])
        audit(request,'DISPENSE_PRESCRIPTION',rx)
        return Response({'prescription':PrescriptionSerializer(rx).data,'invoice_id':invoice.invoice_id,'total':invoice.total})

class MedicineViewSet(AuditedViewSet): queryset=Medicine.objects.select_related('supplier').prefetch_related('batches').all(); serializer_class=MedicineSerializer
class SupplierViewSet(AuditedViewSet): queryset=Supplier.objects.all(); serializer_class=serializer_for(Supplier)
class BatchViewSet(AuditedViewSet):
    queryset=MedicineBatch.objects.select_related('medicine').all(); serializer_class=serializer_for(MedicineBatch)
    @transaction.atomic
    def perform_create(self,serializer):
        batch=serializer.save()
        InventoryTransaction.objects.create(medicine=batch.medicine,batch=batch,transaction_type='purchase',quantity_change=batch.quantity_available,balance_after=batch.medicine.quantity_available,reference=batch.batch_number,performed_by=self.request.user.hms_profile)
        audit(self.request,'RECEIVE_MEDICINE_BATCH',batch)
    @transaction.atomic
    def perform_update(self,serializer):
        previous=serializer.instance.quantity_available
        batch=serializer.save()
        delta=batch.quantity_available-previous
        if delta:
            InventoryTransaction.objects.create(medicine=batch.medicine,batch=batch,transaction_type='adjustment',quantity_change=delta,balance_after=batch.medicine.quantity_available,reference=batch.batch_number,performed_by=self.request.user.hms_profile)
        audit(self.request,'UPDATE_MEDICINE_BATCH',batch)
    def destroy(self,request,*args,**kwargs):
        batch=self.get_object()
        if batch.quantity_available>0: return Response({'detail':'Remove or quarantine remaining units before deleting a batch.'},status=409)
        return super().destroy(request,*args,**kwargs)
class InventoryTransactionViewSet(StableReadOnlyModelViewSet): queryset=InventoryTransaction.objects.select_related('medicine','batch','performed_by').all(); serializer_class=serializer_for(InventoryTransaction); permission_classes=[RolePermission]
class LabTestViewSet(AuditedViewSet): queryset=LabTest.objects.all(); serializer_class=serializer_for(LabTest)
class LabRequestViewSet(AuditedViewSet):
    queryset=LabRequest.objects.select_related('patient','doctor','test').all(); serializer_class=LabRequestSerializer
    def get_queryset(self):
        qs=self.queryset; p=self.request.user.hms_profile
        if p.role=='doctor': qs=qs.filter(doctor=p)
        elif p.role=='patient': qs=qs.filter(patient__user=self.request.user)
        return qs
    @transaction.atomic
    def perform_create(self,serializer):
        request_obj=serializer.save(doctor=self.request.user.hms_profile)
        if request_obj.test.price>0:
            invoice=Invoice.objects.create(patient=request_obj.patient,created_by=self.request.user.hms_profile)
            InvoiceItem.objects.create(invoice=invoice,description=request_obj.test.name,category='Laboratory',quantity=1,unit_price=request_obj.test.price,amount=request_obj.test.price,source_type='lab_request',source_id=request_obj.request_id)
            invoice.subtotal=request_obj.test.price; invoice.total=request_obj.test.price; invoice.save(update_fields=['subtotal','total','updated_at'])
        for tech in User.objects.filter(hms_profile__role='lab_tech',hms_profile__is_active=True):
            Notification.objects.create(recipient=tech,title='New laboratory request',message=f'{request_obj.test.name} requested for {request_obj.patient.full_name}.',link='/lab-requests')
    def update(self,request,*args,**kwargs): return Response({'detail':'Use the laboratory status workflow to update a test request.'},status=405)
    def destroy(self,request,*args,**kwargs): return Response({'detail':'Laboratory requests cannot be deleted.'},status=405)
    @action(detail=True,methods=['post'])
    def status(self,request,pk=None):
        obj=self.get_object(); next_status=request.data.get('status')
        allowed={'requested':['sample_collected','cancelled'],'sample_collected':['processing','cancelled'],'processing':['completed','cancelled'],'completed':['verified'],'verified':[],'cancelled':[]}
        if next_status not in allowed.get(obj.status,[]): return Response({'detail':'Invalid laboratory status transition.'},status=409)
        if next_status=='completed': return Response({'detail':'Enter a laboratory result to complete this request.'},status=400)
        obj.status=next_status
        if next_status=='sample_collected': obj.sample_collected_at=timezone.now()
        obj.save(update_fields=['status','sample_collected_at','updated_at']); audit(request,'LAB_STATUS_'+next_status.upper(),obj)
        return Response(self.get_serializer(obj).data)
    @action(detail=True,methods=['post'])
    def result(self,request,pk=None):
        obj=self.get_object()
        if obj.status not in ('sample_collected','processing'): return Response({'detail':'Collect a sample before entering results.'},status=409)
        result_text=str(request.data.get('result_text','')).strip()
        if not result_text: raise ValidationError({'result_text':'Result text is required.'})
        result=LabResult.objects.create(request=obj,result_text=result_text,entered_by=request.user.hms_profile,document=request.FILES.get('document'))
        obj.status='completed'; obj.save(update_fields=['status','updated_at'])
        audit(request,'LAB_RESULT_ENTERED',obj)
        return Response(LabResultSerializer(result).data,status=201)
    @action(detail=True,methods=['post'])
    def verify(self,request,pk=None):
        obj=self.get_object()
        if obj.status!='completed': return Response({'detail':'Only completed results can be verified.'},status=409)
        result=obj.result; result.verified_by=request.user.hms_profile; result.verified_at=timezone.now(); result.save(update_fields=['verified_by','verified_at','updated_at'])
        obj.status='verified'; obj.save(update_fields=['status','updated_at']); audit(request,'LAB_RESULT_VERIFIED',obj)
        Notification.objects.create(recipient=obj.doctor.user,title='Lab result verified',message=f'{obj.test.name} is ready for {obj.patient.full_name}.',link='/lab-requests')
        return Response(self.get_serializer(obj).data)

class LabResultViewSet(StableReadOnlyModelViewSet):
    queryset=LabResult.objects.select_related('request','entered_by','verified_by').all(); serializer_class=LabResultSerializer; permission_classes=[RolePermission]
    def get_queryset(self):
        qs=self.queryset;p=self.request.user.hms_profile
        if p.role=='doctor': qs=qs.filter(request__doctor=p)
        elif p.role=='patient': qs=qs.filter(request__patient__user=self.request.user)
        return qs

class WardViewSet(AuditedViewSet): queryset=Ward.objects.all(); serializer_class=serializer_for(Ward)
class RoomViewSet(AuditedViewSet): queryset=Room.objects.select_related('ward').all(); serializer_class=serializer_for(Room)
class BedViewSet(AuditedViewSet): queryset=Bed.objects.select_related('room','room__ward').all(); serializer_class=serializer_for(Bed)
class AdmissionViewSet(AuditedViewSet):
    queryset=Admission.objects.select_related('patient','attending_doctor','bed','bed__room','bed__room__ward').all(); serializer_class=AdmissionSerializer
    def get_queryset(self):
        qs=self.queryset;p=self.request.user.hms_profile
        if p.role=='patient': qs=qs.filter(patient__user=self.request.user)
        elif p.role=='doctor': qs=qs.filter(attending_doctor=p)
        return qs
    @transaction.atomic
    def perform_create(self,serializer):
        bed=Bed.objects.select_for_update().get(pk=serializer.validated_data['bed'].pk)
        if bed.status!='available': raise ValidationError({'bed':'Bed has already been allocated.'})
        bed.status='occupied'; bed.save(update_fields=['status','updated_at'])
        serializer.save(bed=bed,attending_doctor=serializer.validated_data.get('attending_doctor') or self.request.user.hms_profile)
        audit(self.request,'ADMIT_PATIENT',serializer.instance)
    def update(self,request,*args,**kwargs): return Response({'detail':'Use admission and discharge workflows to change occupancy.'},status=405)
    def destroy(self,request,*args,**kwargs): return Response({'detail':'Admissions cannot be deleted.'},status=405)
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def discharge(self,request,pk=None):
        adm=Admission.objects.select_for_update().select_related('bed').get(pk=pk)
        if adm.status!='admitted': return Response({'detail':'Admission is already closed.'},status=409)
        discharge=Discharge.objects.create(admission=adm,discharged_by=request.user.hms_profile,summary=request.data.get('summary',''),follow_up=request.data.get('follow_up',''))
        adm.status='discharged'; adm.discharged_at=discharge.discharged_at; adm.save(update_fields=['status','discharged_at','updated_at'])
        adm.bed.status='available'; adm.bed.save(update_fields=['status','updated_at']); audit(request,'DISCHARGE_PATIENT',adm)
        room_service=HospitalService.objects.filter(is_active=True,name__icontains='bed').first() or HospitalService.objects.filter(is_active=True,name__icontains='room').first()
        if room_service:
            days=max(1,(timezone.localdate()-adm.admitted_at.date()).days)
            total=room_service.price*days
            invoice=Invoice.objects.create(patient=adm.patient,created_by=request.user.hms_profile)
            InvoiceItem.objects.create(invoice=invoice,description=f'{room_service.name} — {days} day(s)',category='Room and bed',quantity=days,unit_price=room_service.price,amount=total,source_type='admission',source_id=adm.admission_id)
            invoice.subtotal=total; invoice.total=total; invoice.save(update_fields=['subtotal','total','updated_at'])
        return Response({'admission_id':adm.admission_id,'status':adm.status,'bed_status':adm.bed.status,'discharged_at':discharge.discharged_at})

class NursingNoteViewSet(AuditedViewSet):
    queryset=NursingNote.objects.select_related('patient','nurse','admission').all(); serializer_class=serializer_for(NursingNote)
    def perform_create(self,serializer): serializer.save(nurse=self.request.user.hms_profile)
class VitalViewSet(AuditedViewSet):
    queryset=Vital.objects.select_related('patient','recorded_by','admission').all(); serializer_class=serializer_for(Vital)
    def perform_create(self,serializer): serializer.save(recorded_by=self.request.user.hms_profile)
class CareTaskViewSet(AuditedViewSet): queryset=CareTask.objects.select_related('patient','assigned_to').all(); serializer_class=serializer_for(CareTask)
class DischargeViewSet(StableReadOnlyModelViewSet):
    queryset=Discharge.objects.select_related('admission','admission__patient','admission__attending_doctor').all(); serializer_class=serializer_for(Discharge); permission_classes=[RolePermission]
    def get_queryset(self):
        qs=self.queryset;p=self.request.user.hms_profile
        if p.role=='patient': return qs.filter(admission__patient__user=self.request.user)
        if p.role=='doctor': return qs.filter(admission__attending_doctor=p)
        return qs

class InvoiceViewSet(AuditedViewSet):
    queryset=Invoice.objects.select_related('patient','created_by').prefetch_related('items','payments').all(); serializer_class=InvoiceSerializer
    def get_queryset(self):
        qs=self.queryset;p=self.request.user.hms_profile
        return qs.filter(patient__user=self.request.user) if p.role=='patient' else qs
    def update(self,request,*args,**kwargs): return Response({'detail':'Invoices are immutable; record an adjustment through an authorized billing workflow.'},status=405)
    def destroy(self,request,*args,**kwargs): return Response({'detail':'Invoices cannot be deleted.'},status=405)
    def create(self,request,*args,**kwargs):
        data=request.data; patient=Patient.objects.filter(pk=data.get('patient')).first(); items=data.get('items') or []
        if not patient or not isinstance(items,list) or not items: return Response({'detail':'Patient and at least one bill item are required.'},status=400)
        with transaction.atomic():
            invoice=Invoice.objects.create(patient=patient,created_by=request.user.hms_profile)
            subtotal=Decimal('0')
            for row in items:
                if not isinstance(row, dict): raise ValidationError('Each invoice item must be an object.')
                description=str(row.get('description','')).strip()
                category=str(row.get('category','Other')).strip() or 'Other'
                if not description or len(description)>220 or len(category)>80:
                    raise ValidationError('Each invoice item needs a description of 1–220 characters and a category of at most 80 characters.')
                try: qty=int(row.get('quantity',1)); price=Decimal(str(row.get('unit_price',0))).quantize(Decimal('0.01'))
                except (ValueError,TypeError,ArithmeticError): raise ValidationError('Invoice quantities and prices must be valid numbers.')
                if qty<1 or not price.is_finite() or price<0: raise ValidationError('Invoice quantities must be positive and prices finite and nonnegative.')
                amount=qty*price; subtotal+=amount
                InvoiceItem.objects.create(invoice=invoice,description=description,category=category,quantity=qty,unit_price=price,amount=amount)
            try: discount=Decimal(str(data.get('discount',0))); tax=Decimal(str(data.get('tax',0)))
            except (ValueError,TypeError,ArithmeticError): raise ValidationError('Discount and tax must be valid numbers.')
            if not discount.is_finite() or not tax.is_finite() or discount<0 or discount>subtotal or tax<0: raise ValidationError('Discount and tax are outside the allowed range.')
            if discount>0 and request.user.hms_profile.role!='admin': raise ValidationError({'discount':'An administrator must authorize invoice discounts.'})
            invoice.subtotal=subtotal; invoice.discount=discount; invoice.tax=tax; invoice.total=subtotal-discount+tax; invoice.due_at=data.get('due_at'); invoice.save()
            audit(request,'CREATE_INVOICE',invoice)
        return Response(self.get_serializer(invoice).data,status=201)

class PaymentViewSet(StableReadOnlyModelViewSet):
    queryset=Payment.objects.select_related('invoice','invoice__patient','received_by').all(); serializer_class=PaymentSerializer; permission_classes=[RolePermission]
    def get_queryset(self):
        qs=self.queryset
        return qs.filter(invoice__patient__user=self.request.user) if self.request.user.hms_profile.role=='patient' else qs
    @action(detail=False,methods=['post'])
    @transaction.atomic
    def receive(self,request):
        invoice=Invoice.objects.select_for_update().filter(pk=request.data.get('invoice')).first()
        if not invoice: return Response({'detail':'Invoice not found.'},status=404)
        try: amount=Decimal(str(request.data.get('amount',0)))
        except (ValueError,TypeError,ArithmeticError): return Response({'detail':'Enter a valid payment amount.'},status=400)
        method=request.data.get('method','cash')
        if not amount.is_finite() or amount<=0 or amount>invoice.balance_due: return Response({'detail':'Payment must be finite, positive, and no greater than the remaining balance.'},status=400)
        if method not in dict(Payment.METHODS): return Response({'detail':'Choose a supported payment method.'},status=400)
        payment=Payment.objects.create(invoice=invoice,amount=amount,method=method,received_by=request.user.hms_profile)
        invoice.status='paid' if invoice.balance_due==0 else 'partially_paid'; invoice.save(update_fields=['status','updated_at']); audit(request,'RECEIVE_PAYMENT',invoice)
        return Response(PaymentSerializer(payment).data,status=201)

class EmergencyViewSet(AuditedViewSet): queryset=EmergencyCase.objects.select_related('patient','assigned_doctor').all(); serializer_class=serializer_for(EmergencyCase)
class NotificationViewSet(StableReadOnlyModelViewSet):
    queryset=Notification.objects.all(); serializer_class=serializer_for(Notification)
    def get_queryset(self): return self.queryset.filter(recipient=self.request.user)
    def perform_create(self,serializer): raise ValidationError('Notifications are generated by hospital workflows.')
    @action(detail=True,methods=['post'])
    def mark_read(self,request,pk=None):
        notification=self.get_object(); notification.read_at=timezone.now(); notification.save(update_fields=['read_at','updated_at']); return Response(self.get_serializer(notification).data)

class DashboardView(APIView):
    resource='dashboard'
    permission_classes=[RolePermission]
    def get(self,request):
        today=timezone.localdate(); role=request.user.hms_profile.role
        appointments=Appointment.objects.filter(starts_at__date=today)
        patients=Patient.objects.all()
        if role=='doctor': appointments=appointments.filter(doctor=request.user.hms_profile); patients=patients.filter(appointments__doctor=request.user.hms_profile).distinct()
        elif role=='patient': appointments=appointments.filter(patient__user=request.user); patients=patients.filter(user=request.user)
        admissions=Admission.objects.filter(status='admitted')
        data={'role':role,'patients':patients.count(),'appointments_today':appointments.count(),'waiting':appointments.filter(status__in=['scheduled','checked_in']).count(),'completed_consultations':Consultation.objects.filter(completed_at__date=today).count()}
        if role in ('admin','receptionist','nurse','doctor'): data.update({'doctors':StaffProfile.objects.filter(role='doctor',is_active=True).count(),'staff':StaffProfile.objects.exclude(role__in=['patient']).filter(is_active=True).count(),'admissions':admissions.count(),'beds_total':Bed.objects.count(),'beds_occupied':Bed.objects.filter(status='occupied').count()})
        if role in ('admin','billing'):
            outstanding=sum((invoice.balance_due for invoice in Invoice.objects.exclude(status__in=['paid','void']).prefetch_related('payments')),Decimal('0'))
            data.update({'revenue_today':Payment.objects.filter(paid_at__date=today).aggregate(total=Sum('amount'))['total'] or 0,'outstanding':outstanding,'invoices_pending':Invoice.objects.filter(status__in=['unpaid','partially_paid']).count()})
        if role in ('admin','pharmacist'): data.update({'medicines':Medicine.objects.filter(is_active=True).count(),'low_stock':sum(1 for m in Medicine.objects.filter(is_active=True) if m.quantity_available<=m.reorder_level),'expiring_batches':MedicineBatch.objects.filter(status='active',expiry_date__range=(today,today+timedelta(days=30))).count(),'prescriptions_pending':Prescription.objects.filter(status='pending').count()})
        if role in ('admin','lab_tech','doctor'): data.update({'lab_pending':LabRequest.objects.filter(status__in=['requested','sample_collected','processing']).count(),'lab_processing':LabRequest.objects.filter(status='processing').count(),'lab_verification':LabRequest.objects.filter(status='completed').count()})
        if role=='patient': data['balance_due']=sum((invoice.balance_due for invoice in Invoice.objects.filter(patient__user=request.user).exclude(status__in=['paid','void']).prefetch_related('payments')),Decimal('0'))
        audit(request,'VIEW_DASHBOARD')
        return Response(data)

class DoctorDirectoryView(APIView):
    resource='doctors'
    def get(self,request):
        rows=StaffProfile.objects.filter(role='doctor',is_active=True).select_related('department').order_by('display_name')
        return Response([{'id':p.id,'display_name':p.display_name,'department':p.department.name if p.department else '', 'specialization':p.specialization} for p in rows])

class AuditLogViewSet(StableReadOnlyModelViewSet): queryset=AuditLog.objects.select_related('actor','patient').all().order_by('-created_at'); serializer_class=serializer_for(AuditLog); permission_classes=[RolePermission]
