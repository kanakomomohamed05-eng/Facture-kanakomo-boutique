from django.core.paginator import (Paginator, EmptyPage, PageNotAnInteger)
from django.db.models import Q
from django.shortcuts import get_object_or_404

from .models import Invoice


def pagination(request, invoices):
    # default_page
    default_page = 1

    page = request.GET.get('page', default_page)

    # paginate items
    items_per_page = 5

    paginator = Paginator(invoices, items_per_page)

    try:
        items_page = paginator.page(page)
    except PageNotAnInteger:
        items_page = paginator.page(default_page)
    except EmptyPage:
        items_page = paginator.page(paginator.num_pages)

    return items_page


def get_invoice(pk, user=None):
    """ get invoice function (scoped to creator, message recipient, or superuser) """
    qs = Invoice.objects.select_related('customer', 'save_by')
    if user is not None and not user.is_superuser:
        qs = qs.filter(
            Q(save_by=user)
            | Q(supportmessage__recipient=user)
            | Q(supportmessage__sender=user)
        ).distinct()

    obj = get_object_or_404(qs, pk=pk)

    articles = obj.article_set.all()

    context = {
        'obj': obj,
        'articles': articles,
    }

    return context
