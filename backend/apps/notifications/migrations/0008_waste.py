"""The reminder of the waste collection: a new event and a new category. Whoever saved their
channels before gets the category on every channel in use (an empty list stays switched off)."""

from django.db import migrations, models

FIELDS = ('email_categories', 'telegram_categories', 'whatsapp_categories')


def _each(apps, change):
    for channels in apps.get_model('notifications', 'NotificationSettings').objects.all():
        for field in FIELDS:
            setattr(channels, field, change(getattr(channels, field)))
        channels.save(update_fields=FIELDS)


def add_waste(apps, schema_editor):
    _each(apps, lambda chosen: [*chosen, 'WASTE'] if chosen and 'WASTE' not in chosen else chosen)


def remove_waste(apps, schema_editor):
    _each(apps, lambda chosen: [name for name in chosen if name != 'WASTE'])


class Migration(migrations.Migration):

    dependencies = [
        ('notifications', '0007_ownership_events'),
    ]

    operations = [
        migrations.AlterField(
            model_name='notification',
            name='event_type',
            field=models.CharField(choices=[('BILL_PUBLISHED', 'Bill Published'), ('BILL_CORRECTED', 'Bill Corrected'), ('PAYMENT_RECORDED', 'Payment Recorded'), ('PAYMENT_OVERDUE', 'Payment Overdue'), ('TARIFF_CHANGED', 'Tariff Changed'), ('EXPENSE_ADDED', 'Expense Added'), ('CLEANING_WEEK', 'Cleaning Week'), ('CLEANING_DAY', 'Cleaning Day'), ('SWAP_REQUESTED', 'Swap Requested'), ('SWAP_DECIDED', 'Swap Decided'), ('MAINTENANCE_DUE', 'Maintenance Due'), ('WASTE_PICKUP', 'Waste Pickup'), ('ACTIVITY', 'Activity'), ('OWNERSHIP_OFFERED', 'Ownership Offered'), ('OWNERSHIP_DECIDED', 'Ownership Decided')], max_length=20),
        ),
        migrations.RunPython(add_waste, remove_waste),
    ]
