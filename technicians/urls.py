from django.urls import path
from technicians import views

app_name = 'technicians'

urlpatterns = [
    path('supervisor/technicians/', views.technician_list, name='list'),
    path('supervisor/technicians/<uuid:pk>/edit/', views.technician_edit, name='edit'),
    path('supervisor/technicians/<uuid:pk>/toggle-active/', views.technician_toggle_active, name='toggle_active'),
    path('supervisor/technicians/availability/', views.technician_availability, name='availability'),
]
