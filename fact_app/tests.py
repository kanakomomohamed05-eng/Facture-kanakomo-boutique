from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from .models import Article, Customer, Invoice


class FactAppViewsTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username='admin_test',
            email='admin@example.com',
            password='password123',
        )
        self.client = Client()
        self.client.force_login(self.user)
        self.customer = Customer.objects.create(
            name='Test Client',
            email='client@example.com',
            phone='+22370000000',
            address='Rue 1',
            sex='M',
            age='25-35',
            city='Sevare',
            zip_code='1000',
            save_by=self.user,
        )
        self.invoice = Invoice.objects.create(
            customer=self.customer,
            save_by=self.user,
            total=Decimal('5000.00'),
            invoice_type='I',
            comments='Test comment',
        )
        self.article = Article.objects.create(
            invoice=self.invoice,
            name='Produit A',
            quantity=2,
            unit_price=Decimal('2500.00'),
            total=Decimal('5000.00'),
        )

    def test_home_view_get(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Client')

    def test_home_view_modify_paid_status(self):
        response = self.client.post(
            reverse('home'),
            {'id_modified': self.invoice.pk, 'modified': 'True'},
        )
        self.assertEqual(response.status_code, 302)
        self.invoice.refresh_from_db()
        self.assertTrue(self.invoice.paid)
        self.assertIsNotNone(self.invoice.last_updated_date)

    def test_add_customer_post(self):
        response = self.client.post(
            reverse('add-customer'),
            {
                'name': 'Nouveau Client',
                'email': 'new@example.com',
                'phone': '+22376112233',
                'address': 'Quartier 2',
                'sex': 'F',
                'age': '15-25',
                'city': 'Mopti',
                'zip': '2000',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Customer.objects.filter(name='Nouveau Client').exists())

    def test_add_invoice_post_saves_comment_and_computes_totals(self):
        response = self.client.post(
            reverse('add-invoice'),
            {
                'customer': self.customer.pk,
                'invoice_type': 'R',
                'article': ['Article 1', 'Article 2'],
                'qty': ['2', '3'],
                'unit': ['1000', '500.50'],
                'comment': 'Livraison rapide',
            },
        )
        self.assertEqual(response.status_code, 302)
        new_invoice = Invoice.objects.exclude(pk=self.invoice.pk).first()
        self.assertIsNotNone(new_invoice)
        self.assertEqual(new_invoice.comments, 'Livraison rapide')
        self.assertEqual(new_invoice.total, Decimal('3501.50'))
        self.assertEqual(new_invoice.article_set.count(), 2)

    def test_view_invoice_and_404(self):
        response = self.client.get(reverse('view-invoice', kwargs={'pk': self.invoice.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Produit A')

        response_404 = self.client.get(reverse('view-invoice', kwargs={'pk': 99999}))
        self.assertEqual(response_404.status_code, 404)

    def test_get_invoice_pdf_returns_valid_pdf(self):
        response = self.client.get(reverse('invoice-pdf', kwargs={'pk': self.invoice.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn(f'attachment; filename="facture_{self.invoice.pk}.pdf"', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'%PDF-'))
        self.assertGreater(len(response.content), 1000)

    def test_home_view_delete_invoice(self):
        response = self.client.post(
            reverse('home'),
            {'id_supprimer': self.invoice.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Invoice.objects.filter(pk=self.invoice.pk).exists())
