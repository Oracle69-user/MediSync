from django.contrib import admin
from .models import *

for model in [Department,StaffProfile,Patient,DoctorSchedule,Appointment,Consultation,Diagnosis,Prescription,PrescriptionItem,Supplier,Medicine,MedicineBatch,InventoryTransaction,LabTest,LabRequest,LabResult,Ward,Room,Bed,Admission,NursingNote,Vital,CareTask,HospitalService,Invoice,InvoiceItem,Payment,Discharge,EmergencyCase,Notification,AuditLog]:
    try: admin.site.register(model)
    except admin.sites.AlreadyRegistered: pass
