from functools import wraps
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def role_required(*roles):
    """Decorator enforcing that the logged-in user holds one of the allowed roles."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('accounts:login')
            if request.user.is_superuser or request.user.role in roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, 'You do not have permission to access this page.')
            raise PermissionDenied('Insufficient role permissions.')

        return _wrapped

    return decorator


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    allowed_roles = ()

    def test_func(self):
        user = self.request.user
        return user.is_superuser or user.role in self.allowed_roles

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied('Insufficient role permissions.')
        return super().handle_no_permission()


def get_supervisor_properties(user):
    """Return active Property queryset authorized for supervisors and admins."""
    from properties.models import Property

    if user.is_superuser or user.role in ('ADMIN', 'SUPERVISOR'):
        return Property.objects.filter(is_active=True)
    return Property.objects.none()


def assert_tenant_complaint_access(user, complaint):
    """Ensure tenant only accesses complaints associated with their authorized apartment."""
    if complaint.tenant_id == user.id:
        return True
    profile = getattr(user, 'tenant_profile', None)
    if profile and profile.apartment_id and profile.apartment_id == complaint.apartment_id:
        return True
    raise PermissionDenied('You can only access complaints for your authorized apartment.')


def assert_supervisor_complaint_access(user, complaint):
    """Ensure only supervisors and admins can access supervisor complaint views."""
    if user.is_superuser or user.role in ('ADMIN', 'SUPERVISOR'):
        return True
    raise PermissionDenied('You do not have supervisor access to this complaint.')


def assert_technician_workorder_access(user, work_order):
    """Ensure technician only accesses work orders assigned to them."""
    if work_order.assigned_technician_id == user.id:
        return True
    if work_order.assignments.filter(technician=user).exists():
        return True
    raise PermissionDenied('You can only access work orders assigned to you.')
