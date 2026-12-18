from django.contrib import admin
from .models import * 
from django.utils.translation import gettext_lazy as _

# Register your models here.


class AdminCustomer(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone', 'address', 'sex', 'age', 'city', 'zip_code')

class AdminInvoice(admin.ModelAdmin):
    list_display = ('customer', 'save_by', 'invoice_date_time', 'total', 'last_updated_date', 'paid', 'invoice_type')    

class AdminSupportMessage(admin.ModelAdmin):
    list_display = ('sender', 'recipient', 'subject', 'invoice', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')


admin.site.register(Customer, AdminCustomer)
admin.site.register(Invoice, AdminInvoice)
admin.site.register(Article)
admin.site.register(SupportMessage, AdminSupportMessage)
admin.site.register(UserPresence)

admin.site.site_title = _("HOOYIA INVOICE SYSTEM")
admin.site.site_header = _("HOOYIA INVOICE SYSTEM")
admin.site.index_title = _("HOOYIA INVOICE SYSTEM")