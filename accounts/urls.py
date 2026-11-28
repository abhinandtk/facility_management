from django.urls import path
from accounts import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.PortalLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('password-reset/', views.PortalPasswordResetView.as_view(), name='password_reset'),
    path('password-reset/done/', views.PortalPasswordResetDoneView.as_view(), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', views.PortalPasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('reset/done/', views.PortalPasswordResetCompleteView.as_view(), name='password_reset_complete'),
]
