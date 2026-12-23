from datetime import timedelta

from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from tickets.models import Ticket, TicketAuditLog, TicketComment, TicketHistory

from .forms import CustomerRegistrationForm

User = get_user_model()


def is_staff_user(user):
    return user.is_staff


def get_visible_tickets_for_user(user):
    if user.is_superuser:
        return Ticket.objects.all()
    if user.is_staff:
        return Ticket.objects.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    return Ticket.objects.filter(created_by=user)


@login_required
def home(request):
    if not request.user.is_staff:
        return redirect('customer_tickets')

    qs = get_visible_tickets_for_user(request.user)

    overdue_tickets = qs.exclude(status__in=('Resolved', 'Closed')).filter(
        due_at__lt=timezone.now()
    ).count()

    staff_performance = []
    customers = []
    superusers = []

    if request.user.is_superuser:
        staff_performance = (
            User.objects.filter(is_staff=True, is_superuser=False)
            .annotate(
                total_assigned=Count('assigned_tickets'),
                tickets_cleared=Count(
                    'assigned_tickets',
                    filter=Q(assigned_tickets__status='Closed'),
                ),
                pending_tickets=Count(
                    'assigned_tickets',
                    filter=~Q(assigned_tickets__status='Closed'),
                ),
            )
            .order_by('-tickets_cleared')
        )

        customers = (
            User.objects.filter(is_staff=False, is_superuser=False)
            .annotate(total_tickets=Count('created_tickets'))
            .order_by('-date_joined')
        )

        superusers = (
            User.objects.filter(is_superuser=True)
            .order_by('-date_joined')
        )

    context = {
        'total_tickets': qs.count(),
        'open_tickets': qs.filter(status='Open').count(),
        'progress_tickets': qs.filter(status='In Progress').count(),
        'closed_tickets': qs.filter(status='Closed').count(),
        'overdue_tickets': overdue_tickets,
        'recent_tickets': qs.order_by('-created_at')[:5],
        'can_view_customer_details': request.user.is_superuser,
        'staff_performance': staff_performance,
        'customers': customers,
        'superusers': superusers,
    }

    return render(request, 'dashboard/home.html', context)


@login_required
def create_ticket(request):
    if request.user.is_staff or request.user.is_superuser:
        return redirect('home')

    if request.method == 'POST':
        ticket = Ticket.objects.create(
            customer_name=request.POST.get('customer_name'),
            email=request.POST.get('email'),
            subject=request.POST.get('subject'),
            description=request.POST.get('description'),
            priority=request.POST.get('priority'),
            created_by=request.user,
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket.ticket_number or f'HD-{ticket.pk:04d}',
            action='CREATED',
            field_name='Ticket',
            new_value=f'{ticket.subject} ({ticket.priority})',
            performed_by=request.user,
        )
        return redirect('customer_tickets')

    return render(request, 'dashboard/create_ticket.html')


@user_passes_test(is_staff_user)
def ticket_list(request):
    tickets = get_visible_tickets_for_user(request.user).select_related(
        'assigned_to'
    ).order_by('-created_at')

    search_query = request.GET.get('q', '').strip()
    priority = request.GET.get('priority', '')
    status = request.GET.get('status', '')
    assigned_filter = request.GET.get('assigned', '')

    if search_query:
        if request.user.is_superuser:
            tickets = tickets.filter(
                Q(customer_name__icontains=search_query) |
                Q(subject__icontains=search_query)
            )
        else:
            tickets = tickets.filter(subject__icontains=search_query)

    if priority:
        tickets = tickets.filter(priority=priority)

    if status:
        tickets = tickets.filter(status=status)

    if assigned_filter == 'unassigned':
        tickets = tickets.filter(assigned_to__isnull=True)
    elif assigned_filter == 'mine' and not request.user.is_superuser:
        tickets = tickets.filter(assigned_to=request.user)

    return render(request, 'dashboard/ticket_list.html', {
        'tickets': tickets,
        'search_query': search_query,
        'current_priority': priority,
        'current_status': status,
        'current_assigned': assigned_filter,
        'priority_choices': Ticket.PRIORITY_CHOICES,
        'status_choices': Ticket.STATUS_CHOICES,
        'can_view_customer_details': request.user.is_superuser,
    })


