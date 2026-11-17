import django.db.models.deletion
import django.utils.timezone
import hospital.fields
from django.db import migrations, models


SEED_PATIENTS = {
    'PT-2081': ('Olivia Rhye', '+1 (555) 789-0123'),
    'PT-2079': ('Phoenix Baker', '+1 (555) 890-1234'),
    'PT-2078': ('Lana Steiner', '+1 (555) 901-2345'),
    'PT-2077': ('Demi Wilkinson', '+1 (555) 012-3456'),
    'PT-2075': ('Candice Wu', '+1 (555) 123-7890'),
    'PT-2072': ('Natali Craig', '+1 (555) 234-8901'),
}


def mark_known_seed_patients_synthetic(apps, schema_editor):
    Patient = apps.get_model('hospital', 'Patient')
    for patient_id, (name, phone) in SEED_PATIENTS.items():
        Patient.objects.using(schema_editor.connection.alias).filter(
            patient_id=patient_id, name=name, phone=phone, user__isnull=True
        ).update(is_synthetic=True)


class Migration(migrations.Migration):
    dependencies = [('hospital', '0012_patientrecordchunk')]

    operations = [
        migrations.AddField(
            model_name='patient',
            name='is_synthetic',
            field=models.BooleanField(db_index=True, default=False),
        ),
        migrations.AddField(
            model_name='appointment',
            name='started_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='prescriptionitem',
            name='lifecycle_status',
            field=models.CharField(choices=[('Active', 'Active'), ('Discontinued', 'Discontinued'), ('Expired', 'Expired'), ('Historical', 'Historical')], default='Historical', max_length=20),
        ),
        migrations.AddField(
            model_name='prescriptionitem',
            name='start_date',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='prescriptionitem',
            name='end_date',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name='PatientCondition',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', hospital.fields.EncryptedTextField()),
                ('status', models.CharField(choices=[('Active', 'Active'), ('Resolved', 'Resolved'), ('Historical', 'Historical')], default='Active', max_length=20)),
                ('recorded_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ('notes', hospital.fields.EncryptedTextField(blank=True)),
                ('source_ref', models.CharField(blank=True, max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('patient', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='documented_conditions', to='hospital.patient')),
            ],
        ),
        migrations.CreateModel(
            name='PatientAllergy',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('substance', hospital.fields.EncryptedTextField()),
                ('reaction', hospital.fields.EncryptedTextField(blank=True)),
                ('severity', models.CharField(choices=[('Unknown', 'Unknown'), ('Mild', 'Mild'), ('Moderate', 'Moderate'), ('Severe', 'Severe')], default='Unknown', max_length=20)),
                ('status', models.CharField(choices=[('Active', 'Active'), ('Resolved', 'Resolved'), ('Unknown', 'Unknown')], default='Active', max_length=20)),
                ('recorded_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ('source_ref', models.CharField(blank=True, max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('patient', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='documented_allergies', to='hospital.patient')),
            ],
        ),
        migrations.CreateModel(
            name='LabResult',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('analyte', hospital.fields.EncryptedTextField()),
                ('value', hospital.fields.EncryptedTextField()),
                ('unit', hospital.fields.EncryptedTextField(blank=True)),
                ('reference_range', hospital.fields.EncryptedTextField(blank=True)),
                ('flag', models.CharField(choices=[('Unknown', 'Unknown'), ('Normal', 'Normal'), ('High', 'High'), ('Low', 'Low'), ('Abnormal', 'Abnormal')], default='Unknown', max_length=20)),
                ('measured_at', models.DateTimeField(db_index=True)),
                ('source_ref', models.CharField(blank=True, max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('patient', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='lab_results', to='hospital.patient')),
            ],
        ),
        migrations.RunPython(mark_known_seed_patients_synthetic, migrations.RunPython.noop),
    ]
