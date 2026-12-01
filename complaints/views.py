from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User
from complaints.forms import (
    VISIT_TIME_SLOT_CHOICES,
    ComplaintCategoryForm,
    ComplaintCreateForm,
    SupervisorReviewForm,
    TenantAdditionalInfoForm,
    TenantFeedbackForm,
    TenantReopenForm,
    validate_uploaded_files,
)
from complaints.models import Complaint, ComplaintCategory
from complaints.services import ComplaintService, parse_visit_time_slot
from core.services import AuditService
from core.permissions import (
    assert_supervisor_complaint_access,
    assert_tenant_complaint_access,
    get_supervisor_properties,
    role_required,
)
from sla.models import SLATracking
from technicians.models import TechnicianProfile
from workorders.models import WorkOrder
from workorders.services import WorkOrderService


# ==============================================================================
# TENANT PORTAL VIEWS
# ==============================================================================

@role_required('TENANT')
def tenant_dashboard(request):
    tenant_profile = getattr(request.user, 'tenant_profile', None)
    qs = Complaint.objects.filter(tenant=request.user).select_related('category', 'apartment', 'building', 'property')

    total_count = qs.count()
    open_count = qs.exclude(status__in=['CLOSED', 'REJECTED', 'CANCELLED']).count()
    in_progress_count = qs.filter(status__in=['ASSIGNED', 'IN_PROGRESS', 'PENDING_VERIFICATION']).count()
    resolved_count = qs.filter(status__in=['RESOLVED', 'CLOSED']).count()

    recent_complaints = qs[:6]
    status_counts = list(qs.values('status').annotate(total=Count('id')).order_by('-total'))
    recent_notifications = request.user.notifications.all()[:5]

    return render(request, 'complaints/tenant_dashboard.html', {
        'tenant_profile': tenant_profile,
        'total_count': total_count,
        'open_count': open_count,
        'in_progress_count': in_progress_count,
        'resolved_count': resolved_count,
        'recent_complaints': recent_complaints,
        'status_counts': status_counts,
        'recent_notifications': recent_notifications,
    })


@role_required('TENANT')
def tenant_create(request):
    tenant_profile = getattr(request.user, 'tenant_profile', None)
    apartment = tenant_profile.apartment if tenant_profile else None

    if not apartment:
        messages.warning(request, 'Your account is not yet linked to an apartment. Contact your facility manager.')
        return redirect('complaints:tenant_dashboard')

    if request.method == 'POST':
        form = ComplaintCreateForm(request.POST)
        files = request.FILES.getlist('attachments')
        try:
            if files:
                validate_uploaded_files(files)
            if form.is_valid():
                start_time, end_time = parse_visit_time_slot(form.cleaned_data.get('preferred_visit_slot', ''))
                complaint = ComplaintService.create_complaint(
                    tenant=request.user,
                    apartment=apartment,
                    category=form.cleaned_data['category'],
                    location_within_apartment=form.cleaned_data['location_within_apartment'],
                    description=form.cleaned_data['description'],
                    preferred_visit_date=form.cleaned_data['preferred_visit_date'],
                    preferred_visit_start_time=start_time,
                    preferred_visit_end_time=end_time,
                    access_availability=form.cleaned_data['access_availability'],
                    attachments=files,
                    request=request,
                )
                messages.success(request, f'Complaint {complaint.complaint_number} submitted successfully.')
                return redirect('complaints:tenant_detail', pk=complaint.id)
        except ValidationError as exc:
            messages.error(request, exc.message)
    else:
        form = ComplaintCreateForm()

    return render(request, 'complaints/tenant_create.html', {
        'form': form,
        'apartment': apartment,
    })


@role_required('TENANT')
def tenant_list(request):
    qs = Complaint.objects.filter(tenant=request.user).select_related('category', 'apartment', 'building')
    status = request.GET.get('status', '')
    q = request.GET.get('q', '').strip()
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(complaint_number__icontains=q) | Q(description__icontains=q) | Q(location_within_apartment__icontains=q))

    paginator = Paginator(qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'complaints/tenant_list.html', {
        'page_obj': page_obj,
        'status_choices': Complaint.Status.choices,
        'selected_status': status,
        'query': q,
    })


