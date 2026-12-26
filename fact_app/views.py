from decimal import Decimal, InvalidOperation
import datetime
from io import BytesIO
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from xhtml2pdf import pisa

from .models import Article, Customer, Invoice, SupportMessage, UserPresence
from .utils import get_invoice, pagination


class UserLoginView(View):
    """ Login page for normal users and administrator """

    template_name = 'auth/login.html'

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('home')
        return render(request, self.template_name)

    def post(self, request, *args, **kwargs):
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        next_url = request.POST.get('next') or request.GET.get('next')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            if user.is_active:
                login(request, user)
                messages.success(request, f"Bienvenue, {user.username} !")
                if next_url and next_url.startswith('/'):
                    return redirect(next_url)
                return redirect('home')
            messages.error(request, "Ce compte est désactivé. Contactez l'administrateur.")
        else:
            messages.error(request, "Nom d'utilisateur ou mot de passe incorrect.")

        return render(request, self.template_name, {'username': username})


class UserRegisterView(View):
    """ Registration page for normal users (never creates superuser/staff) """

    template_name = 'auth/register.html'

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('home')
        return render(request, self.template_name)

    def post(self, request, *args, **kwargs):
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')

        form_data = {
            'username': username,
            'email': email,
            'first_name': first_name,
            'last_name': last_name,
        }

        if not username or not email or not password1:
            messages.error(request, "Veuillez remplir tous les champs obligatoires.")
            return render(request, self.template_name, form_data)

        if password1 != password2:
            messages.error(request, "Les mots de passe ne correspondent pas.")
            return render(request, self.template_name, form_data)

        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, "Ce nom d'utilisateur est déjà pris.")
            return render(request, self.template_name, form_data)

        if User.objects.filter(email__iexact=email).exists():
            messages.error(request, "Cette adresse e-mail est déjà utilisée.")
            return render(request, self.template_name, form_data)

        try:
            validate_password(password1)
        except ValidationError as exc:
            for err in exc.messages:
                messages.error(request, err)
            return render(request, self.template_name, form_data)

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password1,
            first_name=first_name,
            last_name=last_name,
        )
        # Strictly normal user — only the sole admin has is_superuser/is_staff
        user.is_staff = False
        user.is_superuser = False
        user.save()

        login(request, user)
        messages.success(request, "Compte créé avec succès ! Bienvenue.")
        return redirect('home')


@login_required
def user_logout(request):
    """ Log out the current user """
    if request.method == 'POST':
        logout(request)
        messages.info(request, "Vous avez été déconnecté.")
    return redirect('login')


class HomeView(View):
    """ Main view: public SEO landing page for visitors; invoices dashboard for logged-in users """

    template_name = 'index.html'
    landing_template_name = 'landing.html'

    def _get_invoices(self, user):
        qs = Invoice.objects.select_related('customer', 'save_by').all().order_by('-invoice_date_time')
        if not user.is_superuser:
            qs = qs.filter(save_by=user)
        return qs

    def get(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return render(request, self.landing_template_name)
        all_invoices = self._get_invoices(request.user)
        total_count = all_invoices.count()
        paid_count = all_invoices.filter(paid=True).count()
        items = pagination(request, all_invoices)
        context = {
            'invoices': items,
            'total_invoices_count': total_count,
            'paid_invoices_count': paid_count,
            'unpaid_invoices_count': total_count - paid_count,
        }
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        # modify an invoice
        if request.POST.get('id_modified'):
            paid = request.POST.get('modified')
            try:
                qs = Invoice.objects.all() if request.user.is_superuser else Invoice.objects.filter(save_by=request.user)
                obj = qs.get(id=request.POST.get('id_modified'))
                obj.paid = (paid == 'True')
                obj.last_updated_date = timezone.now()
                obj.save()
                messages.success(request, _("Change made successfully."))
            except Exception as e:
                messages.error(request, f"Sorry, the following error has occured {e}.")

        # deleting an invoice
        if request.POST.get('id_supprimer'):
            try:
                qs = Invoice.objects.all() if request.user.is_superuser else Invoice.objects.filter(save_by=request.user)
                obj = qs.get(pk=request.POST.get('id_supprimer'))
                obj.delete()
                messages.success(request, _("The deletion was successful."))
            except Exception as e:
                messages.error(request, f"Sorry, the following error has occured {e}.")

        return redirect('home')


class AddCustomerView(LoginRequiredMixin, View):
    """ add new customer """

    template_name = 'add_customer.html'

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name)

    def post(self, request, *args, **kwargs):
        sex = request.POST.get('sex')
        if sex not in ('M', 'F'):
            messages.error(request, "Please select a valid gender.")
            return render(request, self.template_name)

        data = {
            'name': request.POST.get('name', '').strip(),
            'email': request.POST.get('email', '').strip(),
            'phone': request.POST.get('phone', '').strip(),
            'address': request.POST.get('address', '').strip(),
            'sex': sex,
            'age': request.POST.get('age', '').strip(),
            'city': request.POST.get('city', '').strip(),
            'zip_code': request.POST.get('zip', '').strip(),
            'save_by': request.user,
        }

        try:
            created = Customer.objects.create(**data)
            if created:
                messages.success(request, "Customer registered successfully.")
                return redirect('add-customer')
            else:
                messages.error(request, "Sorry, please try again the sent data is corrupt.")
        except Exception as e:
            messages.error(request, f"Sorry our system is detecting the following issues {e}.")

        return render(request, self.template_name)