@login_required
def customer_tickets(request):
    tickets = Ticket.objects.filter(created_by=request.user).order_by('-created_at')
    return render(request, 'dashboard/customer_tickets.html', {'tickets': tickets})


@login_required
def ticket_detail(request, ticket_id):
    ticket = get_object_or_404(Ticket.objects.select_related('assigned_to'), id=ticket_id)
    user = request.user

    if not user.is_staff and ticket.created_by != user:
        raise Http404('Ticket not found.')

    if user.is_staff and not user.is_superuser:
        if ticket.assigned_to is not None and ticket.assigned_to != user:
            raise Http404('Ticket not found.')

    comments = ticket.comments.all()
    can_view_customer_details = user.is_superuser or ticket.created_by == user
    can_claim = user.is_staff and not user.is_superuser and ticket.assigned_to is None
    can_edit_or_comment = (
        user.is_superuser
        or (not user.is_staff and ticket.created_by == user)
        or (user.is_staff and ticket.assigned_to == user)
    )
    can_reassign = user.is_superuser and ticket.status not in ('Resolved', 'Closed')
    staff_members = (
        User.objects.filter(is_staff=True, is_superuser=False).order_by('username')
        if can_reassign else []
    )

    return render(request, 'dashboard/ticket_detail.html', {
        'ticket': ticket,
        'comments': comments,
        'can_view_customer_details': can_view_customer_details,
        'can_claim': can_claim,
        'can_edit_or_comment': can_edit_or_comment,
        'can_reassign': can_reassign,
        'staff_members': staff_members,
    })


@user_passes_test(is_staff_user)
def claim_ticket(request, ticket_id):
    if request.method != 'POST':
        return redirect('ticket_detail', ticket_id=ticket_id)

    user = request.user
    if user.is_superuser:
        return HttpResponseForbidden('Only support staff can claim tickets.')

    ticket = get_object_or_404(Ticket, id=ticket_id)
    old_status = ticket.status

    hours = Ticket.SLA_HOURS.get(ticket.priority, 24)
    due_time = timezone.now() + timedelta(hours=hours)

    # Atomic update: assigns staff, sets In Progress, and starts SLA timer
    updated_rows = Ticket.objects.filter(
        pk=ticket_id, assigned_to__isnull=True
    ).update(assigned_to=user, status='In Progress', due_at=due_time)

    if not updated_rows:
        return HttpResponseForbidden('This ticket has already been claimed.')

    ticket.refresh_from_db()
    ticket_number = ticket.ticket_number or f'HD-{ticket.pk:04d}'

    TicketHistory.objects.create(
        ticket=ticket,
        changed_by=user,
        field_name='assigned_to',
        old_value='Unassigned',
        new_value=user.username,
    )
    TicketAuditLog.objects.create(
        ticket=ticket,
        ticket_number=ticket_number,
        action='CLAIMED',
        field_name='assigned_to',
        old_value='Unassigned',
        new_value=user.username,
        performed_by=user,
    )

    if old_status != 'In Progress':
        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=user,
            field_name='status',
            old_value=old_status,
            new_value='In Progress',
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket_number,
            action='EDITED',
            field_name='status',
            old_value=old_status,
            new_value='In Progress',
            performed_by=user,
        )

    return redirect('ticket_detail', ticket_id=ticket.id)