@role_required('TENANT')
def tenant_detail(request, pk):
    complaint = get_object_or_404(
        Complaint.objects.select_related('category', 'property', 'building', 'apartment', 'sla_tracking'),
        pk=pk,
    )
    assert_tenant_complaint_access(request.user, complaint)

    active_wo = complaint.active_work_order
    info_form = TenantAdditionalInfoForm()
    reopen_form = TenantReopenForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_info':
            info_form = TenantAdditionalInfoForm(request.POST)
            files = request.FILES.getlist('attachments')
            try:
                if files:
                    validate_uploaded_files(files)
                if info_form.is_valid():
                    ComplaintService.submit_additional_info(
                        complaint, request.user, info_form.cleaned_data['additional_info'], files, request
                    )
                    messages.success(request, 'Additional information submitted.')
                    return redirect('complaints:tenant_detail', pk=complaint.id)
            except ValidationError as exc:
                messages.error(request, exc.message)
        elif action == 'reopen':
            reopen_form = TenantReopenForm(request.POST)
            if reopen_form.is_valid():
                try:
                    ComplaintService.reopen_complaint(complaint, request.user, reopen_form.cleaned_data['reason'], request)
                    messages.success(request, 'Complaint has been reopened for supervisor review.')
                    return redirect('complaints:tenant_detail', pk=complaint.id)
                except ValidationError as exc:
                    messages.error(request, exc.message)

    return render(request, 'complaints/tenant_detail.html', {
        'complaint': complaint,
        'active_wo': active_wo,
        'attachments': complaint.attachments.all(),
        'history': complaint.status_history.select_related('changed_by').all(),
        'info_form': info_form,
        'reopen_form': reopen_form,
    })


@role_required('TENANT')
def tenant_timeline(request, pk):
    complaint = get_object_or_404(Complaint, pk=pk)
    assert_tenant_complaint_access(request.user, complaint)
    history = complaint.status_history.select_related('changed_by').all()
    wo_histories = []
    for wo in complaint.work_orders.all():
        for h in wo.status_history.select_related('changed_by').all():
            wo_histories.append((wo.work_order_number, h))
    wo_histories.sort(key=lambda item: item[1].created_at)
    return render(request, 'complaints/tenant_timeline.html', {
        'complaint': complaint,
        'history': history,
        'wo_histories': wo_histories,
    })


@role_required('TENANT')
def tenant_feedback(request, pk):
    complaint = get_object_or_404(Complaint, pk=pk)
    assert_tenant_complaint_access(request.user, complaint)

    if complaint.status != Complaint.Status.RESOLVED:
        messages.warning(request, 'Feedback and confirmation are available once the complaint is resolved.')
        return redirect('complaints:tenant_detail', pk=complaint.id)

    if request.method == 'POST':
        form = TenantFeedbackForm(request.POST)
        if form.is_valid():
            try:
                ComplaintService.confirm_and_close(
                    complaint=complaint,
                    tenant=request.user,
                    rating=form.cleaned_data['rating'],
                    timeliness_rating=form.cleaned_data['timeliness_rating'],
                    quality_rating=form.cleaned_data['quality_rating'],
                    comments=form.cleaned_data['comments'],
                    would_recommend=form.cleaned_data['would_recommend'],
                    request=request,
                )
                messages.success(request, 'Thank you! Complaint resolution confirmed and closed.')
                return redirect('complaints:tenant_detail', pk=complaint.id)
            except ValidationError as exc:
                messages.error(request, exc.message)
    else:
        form = TenantFeedbackForm(initial={'rating': 5})

    return render(request, 'complaints/tenant_feedback.html', {
        'complaint': complaint,
        'active_wo': complaint.active_work_order,
        'form': form,
    })


# ==============================================================================
# SUPERVISOR PORTAL VIEWS
# ==============================================================================