class AddInvoiceView(LoginRequiredMixin, View):
    """ add a new invoice view """

    template_name = 'add_invoice.html'

    def _get_customers(self, user):
        qs = Customer.objects.select_related('save_by').all()
        if not user.is_superuser:
            qs = qs.filter(save_by=user)
        return qs

    def _get_context(self, user):
        return {
            'customers': self._get_customers(user),
        }

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, self._get_context(request.user))

    def post(self, request, *args, **kwargs):
        try:
            customer_id = request.POST.get('customer')
            invoice_type = request.POST.get('invoice_type')
            articles = request.POST.getlist('article')
            qties = request.POST.getlist('qty')
            units = request.POST.getlist('unit')
            comment = request.POST.get('comment', '')

            allowed_customers = self._get_customers(request.user)
            if not customer_id or not allowed_customers.filter(pk=customer_id).exists():
                messages.error(request, "Please select a valid customer.")
                return render(request, self.template_name, self._get_context(request.user))

            if invoice_type not in ('R', 'P', 'I'):
                messages.error(request, "Please select a valid invoice type.")
                return render(request, self.template_name, self._get_context(request.user))

            if not articles:
                messages.error(request, "Please add at least one item.")
                return render(request, self.template_name, self._get_context(request.user))

            parsed_items = []
            grand_total = Decimal('0.00')

            for index, article_name in enumerate(articles):
                name = article_name.strip()
                if not name:
                    raise ValueError("Item name cannot be empty.")
                try:
                    qty = int(qties[index])
                    unit_price = Decimal(units[index])
                except (IndexError, ValueError, InvalidOperation):
                    raise ValueError(f"Invalid quantity or unit price on line #{index + 1}.")

                if qty < 1 or unit_price < 0:
                    raise ValueError(f"Quantity must be >= 1 and unit price >= 0 on line #{index + 1}.")

                line_total = unit_price * qty
                grand_total += line_total
                parsed_items.append((name, qty, unit_price, line_total))

            with transaction.atomic():
                invoice = Invoice.objects.create(
                    customer_id=customer_id,
                    save_by=request.user,
                    total=grand_total,
                    invoice_type=invoice_type,
                    comments=comment,
                )

                items = [
                    Article(
                        invoice=invoice,
                        name=name,
                        quantity=qty,
                        unit_price=unit_price,
                        total=line_total,
                    )
                    for name, qty, unit_price, line_total in parsed_items
                ]

                created = Article.objects.bulk_create(items)

            if created:
                messages.success(request, "Data saved successfully.")
                return redirect('home')
            else:
                messages.error(request, "Sorry, please try again the sent data is corrupt.")

        except Exception as e:
            messages.error(request, f"Sorry the following error has occured {e}.")

        return render(request, self.template_name, self._get_context(request.user))


