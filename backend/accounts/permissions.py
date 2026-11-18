from rest_framework.permissions import BasePermission


class MediSyncPermission(BasePermission):
    """Require JWT identity and constrain each API operation by staff role."""
    PUBLIC = {'auth_login', 'patient_register', 'token_refresh', 'schema', 'swagger-ui', 'redoc'}
    ROLE_RULES = {
        ('auth_me', 'GET'): {'doctor', 'receptionist', 'pharmacist', 'patient', 'hospital'},
        ('auth_logout', 'POST'): {'doctor', 'receptionist', 'pharmacist', 'patient', 'hospital'},
        ('list_users', 'GET'): {'doctor', 'receptionist'},
        ('list_doctors', 'GET'): {'doctor', 'receptionist', 'patient'},
        ('reception_overview', 'GET'): {'receptionist'},
        ('patients_list_create', 'GET'): {'doctor', 'receptionist', 'patient'},
        ('patients_list_create', 'POST'): {'receptionist'},
        ('patient_detail', 'GET'): {'doctor', 'receptionist', 'patient'},
        ('patient_detail', 'PUT'): {'doctor', 'receptionist', 'patient'},
        ('patient_detail', 'PATCH'): {'doctor', 'receptionist', 'patient'},
        ('patient_assign_doctor', 'POST'): {'receptionist'},
        ('appointments_list_create', 'GET'): {'doctor', 'receptionist'},
        ('appointments_list_create', 'POST'): {'doctor', 'receptionist'},
        ('appointment_update_status', 'PATCH'): {'doctor', 'receptionist'},
        ('appointment_update_status', 'PUT'): {'doctor', 'receptionist'},
        ('doctor_dashboard', 'GET'): {'doctor'},
        ('doctor_reports', 'GET'): {'doctor'},
        ('doctor_report_document', 'GET'): {'doctor'},
        ('patient_record_ingest', 'POST'): {'doctor'},
        ('patient_rag_query', 'POST'): {'doctor'},
        ('patient_record_summary', 'POST'): {'doctor'},
        ('doctor_assigned_patients', 'GET'): {'doctor'},
        ('doctor_patient_session_start', 'POST'): {'doctor'},
        ('doctor_patient_session_start', 'GET'): {'doctor'},
        ('doctor_patient_session_records', 'GET'): {'doctor'},
        ('doctor_patient_session_end', 'POST'): {'doctor'},
        ('doctor_patient_history', 'GET'): {'doctor', 'patient'},
        ('doctor_create_consultation', 'POST'): {'doctor'},
        ('doctor_prescriptions_list_create', 'GET'): {'doctor'},
        ('doctor_prescriptions_list_create', 'POST'): {'doctor'},
        ('doctor_prescriptions_list_create', 'PATCH'): {'doctor'},
        ('pharmacy_dashboard', 'GET'): {'pharmacist'},
        ('pharmacy_pos_inventory', 'GET'): {'pharmacist'},
        ('pharmacy_customers', 'GET'): {'pharmacist'},
        ('pharmacy_commerce', 'GET'): {'pharmacist'},
        ('pharmacy_checkout', 'POST'): {'pharmacist'},
        ('pharmacy_import_template', 'GET'): {'pharmacist'},
        ('pharmacy_import_stock', 'POST'): {'pharmacist'},
        ('pharmacy_sales', 'GET'): {'pharmacist'},
        ('pharmacy_sales', 'POST'): {'pharmacist'},
        ('pharmacy_bulk_import', 'POST'): {'pharmacist'},
        ('pharmacy_purchases', 'GET'): {'pharmacist'},
        ('pharmacy_purchases', 'POST'): {'pharmacist'},
        ('batches_list_create', 'GET'): {'pharmacist'},
        ('batches_list_create', 'POST'): {'pharmacist'},
        ('batch_detail', 'GET'): {'pharmacist'},
        ('batch_detail', 'PUT'): {'pharmacist'},
        ('batch_detail', 'PATCH'): {'pharmacist'},
        ('suppliers_list_create', 'GET'): {'pharmacist'},
        ('suppliers_list_create', 'POST'): {'pharmacist'},
        ('supplier_detail', 'GET'): {'pharmacist'},
        ('supplier_detail', 'PUT'): {'pharmacist'},
        ('supplier_detail', 'PATCH'): {'pharmacist'},
        ('supplier_detail', 'DELETE'): {'pharmacist'},
        ('medicines_list_create', 'GET'): {'doctor', 'pharmacist'},
        ('medicines_list_create', 'POST'): {'pharmacist'},
        ('medicine_detail', 'GET'): {'doctor', 'pharmacist'},
        ('medicine_detail', 'PUT'): {'pharmacist'},
        ('medicine_detail', 'PATCH'): {'pharmacist'},
        ('medicine_detail', 'DELETE'): {'pharmacist'},
        ('medicine_stock_update', 'POST'): {'pharmacist'},
        ('pharmacy_prescriptions_list', 'GET'): {'pharmacist'},
        ('pharmacy_fulfill_prescription', 'POST'): {'pharmacist'},
        ('pharmacy_deliver_prescription_item', 'POST'): {'pharmacist'},
        ('inventory_alerts_list', 'GET'): {'pharmacist'},
        ('inventory_alert_resolve', 'POST'): {'pharmacist'},
        ('run_inventory_scan', 'POST'): {'pharmacist'},
        ('stock_transactions_list', 'GET'): {'pharmacist'},
        ('reorder_rules', 'GET'): {'pharmacist'},
        ('reorder_rules', 'POST'): {'pharmacist'},
        ('patient_consents', 'GET'): {'patient'},
        ('patient_consents', 'POST'): {'patient'},
        ('patient_consent_detail', 'DELETE'): {'patient'},
        ('hospital_dashboard', 'GET'): {'hospital'},
        ('hospital_profile', 'GET'): {'hospital'},
        ('hospital_profile', 'PUT'): {'hospital'},
        ('hospital_profile', 'PATCH'): {'hospital'},
        ('hospital_doctors', 'GET'): {'hospital'},
        ('hospital_patients', 'GET'): {'hospital'},
        ('hospital_patients', 'POST'): {'hospital'},
        ('hospital_appointments', 'GET'): {'hospital'},
        ('hospital_patient_records', 'GET'): {'hospital'},
    }

    def has_permission(self, request, view):
        name = getattr(getattr(request, 'resolver_match', None), 'url_name', None)
        if name in self.PUBLIC:
            return True
        user = request.user
        if not user or not user.is_authenticated:
            return False
        try:
            role = user.profile.role
        except Exception:
            return False
        allowed = self.ROLE_RULES.get((name, request.method))
        return allowed is not None and role in allowed