@role_required('SUPERVISOR', 'ADMIN')
def supervisor_dashboard(request):
    props = get_supervisor_properties(request.user)
    qs = Complaint.objects.filter(property__in=props).select_related('category', 'apartment', 'building', 'property', 'tenant')

    total_complaints = qs.count()
    new_complaints = qs.filter(status='SUBMITTED').count()
    pending_review = qs.filter(status__in=['SUBMITTED', 'UNDER_REVIEW', 'AWAITING_INFORMATION', 'REOPENED']).count()
    assigned_jobs = qs.filter(status='ASSIGNED').count()
    in_progress = qs.filter(status='IN_PROGRESS').count()
    pending_verification = qs.filter(status='PENDING_VERIFICATION').count()

    sla_qs = SLATracking.objects.filter(complaint__property__in=props)
    sla_breached = sla_qs.filter(is_breached=True, resolved_at__isnull=True).count()
    total_sla = sla_qs.count()
    met_sla = sla_qs.filter(is_breached=False).count()
    sla_compliance = round((met_sla / total_sla * 100), 1) if total_sla else 100.0

    # Average resolution time (hours)
    resolved_list = qs.filter(resolved_at__isnull=False)
    avg_res_hours = 0.0
    if resolved_list.exists():
        total_secs = sum((c.resolved_at - c.created_at).total_seconds() for c in resolved_list)
        avg_res_hours = round((total_secs / resolved_list.count()) / 3600, 1)

    priority_dist = {
        p: qs.filter(priority=p).count()
        for p, _ in Complaint.Priority.choices
    }

    tech_workload = TechnicianProfile.objects.filter(assigned_properties__in=props).distinct().select_related('user')[:6]
    recent_complaints = qs[:8]
    upcoming_visits = WorkOrder.objects.filter(
        complaint__property__in=props,
        scheduled_date__gte=timezone.localdate(),
        status__in=['ASSIGNED', 'ACCEPTED', 'SCHEDULED'],
    ).select_related('complaint', 'assigned_technician', 'complaint__apartment').order_by('scheduled_date')[:6]

    return render(request, 'complaints/supervisor_dashboard.html', {
        'total_complaints': total_complaints,
        'new_complaints': new_complaints,
        'pending_review': pending_review,
        'assigned_jobs': assigned_jobs,
        'in_progress': in_progress,
        'pending_verification': pending_verification,
        'sla_breached': sla_breached,
        'sla_compliance': sla_compliance,
        'avg_res_hours': avg_res_hours,
        'priority_dist': priority_dist,
        'tech_workload': tech_workload,
        'recent_complaints': recent_complaints,
        'upcoming_visits': upcoming_visits,
    })


@role_required('SUPERVISOR', 'ADMIN')
def supervisor_inbox(request):
    props = get_supervisor_properties(request.user)
    qs = Complaint.objects.filter(property__in=props).select_related(
        'category', 'property', 'building', 'apartment', 'tenant', 'sla_tracking'
    )

    status = request.GET.get('status', '')
    priority = request.GET.get('priority', '')
    category = request.GET.get('category', '')
    q = request.GET.get('q', '').strip()

    if status:
        qs = qs.filter(status=status)
    if priority:
        qs = qs.filter(priority=priority)
    if category:
        qs = qs.filter(category_id=category)
    if q:
        qs = qs.filter(
            Q(complaint_number__icontains=q)
            | Q(description__icontains=q)
            | Q(apartment__unit_number__icontains=q)
            | Q(tenant__first_name__icontains=q)
            | Q(tenant__last_name__icontains=q)
        )

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'complaints/supervisor_inbox.html', {
        'page_obj': page_obj,
        'status_choices': Complaint.Status.choices,
        'priority_choices': Complaint.Priority.choices,
        'categories': ComplaintCategory.objects.filter(is_active=True),
        'selected_status': status,
        'selected_priority': priority,
        'selected_category': category,
        'query': q,
    })


@role_required('SUPERVISOR', 'ADMIN')
def supervisor_detail(request, pk):
    complaint = get_object_or_404(
        Complaint.objects.select_related(
            'category', 'property', 'building', 'apartment', 'tenant', 'sla_tracking', 'sla_tracking__sla_config'
        ),
        pk=pk,
    )
    assert_supervisor_complaint_access(request.user, complaint)

    if request.method == 'POST':
        form = SupervisorReviewForm(request.POST)
        if form.is_valid():
            try:
                ComplaintService.review_complaint(
                    complaint=complaint,
                    supervisor=request.user,
                    decision=form.cleaned_data['decision'],
                    priority=form.cleaned_data['priority'],
                    remarks=form.cleaned_data['remarks'],
                    request=request,
                )
                messages.success(request, f'Complaint {complaint.complaint_number} updated.')
                return redirect('complaints:supervisor_detail', pk=complaint.id)
            except ValidationError as exc:
                messages.error(request, exc.message)
    else:
        form = SupervisorReviewForm(initial={'priority': complaint.priority})

    return render(request, 'complaints/supervisor_detail.html', {
        'complaint': complaint,
        'form': form,
        'attachments': complaint.attachments.all(),
        'history': complaint.status_history.select_related('changed_by').all(),
        'work_orders': complaint.work_orders.select_related('assigned_technician').all(),
        'approvals': complaint.approvals.select_related('approved_by').all(),
    })


