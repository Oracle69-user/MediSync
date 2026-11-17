"""
Migration 0009: Add Supplier, InventoryAlert, ReorderRule, MedicineBatch
for full batch-level inventory management, FIFO dispensing, and smart alerts.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("hospital", "0008_appointment_completed_at_appointment_priority_and_more"),
    ]

    operations = [
        # --- Supplier ---
        migrations.CreateModel(
            name="Supplier",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=200)),
                ("contact_person", models.CharField(blank=True, max_length=150)),
                ("email", models.EmailField(blank=True)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("address", models.TextField(blank=True)),
                ("license_number", models.CharField(blank=True, max_length=80, unique=True, null=True)),
                ("is_active", models.BooleanField(default=True)),
                ("lead_time_days", models.SmallIntegerField(default=7)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        # --- ReorderRule ---
        migrations.CreateModel(
            name="ReorderRule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("minimum_stock", models.PositiveIntegerField(default=20)),
                ("reorder_quantity", models.PositiveIntegerField(default=100)),
                ("auto_generate_po", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("medicine", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="reorder_rule",
                    to="hospital.medicine",
                )),
                ("preferred_supplier", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    to="hospital.supplier",
                    related_name="reorder_rules",
                )),
            ],
        ),
        # --- MedicineBatch ---
        migrations.CreateModel(
            name="MedicineBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("batch_number", models.CharField(max_length=100)),
                ("barcode", models.CharField(blank=True, max_length=100)),
                ("manufacture_date", models.DateField(blank=True, null=True)),
                ("expiry_date", models.DateField()),
                ("received_date", models.DateField(auto_now_add=True)),
                ("quantity_received", models.PositiveIntegerField()),
                ("quantity_on_hand", models.PositiveIntegerField()),
                ("unit_cost", models.DecimalField(decimal_places=2, max_digits=10)),
                ("selling_price", models.DecimalField(decimal_places=2, max_digits=10)),
                ("location", models.CharField(blank=True, max_length=50)),
                ("status", models.CharField(
                    choices=[
                        ("active", "Active"),
                        ("quarantine", "Quarantine"),
                        ("expired", "Expired"),
                        ("depleted", "Depleted"),
                    ],
                    default="active",
                    max_length=20,
                )),
                ("expiry_alert_sent", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("medicine", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="batches",
                    to="hospital.medicine",
                )),
                ("supplier", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="batches",
                    to="hospital.supplier",
                )),
            ],
            options={"ordering": ["expiry_date", "created_at"]},
        ),
        # --- InventoryAlert ---
        migrations.CreateModel(
            name="InventoryAlert",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("alert_type", models.CharField(
                    choices=[
                        ("EXPIRY_NEAR", "Expiry Near"),
                        ("EXPIRED", "Expired"),
                        ("LOW_STOCK", "Low Stock"),
                        ("OUT_OF_STOCK", "Out of Stock"),
                        ("REORDER_TRIGGERED", "Reorder Triggered"),
                    ],
                    max_length=30,
                )),
                ("severity", models.CharField(
                    choices=[("INFO", "Info"), ("WARNING", "Warning"), ("CRITICAL", "Critical")],
                    max_length=10,
                    default="INFO",
                )),
                ("message", models.TextField()),
                ("threshold_value", models.IntegerField(blank=True, null=True)),
                ("is_read", models.BooleanField(default=False)),
                ("is_resolved", models.BooleanField(default=False)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("medicine", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="inventory_alerts",
                    to="hospital.medicine",
                )),
                ("batch", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="alerts",
                    to="hospital.medicinebatch",
                )),
                ("resolved_by", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="resolved_alerts",
                    to="hospital.userprofile",
                )),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
