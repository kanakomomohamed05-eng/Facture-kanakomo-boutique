from django.urls import path
from . import views

urlpatterns = [
    path('', views.HomeView.as_view(), name='home'),
    path('login', views.UserLoginView.as_view(), name='login'),
    path('register', views.UserRegisterView.as_view(), name='register'),
    path('logout', views.user_logout, name='logout'),
    path('add-customer', views.AddCustomerView.as_view(), name='add-customer'),
    path('add-invoice', views.AddInvoiceView.as_view(), name='add-invoice'),
    path('view-invoice/<int:pk>', views.InvoiceVisualizationView.as_view(), name='view-invoice'),
    path('invoice-pdf/<int:pk>', views.get_invoice_pdf, name='invoice-pdf'),
    path('messages', views.MessagesView.as_view(), name='messages'),
    path('messages/<int:user_id>', views.MessagesView.as_view(), name='messages-thread'),
    path('messages/api/poll', views.messages_poll_api, name='messages-poll'),
    path('messages/api/poll/<int:user_id>', views.messages_poll_api, name='messages-poll-thread'),
    path('messages/api/typing', views.messages_typing_api, name='messages-typing'),
    path('messages/api/typing/<int:user_id>', views.messages_typing_api, name='messages-typing-thread'),
    path('messages/api/unread', views.messages_unread_api, name='messages-unread'),
    path('privacy', views.privacy_policy_view, name='privacy'),
]
