from django.urls import path
from complaints import views

app_name = 'complaints'

urlpatterns = [
    # Tenant Portal
    path('tenant/dashboard/', views.tenant_dashboard, name='tenant_dashboard'),
    path('tenant/complaints/', views.tenant_list, name='tenant_list'),
    path('tenant/complaints/new/', views.tenant_create, name='tenant_create'),
    path('tenant/complaints/<uuid:pk>/', views.tenant_detail, name='tenant_detail'),
    path('tenant/complaints/<uuid:pk>/timeline/', views.tenant_timeline, name='tenant_timeline'),
    path('tenant/complaints/<uuid:pk>/feedback/', views.tenant_feedback, name='tenant_feedback'),

    # Supervisor Portal
    path('supervisor/dashboard/', views.supervisor_dashboard, name='supervisor_dashboard'),
    path('supervisor/complaints/', views.supervisor_inbox, name='supervisor_inbox'),
    path('supervisor/complaints/<uuid:pk>/', views.supervisor_detail, name='supervisor_detail'),
    path('supervisor/complaints/<uuid:pk>/assign/', views.supervisor_assign, name='supervisor_assign'),
    path('supervisor/categories/', views.category_list, name='category_list'),
    path('supervisor/categories/<uuid:pk>/edit/', views.category_edit, name='category_edit'),
    path('supervisor/categories/<uuid:pk>/toggle-active/', views.category_toggle_active, name='category_toggle_active'),
]
