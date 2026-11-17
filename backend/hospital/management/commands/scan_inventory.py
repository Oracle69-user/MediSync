"""
Management command: scan_inventory
Runs the expiry scanner and stock monitor algorithms.
Flags medicines nearing expiry, marks expired batches, and raises low-stock alerts.

Usage:
  python manage.py scan_inventory
  python manage.py scan_inventory --thresholds 90 60 30 7
  python manage.py scan_inventory --dry-run
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from hospital.models import Medicine, MedicineBatch, InventoryAlert


ALERT_THRESHOLDS_DAYS = [90, 60, 30, 7]  # configurable per threshold arg


def _upsert_alert(alert_type, severity, medicine, batch, message, threshold_value):
    """Create a new alert or update severity on existing unresolved one."""
    alert, created = InventoryAlert.objects.get_or_create(
        alert_type=alert_type,
        medicine=medicine,
        batch=batch,
        is_resolved=False,
        defaults={'severity': severity, 'message': message, 'threshold_value': threshold_value},
    )
    if not created and alert.severity != severity:
        alert.severity = severity
        alert.message = message
        alert.threshold_value = threshold_value
        alert.save(update_fields=['severity', 'message', 'threshold_value'])
    return alert, created


class Command(BaseCommand):
    help = 'Scan medicine inventory for expiry and low-stock conditions, generate alerts.'

    def add_arguments(self, parser):
        parser.add_argument('--thresholds', nargs='+', type=int, default=ALERT_THRESHOLDS_DAYS,
                            help='Days-to-expiry threshold values (default: 90 60 30 7)')
        parser.add_argument('--dry-run', action='store_true', help='Report findings without saving alerts.')

    def handle(self, *args, **options):
        today = timezone.now().date()
        thresholds = sorted(options['thresholds'], reverse=True)
        dry_run = options['dry_run']
        created_count = 0
        updated_count = 0

        self.stdout.write(f"[scan_inventory] Running {'DRY RUN — ' if dry_run else ''}expiry + stock scan...")

        # ── 1. EXPIRY SCAN ON MedicineBatch ──────────────────────────────────
        for threshold in thresholds:
            target_date = today + timedelta(days=threshold)
            batches = MedicineBatch.objects.filter(
                status='active',
                expiry_date__lte=target_date,
                quantity_on_hand__gt=0,
            ).select_related('medicine')

            for batch in batches:
                days_left = (batch.expiry_date - today).days

                if days_left < 0:
                    alert_type = 'EXPIRED'
                    severity = 'CRITICAL'
                    msg = (f"{batch.medicine.name} · Batch {batch.batch_number} EXPIRED "
                           f"{abs(days_left)} day(s) ago. {batch.quantity_on_hand} units at risk.")
                elif days_left <= 7:
                    alert_type = 'EXPIRY_NEAR'
                    severity = 'CRITICAL'
                    msg = (f"{batch.medicine.name} · Batch {batch.batch_number} expires in "
                           f"{days_left} day(s). {batch.quantity_on_hand} units — URGENT action required.")
                elif days_left <= 30:
                    alert_type = 'EXPIRY_NEAR'
                    severity = 'WARNING'
                    msg = (f"{batch.medicine.name} · Batch {batch.batch_number} expires in "
                           f"{days_left} day(s). {batch.quantity_on_hand} units available.")
                else:
                    alert_type = 'EXPIRY_NEAR'
                    severity = 'INFO'
                    msg = (f"{batch.medicine.name} · Batch {batch.batch_number} expires in "
                           f"{days_left} day(s). Plan dispensing or return to supplier.")

                self.stdout.write(f"  [{severity}] {alert_type}: {msg}")
                if not dry_run:
                    _, new = _upsert_alert(alert_type, severity, batch.medicine, batch, msg, days_left)
                    if new:
                        created_count += 1
                    else:
                        updated_count += 1

        # ── 2. MARK EXPIRED BATCHES ───────────────────────────────────────────
        if not dry_run:
            expired_updated = MedicineBatch.objects.filter(
                expiry_date__lt=today, status='active'
            ).update(status='expired')
            if expired_updated:
                self.stdout.write(f"  [INFO] Marked {expired_updated} batch(es) as expired.")

        # ── 3. EXPIRY SCAN ON flat Medicine.expiry_date (legacy) ─────────────
        for threshold in thresholds:
            target_date = today + timedelta(days=threshold)
            meds = Medicine.objects.filter(
                expiry_date__lte=target_date,
                stock__gt=0,
            )
            for med in meds:
                days_left = (med.expiry_date - today).days
                if days_left < 0:
                    alert_type, severity = 'EXPIRED', 'CRITICAL'
                    msg = f"{med.name} EXPIRED {abs(days_left)} day(s) ago. {med.stock} units in stock."
                elif days_left <= 7:
                    alert_type, severity = 'EXPIRY_NEAR', 'CRITICAL'
                    msg = f"{med.name} expires in {days_left} day(s). URGENT: {med.stock} units at risk."
                elif days_left <= 30:
                    alert_type, severity = 'EXPIRY_NEAR', 'WARNING'
                    msg = f"{med.name} expires in {days_left} day(s). {med.stock} units available."
                else:
                    alert_type, severity = 'EXPIRY_NEAR', 'INFO'
                    msg = f"{med.name} expires in {days_left} day(s). Plan dispensing ahead."

                self.stdout.write(f"  [{severity}] {alert_type} (medicine): {msg}")
                if not dry_run:
                    _, new = _upsert_alert(alert_type, severity, med, None, msg, days_left)
                    if new:
                        created_count += 1

        # ── 4. LOW-STOCK / OUT-OF-STOCK SCAN ─────────────────────────────────
        all_medicines = Medicine.objects.all()
        for med in all_medicines:
            stock = med.stock
            threshold = med.min_threshold

            if stock <= 0:
                alert_type, severity = 'OUT_OF_STOCK', 'CRITICAL'
                msg = f"{med.name} is OUT OF STOCK. Reorder {getattr(med, 'reorder_quantity', 100)} units immediately."
            elif stock <= threshold:
                alert_type, severity = 'LOW_STOCK', 'WARNING'
                msg = f"{med.name} is LOW: {stock} units remaining (minimum threshold: {threshold})."
            elif stock <= int(threshold * 1.5):
                alert_type, severity = 'LOW_STOCK', 'INFO'
                msg = f"{med.name} stock is approaching minimum: {stock} units (threshold: {threshold})."
            else:
                # Resolve any existing low-stock alert if stock is healthy again
                if not dry_run:
                    InventoryAlert.objects.filter(
                        medicine=med,
                        alert_type__in=['LOW_STOCK', 'OUT_OF_STOCK'],
                        is_resolved=False,
                    ).update(is_resolved=True, resolved_at=timezone.now())
                continue

            self.stdout.write(f"  [{severity}] {alert_type}: {msg}")
            if not dry_run:
                _, new = _upsert_alert(alert_type, severity, med, None, msg, stock)
                if new:
                    created_count += 1

        self.stdout.write(self.style.SUCCESS(
            f"[scan_inventory] Done. {created_count} alert(s) created, {updated_count} updated."
            + (" (DRY RUN — nothing saved)" if dry_run else "")
        ))
