from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .auth import RegisterPatientView
from . import views

router=DefaultRouter()
routes=[
 ('staff',views.StaffViewSet,'staff'),('departments',views.DepartmentViewSet,'departments'),('services',views.ServiceViewSet,'services'),
 ('schedules',views.ScheduleViewSet,'schedules'),('patients',views.PatientViewSet,'patients'),('appointments',views.AppointmentViewSet,'appointments'),
 ('consultations',views.ConsultationViewSet,'consultations'),('prescriptions',views.PrescriptionViewSet,'prescriptions'),('medicines',views.MedicineViewSet,'medicines'),
 ('suppliers',views.SupplierViewSet,'suppliers'),('batches',views.BatchViewSet,'batches'),('inventory-transactions',views.InventoryTransactionViewSet,'inventory-transactions'),
 ('lab-tests',views.LabTestViewSet,'lab-tests'),('lab-requests',views.LabRequestViewSet,'lab-requests'),('lab-results',views.LabResultViewSet,'lab-results'),
 ('wards',views.WardViewSet,'wards'),('rooms',views.RoomViewSet,'rooms'),('beds',views.BedViewSet,'beds'),('admissions',views.AdmissionViewSet,'admissions'),
 ('nursing-notes',views.NursingNoteViewSet,'nursing-notes'),('vitals',views.VitalViewSet,'vitals'),('care-tasks',views.CareTaskViewSet,'care-tasks'),
 ('invoices',views.InvoiceViewSet,'invoices'),('payments',views.PaymentViewSet,'payments'),('discharges',views.DischargeViewSet,'discharges'),
 ('emergencies',views.EmergencyViewSet,'emergencies'),('notifications',views.NotificationViewSet,'notifications'),('audit-logs',views.AuditLogViewSet,'audit-logs'),
]
for prefix,viewset,basename in routes: router.register(prefix,viewset,basename=basename)

urlpatterns=[path('register-patient/',RegisterPatientView.as_view(),name='register-patient'),path('dashboard/',views.DashboardView.as_view(),name='dashboard'),path('doctors/',views.DoctorDirectoryView.as_view(),name='doctors'),path('',include(router.urls))]