@role_required('SUPERVISOR', 'ADMIN')
def supervisor_assign(request, pk):
    complaint = get_object_or_404(Complaint.objects.select_related('property', 'building', 'apartment', 'category'), pk=pk)
    assert_supervisor_complaint_access(request.user, complaint)

    technicians = TechnicianProfile.objects.filter(
        assigned_properties=complaint.property,
        user__is_active=True,
    ).select_related('user').prefetch_related('skills').distinct()

    if not technicians.exists():
        technicians = TechnicianProfile.objects.filter(user__is_active=True).select_related('user').prefetch_related('skills')

    if request.method == 'POST':
        tech_id = request.POST.get('technician_id')
        scheduled_date = request.POST.get('scheduled_date') or None
        scheduled_time_slot = request.POST.get('scheduled_time_slot', '')
        notes = request.POST.get('notes', '')

        technician = get_object_or_404(User, pk=tech_id, role=User.Role.TECHNICIAN)
        try:
            wo = WorkOrderService.assign_technician(
                complaint=complaint,
                technician=technician,
                supervisor=request.user,
                scheduled_date=scheduled_date,
                scheduled_time_slot=scheduled_time_slot,
                notes=notes,
                request=request,
            )
            messages.success(request, f'Work order {wo.work_order_number} assigned to {technician}.')
            return redirect('workorders:supervisor_detail', pk=wo.id)
        except ValidationError as exc:
            messages.error(request, exc.message)

    return render(request, 'complaints/supervisor_assign.html', {
        'complaint': complaint,
        'technicians': technicians,
        'time_slot_choices': VISIT_TIME_SLOT_CHOICES,
    })


@role_required('SUPERVISOR', 'ADMIN')
def category_list(request):
    categories = ComplaintCategory.objects.all()
    if request.method == 'POST':
        form = ComplaintCategoryForm(request.POST)
        if form.is_valid():
            cat = form.save()
            AuditService.log(request.user, 'CATEGORY_CREATED', 'ComplaintCategory', cat.id, f'Created category {cat.name}.', request=request)
            messages.success(request, 'Category created successfully.')
            return redirect('complaints:category_list')
    else:
        form = ComplaintCategoryForm()
    page_obj = Paginator(categories, 12).get_page(request.GET.get('page'))
    return render(request, 'complaints/category_list.html', {
        'categories': page_obj,
        'page_obj': page_obj,
        'form': form,
    })


@role_required('SUPERVISOR', 'ADMIN')
def category_edit(request, pk):
    category = get_object_or_404(ComplaintCategory, pk=pk)
    if request.method == 'POST':
        form = ComplaintCategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            AuditService.log(request.user, 'CATEGORY_UPDATED', 'ComplaintCategory', category.id, f'Updated category {category.name}.', request=request)
            messages.success(request, f'Category "{category.name}" updated.')
        else:
            messages.error(request, 'Could not update category. Please check the form fields.')
    return redirect('complaints:category_list')


@role_required('SUPERVISOR', 'ADMIN')
def category_toggle_active(request, pk):
    if request.method == 'POST':
        category = get_object_or_404(ComplaintCategory, pk=pk)
        category.is_active = not category.is_active
        category.save(update_fields=['is_active'])
        state = 'activated' if category.is_active else 'deactivated'
        AuditService.log(request.user, f'CATEGORY_{state.upper()}', 'ComplaintCategory', category.id, f'{state.title()} category {category.name}.', request=request)
        messages.success(request, f'Category "{category.name}" {state}.')
    return redirect('complaints:category_list')
