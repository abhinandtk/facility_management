from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from core.permissions import get_supervisor_properties, role_required
from core.services import AuditService
from sla.models import SLAConfiguration, SLATracking
from sla.services import SLAService


@role_required('SUPERVISOR', 'ADMIN')
def sla_monitoring(request):
    SLAService.check_and_escalate_breaches()
    props = get_supervisor_properties(request.user)
    trackings = SLATracking.objects.filter(
        complaint__property__in=props
    ).select_related('complaint', 'complaint__category', 'complaint__apartment', 'sla_config')

    if request.method == 'POST':
        action = request.POST.get('action')
        tracking_id = request.POST.get('tracking_id')
        tracking = get_object_or_404(SLATracking, pk=tracking_id)
        if action == 'pause':
            reason = request.POST.get('reason', 'Supervisor approved SLA pause')
            SLAService.pause_sla(tracking.complaint, request.user, reason)
            messages.info(request, f'SLA paused for {tracking.complaint.complaint_number}.')
        elif action == 'resume':
            SLAService.resume_sla(tracking.complaint)
            messages.success(request, f'SLA resumed for {tracking.complaint.complaint_number}.')
        return redirect('sla:monitoring')

    open_trackings = trackings.filter(resolved_at__isnull=True)
    page_obj = Paginator(open_trackings, 15).get_page(request.GET.get('page'))
    return render(request, 'sla/monitoring.html', {
        'trackings': page_obj,
        'page_obj': page_obj,
        'total_open': open_trackings.count(),
        'breached_count': open_trackings.filter(is_breached=True).count(),
        'paused_count': open_trackings.filter(is_paused=True).count(),
    })


@role_required('SUPERVISOR', 'ADMIN')
def overdue_complaints(request):
    SLAService.check_and_escalate_breaches()
    props = get_supervisor_properties(request.user)
    overdue = SLATracking.objects.filter(
        complaint__property__in=props,
        resolved_at__isnull=True,
        is_breached=True,
    ).select_related('complaint', 'complaint__category', 'complaint__apartment', 'complaint__tenant', 'sla_config')

    page_obj = Paginator(overdue, 15).get_page(request.GET.get('page'))
    return render(request, 'sla/overdue.html', {'overdue': page_obj, 'page_obj': page_obj})


@role_required('SUPERVISOR', 'ADMIN')
def sla_config(request):
    SLAService.ensure_default_configs()
    configs = SLAConfiguration.objects.all()

    if request.method == 'POST':
        config_id = request.POST.get('config_id')
        cfg = get_object_or_404(SLAConfiguration, pk=config_id)
        cfg.response_minutes = int(request.POST.get('response_minutes') or cfg.response_minutes)
        cfg.assignment_minutes = int(request.POST.get('assignment_minutes') or cfg.assignment_minutes)
        cfg.arrival_minutes = int(request.POST.get('arrival_minutes') or cfg.arrival_minutes)
        cfg.resolution_minutes = int(request.POST.get('resolution_minutes') or cfg.resolution_minutes)
        cfg.warning_threshold_percent = int(request.POST.get('warning_threshold_percent') or cfg.warning_threshold_percent)
        cfg.save()
        AuditService.log(request.user, 'SLA_CONFIG_UPDATED', 'SLAConfiguration', cfg.id, f'Updated SLA config for {cfg.get_priority_display()}.', request=request)
        messages.success(request, f'SLA configuration for {cfg.get_priority_display()} updated.')
        return redirect('sla:config')

    return render(request, 'sla/config.html', {'configs': configs})
