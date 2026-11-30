from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    LoginView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from accounts.forms import (
    PortalLoginForm,
    PortalPasswordResetForm,
    PortalSetPasswordForm,
    ProfileUpdateForm,
    UserProfileDetailForm,
)
from accounts.models import UserProfile
from core.services import AuditService


class PortalLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = PortalLoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        AuditService.log(
            user=self.request.user,
            action='USER_LOGIN',
            entity_type='User',
            entity_id=self.request.user.id,
            description=f'User {self.request.user.username} logged in ({self.request.user.role}).',
            request=self.request,
        )
        return response


def logout_view(request):
    if request.user.is_authenticated:
        AuditService.log(
            user=request.user,
            action='USER_LOGOUT',
            entity_type='User',
            entity_id=request.user.id,
            description=f'User {request.user.username} logged out.',
            request=request,
        )
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('accounts:login')


class PortalPasswordResetView(PasswordResetView):
    template_name = 'accounts/password_reset.html'
    form_class = PortalPasswordResetForm
    email_template_name = 'accounts/password_reset_email.html'
    html_email_template_name = 'accounts/password_reset_email_html.html'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')


class PortalPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class PortalPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    form_class = PortalSetPasswordForm
    success_url = reverse_lazy('accounts:password_reset_complete')


class PortalPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'


@login_required
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        user_form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        detail_form = UserProfileDetailForm(request.POST, instance=profile)
        if user_form.is_valid() and detail_form.is_valid():
            user_form.save()
            detail_form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('accounts:profile')
    else:
        user_form = ProfileUpdateForm(instance=request.user)
        detail_form = UserProfileDetailForm(instance=profile)

    return render(request, 'accounts/profile.html', {
        'user_form': user_form,
        'detail_form': detail_form,
        'tenant_profile': getattr(request.user, 'tenant_profile', None),
        'technician_profile': getattr(request.user, 'technician_profile', None),
    })
