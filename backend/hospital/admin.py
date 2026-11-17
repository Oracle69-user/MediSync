from django.contrib import admin
from .models import (
    UserProfile, Patient, DoctorAssignment, Appointment, Consultation,
    Medicine, StockTransaction, Prescription, PrescriptionItem,
    Pharmacy, HospitalOrganization, PatientConsent, MedicalReport, AuditLog,
    MedicinePurchase, MedicinePurchaseItem, MedicineOrder, MedicineOrderItem,
)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'action', 'resource_type', 'resource_id', 'patient')
    list_filter = ('action', 'resource_type', 'created_at')
    search_fields = ('resource_id', 'patient__patient_id', 'actor__title')
    readonly_fields = tuple(field.name for field in AuditLog._meta.fields)
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


for model in (
    UserProfile, Patient, DoctorAssignment, Appointment, Consultation,
    Medicine, StockTransaction, Prescription, PrescriptionItem,
    Pharmacy, HospitalOrganization, PatientConsent, MedicalReport,
    MedicinePurchase, MedicinePurchaseItem, MedicineOrder, MedicineOrderItem,
):
    admin.site.register(model)

# Register your models here.
