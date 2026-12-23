from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Category, Ticket

User = get_user_model()


class HelpDeskAPITests(APITestCase):
    def setUp(self):
        self.customer_a = User.objects.create_user(username='customer_a', password='password123')
        self.customer_b = User.objects.create_user(username='customer_b', password='password123')
        self.staff = User.objects.create_user(username='agent1', password='password123', is_staff=True)
        self.superuser = User.objects.create_superuser(
            username='admin1',
            email='admin@example.com',
            password='password123',
        )

        self.category = Category.objects.create(name='Technical', description='Tech issues')

        self.ticket_a = Ticket.objects.create(
            customer_name='Customer A',
            email='a@example.com',
            subject='Login issue',
            description='Cannot sign in',
            category=self.category,
            priority='High',
            status='Open',
            created_by=self.customer_a,
        )
        self.ticket_b = Ticket.objects.create(
            customer_name='Customer B',
            email='b@example.com',
            subject='Billing question',
            description='Need invoice',
            category=self.category,
            priority='Low',
            status='Open',
            created_by=self.customer_b,
        )

    def test_unauthenticated_access_rejected(self):
        res = self.client.get('/api/tickets/')
        self.assertIn(res.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_customer_cannot_view_other_customer_ticket(self):
        self.client.force_authenticate(user=self.customer_a)
        res = self.client.get('/api/tickets/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in res.data]
        self.assertIn(self.ticket_a.id, ids)
        self.assertNotIn(self.ticket_b.id, ids)

        detail_res = self.client.get(f'/api/tickets/{self.ticket_b.id}/')
        self.assertEqual(detail_res.status_code, status.HTTP_404_NOT_FOUND)

    def test_staff_cannot_see_customer_details(self):
        self.client.force_authenticate(user=self.staff)
        res = self.client.get(f'/api/tickets/{self.ticket_a.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertNotIn('customer_name', res.data)
        self.assertNotIn('email', res.data)

    def test_only_superuser_can_assign_ticket(self):
        self.client.force_authenticate(user=self.customer_a)
        res = self.client.post(f'/api/tickets/{self.ticket_a.id}/assign/', {'assigned_to': self.staff.id})
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.superuser)
        res = self.client.post(f'/api/tickets/{self.ticket_a.id}/assign/', {'assigned_to': self.staff.id})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.ticket_a.refresh_from_db()
        self.assertEqual(self.ticket_a.assigned_to, self.staff)

    def test_unique_ticket_number_and_sla_due_time(self):
        self.assertIsNotNone(self.ticket_a.ticket_number)
        self.assertIsNotNone(self.ticket_b.ticket_number)
        self.assertNotEqual(self.ticket_a.ticket_number, self.ticket_b.ticket_number)

        # SLA timer starts only when assigned/claimed
        self.assertIsNone(self.ticket_a.due_at)
        before = timezone.now()
        self.ticket_a.assigned_to = self.staff
        self.ticket_a.save()
        self.ticket_a.refresh_from_db()

        diff_a = self.ticket_a.due_at - before
        self.assertAlmostEqual(diff_a.total_seconds(), timedelta(hours=8).total_seconds(), delta=60)

    def test_invalid_priority_and_status_rejected(self):
        self.client.force_authenticate(user=self.customer_a)
        res = self.client.post('/api/tickets/', {
            'customer_name': 'Customer A',
            'email': 'a@example.com',
            'subject': 'Bad ticket',
            'description': 'Invalid values',
            'priority': 'SuperUrgent',
            'status': 'Unknown',
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_comment_uses_authenticated_author(self):
        # Staff must claim/own the ticket before commenting
        self.ticket_a.assigned_to = self.staff
        self.ticket_a.save()

        self.client.force_authenticate(user=self.staff)
        res = self.client.post(f'/api/tickets/{self.ticket_a.id}/comments/', {
            'message': 'Working on this now.',
            'author_name': 'FakeName',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['author_name'], self.staff.username)

    def test_resolved_ticket_sets_resolved_at(self):
        self.assertIsNone(self.ticket_a.resolved_at)
        self.ticket_a.status = 'Resolved'
        self.ticket_a.save()
        self.ticket_a.refresh_from_db()
        self.assertIsNotNone(self.ticket_a.resolved_at)

    def test_filter_and_search(self):
        self.client.force_authenticate(user=self.superuser)
        res = self.client.get('/api/tickets/?priority=High')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]['subject'], 'Login issue')

        search_res = self.client.get('/api/tickets/?search=Billing')
        self.assertEqual(search_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(search_res.data), 1)
        self.assertEqual(search_res.data[0]['subject'], 'Billing question')