from django.urls import path
from properties import views

app_name = 'properties'

urlpatterns = [
    path('supervisor/properties/', views.property_list, name='property_list'),
    path('supervisor/properties/<uuid:pk>/edit/', views.property_edit, name='property_edit'),
    path('supervisor/properties/<uuid:pk>/toggle-active/', views.property_toggle_active, name='property_toggle_active'),
    path('supervisor/buildings/', views.building_list, name='building_list'),
    path('supervisor/buildings/<uuid:pk>/edit/', views.building_edit, name='building_edit'),
    path('supervisor/buildings/<uuid:pk>/toggle-active/', views.building_toggle_active, name='building_toggle_active'),
    path('supervisor/apartments/', views.apartment_list, name='apartment_list'),
    path('supervisor/apartments/<uuid:pk>/edit/', views.apartment_edit, name='apartment_edit'),
    path('supervisor/apartments/<uuid:pk>/toggle-active/', views.apartment_toggle_active, name='apartment_toggle_active'),
    path('supervisor/tenants/', views.tenant_list, name='tenant_list'),
    path('supervisor/tenants/<uuid:pk>/edit/', views.tenant_edit, name='tenant_edit'),
    path('supervisor/tenants/<uuid:pk>/toggle-active/', views.tenant_toggle_active, name='tenant_toggle_active'),
    path('supervisor/users/', views.user_list, name='user_list'),
    path('supervisor/users/<uuid:pk>/edit/', views.user_edit, name='user_edit'),
    path('supervisor/users/<uuid:pk>/toggle-active/', views.user_toggle_active, name='user_toggle_active'),
]
