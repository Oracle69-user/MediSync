from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('hospital', '0014_merge_20261118_0214'),
    ]

    operations = [
        migrations.AlterField(
            model_name='appointment',
            name='status',
            field=models.CharField(
                choices=[
                    ('Requested', 'Requested'),
                    ('Scheduled', 'Scheduled'),
                    ('Confirmed', 'Confirmed'),
                    ('In Progress', 'In Progress'),
                    ('Completed', 'Completed'),
                    ('Cancelled', 'Cancelled'),
                    ('No Show', 'No Show'),
                ],
                default='Scheduled',
                max_length=30,
            ),
        ),
    ]