class InvoiceVisualizationView(LoginRequiredMixin, View):
    """ This view helps to visualize the invoice """

    template_name = 'invoice.html'

    def get(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        context = get_invoice(pk, user=request.user)
        return render(request, self.template_name, context)


@login_required
def get_invoice_pdf(request, *args, **kwargs):
    """ generate pdf file from html file """
    pk = kwargs.get('pk')
    context = get_invoice(pk, user=request.user)
    context['date'] = datetime.datetime.today()

    logo_path = os.path.join(settings.BASE_DIR, 'static', 'images', 'kanakomo_logo.jpeg')
    context['logo_path'] = logo_path if os.path.exists(logo_path) else None

    template = get_template('invoice-pdf.html')
    html = template.render(context)

    result = BytesIO()
    pisa_status = pisa.CreatePDF(src=html, dest=result, encoding='UTF-8')

    if pisa_status.err:
        return HttpResponse(
            'Error generating PDF. Please try again.',
            status=500,
            content_type='text/plain',
        )

    pdf = result.getvalue()
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="facture_{pk}.pdf"'
    return response


class MessagesView(LoginRequiredMixin, View):
    """ Online messaging between normal users and the sole administrator """

    template_name = 'messages.html'

    def _get_admin_user(self):
        return User.objects.filter(is_superuser=True).order_by('id').first()

    def _get_thread(self, user_a, user_b):
        return SupportMessage.objects.select_related('sender', 'recipient', 'invoice').filter(
            Q(sender=user_a, recipient=user_b) | Q(sender=user_b, recipient=user_a)
        ).order_by('created_at')

    def _build_context(self, request, user_id=None):
        if request.user.is_superuser:
            users_list = (
                User.objects.filter(is_superuser=False)
                .annotate(
                    unread_count=Count(
                        'sent_support_messages',
                        filter=Q(
                            sent_support_messages__recipient=request.user,
                            sent_support_messages__is_read=False,
                        ),
                    ),
                    total_messages=Count(
                        'sent_support_messages',
                        filter=Q(sent_support_messages__recipient=request.user),
                    ),
                )
                .order_by('-unread_count', '-total_messages', 'username')
            )

            selected_user = None
            if user_id:
                selected_user = get_object_or_404(User, pk=user_id, is_superuser=False)
            elif users_list.exists():
                selected_user = users_list.first()

            thread = []
            user_invoices = []
            if selected_user:
                SupportMessage.objects.filter(
                    sender=selected_user, recipient=request.user, is_read=False
                ).update(is_read=True, read_at=timezone.now())
                thread = self._get_thread(request.user, selected_user)
                user_invoices = Invoice.objects.select_related('customer').order_by('-invoice_date_time')[:30]

            presence_map = _get_presence_map([u.pk for u in users_list])
            users_with_presence = []
            for u in users_list:
                p = presence_map.get(u.pk, {'is_online': False, 'last_seen': ''})
                u.is_online = p['is_online']
                u.last_seen_str = p['last_seen']
                users_with_presence.append(u)

            selected_presence = _get_presence_info(selected_user) if selected_user else None

            return {
                'is_admin_inbox': True,
                'users_list': users_with_presence,
                'selected_user': selected_user,
                'selected_presence': selected_presence,
                'thread': thread,
                'user_invoices': user_invoices,
            }
        else:
            admin_user = self._get_admin_user()
            thread = []
            if admin_user:
                SupportMessage.objects.filter(
                    sender=admin_user, recipient=request.user, is_read=False
                ).update(is_read=True, read_at=timezone.now())
                thread = self._get_thread(request.user, admin_user)

            user_invoices = Invoice.objects.filter(save_by=request.user).order_by('-invoice_date_time')[:20]
            selected_presence = _get_presence_info(admin_user) if admin_user else None
            return {
                'is_admin_inbox': False,
                'admin_user': admin_user,
                'selected_user': admin_user,
                'selected_presence': selected_presence,
                'thread': thread,
                'user_invoices': user_invoices,
            }

    def get(self, request, user_id=None, *args, **kwargs):
        _touch_presence(request.user)
        context = self._build_context(request, user_id=user_id)
        return render(request, self.template_name, context)

    def post(self, request, user_id=None, *args, **kwargs):
        _touch_presence(request.user)
        body = request.POST.get('body', '').strip()
        subject = request.POST.get('subject', '').strip()
        invoice_id = request.POST.get('invoice_id', '').strip()
        audio_data = request.POST.get('audio_data', '').strip()

        if audio_data:
            if not audio_data.startswith('data:audio/') or ';base64,' not in audio_data:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'ok': False, 'error': 'Format audio invalide.'}, status=400)
                messages.error(request, "Format audio invalide.")
                return redirect('messages')
            if len(audio_data) > 2_500_000:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'ok': False, 'error': 'Audio trop volumineux (max 60s).'}, status=400)
                messages.error(request, "Audio trop volumineux.")
                return redirect('messages')

        if not body and not audio_data:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'ok': False, 'error': 'Le message ne peut pas être vide.'}, status=400)
            messages.error(request, "Le message ne peut pas être vide.")
            if request.user.is_superuser and user_id:
                return redirect('messages-thread', user_id=user_id)
            return redirect('messages')

        if request.user.is_superuser:
            target_id = user_id or request.POST.get('recipient_id')
            recipient = get_object_or_404(User, pk=target_id, is_superuser=False)
        else:
            recipient = self._get_admin_user()
            if recipient is None:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'ok': False, 'error': 'Aucun administrateur disponible.'}, status=400)
                messages.error(request, "Aucun administrateur disponible pour le moment.")
                return redirect('messages')

        invoice_obj = None
        if invoice_id:
            inv_qs = Invoice.objects.filter(pk=invoice_id)
            if not request.user.is_superuser:
                inv_qs = inv_qs.filter(save_by=request.user)
            invoice_obj = inv_qs.first()

        msg = SupportMessage.objects.create(
            sender=request.user,
            recipient=recipient,
            subject=subject,
            body=body,
            audio_data=audio_data,
            invoice=invoice_obj,
        )
        UserPresence.objects.filter(user=request.user).update(typing_to=None, typing_at=None)

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'ok': True,
                'message': _serialize_support_message(msg, request.user),
            })

        messages.success(request, "Message envoyé.")

        if request.user.is_superuser:
            return redirect('messages-thread', user_id=recipient.pk)
        return redirect('messages')


