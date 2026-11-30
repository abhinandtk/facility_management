from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from complaints.forms import validate_uploaded_files
from core.permissions import (
    assert_supervisor_complaint_access,
    assert_technician_workorder_access,
    get_supervisor_properties,
    role_required,
)
from workorders.models import MaterialUsage, WorkLog, WorkOrder
from workorders.services import WorkOrderService


# ==============================================================================
# TECHNICIAN PORTAL VIEWS
# ==============================================================================

@role_required('TECHNICIAN')
def technician_dashboard(request):
    qs = WorkOrder.objects.filter(assigned_technician=request.user).select_related(
        'complaint', 'complaint__category', 'complaint__apartment', 'complaint__building', 'complaint__property'
    )
    today = timezone.localdate()

    new_assignments = qs.filter(status='ASSIGNED').count()
    accepted_count = qs.filter(status__in=['ACCEPTED', 'SCHEDULED', 'EN_ROUTE', 'ARRIVED']).count()
    todays_visits = qs.filter(scheduled_date=today).exclude(status__in=['VERIFIED', 'CLOSED', 'REASSIGNED'])
    in_progress = qs.filter(status__in=['IN_PROGRESS', 'ON_HOLD', 'PENDING_PARTS']).count()
    completed_jobs = qs.filter(status__in=['COMPLETED', 'VERIFIED', 'CLOSED']).count()
    upcoming_schedule = qs.filter(scheduled_date__gte=today).exclude(
        status__in=['COMPLETED', 'VERIFIED', 'CLOSED', 'REASSIGNED']
    ).order_by('scheduled_date')[:6]

    return render(request, 'workorders/technician_dashboard.html', {
        'new_assignments': new_assignments,
        'accepted_count': accepted_count,
        'todays_visits': todays_visits,
        'todays_visits_count': todays_visits.count(),
        'in_progress': in_progress,
        'completed_jobs': completed_jobs,
        'upcoming_schedule': upcoming_schedule,
        'pending_accept_list': qs.filter(status='ASSIGNED')[:5],
    })


@role_required('TECHNICIAN')
def technician_assignments(request):
    qs = WorkOrder.objects.filter(assigned_technician=request.user).exclude(
        status__in=['VERIFIED', 'CLOSED', 'REASSIGNED']
    ).select_related('complaint', 'complaint__category', 'complaint__apartment', 'complaint__building')

    status = request.GET.get('status', '')
    if status:
        qs = qs.filter(status=status)

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'workorders/technician_assignments.html', {
        'page_obj': page_obj,
        'selected_status': status,
        'status_choices': WorkOrder.Status.choices,
    })


@role_required('TECHNICIAN')
def technician_schedule(request):
    today = timezone.localdate()
    visits = WorkOrder.objects.filter(
        assigned_technician=request.user,
        scheduled_date__gte=today,
    ).exclude(status__in=['VERIFIED', 'CLOSED', 'REASSIGNED']).select_related(
        'complaint', 'complaint__apartment', 'complaint__building', 'complaint__category'
    ).order_by('scheduled_date', 'scheduled_time_slot')

    return render(request, 'workorders/technician_schedule.html', {
        'visits': visits,
        'today': today,
    })


@role_required('TECHNICIAN')
def technician_history(request):
    qs = WorkOrder.objects.filter(
        assigned_technician=request.user,
        status__in=['COMPLETED', 'VERIFIED', 'CLOSED'],
    ).select_related('complaint', 'complaint__category', 'complaint__apartment')

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'workorders/technician_history.html', {
        'page_obj': page_obj,
    })


