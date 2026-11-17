from django.urls import path
from rest_framework.decorators import api_view
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from . import views
from . import hospital_views


def endpoint(view, methods, request=None):
    wrapped = api_view(methods)(view)
    return extend_schema(methods=methods, request=request, responses={200: OpenApiTypes.ANY, 201: OpenApiTypes.ANY})(wrapped)


urlpatterns = [
    path('records/ingest/', endpoint(views.patient_record_ingest, ['POST']), name='patient_record_ingest'),
    path('query/patient-rag/', endpoint(views.patient_rag_query, ['POST']), name='patient_rag_query'),
    path('records/summary/', endpoint(views.patient_record_summary, ['POST']), name='patient_record_summary'),
    path('hospital/dashboard/', endpoint(hospital_views.hospital_dashboard, ['GET']), name='hospital_dashboard'),
    path('hospital/profile/', endpoint(hospital_views.hospital_profile, ['GET', 'PUT', 'PATCH']), name='hospital_profile'),
    path('hospital/doctors/', endpoint(hospital_views.hospital_doctors, ['GET']), name='hospital_doctors'),
    path('hospital/patients/', endpoint(hospital_views.hospital_patients, ['GET', 'POST']), name='hospital_patients'),
    path('hospital/appointments/', endpoint(hospital_views.hospital_appointments, ['GET']), name='hospital_appointments'),
    path('hospital/patients/<str:patient_id>/records/', endpoint(hospital_views.hospital_patient_records, ['GET']), name='hospital_patient_records'),
    path('reception/overview/', endpoint(views.reception_overview, ['GET']), name='reception_overview'),
    path('patients/', endpoint(views.patients_list_create, ['GET', 'POST']), name='patients_list_create'),
    path('patients/<str:patient_id>/', endpoint(views.patient_detail, ['GET', 'PUT', 'PATCH']), name='patient_detail'),
    path('patients/<str:patient_id>/assign-doctor/', endpoint(views.patient_assign_doctor, ['POST']), name='patient_assign_doctor'),
    path('patients/<str:patient_id>/consents/', endpoint(views.patient_consents, ['GET', 'POST']), name='patient_consents'),
    path('patients/<str:patient_id>/consents/<int:consent_id>/', endpoint(views.patient_consent_detail, ['DELETE']), name='patient_consent_detail'),
    path('appointments/', endpoint(views.appointments_list_create, ['GET', 'POST']), name='appointments_list_create'),
    path('appointments/<int:appt_id>/status/', endpoint(views.appointment_update_status, ['PATCH', 'PUT']), name='appointment_update_status'),
    path('doctor/dashboard/', endpoint(views.doctor_dashboard, ['GET']), name='doctor_dashboard'),
    path('doctor/reports/', endpoint(views.doctor_reports, ['GET']), name='doctor_reports'),
    path('doctor/reports/<int:report_id>/document/', endpoint(views.doctor_report_document, ['GET']), name='doctor_report_document'),
    path('doctor/assigned-patients/', endpoint(views.doctor_assigned_patients, ['GET']), name='doctor_assigned_patients'),
    path('doctor/patients/<str:patient_id>/sessions/', endpoint(views.doctor_patient_session_start, ['GET', 'POST']), name='doctor_patient_session_start'),
    path('doctor/patients/<str:patient_id>/sessions/<int:session_id>/records/', endpoint(views.doctor_patient_session_records, ['GET']), name='doctor_patient_session_records'),
    path('doctor/sessions/<int:session_id>/end/', endpoint(views.doctor_patient_session_end, ['POST']), name='doctor_patient_session_end'),
    path('doctor/patients/<str:patient_id>/history/', endpoint(views.doctor_patient_history, ['GET']), name='doctor_patient_history'),
    path('doctor/consultations/', endpoint(views.doctor_create_consultation, ['POST']), name='doctor_create_consultation'),
    path('doctor/prescriptions/', endpoint(views.doctor_prescriptions_list_create, ['GET', 'POST', 'PATCH']), name='doctor_prescriptions_list_create'),
]