def _touch_presence(user):
    if user and user.is_authenticated:
        UserPresence.objects.update_or_create(
            user=user,
            defaults={'last_seen': timezone.now()},
        )


def _get_presence_info(user):
    if not user:
        return {'is_online': False, 'last_seen': ''}
    pres = UserPresence.objects.filter(user=user).first()
    if not pres:
        return {'is_online': False, 'last_seen': ''}
    return {
        'is_online': pres.is_online,
        'last_seen': timezone.localtime(pres.last_seen).strftime('%d/%m/%Y %H:%M') if pres.last_seen else '',
    }


def _get_presence_map(user_ids):
    result = {}
    for pres in UserPresence.objects.filter(user_id__in=user_ids):
        result[pres.user_id] = {
            'is_online': pres.is_online,
            'last_seen': timezone.localtime(pres.last_seen).strftime('%d/%m/%Y %H:%M') if pres.last_seen else '',
        }
    return result


def _serialize_support_message(msg, current_user):
    invoice_data = None
    if msg.invoice_id and msg.invoice:
        invoice_data = {
            'id': msg.invoice.pk,
            'total': str(msg.invoice.get_total),
            'view_url': reverse('view-invoice', kwargs={'pk': msg.invoice.pk}),
            'pdf_url': reverse('invoice-pdf', kwargs={'pk': msg.invoice.pk}),
        }
    return {
        'id': msg.pk,
        'sender': msg.sender.username,
        'is_admin': msg.sender.is_superuser,
        'is_mine': msg.sender_id == current_user.id,
        'subject': msg.subject or '',
        'body': msg.body or '',
        'audio_data': msg.audio_data or '',
        'is_read': msg.is_read,
        'read_at': timezone.localtime(msg.read_at).strftime('%H:%M') if msg.read_at else '',
        'created_at': timezone.localtime(msg.created_at).strftime('%d/%m/%Y %H:%M'),
        'invoice': invoice_data,
    }


