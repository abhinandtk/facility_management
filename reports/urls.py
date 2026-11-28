from django.urls import path
from reports import views

app_name = 'reports'

urlpatterns = [
    path('supervisor/reports/', views.analytics, name='analytics'),
    path('supervisor/reports/export.csv', views.export_csv, name='export_csv'),
]
