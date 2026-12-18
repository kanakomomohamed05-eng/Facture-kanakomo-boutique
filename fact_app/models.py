from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Customer(models.Model):
    """
    Name: Customer model definition
    """
    SEX_TYPES = (
        ('M', _('Male')),
        ('F', _('Feminine')),
    )
    name = models.CharField(max_length=132)

    email = models.EmailField()

    phone = models.CharField(max_length=132)

    address = models.CharField(max_length=64)

    sex = models.CharField(max_length=1, choices=SEX_TYPES)

    age = models.CharField(max_length=12)

    city = models.CharField(max_length=32)

    zip_code = models.CharField(max_length=16)

    created_date = models.DateTimeField(auto_now_add=True)

    save_by = models.ForeignKey(User, on_delete=models.PROTECT)

    class Meta: 
        verbose_name = "Customer"
        verbose_name_plural = "Customers"

    def __str__(self):
        return self.name     



class Invoice(models.Model):
    """
    Name: Invoice model definition
    Description: 
    author: donaldtedom0@gmail.com
    """

    INVOICE_TYPE = (
        ('R', _('RECEIPT')),
        ('P', _('PROFORMA INVOICE')),
        ('I', _('INVOICE'))
    )

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)

    save_by = models.ForeignKey(User, on_delete=models.PROTECT)

    invoice_date_time = models.DateTimeField(auto_now_add=True)

    total = models.DecimalField(max_digits=500, decimal_places=2)

    last_updated_date = models.DateTimeField(null=True, blank=True)

    paid  = models.BooleanField(default=False)

    invoice_type = models.CharField(max_length=1, choices=INVOICE_TYPE)

    comments = models.TextField(null=True, max_length=1000, blank=True)

    
    class Meta:
        verbose_name = "Invoice"
        verbose_name_plural = "Invoices"

    def __str__(self):
           return f"{self.customer.name}_{self.invoice_date_time}"

    @property
    def get_total(self):
        articles = self.article_set.all()   
        total = sum(article.get_total for article in articles)
        return total    


class Article(models.Model):
    """
    Name: Article model definiton
    Descripiton: 
    Author: kanakomomohamed05@gmail.com.com
    """

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE)

    name = models.CharField(max_length=32)

    quantity = models.IntegerField()

    unit_price = models.DecimalField(max_digits=1000, decimal_places=2)

    total = models.DecimalField(max_digits=1000, decimal_places=2)

    class Meta:
        verbose_name = 'Article'
        verbose_name_plural = 'Articles'

    @property
    def get_total(self):
        total = self.quantity * self.unit_price   
        return total 


class SupportMessage(models.Model):
    """ Direct online messaging between normal users and the sole administrator """

    sender = models.ForeignKey(User, related_name='sent_support_messages', on_delete=models.CASCADE)
    recipient = models.ForeignKey(User, related_name='received_support_messages', on_delete=models.CASCADE)
    invoice = models.ForeignKey(Invoice, null=True, blank=True, on_delete=models.SET_NULL)
    subject = models.CharField(max_length=150, blank=True, default='')
    body = models.TextField(max_length=2000, blank=True, default='')
    audio_data = models.TextField(blank=True, default='')
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Message'
        verbose_name_plural = 'Messages'
        ordering = ['created_at']

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username} ({self.created_at:%Y-%m-%d %H:%M})"


class UserPresence(models.Model):
    """ Tracks online/offline status and typing indicator for users and admin """

    user = models.OneToOneField(User, related_name='presence', on_delete=models.CASCADE)
    last_seen = models.DateTimeField(default=timezone.now)
    typing_to = models.ForeignKey(User, null=True, blank=True, related_name='typing_from', on_delete=models.SET_NULL)
    typing_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'User Presence'
        verbose_name_plural = 'User Presences'

    @property
    def is_online(self):
        if not self.last_seen:
            return False
        return (timezone.now() - self.last_seen).total_seconds() <= 35

    def is_typing_to(self, target_user):
        if not target_user or self.typing_to_id != target_user.id or not self.typing_at:
            return False
        return (timezone.now() - self.typing_at).total_seconds() <= 6

    def __str__(self):
        status = 'Online' if self.is_online else 'Offline'
        return f"{self.user.username} ({status})"

        


