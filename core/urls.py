from django.urls import path
from core import views

app_name = 'core'

urlpatterns = [
    path('', views.dashboard_redirect, name='dashboard_redirect'),
    path('supervisor/audit-logs/', views.audit_log_list, name='audit_logs'),
]