@user_passes_test(is_staff_user)
def reassign_ticket(request, ticket_id):
    if not request.user.is_superuser:
        return HttpResponseForbidden('Only admin can reassign tickets.')

    if request.method != 'POST':
        return redirect('ticket_detail', ticket_id=ticket_id)

    ticket = get_object_or_404(Ticket, id=ticket_id)

    if ticket.status in ('Resolved', 'Closed'):
        return HttpResponseForbidden('Resolved or closed tickets cannot be reassigned.')

    agent_id = request.POST.get('assigned_to')

    agent = get_object_or_404(User, pk=agent_id, is_staff=True, is_superuser=False)
    old_agent = ticket.assigned_to.username if ticket.assigned_to else 'Unassigned'
    was_unassigned = ticket.assigned_to is None
    old_status = ticket.status

    if ticket.assigned_to != agent:
        ticket.assigned_to = agent
        update_fields = ['assigned_to']

        if ticket.status == 'Open':
            ticket.status = 'In Progress'
            update_fields.append('status')

        # Start SLA timer if not already started
        if ticket.due_at is None:
            hours = Ticket.SLA_HOURS.get(ticket.priority, 24)
            ticket.due_at = timezone.now() + timedelta(hours=hours)
            update_fields.append('due_at')

        ticket.save(update_fields=update_fields)

        ticket_number = ticket.ticket_number or f'HD-{ticket.pk:04d}'
        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=request.user,
            field_name='assigned_to',
            old_value=old_agent,
            new_value=agent.username,
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket_number,
            action='ASSIGNED' if was_unassigned else 'REASSIGNED',
            field_name='assigned_to',
            old_value=old_agent,
            new_value=agent.username,
            performed_by=request.user,
        )

        if old_status == 'Open' and ticket.status == 'In Progress':
            TicketHistory.objects.create(
                ticket=ticket,
                changed_by=request.user,
                field_name='status',
                old_value=old_status,
                new_value='In Progress',
            )
            TicketAuditLog.objects.create(
                ticket=ticket,
                ticket_number=ticket_number,
                action='EDITED',
                field_name='status',
                old_value=old_status,
                new_value='In Progress',
                performed_by=request.user,
            )

    return redirect('ticket_detail', ticket_id=ticket.id)


@user_passes_test(is_staff_user)
def extend_due_time(request, ticket_id):
    if not request.user.is_superuser:
        return HttpResponseForbidden('Only admin can extend SLA due time.')

    if request.method != 'POST':
        return redirect('ticket_detail', ticket_id=ticket_id)

    ticket = get_object_or_404(Ticket, id=ticket_id)
    hours_str = request.POST.get('hours', '0')
    reason = request.POST.get('reason', '').strip()

    try:
        hours = int(hours_str)
    except ValueError:
        hours = 0

    if hours > 0 and reason and ticket.due_at is not None:
        old_due = ticket.due_at
        ticket.due_at = old_due + timedelta(hours=hours)
        ticket.save(update_fields=['due_at'])

        ticket_number = ticket.ticket_number or f'HD-{ticket.pk:04d}'
        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=request.user,
            field_name='due_at',
            old_value=old_due.strftime('%Y-%m-%d %H:%M'),
            new_value=ticket.due_at.strftime('%Y-%m-%d %H:%M'),
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket_number,
            action='EDITED',
            field_name='due_at',
            old_value=old_due.strftime('%Y-%m-%d %H:%M'),
            new_value=ticket.due_at.strftime('%Y-%m-%d %H:%M'),
            reason=f'Extended by +{hours}h: {reason}',
            performed_by=request.user,
        )

    return redirect('ticket_detail', ticket_id=ticket.id)


@login_required
def add_comment(request, ticket_id):
    ticket = get_object_or_404(Ticket, id=ticket_id)
    user = request.user

    if not user.is_staff and ticket.created_by != user:
        raise Http404('Ticket not found.')

    if user.is_staff and not user.is_superuser and ticket.assigned_to != user:
        return HttpResponseForbidden('Claim this ticket before adding a comment.')

    if request.method == 'POST':
        author_name = request.POST.get('author_name', '').strip() or user.username
        message = request.POST.get('message', '').strip()
        if author_name and message:
            TicketComment.objects.create(
                ticket=ticket,
                author_name=author_name,
                message=message,
            )
            TicketAuditLog.objects.create(
                ticket=ticket,
                ticket_number=ticket.ticket_number or f'HD-{ticket.pk:04d}',
                action='COMMENTED',
                field_name='Comment',
                new_value=message,
                performed_by=user,
            )

    return redirect('ticket_detail', ticket_id=ticket.id)


