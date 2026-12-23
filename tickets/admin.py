from django.contrib import admin
from .models import Category, Ticket, TicketAuditLog, TicketComment, TicketHistory


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'active')
    list_filter = ('active',)
    search_fields = ('name',)


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = (
        'ticket_number',
        'subject',
        'category',
        'priority',
        'status',
        'assigned_to',
        'due_at',
        'created_at',
    )
    list_filter = ('status', 'priority', 'category', 'assigned_to')
    search_fields = ('ticket_number', 'subject', 'customer_name', 'email')
    readonly_fields = ('ticket_number', 'created_at', 'resolved_at')


@admin.register(TicketComment)
class TicketCommentAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'author_name', 'created_at')
    search_fields = ('ticket__ticket_number', 'author_name', 'message')


@admin.register(TicketHistory)
class TicketHistoryAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'field_name', 'old_value', 'new_value', 'changed_by', 'changed_at')
    list_filter = ('field_name',)
    readonly_fields = ('ticket', 'changed_by', 'field_name', 'old_value', 'new_value', 'changed_at')


@admin.register(TicketAuditLog)
class TicketAuditLogAdmin(admin.ModelAdmin):
    list_display = (
        'ticket_number',
        'action',
        'field_name',
        'old_value',
        'new_value',
        'reason',
        'performed_by',
        'timestamp',
    )
    list_filter = ('action', 'field_name')
    search_fields = ('ticket_number', 'reason', 'old_value', 'new_value')
    readonly_fields = (
        'ticket',
        'ticket_number',
        'action',
        'field_name',
        'old_value',
        'new_value',
        'reason',
        'performed_by',
        'timestamp',
    )