from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from hospital.models import Appointment, Consultation, DoctorAssignment, HospitalOrganization, Patient, Pharmacy, Prescription, UserProfile


class Command(BaseCommand):
    help = 'Create or refresh local doctor, reception, hospital, and IMS demo accounts.'

    @transaction.atomic
    def handle(self, *args, **options):
        doctor_user, _ = User.objects.get_or_create(username='saroj.thapa')
        doctor_user.set_password('test123')
        doctor_user.first_name = 'Saroj'
        doctor_user.last_name = 'Thapa'
        doctor_user.is_active = True
        doctor_user.save()
        doctor, _ = UserProfile.objects.update_or_create(user=doctor_user, defaults={
            'role': 'doctor', 'title': 'Saroj Thapa', 'specialization': 'General Medicine',
            'department': 'Clinical Services', 'avatar_initials': 'ST', 'avatar_tone': 'blue', 'is_available': True,
        })

        hospital_user, _ = User.objects.get_or_create(username='suju')
        hospital_user.set_password('test123')
        hospital_user.first_name = 'Suju'
        hospital_user.last_name = 'Hospital'
        hospital_user.is_active = True
        hospital_user.save()
        hospital_profile, _ = UserProfile.objects.update_or_create(user=hospital_user, defaults={
            'role': 'hospital', 'title': 'Suju Hospital', 'specialization': 'Hospital Administration',
            'department': 'Hospital Management', 'avatar_initials': 'SH', 'avatar_tone': 'green', 'is_available': True,
        })
        organization, _ = HospitalOrganization.objects.update_or_create(
            profile=hospital_profile, defaults={'name': 'Suju Hospital', 'address': '', 'phone': ''}
        )
        organization.doctors.add(doctor)
        receptionist_user, _ = User.objects.get_or_create(username='receptionist.alex')
        receptionist_user.set_password('test123')
        receptionist_user.first_name = 'Alex'
        receptionist_user.last_name = 'Rivera'
        receptionist_user.is_active = True
        receptionist_user.save()
        receptionist, _ = UserProfile.objects.update_or_create(user=receptionist_user, defaults={
            'role': 'receptionist', 'title': 'Alex Rivera', 'specialization': 'Front Desk Coordinator',
            'department': 'Reception & Patient Services', 'avatar_initials': 'AR', 'avatar_tone': 'peach', 'is_available': True,
        })
        organization.receptionists.add(receptionist)

        pharmacist_user, _ = User.objects.get_or_create(username='pharma.sam')
        pharmacist_user.set_password('test123')
        pharmacist_user.first_name = 'Sam'
        pharmacist_user.last_name = 'Chen'
        pharmacist_user.is_active = True
        pharmacist_user.save()
        UserProfile.objects.update_or_create(user=pharmacist_user, defaults={
            'role': 'pharmacist', 'title': 'Sam Chen', 'specialization': 'Pharmacy Services',
            'department': 'Inventory Management', 'avatar_initials': 'SC', 'avatar_tone': 'lavender', 'is_available': True,
        })

        Pharmacy.objects.get_or_create(
            license_number='MEDISYNC-DEMO-001',
            defaults={'name': 'MeroPharma Demo Pharmacy', 'phone': '', 'address': '', 'is_active': True},
        )

        # Keep support for the explicit optional sample dataset without touching other patients.
        patients = Patient.objects.filter(patient_id__in=['PT-2081', 'PT-2079', 'PT-2078', 'PT-2077', 'PT-2075', 'PT-2072'])
        patients.update(hospital=organization, assigned_doctor=doctor)
        DoctorAssignment.objects.filter(patient__in=patients, status='Active').exclude(doctor=doctor).update(status='Reassigned')
        for patient in patients:
            DoctorAssignment.objects.get_or_create(
                patient=patient, doctor=doctor, status='Active',
                defaults={'assigned_by': hospital_profile, 'notes': 'Hackathon demo assignment'},
            )
        Appointment.objects.filter(patient__hospital=organization).update(doctor=doctor)
        Consultation.objects.filter(patient__hospital=organization).update(doctor=doctor)
        Prescription.objects.filter(patient__hospital=organization).update(doctor=doctor)

        self.stdout.write(self.style.SUCCESS(
            'Local demo accounts ready: doctor saroj.thapa / test123; '
            'receptionist.alex / test123; IMS pharmacist pharma.sam / test123; hospital suju / test123.'
        ))