@user_passes_test(is_staff_user)
def edit_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, id=ticket_id)

    if not request.user.is_superuser and ticket.assigned_to != request.user:
        return HttpResponseForbidden('Claim this ticket before editing it.')

    if request.method == 'POST':
        old_values = {
            'subject': ticket.subject,
            'priority': ticket.priority,
            'status': ticket.status,
        }

        if request.user.is_superuser:
            ticket.customer_name = request.POST.get('customer_name')
            ticket.email = request.POST.get('email')

        ticket.subject = request.POST.get('subject')
        ticket.description = request.POST.get('description')
        ticket.priority = request.POST.get('priority')

        requested_status = request.POST.get('status')
        if not request.user.is_superuser and requested_status == 'Closed':
            ticket.status = 'Resolved'
        else:
            ticket.status = requested_status

        ticket.save()

        new_values = {
            'subject': ticket.subject,
            'priority': ticket.priority,
            'status': ticket.status,
        }

        changed_by = request.user if request.user.is_authenticated else None
        ticket_number = ticket.ticket_number or f'HD-{ticket.pk:04d}'
        for field_name, old_val in old_values.items():
            new_val = new_values[field_name]
            if old_val != new_val:
                TicketHistory.objects.create(
                    ticket=ticket,
                    changed_by=changed_by,
                    field_name=field_name,
                    old_value=old_val,
                    new_value=new_val,
                )
                TicketAuditLog.objects.create(
                    ticket=ticket,
                    ticket_number=ticket_number,
                    action='EDITED',
                    field_name=field_name,
                    old_value=old_val,
                    new_value=new_val,
                    performed_by=changed_by,
                )

        return redirect('ticket_list')

    return render(request, 'dashboard/edit_ticket.html', {
        'ticket': ticket,
        'can_view_customer_details': request.user.is_superuser,
    })


@login_required
def confirm_close_ticket(request, ticket_id):
    if request.method != 'POST':
        return redirect('ticket_detail', ticket_id=ticket_id)

    ticket = get_object_or_404(Ticket, id=ticket_id)
    if request.user != ticket.created_by:
        return HttpResponseForbidden('Only the ticket owner can confirm and close this ticket.')

    if ticket.status == 'Resolved':
        ticket.status = 'Closed'
        ticket.save(update_fields=['status'])

        ticket_number = ticket.ticket_number or f'HD-{ticket.pk:04d}'
        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=request.user,
            field_name='status',
            old_value='Resolved',
            new_value='Closed',
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket_number,
            action='CLOSED',
            field_name='status',
            old_value='Resolved',
            new_value='Closed',
            performed_by=request.user,
        )

    return redirect('ticket_detail', ticket_id=ticket.id)


@login_required
def reopen_ticket(request, ticket_id):
    if request.method != 'POST':
        return redirect('ticket_detail', ticket_id=ticket_id)

    ticket = get_object_or_404(Ticket, id=ticket_id)
    if request.user != ticket.created_by:
        return HttpResponseForbidden('Only the ticket owner can reopen this ticket.')

    if ticket.status == 'Resolved':
        ticket.status = 'Open'
        ticket.save(update_fields=['status'])

        ticket_number = ticket.ticket_number or f'HD-{ticket.pk:04d}'
        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=request.user,
            field_name='status',
            old_value='Resolved',
            new_value='Open',
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket_number,
            action='REOPENED',
            field_name='status',
            old_value='Resolved',
            new_value='Open',
            performed_by=request.user,
        )

    return redirect('ticket_detail', ticket_id=ticket.id)


@user_passes_test(is_staff_user)
def delete_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, id=ticket_id)

    if not request.user.is_superuser and ticket.assigned_to != request.user:
        return HttpResponseForbidden('Only the assigned staff or admin can delete this ticket.')

    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        if not reason:
            return render(request, 'dashboard/delete_ticket.html', {
                'ticket': ticket,
                'error': 'Please provide a reason for deleting this ticket.',
            })

        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket.ticket_number or f'HD-{ticket.pk:04d}',
            action='DELETED',
            field_name='Ticket',
            old_value=f'{ticket.subject} ({ticket.status}, {ticket.priority})',
            reason=reason,
            performed_by=request.user,
        )
        ticket.delete()
        return redirect('ticket_list')

    return render(request, 'dashboard/delete_ticket.html', {'ticket': ticket})


def register(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_staff = False
            user.is_superuser = False
            user.save()
            login(request, user)
            return redirect('customer_tickets')
    else:
        form = CustomerRegistrationForm()

    return render(request, 'dashboard/register.html', {'form': form})


@login_required
def customer_dashboard(request):
    return render(request, 'dashboard/customer_dashboard.html')


@login_required
def staff_dashboard(request):
    if not request.user.is_staff:
        return HttpResponseForbidden("Staff access only.")
    return render(request, 'dashboard/staff_dashboard.html')


@login_required
def admin_dashboard(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Superuser access only.")
    return render(request, 'dashboard/admin_dashboard.html')