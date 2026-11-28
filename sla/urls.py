from django.urls import path
from sla import views

app_name = 'sla'

urlpatterns = [
    path('supervisor/sla/', views.sla_monitoring, name='monitoring'),
    path('supervisor/sla/overdue/', views.overdue_complaints, name='overdue'),
    path('supervisor/sla/config/', views.sla_config, name='config'),
]
