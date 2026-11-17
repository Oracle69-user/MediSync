from django.urls import path
from . import views

urlpatterns = [
    # Auth & Users
    path('auth/login/', views.auth_login, name='auth_login'),
    path('auth/me/', views.auth_me, name='auth_me'),
    path('auth/users/', views.list_users, name='list_users'),
    path('doctors/', views.list_doctors, name='list_doctors'),

    # Reception Portal
    path('reception/overview/', views.reception_overview, name='reception_overview'),
    path('patients/', views.patients_list_create, name='patients_list_create'),
    path('patients/<str:patient_id>/', views.patient_detail, name='patient_detail'),
    path('patients/<str:patient_id>/assign-doctor/', views.patient_assign_doctor, name='patient_assign_doctor'),
    path('appointments/', views.appointments_list_create, name='appointments_list_create'),
    path('appointments/<int:appt_id>/status/', views.appointment_update_status, name='appointment_update_status'),

    # Doctor Portal
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor/assigned-patients/', views.doctor_assigned_patients, name='doctor_assigned_patients'),
    path('doctor/patients/<str:patient_id>/history/', views.doctor_patient_history, name='doctor_patient_history'),
    path('doctor/consultations/', views.doctor_create_consultation, name='doctor_create_consultation'),
    path('doctor/prescriptions/', views.doctor_prescriptions_list_create, name='doctor_prescriptions_list_create'),

    # Pharmacy Portal
    path('pharmacy/dashboard/', views.pharmacy_dashboard, name='pharmacy_dashboard'),
    path('medicines/', views.medicines_list_create, name='medicines_list_create'),
    path('medicines/<int:med_id>/', views.medicine_detail, name='medicine_detail'),
    path('medicines/<int:med_id>/stock/', views.medicine_stock_update, name='medicine_stock_update'),
    path('pharmacy/prescriptions/', views.pharmacy_prescriptions_list, name='pharmacy_prescriptions_list'),
    path('pharmacy/prescriptions/<int:rx_id>/fulfill/', views.pharmacy_fulfill_prescription, name='pharmacy_fulfill_prescription'),
]