@login_required
def messages_poll_api(request, user_id=None):
    """ Return new messages, live read receipts, and online/offline presence """
    _touch_presence(request.user)
    try:
        after_id = int(request.GET.get('after', '0'))
    except ValueError:
        after_id = 0

    selected_user = None
    if request.user.is_superuser:
        if user_id:
            selected_user = User.objects.filter(pk=user_id, is_superuser=False).first()
    else:
        selected_user = User.objects.filter(is_superuser=True).order_by('id').first()

    new_messages = []
    read_ids = []
    partner_presence = {'is_online': False, 'last_seen': ''}
    partner_typing = False

    if selected_user:
        # Mark incoming messages in this open thread as read FIRST
        SupportMessage.objects.filter(
            sender=selected_user, recipient=request.user, is_read=False
        ).update(is_read=True, read_at=timezone.now())

        qs = (
            SupportMessage.objects.select_related('sender', 'recipient', 'invoice')
            .filter(
                Q(sender=request.user, recipient=selected_user)
                | Q(sender=selected_user, recipient=request.user),
                pk__gt=after_id,
            )
            .order_by('created_at')
        )
        new_messages = [_serialize_support_message(m, request.user) for m in qs]

        # Return IDs of messages sent by current user that recipient has read ("Vu")
        read_ids = list(
            SupportMessage.objects.filter(
                sender=request.user, recipient=selected_user, is_read=True
            ).values_list('id', flat=True)
        )

        partner_presence = _get_presence_info(selected_user)
        p_obj = UserPresence.objects.filter(user=selected_user).first()
        partner_typing = p_obj.is_typing_to(request.user) if p_obj else False

    total_unread = SupportMessage.objects.filter(
        recipient=request.user, is_read=False
    ).count()

    users_unread = {}
    users_online = {}
    if request.user.is_superuser:
        rows = (
            SupportMessage.objects.filter(recipient=request.user, is_read=False)
            .values('sender_id')
            .annotate(cnt=Count('id'))
        )
        users_unread = {str(r['sender_id']): r['cnt'] for r in rows}

        all_user_ids = list(User.objects.filter(is_superuser=False).values_list('id', flat=True))
        pmap = _get_presence_map(all_user_ids)
        users_online = {str(uid): pmap.get(uid, {}).get('is_online', False) for uid in all_user_ids}

    return JsonResponse({
        'messages': new_messages,
        'read_ids': read_ids,
        'partner_presence': partner_presence,
        'partner_typing': partner_typing,
        'total_unread': total_unread,
        'users_unread': users_unread,
        'users_online': users_online,
    })


@login_required
def messages_typing_api(request, user_id=None):
    """ Record that the current user is currently typing in a chat thread """
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)

    if request.user.is_superuser:
        target = User.objects.filter(pk=user_id, is_superuser=False).first() if user_id else None
    else:
        target = User.objects.filter(is_superuser=True).order_by('id').first()

    if target:
        UserPresence.objects.update_or_create(
            user=request.user,
            defaults={'last_seen': timezone.now(), 'typing_to': target, 'typing_at': timezone.now()},
        )
    return JsonResponse({'ok': True})


@login_required
def messages_unread_api(request):
    """ Lightweight global notification + presence heartbeat """
    _touch_presence(request.user)
    unread_qs = (
        SupportMessage.objects.select_related('sender')
        .filter(recipient=request.user, is_read=False)
        .order_by('-created_at')
    )
    unread_count = unread_qs.count()
    latest = unread_qs.first()
    latest_data = None
    if latest:
        thread_url = (
            reverse('messages-thread', kwargs={'user_id': latest.sender_id})
            if request.user.is_superuser
            else reverse('messages')
        )
        if latest.body:
            preview = (latest.body[:70] + '...') if len(latest.body) > 70 else latest.body
        elif latest.audio_data:
            preview = "🎤 Message vocal"
        else:
            preview = "Nouveau message"
        latest_data = {
            'id': latest.pk,
            'sender': latest.sender.username,
            'preview': preview,
            'url': thread_url,
        }

    return JsonResponse({
        'unread_count': unread_count,
        'latest': latest_data,
    })


