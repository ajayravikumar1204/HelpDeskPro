from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Ticket(models.Model):

    PRIORITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
    ]

    STATUS_CHOICES = [
        ('Open', 'Open'),
        ('In Progress', 'In Progress'),
        ('Waiting for Customer', 'Waiting for Customer'),
        ('Resolved', 'Resolved'),
        ('Closed', 'Closed'),
    ]

    SLA_HOURS = {
        'High': 8,
        'Medium': 24,
        'Low': 48,
    }

    ticket_number = models.CharField(max_length=20, unique=True, blank=True, null=True)
    customer_name = models.CharField(max_length=100)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    description = models.TextField()

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tickets',
    )

    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='Medium'
    )

    status = models.CharField(
        max_length=25,
        choices=STATUS_CHOICES,
        default='Open'
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_tickets',
    )

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tickets',
        limit_choices_to={'is_staff': True, 'is_superuser': False},
    )

    created_at = models.DateTimeField(auto_now_add=True)
    due_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def save(self, *args, **kwargs):
        # Start SLA timer ONLY when a ticket is assigned/claimed and due_at is not set yet
        if self.assigned_to is not None and self.due_at is None:
            hours = self.SLA_HOURS.get(self.priority, 24)
            self.due_at = timezone.now() + timedelta(hours=hours)

        # Stamp resolved_at when resolved/closed; clear it if reopened
        if self.status in ('Resolved', 'Closed') and self.resolved_at is None:
            self.resolved_at = timezone.now()
        elif self.status not in ('Resolved', 'Closed') and self.resolved_at is not None:
            self.resolved_at = None

        is_new = self.pk is None
        super().save(*args, **kwargs)

        # Auto-generate unique ticket_number after first save (uses PK)
        if is_new and not self.ticket_number:
            self.ticket_number = f'HD-{self.pk:04d}'
            Ticket.objects.filter(pk=self.pk).update(ticket_number=self.ticket_number)

    @property
    def is_overdue(self):
        if self.status in ('Resolved', 'Closed') or self.due_at is None:
            return False
        return timezone.now() > self.due_at

    def __str__(self):
        label = self.ticket_number or f'#{self.pk}'
        return f'{label} - {self.subject}'


class TicketComment(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    author_name = models.CharField(max_length=100)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'Comment on {self.ticket.subject} by {self.author_name}'


class TicketHistory(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name='history',
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ticket_changes',
    )
    field_name = models.CharField(max_length=50)
    old_value = models.CharField(max_length=200, blank=True)
    new_value = models.CharField(max_length=200, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        return f'{self.ticket.subject}: {self.field_name} ({self.old_value} -> {self.new_value})'


class TicketAuditLog(models.Model):
    ACTION_CHOICES = [
        ('CREATED', 'Created'),
        ('EDITED', 'Edited'),
        ('COMMENTED', 'Commented'),
        ('CLAIMED', 'Claimed'),
        ('REASSIGNED', 'Reassigned'),
        ('DELETED', 'Deleted'),
    ]

    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    ticket_number = models.CharField(max_length=20)
    action = models.CharField(max_length=15, choices=ACTION_CHOICES)
    field_name = models.CharField(max_length=50, blank=True)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    reason = models.TextField(blank=True)  # Captures why a ticket was deleted
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ticket_audit_logs',
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f'{self.ticket_number} - {self.action} ({self.timestamp:%Y-%m-%d %H:%M})'