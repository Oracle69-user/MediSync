from rest_framework.permissions import BasePermission, SAFE_METHODS

class RolePermission(BasePermission):
    """Role and object-scope authorization; administrators can administer all modules."""
    READ = {
      'dashboard': {'admin','receptionist','doctor','nurse','pharmacist','lab_tech','billing','patient'},
      'doctors': {'admin','receptionist','doctor','nurse','patient'},
      'staff': {'admin'}, 'departments': {'admin','receptionist','doctor','nurse','lab_tech','billing'},
      'patients': {'admin','receptionist','doctor','nurse','lab_tech','pharmacist','billing','patient'},
      'appointments': {'admin','receptionist','doctor','patient'}, 'consultations': {'admin','doctor','patient'},
      'prescriptions': {'admin','doctor','pharmacist','patient'}, 'medicines': {'admin','doctor','pharmacist'},
      'suppliers': {'admin','pharmacist'}, 'batches': {'admin','pharmacist'}, 'inventory-transactions': {'admin','pharmacist'},
      'lab-tests': {'admin','doctor','lab_tech'}, 'lab-requests': {'admin','doctor','lab_tech','patient'},
      'lab-results': {'admin','doctor','lab_tech','patient'}, 'wards': {'admin','nurse'}, 'rooms': {'admin','nurse','receptionist'}, 'beds': {'admin','nurse','receptionist'},
      'admissions': {'admin','receptionist','doctor','nurse','patient'}, 'nursing-notes': {'admin','nurse','doctor'}, 'vitals': {'admin','nurse','doctor'},
      'care-tasks': {'admin','nurse','doctor'}, 'invoices': {'admin','billing','patient'}, 'payments': {'admin','billing','patient'},
      'discharges': {'admin','doctor','nurse','billing','patient'}, 'audit-logs': {'admin'}, 'notifications': {'admin','receptionist','doctor','nurse','pharmacist','lab_tech','billing','patient'},
      'services': {'admin','receptionist','billing'}, 'schedules': {'admin','receptionist','doctor'}, 'emergencies': {'admin','receptionist','doctor','nurse'},
    }
    WRITE = {
      'staff': {'admin'}, 'departments': {'admin'}, 'patients': {'admin','receptionist','patient'},
      'appointments': {'admin','receptionist','doctor','patient'}, 'consultations': {'admin','doctor'},
      'prescriptions': {'admin','doctor','pharmacist'}, 'medicines': {'admin','pharmacist'}, 'suppliers': {'admin','pharmacist'},
      'batches': {'admin','pharmacist'}, 'inventory-transactions': {'admin','pharmacist'}, 'lab-tests': {'admin','lab_tech'},
      'lab-requests': {'admin','doctor','lab_tech'}, 'lab-results': {'admin','lab_tech'}, 'wards': {'admin'}, 'rooms': {'admin'}, 'beds': {'admin'},
      'admissions': {'admin','receptionist','nurse'}, 'nursing-notes': {'admin','nurse'}, 'vitals': {'admin','nurse'}, 'care-tasks': {'admin','nurse','doctor'},
      'invoices': {'admin','billing'}, 'payments': {'admin','billing'}, 'discharges': {'admin','doctor','nurse','billing'},
      'audit-logs': set(), 'notifications': {'admin','receptionist','doctor','nurse','pharmacist','lab_tech','billing'},
      'services': {'admin'}, 'schedules': {'admin','doctor'}, 'emergencies': {'admin','receptionist','doctor','nurse'},
    }
    def has_permission(self, request, view):
        if getattr(view, 'action', None) in ('login', 'register'):
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        profile = getattr(request.user, 'hms_profile', None)
        if not profile or not profile.is_active:
            return False
        role = profile.role
        if role == 'admin': return True
        resource = getattr(view, 'basename', '') or getattr(view, 'resource', '')
        action = getattr(view, 'action', '')
        if resource=='prescriptions' and request.method not in SAFE_METHODS:
            return action=='dispense' and role=='pharmacist'
        if resource=='lab-requests' and request.method not in SAFE_METHODS:
            if action=='create': return role=='doctor'
            return role=='lab_tech' and action in ('status','result','verify')
        if resource=='notifications' and request.method not in SAFE_METHODS:
            return action=='mark_read'
        if resource=='admissions' and request.method not in SAFE_METHODS:
            if action=='create': return role in ('receptionist','nurse')
            return role in ('doctor','nurse','billing') and action=='discharge'
        if resource=='invoices' and request.method not in SAFE_METHODS:
            return action=='create' and role=='billing'
        actions = self.READ if request.method in SAFE_METHODS else self.WRITE
        return role in actions.get(resource, set())

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser or request.user.hms_profile.role == 'admin': return True
        role = request.user.hms_profile.role
        patient = obj if obj.__class__.__name__ == 'Patient' else getattr(obj, 'patient', None)
        if role == 'patient' and patient:
            return patient.user_id == request.user.id
        if role == 'doctor' and patient and obj.__class__.__name__ not in ('Appointment','Consultation','Prescription'):
            return patient.appointments.filter(doctor=request.user.hms_profile).exists()
        return True
