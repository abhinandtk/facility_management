from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect, render

from accounts.models import User
from core.models import AuditLog
from core.permissions import role_required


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


@role_required('SUPERVISOR', 'ADMIN')
def audit_log_list(request):
    qs = AuditLog.objects.select_related('user').all()
    entity_type = request.GET.get('entity_type', '').strip()
    q = request.GET.get('q', '').strip()

    if entity_type:
        qs = qs.filter(entity_type=entity_type)
    if q:
        qs = qs.filter(
            Q(action__icontains=q)
            | Q(entity_type__icontains=q)
            | Q(description__icontains=q)
            | Q(user__username__icontains=q)
        )

    entity_types = (
        AuditLog.objects.order_by('entity_type')
        .values_list('entity_type', flat=True)
        .distinct()
    )
    page_obj = Paginator(qs, 20).get_page(request.GET.get('page'))
    return render(request, 'core/audit_logs.html', {
        'page_obj': page_obj,
        'entity_types': entity_types,
        'selected_entity_type': entity_type,
        'query': q,
    })
