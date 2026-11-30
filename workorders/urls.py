from django.urls import path
from workorders import views

app_name = 'workorders'

urlpatterns = [
    # Technician Portal
    path('technician/dashboard/', views.technician_dashboard, name='technician_dashboard'),
    path('technician/assignments/', views.technician_assignments, name='technician_assignments'),
    path('technician/schedule/', views.technician_schedule, name='technician_schedule'),
    path('technician/history/', views.technician_history, name='technician_history'),
    path('technician/work-orders/<uuid:pk>/', views.technician_detail, name='technician_detail'),

    # Supervisor Portal
    path('supervisor/work-orders/', views.supervisor_list, name='supervisor_list'),
    path('supervisor/work-orders/upcoming/', views.supervisor_upcoming_schedule, name='supervisor_upcoming'),
    path('supervisor/work-orders/<uuid:pk>/', views.supervisor_detail, name='supervisor_detail'),
]
