from django.urls import path
from technicians import views

app_name = 'technicians'

urlpatterns = [
    path('supervisor/technicians/', views.technician_list, name='list'),
    path('supervisor/technicians/availability/', views.technician_availability, name='availability'),
]
