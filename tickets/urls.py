from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import CategoryViewSet, TicketViewSet, dashboard_summary

router = DefaultRouter()
router.register(r'tickets', TicketViewSet, basename='ticket')
router.register(r'categories', CategoryViewSet, basename='category')

urlpatterns = router.urls + [
    path('dashboard/summary/', dashboard_summary, name='dashboard-summary'),
]