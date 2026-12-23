from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tickets.models import Ticket, TicketHistory

User = get_user_model()


class TicketModelSLATests(TestCase):
    def test_sla_due_at_set_by_priority(self):
        staff = User.objects.create_user(
            username='sla_staff',
            email='sla_staff@example.com',
            password='password123',
            is_staff=True,
        )
        low_ticket = Ticket.objects.create(
            customer_name='Alice',
            email='alice@example.com',
            subject='Low priority issue',
            description='Details',
            priority='Low',
        )
        high_ticket = Ticket.objects.create(
            customer_name='Bob',
            email='bob@example.com',
            subject='High priority issue',
            description='Details',
            priority='High',
        )
        # SLA timer must NOT start until ticket is claimed/assigned
        self.assertIsNone(low_ticket.due_at)
        self.assertIsNone(high_ticket.due_at)

        before = timezone.now()
        low_ticket.assigned_to = staff
        low_ticket.save()
        high_ticket.assigned_to = staff
        high_ticket.save()

        self.assertAlmostEqual(
            (low_ticket.due_at - before).total_seconds(),
            timedelta(hours=48).total_seconds(),
            delta=60,
        )
        self.assertAlmostEqual(
            (high_ticket.due_at - before).total_seconds(),
            timedelta(hours=8).total_seconds(),
            delta=60,
        )

    def test_resolved_at_set_on_close_and_cleared_on_reopen(self):
        ticket = Ticket.objects.create(
            customer_name='Alice',
            email='alice@example.com',
            subject='Test ticket',
            description='Details',
            priority='Medium',
        )
        self.assertIsNone(ticket.resolved_at)

        ticket.status = 'Closed'
        ticket.save()
        self.assertIsNotNone(ticket.resolved_at)

        ticket.status = 'Open'
        ticket.save()
        self.assertIsNone(ticket.resolved_at)

    def test_is_overdue_property(self):
        ticket = Ticket.objects.create(
            customer_name='Alice',
            email='alice@example.com',
            subject='Past due ticket',
            description='Details',
            priority='High',
            due_at=timezone.now() - timedelta(hours=1),
        )
        self.assertTrue(ticket.is_overdue)

        ticket.status = 'Closed'
        ticket.save()
        self.assertFalse(ticket.is_overdue)


class TicketPermissionsAndWorkflowTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username='admin_user',
            email='admin@example.com',
            password='password123',
        )
        self.staff_user = User.objects.create_user(
            username='staff_user',
            email='staff@example.com',
            password='password123',
            is_staff=True,
        )
        self.customer_a = User.objects.create_user(
            username='cust_a',
            email='a@example.com',
            password='password123',
        )
        self.customer_b = User.objects.create_user(
            username='cust_b',
            email='b@example.com',
            password='password123',
        )
        self.ticket_a = Ticket.objects.create(
            customer_name='Secret Customer A',
            email='secret_a@example.com',
            subject='Login bug',
            description='Cannot sign in',
            priority='High',
            created_by=self.customer_a,
        )

    def test_unauthenticated_user_redirected(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 302)

    def test_customer_cannot_view_other_customers_ticket(self):
        self.client.force_login(self.customer_b)
        response = self.client.get(reverse('ticket_detail', args=[self.ticket_a.id]))
        self.assertEqual(response.status_code, 404)

    def test_staff_cannot_overwrite_customer_details_on_edit(self):
        # Staff must claim/own the ticket before editing it
        self.ticket_a.assigned_to = self.staff_user
        self.ticket_a.save()

        self.client.force_login(self.staff_user)
        response = self.client.post(
            reverse('edit_ticket', args=[self.ticket_a.id]),
            {
                'customer_name': 'Hacked Name',
                'email': 'hacked@example.com',
                'subject': 'Login bug updated',
                'description': 'Still investigating',
                'priority': 'Medium',
                'status': 'In Progress',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.ticket_a.refresh_from_db()
        self.assertEqual(self.ticket_a.customer_name, 'Secret Customer A')
        self.assertEqual(self.ticket_a.email, 'secret_a@example.com')
        self.assertEqual(self.ticket_a.status, 'In Progress')

    def test_edit_ticket_logs_history(self):
        self.client.force_login(self.superuser)
        self.client.post(
            reverse('edit_ticket', args=[self.ticket_a.id]),
            {
                'customer_name': self.ticket_a.customer_name,
                'email': self.ticket_a.email,
                'subject': self.ticket_a.subject,
                'description': self.ticket_a.description,
                'priority': 'Low',
                'status': 'Closed',
            },
        )
        history = TicketHistory.objects.filter(ticket=self.ticket_a)
        changed_fields = set(history.values_list('field_name', flat=True))
        self.assertIn('priority', changed_fields)
        self.assertIn('status', changed_fields) 