def robots_txt(request):
    """ robots.txt for Googlebot, Bingbot (Edge), and AI Search Bots (ChatGPT, Perplexity, Gemini, Claude) """
    site_url = getattr(settings, 'SITE_URL', 'https://facture-kanakomo-boutique.com')
    lines = [
        "# Standard & AI Search Engine Rules for KANAKOMO E-COMMERCE",
        "User-agent: *",
        "Allow: /",
        "Allow: /fr/",
        "Allow: /en/",
        "Allow: /fr/login",
        "Allow: /fr/register",
        "Allow: /en/login",
        "Allow: /en/register",
        "Allow: /fr/privacy",
        "Allow: /en/privacy",
        "Allow: /llms.txt",
        "Allow: /llms-full.txt",
        "Allow: /manifest.json",
        "Allow: /favicon.ico",
        "Disallow: /admin/",
        "Disallow: /fr/messages",
        "Disallow: /en/messages",
        "Disallow: /fr/add-customer",
        "Disallow: /en/add-customer",
        "Disallow: /fr/add-invoice",
        "Disallow: /en/add-invoice",
        "Disallow: /fr/view-invoice/",
        "Disallow: /en/view-invoice/",
        "Disallow: /fr/invoice-pdf/",
        "Disallow: /en/invoice-pdf/",
        "",
        "User-agent: OAI-SearchBot",
        "Allow: /",
        "Disallow: /admin/",
        "",
        "User-agent: ChatGPT-User",
        "Allow: /",
        "Disallow: /admin/",
        "",
        "User-agent: PerplexityBot",
        "Allow: /",
        "Disallow: /admin/",
        "",
        "User-agent: Google-Extended",
        "Allow: /",
        "Disallow: /admin/",
        "",
        "User-agent: ClaudeBot",
        "Allow: /",
        "Disallow: /admin/",
        "",
        f"Sitemap: {site_url}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def sitemap_xml(request):
    """ Multilingual XML Sitemap + Images + AI llms.txt for Google, Bing & AI Search """
    site_url = getattr(settings, 'SITE_URL', 'https://facture-kanakomo-boutique.com')
    today = datetime.date.today().isoformat()
    pages = [
        ("/fr/", "/en/", "weekly", "1.0", True),
        ("/fr/register", "/en/register", "monthly", "0.8", False),
        ("/fr/login", "/en/login", "monthly", "0.7", False),
        ("/fr/privacy", "/en/privacy", "yearly", "0.5", False),
    ]
    xml_parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">',
    ]
    for fr_path, en_path, freq, prio, with_img in pages:
        for path in (fr_path, en_path):
            xml_parts.append("  <url>")
            xml_parts.append(f"    <loc>{site_url}{path}</loc>")
            xml_parts.append(f'    <xhtml:link rel="alternate" hreflang="fr" href="{site_url}{fr_path}" />')
            xml_parts.append(f'    <xhtml:link rel="alternate" hreflang="en" href="{site_url}{en_path}" />')
            xml_parts.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{site_url}{fr_path}" />')
            if with_img:
                xml_parts.append("    <image:image>")
                xml_parts.append(f"      <image:loc>{site_url}/static/images/og-cover.png</image:loc>")
                xml_parts.append("      <image:title>KANAKOMO E-COMMERCE - Facturation en ligne et Factures PDF au Mali</image:title>")
                xml_parts.append("    </image:image>")
            xml_parts.append(f"    <lastmod>{today}</lastmod>")
            xml_parts.append(f"    <changefreq>{freq}</changefreq>")
            xml_parts.append(f"    <priority>{prio}</priority>")
            xml_parts.append("  </url>")

    # Include AI discovery files in sitemap
    for ai_path, prio in (("/llms.txt", "0.6"), ("/llms-full.txt", "0.6")):
        xml_parts.append("  <url>")
        xml_parts.append(f"    <loc>{site_url}{ai_path}</loc>")
        xml_parts.append(f"    <lastmod>{today}</lastmod>")
        xml_parts.append("    <changefreq>weekly</changefreq>")
        xml_parts.append(f"    <priority>{prio}</priority>")
        xml_parts.append("  </url>")

    xml_parts.append("</urlset>")
    return HttpResponse("\n".join(xml_parts), content_type="application/xml; charset=utf-8")


def favicon_ico(request):
    """ Serve root /favicon.ico for Google Search, Bing, Edge, and browsers """
    ico_path = os.path.join(settings.BASE_DIR, 'static', 'images', 'favicon.ico')
    if os.path.exists(ico_path):
        with open(ico_path, 'rb') as f:
            resp = HttpResponse(f.read(), content_type='image/x-icon')
            resp['Cache-Control'] = 'public, max-age=86400'
            return resp
    return HttpResponse(status=404)


