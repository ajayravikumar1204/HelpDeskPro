from rest_framework import serializers
from .models import Category, Ticket, TicketComment, TicketHistory


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'description', 'active']


class TicketCommentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketComment
        fields = ['id', 'ticket', 'author_name', 'message', 'created_at']
        read_only_fields = ['id', 'ticket', 'author_name', 'created_at']


class TicketHistorySerializer(serializers.ModelSerializer):
    changed_by_username = serializers.CharField(
        source='changed_by.username',
        read_only=True,
        default=None,
    )

    class Meta:
        model = TicketHistory
        fields = [
            'id',
            'field_name',
            'old_value',
            'new_value',
            'changed_by',
            'changed_by_username',
            'changed_at',
        ]


class TicketSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True, default=None)
    assigned_to_username = serializers.SerializerMethodField()
    assigned_to_label = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Ticket
        fields = [
            'id',
            'ticket_number',
            'customer_name',
            'email',
            'subject',
            'description',
            'category',
            'category_name',
            'priority',
            'status',
            'created_by',
            'assigned_to',
            'assigned_to_username',
            'assigned_to_label',
            'created_at',
            'due_at',
            'resolved_at',
            'is_overdue',
        ]
        read_only_fields = [
            'id',
            'ticket_number',
            'created_by',
            'assigned_to',
            'created_at',
            'due_at',
            'resolved_at',
            'is_overdue',
        ]

    def get_assigned_to_username(self, obj):
        request = self.context.get('request')
        if request and request.user.is_superuser and obj.assigned_to:
            return obj.assigned_to.username
        return None

    def get_assigned_to_label(self, obj):
        if obj.assigned_to is None:
            return 'Unassigned'
        request = self.context.get('request')
        if request and request.user.is_superuser:
            return obj.assigned_to.username
        return 'Assigned to Support Team'


class TicketRestrictedSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True, default=None)
    assigned_to_username = serializers.CharField(
        source='assigned_to.username',
        read_only=True,
        default=None,
    )
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Ticket
        fields = [
            'id',
            'ticket_number',
            'subject',
            'description',
            'category',
            'category_name',
            'priority',
            'status',
            'created_by',
            'assigned_to',
            'assigned_to_username',
            'created_at',
            'due_at',
            'resolved_at',
            'is_overdue',
        ]
        read_only_fields = [
            'id',
            'ticket_number',
            'created_by',
            'assigned_to',
            'created_at',
            'due_at',
            'resolved_at',
            'is_overdue',
        ]