from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .models import Category, Ticket, TicketAuditLog, TicketComment, TicketHistory
from .serializers import (
    CategorySerializer,
    TicketCommentSerializer,
    TicketHistorySerializer,
    TicketRestrictedSerializer,
    TicketSerializer,
)

User = get_user_model()


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all().order_by('name')
    serializer_class = CategorySerializer

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [permissions.IsAuthenticated()]
        return [permissions.IsAdminUser()]


class TicketViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    filterset_fields = ['status', 'priority', 'category', 'assigned_to']

    search_fields = ['ticket_number', 'subject', 'description']

    ordering_fields = [
        'created_at',
        'due_at',
        'priority',
        'status',
    ]

    def get_queryset(self):
        user = self.request.user
        base_qs = Ticket.objects.select_related(
            'category', 'assigned_to', 'created_by'
        ).order_by('-created_at')

        if user.is_superuser:
            return base_qs
        if user.is_staff:
            # Staff sees only their own assigned tickets + unassigned tickets
            return base_qs.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
        return base_qs.filter(created_by=user)

    def get_serializer_class(self):
        user = self.request.user
        if user.is_superuser or (not user.is_staff):
            # Superusers and customers (viewing their own tickets) see full fields
            return TicketSerializer
        return TicketRestrictedSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        old_ticket = self.get_object()
        user = self.request.user

        # Staff must claim an unassigned ticket before editing it
        if user.is_staff and not user.is_superuser and old_ticket.assigned_to != user:
            raise PermissionDenied('Claim this ticket before editing it.')

        old_status = old_ticket.status
        old_priority = old_ticket.priority
        updated_ticket = serializer.save()

        if old_status != updated_ticket.status:
            TicketHistory.objects.create(
                ticket=updated_ticket,
                changed_by=user,
                field_name='status',
                old_value=old_status,
                new_value=updated_ticket.status,
            )
        if old_priority != updated_ticket.priority:
            TicketHistory.objects.create(
                ticket=updated_ticket,
                changed_by=user,
                field_name='priority',
                old_value=old_priority,
                new_value=updated_ticket.priority,
            )

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated])
    def claim(self, request, pk=None):
        user = request.user
        if not (user.is_staff and not user.is_superuser):
            return Response(
                {'detail': 'Only support staff can claim tickets.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        ticket = self.get_object()
        hours = Ticket.SLA_HOURS.get(ticket.priority, 24)
        due_time = timezone.now() + timedelta(hours=hours)

        # Atomic update: assigns staff + starts SLA timer at the exact moment of claim
        updated_rows = Ticket.objects.filter(
            pk=ticket.pk, assigned_to__isnull=True
        ).update(assigned_to=user, due_at=due_time)

        if not updated_rows:
            return Response(
                {'detail': 'This ticket has already been claimed.'},
                status=status.HTTP_409_CONFLICT,
            )

        ticket.refresh_from_db()

        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=user,
            field_name='assigned_to',
            old_value='Unassigned',
            new_value=user.username,
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket.ticket_number or f'#{ticket.pk}',
            action='CLAIMED',
            field_name='assigned_to',
            old_value='Unassigned',
            new_value=user.username,
            performed_by=user,
        )

        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated])
    def assign(self, request, pk=None):
        if not request.user.is_superuser:
            return Response(
                {'detail': 'Only a superuser/manager can assign or reassign tickets.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        ticket = self.get_object()
        agent_id = request.data.get('assigned_to')

        if agent_id is None:
            return Response(
                {'detail': 'assigned_to (staff user id) is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            agent = User.objects.get(pk=agent_id, is_staff=True, is_superuser=False)
        except User.DoesNotExist:
            return Response(
                {'detail': 'Valid non-superuser staff agent not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        old_agent = ticket.assigned_to.username if ticket.assigned_to else 'Unassigned'
        ticket.assigned_to = agent
        update_fields = ['assigned_to']

        # Start SLA timer if not already started
        if ticket.due_at is None:
            hours = Ticket.SLA_HOURS.get(ticket.priority, 24)
            ticket.due_at = timezone.now() + timedelta(hours=hours)
            update_fields.append('due_at')

        ticket.save(update_fields=update_fields)

        TicketHistory.objects.create(
            ticket=ticket,
            changed_by=request.user,
            field_name='assigned_to',
            old_value=old_agent,
            new_value=agent.username,
        )
        TicketAuditLog.objects.create(
            ticket=ticket,
            ticket_number=ticket.ticket_number or f'#{ticket.pk}',
            action='REASSIGNED',
            field_name='assigned_to',
            old_value=old_agent,
            new_value=agent.username,
            performed_by=request.user,
        )

        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=['get', 'post'], permission_classes=[permissions.IsAuthenticated])
    def comments(self, request, pk=None):
        ticket = self.get_object()
        if request.method == 'GET':
            serializer = TicketCommentSerializer(ticket.comments.all(), many=True)
            return Response(serializer.data)

        user = request.user
        if user.is_staff and not user.is_superuser and ticket.assigned_to != user:
            return Response(
                {'detail': 'Claim this ticket before adding a comment.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = TicketCommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(ticket=ticket, author_name=user.username)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def history(self, request, pk=None):
        ticket = self.get_object()
        serializer = TicketHistorySerializer(ticket.history.all(), many=True)
        return Response(serializer.data)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def dashboard_summary(request):
    user = request.user
    if user.is_superuser:
        qs = Ticket.objects.all()
    elif user.is_staff:
        qs = Ticket.objects.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    else:
        qs = Ticket.objects.filter(created_by=user)

    now = timezone.now()
    open_count = qs.exclude(status__in=('Resolved', 'Closed')).count()
    resolved_count = qs.filter(status__in=('Resolved', 'Closed')).count()
    overdue_count = qs.exclude(status__in=('Resolved', 'Closed')).filter(due_at__lt=now).count()

    data = {
        'total_tickets': qs.count(),
        'open_tickets': open_count,
        'overdue_tickets': overdue_count,
        'resolved_tickets': resolved_count,
    }

    if user.is_superuser:
        staff_performance = (
            User.objects.filter(is_staff=True, is_superuser=False)
            .annotate(
                total_assigned=Count('assigned_tickets'),
                tickets_cleared=Count(
                    'assigned_tickets',
                    filter=Q(assigned_tickets__status__in=('Resolved', 'Closed')),
                ),
                pending_tickets=Count(
                    'assigned_tickets',
                    filter=~Q(assigned_tickets__status__in=('Resolved', 'Closed')),
                ),
            )
            .values('id', 'username', 'total_assigned', 'tickets_cleared', 'pending_tickets')
            .order_by('-tickets_cleared')
        )
        data['staff_performance'] = list(staff_performance)

    return Response(data)