def llms_txt(request):
    """ Standard llms.txt file for Generative Engine Optimization (GEO / AI Search) """
    site_url = getattr(settings, 'SITE_URL', 'https://facture-kanakomo-boutique.com')
    content = f"""# KANAKOMO E-COMMERCE — Facturation en ligne & Factures PDF (Mali)

> Application web et mobile gratuite de facturation en ligne, génération de factures PDF, devis proforma, reçus en FCFA, messagerie vocale en temps réel et guide vocal en français pour personnes non lettrées — basée à Sévaré, région de Mopti, Mali.

## Pages principales
- [Accueil (Français)]({site_url}/fr/): Présentation de la plateforme KANAKOMO E-COMMERCE, fonctionnalités, FAQ et coordonnées.
- [Home (English)]({site_url}/en/): English overview of KANAKOMO E-COMMERCE online invoicing platform.
- [Inscription gratuite]({site_url}/fr/register): Créer un compte utilisateur gratuit en 30 secondes.
- [Connexion]({site_url}/fr/login): Accéder à son espace personnel de factures PDF et messagerie en direct.
- [Politique de confidentialité]({site_url}/fr/privacy): Règles de confidentialité, sécurité des données et utilisation du microphone.
- [Documentation complète IA]({site_url}/llms-full.txt): Détails complets des services, fonctionnalités et coordonnées.

## Coordonnées officielles
- Entreprise : KANAKOMO E-COMMERCE
- Localisation : Commune de Sévaré, Région de Mopti, Mali
- Téléphones : +223 76 21 32 90 / +223 76 42 30 64 / +223 70 55 37 66 / +223 64 27 29 18
- Email : kanakomomohamed05@gmail.com
- Site officiel : {site_url}
"""
    return HttpResponse(content, content_type="text/plain; charset=utf-8")


def llms_full_txt(request):
    """ Detailed llms-full.txt knowledge document for ChatGPT, Perplexity, Gemini, Claude & Copilot """
    site_url = getattr(settings, 'SITE_URL', 'https://facture-kanakomo-boutique.com')
    content = f"""# KANAKOMO E-COMMERCE — Documentation Complète (GEO / Recherche IA)

## Résumé
KANAKOMO E-COMMERCE ({site_url}) est une plateforme malienne de facturation en ligne et de gestion de commandes clients basée à Sévaré (Région de Mopti, Mali). Elle permet aux clients et commerçants de créer, recevoir et télécharger des factures officielles PDF, des factures proforma et des reçus en francs CFA (XOF / FCFA), tout en communicant en temps réel par texte ou message vocal avec l'administrateur.

## Fonctionnalités clés
1. **Facturation PDF instantanée en FCFA** : Génération automatique de factures officielles, devis proforma et reçus en format PDF avec calcul automatique des sous-totaux et totaux, téléchargeables et imprimables en 1 clic.
2. **Messagerie en temps réel avec la boutique** : Chat instantané sans rechargement de page, statut *En ligne / Hors ligne*, indicateur *est en train d'écrire...*, accusé de lecture *✓✓ Vu / ✓ Non vu*, notifications sonores et envoi direct de factures PDF dans la discussion.
3. **Messages vocaux & Accessibilité pour personnes non lettrées** :
   - Enregistrement et lecture de messages vocaux arrondis dans le chat (Android, iPhone, Windows).
   - **Guide Vocal intégré (`🔊 Guide vocal`)** : lit à voix haute en français les boutons, les montants des factures en FCFA, le statut payé/non payé et les messages reçus.
   - **Dictée vocale (`🎙️ Dicter`)** : permet de parler au lieu d'écrire.
4. **Application Multi-appareils (PWA & Android)** : Fonctionne sur Android, iPhone (iOS), tablette et PC Windows, avec installation directe sur l'écran d'accueil (`manifest.json` + Service Worker).
5. **Sécurité & Confidentialité** : Chaque utilisateur dispose d'un espace privé isolé, protégé par chiffrement HTTPS et base PostgreSQL sécurisée.

## Questions Fréquentes (FAQ)
- **L'application KANAKOMO Facturation est-elle gratuite ?** Oui, l'inscription et l'utilisation de l'espace client sont 100% gratuites.
- **Une personne qui ne sait pas lire peut-elle utiliser le site ?** Oui, grâce au Guide Vocal en français qui lit chaque facture et message à voix haute, ainsi qu'aux messages vocaux et icônes visuelles simples.
- **Dans quelle devise sont calculées les factures ?** En Francs CFA (FCFA / XOF).
- **Où se situe KANAKOMO E-COMMERCE ?** À Sévaré, Région de Mopti, Mali.

## Contact
- Site web : {site_url}
- Email : kanakomomohamed05@gmail.com
- Téléphones : +223 76 21 32 90, +223 76 42 30 64, +223 70 55 37 66, +223 64 27 29 18
"""
    return HttpResponse(content, content_type="text/plain; charset=utf-8")


