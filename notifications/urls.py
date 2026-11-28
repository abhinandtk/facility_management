from django.urls import path
from notifications import views

app_name = 'notifications'

urlpatterns = [
    path('notifications/', views.notification_list, name='list'),
    path('notifications/<uuid:pk>/open/', views.read_and_go, name='read_and_go'),
]
