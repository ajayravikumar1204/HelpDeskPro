from django.contrib import admin
from django.urls import path, include
from accounts.views import role_select

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', role_select, name='role_select'),
    path('accounts/', include('accounts.urls')),
    path('dashboard/', include('dashboard.urls')),
    path('api/', include('tickets.urls')),
]