def manifest_json(request):
    """ Web App Manifest for Android, iOS, PWABuilder, and Google Play Store (TWA) """
    data = {
        "id": "/",
        "name": "KANAKOMO E-COMMERCE - Facturation",
        "short_name": "KANAKOMO",
        "description": "Facturation en ligne, factures PDF, devis proforma, reçus et messagerie vocale en direct — KANAKOMO E-COMMERCE (Sévaré, Mopti, Mali).",
        "start_url": "/fr/",
        "scope": "/",
        "display": "standalone",
        "display_override": ["standalone", "minimal-ui"],
        "orientation": "portrait-primary",
        "background_color": "#0f172a",
        "theme_color": "#1A233A",
        "lang": "fr",
        "dir": "ltr",
        "prefer_related_applications": False,
        "launch_handler": {
            "client_mode": ["navigate-existing", "auto"],
        },
        "edge_side_panel": {
            "preferred_width": 440,
        },
        "categories": ["business", "finance", "productivity"],
        "icons": [
            {
                "src": "/static/images/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/static/images/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/static/images/icon-512-maskable.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {
                "name": "Nouvelle facture",
                "short_name": "Facture",
                "url": "/fr/add-invoice",
                "icons": [{"src": "/static/images/icon-192.png", "sizes": "192x192"}],
            },
            {
                "name": "Messages en direct",
                "short_name": "Messages",
                "url": "/fr/messages",
                "icons": [{"src": "/static/images/icon-192.png", "sizes": "192x192"}],
            },
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json; charset=utf-8")


def service_worker_js(request):
    """ Service Worker enabling installable PWA + offline fallback for Google Play TWA """
    sw_code = """const CACHE_NAME = 'kanakomo-facture-v1';
const OFFLINE_URL = '/offline';
const PRECACHE_ASSETS = [
  OFFLINE_URL,
  '/static/style.css',
  '/static/images/icon-192.png',
  '/static/images/icon-512.png',
  '/static/images/kanakomo_logo.jpeg'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.includes('/messages/api/') || url.pathname.includes('/invoice-pdf/')) return;

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(event.request).then((cached) => cached || fetch(event.request))
    );
    return;
  }

  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request).catch(() => caches.match(OFFLINE_URL))
    );
  }
});
"""
    response = HttpResponse(sw_code, content_type="application/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


def assetlinks_json(request):
    """ Digital Asset Links for Google Play Trusted Web Activity (full-screen Android app) """
    package_name = os.environ.get("ANDROID_PACKAGE_NAME", "com.facture_kanakomo_boutique.twa").strip()
    default_fps = [
        # Google Play App Signing (Clé classique)
        "D6:15:21:27:3E:09:CF:EE:70:33:7A:BF:C7:F8:E8:B6:4F:3F:A5:61:6C:FF:D1:F5:22:BC:7A:2A:E5:A5:42:8A",
        # Google Play App Signing (Clé post-quantique)
        "0A:F9:31:3C:F2:10:34:05:CF:3D:A9:E7:70:D7:5B:A1:C2:6F:30:96:D6:20:BE:58:85:88:B6:F2:D5:11:A1:EA",
        # Clé d'importation PWABuilder (APK direct)
        "26:9E:F8:1A:2C:37:AF:44:F6:B7:B0:C3:4B:B1:2C:D1:71:BE:67:66:5C:13:AC:60:54:05:71:BA:39:D7:29:48",
    ]
    fingerprints_raw = os.environ.get("ANDROID_SHA256_FINGERPRINT", "").strip()
    fingerprints = [f.strip() for f in fingerprints_raw.split(",") if f.strip()]
    for fp in default_fps:
        if fp not in fingerprints:
            fingerprints.append(fp)

    payload = [{
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {
            "namespace": "android_app",
            "package_name": package_name,
            "sha256_cert_fingerprints": fingerprints,
        },
    }]
    return JsonResponse(payload, safe=False)


def offline_view(request):
    """ Friendly French offline fallback page for installed PWA / Android app """
    return render(request, 'offline.html')


def privacy_policy_view(request):
    """ Privacy Policy page required by Google Play Store """
    return render(request, 'privacy.html')
