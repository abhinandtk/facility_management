from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from accounts.models import User


@login_required
def dashboard_redirect(request):
    user = request.user
    if user.role == User.Role.TENANT:
        return redirect('complaints:tenant_dashboard')
    if user.role == User.Role.TECHNICIAN:
        return redirect('workorders:technician_dashboard')
    if user.role in (User.Role.SUPERVISOR, User.Role.ADMIN) or user.is_superuser:
        return redirect('complaints:supervisor_dashboard')
    return redirect('accounts:profile')
