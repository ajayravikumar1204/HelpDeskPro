from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('create-ticket/', views.create_ticket, name='create_ticket'),
    path('my-tickets/', views.customer_tickets, name='customer_tickets'),
    path('tickets/', views.ticket_list, name='ticket_list'),
    path('tickets/<int:ticket_id>/', views.ticket_detail, name='ticket_detail'),
    path('tickets/<int:ticket_id>/claim/', views.claim_ticket, name='claim_ticket'),
    path('tickets/<int:ticket_id>/reassign/', views.reassign_ticket, name='reassign_ticket'),
    path('tickets/<int:ticket_id>/extend-due/', views.extend_due_time, name='extend_due_time'),
    path('tickets/<int:ticket_id>/comments/', views.add_comment, name='add_comment'),
    path('tickets/<int:ticket_id>/edit/', views.edit_ticket, name='edit_ticket'),
    path('tickets/<int:ticket_id>/delete/', views.delete_ticket, name='delete_ticket'),
    path('tickets/<int:ticket_id>/confirm-close/', views.confirm_close_ticket, name='confirm_close_ticket'),
    path('tickets/<int:ticket_id>/reopen/', views.reopen_ticket, name='reopen_ticket'),
    # path('register/', views.register, name='register'),
    path('customer/', views.customer_dashboard, name='customer_dashboard'),
    path('staff/', views.staff_dashboard, name='staff_dashboard'),
    path('admin/', views.admin_dashboard, name='admin_dashboard'),
]