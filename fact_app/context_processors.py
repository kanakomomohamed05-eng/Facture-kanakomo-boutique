from .models import SupportMessage


def unread_messages(request):
    if request.user.is_authenticated:
        count = SupportMessage.objects.filter(recipient=request.user, is_read=False).count()
        return {'unread_messages_count': count}
    return {'unread_messages_count': 0}
