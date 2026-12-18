from django.conf import settings
from django.utils import timezone

from .models import SupportMessage, UserPresence


def unread_messages(request):
    ctx = {
        'SITE_URL': getattr(settings, 'SITE_URL', 'https://facture-kanakomo-boutique.com'),
        'unread_messages_count': 0,
    }
    if request.user.is_authenticated:
        UserPresence.objects.update_or_create(
            user=request.user,
            defaults={'last_seen': timezone.now()},
        )
        ctx['unread_messages_count'] = SupportMessage.objects.filter(
            recipient=request.user, is_read=False
        ).count()
    return ctx
