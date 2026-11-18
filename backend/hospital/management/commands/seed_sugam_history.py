"""Add clearly marked synthetic history to Sugam without changing his assignment."""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from hospital.models import Patient, UserProfile
from .seed_sugam_demo import Command as SyntheticHistorySeeder


class Command(BaseCommand):
    help = 'Add the built-in synthetic clinical history to an existing Sugam demo patient.'

    def add_arguments(self, parser):
        parser.add_argument('--patient-id', default='PT-2082')

    @transaction.atomic
    def handle(self, *args, **options):
        patient = Patient.objects.select_for_update().filter(
            patient_id=options['patient_id'], name__iexact='sugam',
        ).first()
        if not patient:
            raise CommandError('Could not find the expected Sugam patient; no data was changed.')

        existing_history = any((
            patient.consultations.exists(), patient.reports.exists(),
            patient.rag_chunks.exists(), patient.documented_conditions.exists(),
            patient.documented_allergies.exists(), patient.lab_results.exists(),
            patient.prescriptions.exists(),
        ))
        if existing_history and not patient.is_synthetic:
            raise CommandError(
                'This patient already has clinical history and is not marked synthetic; no data was changed.'
            )

        doctor = UserProfile.objects.filter(user__username='saroj.thapa', role='doctor').first()
        if not doctor:
            raise CommandError('The Saroj Thapa demo doctor account is missing; no data was changed.')

        patient.is_synthetic = True
        patient.condition = 'Synthetic demonstration history; see documented condition records.'
        patient.save(update_fields=['is_synthetic', 'condition', 'updated_at'])

        seeder = SyntheticHistorySeeder()
        seeder._seed_conditions(patient)
        seeder._seed_visits(patient, doctor)
        seeder._seed_labs(patient)
        seeder._seed_medications(patient, doctor)

        self.stdout.write(self.style.SUCCESS(
            f'Synthetic history added to {patient.patient_id}. Patient assignment was left unchanged.'
        ))