@role_required('TECHNICIAN')
def technician_detail(request, pk):
    wo = get_object_or_404(
        WorkOrder.objects.select_related(
            'complaint', 'complaint__category', 'complaint__property',
            'complaint__building', 'complaint__apartment', 'complaint__tenant',
        ),
        pk=pk,
    )
    assert_technician_workorder_access(request.user, wo)

    if request.method == 'POST':
        action = request.POST.get('action')
        try:
            if action == 'accept':
                WorkOrderService.respond_to_assignment(wo, request.user, accept=True, request=request)
                messages.success(request, f'Assignment {wo.work_order_number} accepted.')
            elif action == 'decline':
                reason = request.POST.get('decline_reason', '').strip()
                WorkOrderService.respond_to_assignment(wo, request.user, accept=False, decline_reason=reason, request=request)
                messages.info(request, f'Assignment {wo.work_order_number} declined.')
                return redirect('workorders:technician_assignments')
            elif action == 'en_route':
                WorkOrderService.transition_status(wo, WorkOrder.Status.EN_ROUTE, request.user, 'Technician en route.', request)
                messages.success(request, 'Status updated to En Route.')
            elif action == 'arrived':
                WorkOrderService.record_arrival(wo, request.user, request)
                messages.success(request, 'Arrival recorded! You can now start maintenance work.')
            elif action == 'start_work':
                diagnosis = request.POST.get('diagnosis', '').strip()
                WorkOrderService.start_work(wo, request.user, diagnosis=diagnosis, request=request)
                messages.success(request, 'Maintenance work started.')
            elif action == 'add_log':
                log_type = request.POST.get('log_type', WorkLog.LogType.PROGRESS)
                progress = int(request.POST.get('progress_percent') or 0)
                note = request.POST.get('note', '').strip()
                photo_stage = request.POST.get('photo_stage', '')
                files = request.FILES.getlist('photo')
                if files:
                    validate_uploaded_files(files)
                    for f in files:
                        WorkLog.objects.create(
                            work_order=wo,
                            technician=request.user,
                            log_type=log_type,
                            progress_percent=progress,
                            note=note,
                            photo=f,
                            photo_stage=photo_stage or WorkLog.PhotoStage.DURING,
                        )
                else:
                    WorkLog.objects.create(
                        work_order=wo,
                        technician=request.user,
                        log_type=log_type,
                        progress_percent=progress,
                        note=note,
                    )
                if log_type == WorkLog.LogType.PAUSE:
                    pause_status = request.POST.get('pause_status', WorkOrder.Status.ON_HOLD)
                    if wo.can_transition_to(pause_status):
                        WorkOrderService.transition_status(wo, pause_status, request.user, note, request)
                elif wo.status in (WorkOrder.Status.ON_HOLD, WorkOrder.Status.PENDING_PARTS):
                    WorkOrderService.transition_status(wo, WorkOrder.Status.IN_PROGRESS, request.user, 'Resumed work.', request)
                messages.success(request, 'Work log updated.')
            elif action == 'add_material':
                MaterialUsage.objects.create(
                    work_order=wo,
                    item_name=request.POST.get('item_name', '').strip(),
                    part_number=request.POST.get('part_number', '').strip(),
                    quantity=request.POST.get('quantity') or 1,
                    unit=request.POST.get('unit', 'pcs').strip(),
                    unit_cost=request.POST.get('unit_cost') or 0,
                    notes=request.POST.get('notes', '').strip(),
                    recorded_by=request.user,
                )
                messages.success(request, 'Material usage recorded.')
            elif action == 'complete':
                after_photos = request.FILES.getlist('after_photos')
                if after_photos:
                    validate_uploaded_files(after_photos)
                WorkOrderService.submit_completion(
                    work_order=wo,
                    technician=request.user,
                    work_performed=request.POST.get('work_performed', '').strip(),
                    repair_description=request.POST.get('repair_description', '').strip(),
                    labor_minutes=int(request.POST.get('labor_minutes') or 0),
                    completion_notes=request.POST.get('completion_notes', '').strip(),
                    after_photos=after_photos,
                    request=request,
                )
                messages.success(request, 'Completion report submitted for supervisor verification!')
        except ValidationError as exc:
            messages.error(request, exc.message)

        return redirect('workorders:technician_detail', pk=wo.id)

    return render(request, 'workorders/technician_detail.html', {
        'wo': wo,
        'complaint': wo.complaint,
        'logs': wo.work_logs.select_related('technician').all(),
        'materials': wo.materials.all(),
        'history': wo.status_history.select_related('changed_by').all(),
    })


# ==============================================================================
# SUPERVISOR WORK ORDER VIEWS
# ==============================================================================

@role_required('SUPERVISOR', 'ADMIN')
def supervisor_list(request):
    props = get_supervisor_properties(request.user)
    qs = WorkOrder.objects.filter(complaint__property__in=props).select_related(
        'complaint', 'complaint__category', 'complaint__apartment', 'assigned_technician'
    )
    status = request.GET.get('status', '')
    q = request.GET.get('q', '').strip()
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(
            Q(work_order_number__icontains=q)
            | Q(complaint__complaint_number__icontains=q)
            | Q(assigned_technician__first_name__icontains=q)
        )

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'workorders/supervisor_list.html', {
        'page_obj': page_obj,
        'status_choices': WorkOrder.Status.choices,
        'selected_status': status,
        'query': q,
    })


@role_required('SUPERVISOR', 'ADMIN')
def supervisor_upcoming_schedule(request):
    props = get_supervisor_properties(request.user)
    today = timezone.localdate()
    qs = WorkOrder.objects.filter(
        complaint__property__in=props,
        scheduled_date__gte=today,
    ).exclude(
        status__in=['VERIFIED', 'CLOSED', 'REASSIGNED']
    ).select_related(
        'complaint', 'complaint__category', 'complaint__property',
        'complaint__apartment', 'assigned_technician',
    ).order_by('scheduled_date', 'scheduled_time_slot')

    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(
            Q(work_order_number__icontains=q)
            | Q(complaint__complaint_number__icontains=q)
            | Q(assigned_technician__first_name__icontains=q)
        )

    page_obj = Paginator(qs, 15).get_page(request.GET.get('page'))
    return render(request, 'workorders/supervisor_upcoming.html', {
        'page_obj': page_obj,
        'query': q,
    })


@role_required('SUPERVISOR', 'ADMIN')
def supervisor_detail(request, pk):
    wo = get_object_or_404(
        WorkOrder.objects.select_related(
            'complaint', 'complaint__category', 'complaint__property',
            'complaint__building', 'complaint__apartment', 'assigned_technician',
        ),
        pk=pk,
    )
    assert_supervisor_complaint_access(request.user, wo.complaint)

    if request.method == 'POST':
        action = request.POST.get('action')
        notes = request.POST.get('verification_notes', '').strip()
        try:
            if action == 'approve':
                WorkOrderService.verify_work(wo, request.user, approved=True, notes=notes, request=request)
                messages.success(request, f'{wo.work_order_number} verified and complaint marked Resolved.')
            elif action == 'return':
                WorkOrderService.verify_work(wo, request.user, approved=False, notes=notes, request=request)
                messages.warning(request, f'{wo.work_order_number} returned to technician for further repair.')
        except ValidationError as exc:
            messages.error(request, exc.message)
        return redirect('workorders:supervisor_detail', pk=wo.id)

    return render(request, 'workorders/supervisor_detail.html', {
        'wo': wo,
        'complaint': wo.complaint,
        'logs': wo.work_logs.select_related('technician').all(),
        'materials': wo.materials.all(),
        'before_photos': wo.before_photos,
        'after_photos': wo.after_photos,
        'history': wo.status_history.select_related('changed_by').all(),
    })
