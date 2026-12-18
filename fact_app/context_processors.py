from django.conf import settings
from .models import SupportMessage


def unread_messages(request):
    ctx = {
        'SITE_URL': getattr(settings, 'SITE_URL', 'https://facture-kanakomo-boutique.com'),
        'unread_messages_count': 0,
    }
    if request.user.is_authenticated:
        ctx['unread_messages_count'] = SupportMessage.objects.filter(
            recipient=request.user, is_read=False
        ).count()
    return ctx

