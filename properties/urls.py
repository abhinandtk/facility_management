from django.urls import path
from properties import views

app_name = 'properties'

urlpatterns = [
    path('supervisor/properties/', views.property_list, name='property_list'),
    path('supervisor/buildings/', views.building_list, name='building_list'),
    path('supervisor/apartments/', views.apartment_list, name='apartment_list'),
    path('supervisor/users/', views.user_list, name='user_list'),
]
