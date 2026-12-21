from django.contrib import admin

from apps.expenses.models import SharedExpense


@admin.register(SharedExpense)
class SharedExpenseAdmin(admin.ModelAdmin):
    """Shared purchases per apartment and year."""

    list_display = ("expense_date", "apartment", "paid_by", "amount", "entry_type", "billing_year")
    list_filter = ("apartment", "billing_year", "entry_type")
