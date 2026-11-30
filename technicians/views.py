from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User, UserProfile
from core.permissions import get_supervisor_properties, role_required
from technicians.models import TechnicianAvailabilitySlot, TechnicianProfile, TechnicianSkill
from workorders.models import WorkOrder


class TechnicianCreateForm(forms.Form):
    username = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control'}))
    phone = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    employee_id = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    skills = forms.ModelMultipleChoiceField(
        queryset=TechnicianSkill.objects.all(),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select'}),
    )
    max_concurrent_jobs = forms.IntegerField(
        initial=4,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )


class TechnicianEditForm(forms.Form):
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control'}))
    phone = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    employee_id = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    skills = forms.ModelMultipleChoiceField(
        queryset=TechnicianSkill.objects.all(),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select'}),
    )
    max_concurrent_jobs = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )
    availability_status = forms.ChoiceField(
        choices=TechnicianProfile.AvailabilityStatus.choices,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    is_active = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile

    def clean_employee_id(self):
        emp_id = self.cleaned_data['employee_id']
        qs = TechnicianProfile.objects.filter(employee_id=emp_id)
        if self.profile is not None:
            qs = qs.exclude(pk=self.profile.pk)
        if qs.exists():
            raise forms.ValidationError('A technician with this employee ID already exists.')
        return emp_id


@role_required('SUPERVISOR', 'ADMIN')
def technician_list(request):
    props = get_supervisor_properties(request.user)
    technicians = TechnicianProfile.objects.select_related('user').prefetch_related('skills', 'assigned_properties')

    if request.method == 'POST':
        form = TechnicianCreateForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            user = User.objects.create_user(
                username=cd['username'],
                first_name=cd['first_name'],
                last_name=cd['last_name'],
                email=cd['email'],
                phone=cd['phone'],
                password=cd['password'],
                role=User.Role.TECHNICIAN,
            )
            UserProfile.objects.get_or_create(user=user)
            tp = TechnicianProfile.objects.create(
                user=user,
                employee_id=cd['employee_id'],
                max_concurrent_jobs=cd['max_concurrent_jobs'],
            )
            tp.skills.set(cd['skills'])
            tp.assigned_properties.set(props)
            messages.success(request, f'Technician {user} added.')
            return redirect('technicians:list')
    else:
        form = TechnicianCreateForm()

    page_obj = Paginator(technicians, 12).get_page(request.GET.get('page'))
    return render(request, 'technicians/technician_list.html', {
        'technicians': page_obj,
        'page_obj': page_obj,
        'form': form,
        'availability_choices': TechnicianProfile.AvailabilityStatus.choices,
    })


@role_required('SUPERVISOR', 'ADMIN')
def technician_edit(request, pk):
    tp = get_object_or_404(
        TechnicianProfile.objects.select_related('user').prefetch_related('skills'),
        pk=pk,
    )
    if request.method == 'POST':
        form = TechnicianEditForm(request.POST, profile=tp)
        if form.is_valid():
            cd = form.cleaned_data
            user = tp.user
            user.first_name = cd['first_name']
            user.last_name = cd['last_name']
            user.email = cd['email']
            user.phone = cd['phone']
            user.is_active = cd['is_active']
            user.save(update_fields=['first_name', 'last_name', 'email', 'phone', 'is_active'])

            tp.employee_id = cd['employee_id']
            tp.max_concurrent_jobs = cd['max_concurrent_jobs']
            tp.availability_status = cd['availability_status']
            tp.save(update_fields=['employee_id', 'max_concurrent_jobs', 'availability_status'])
            tp.skills.set(cd['skills'])

            messages.success(request, f'Technician {user} updated.')
            return redirect('technicians:list')
    else:
        form = TechnicianEditForm(
            profile=tp,
            initial={
                'first_name': tp.user.first_name,
                'last_name': tp.user.last_name,
                'email': tp.user.email,
                'phone': tp.user.phone,
                'employee_id': tp.employee_id,
                'skills': tp.skills.all(),
                'max_concurrent_jobs': tp.max_concurrent_jobs,
                'availability_status': tp.availability_status,
                'is_active': tp.user.is_active,
            },
        )
    return render(request, 'technicians/technician_edit.html', {
        'technician': tp,
        'form': form,
    })


@role_required('SUPERVISOR', 'ADMIN')
def technician_toggle_active(request, pk):
    if request.method == 'POST':
        tp = get_object_or_404(TechnicianProfile.objects.select_related('user'), pk=pk)
        tp.user.is_active = not tp.user.is_active
        tp.user.save(update_fields=['is_active'])
        state = 'activated' if tp.user.is_active else 'deactivated'
        messages.success(request, f'Technician {tp.user} {state}.')
    return redirect('technicians:list')


@role_required('SUPERVISOR', 'ADMIN')
def technician_availability(request):
    props = get_supervisor_properties(request.user)
    technicians = TechnicianProfile.objects.select_related('user').prefetch_related('skills')
    today = timezone.localdate()

    if request.method == 'POST':
        action = request.POST.get('action')
        tech_id = request.POST.get('technician_id')
        tp = get_object_or_404(TechnicianProfile, pk=tech_id)
        if action == 'update_status':
            new_status = request.POST.get('availability_status')
            if new_status in TechnicianProfile.AvailabilityStatus.values:
                tp.availability_status = new_status
                tp.save(update_fields=['availability_status'])
                messages.success(request, f'Updated availability for {tp.user}.')
        elif action == 'add_slot':
            TechnicianAvailabilitySlot.objects.create(
                technician=tp,
                date=request.POST.get('date'),
                start_time=request.POST.get('start_time'),
                end_time=request.POST.get('end_time'),
                is_available=request.POST.get('is_available') == 'on',
                notes=request.POST.get('notes', ''),
            )
            messages.success(request, f'Schedule slot saved for {tp.user}.')
        return redirect('technicians:availability')

    scheduled_visits = WorkOrder.objects.filter(
        complaint__property__in=props,
        scheduled_date__gte=today,
    ).exclude(status__in=['VERIFIED', 'CLOSED', 'REASSIGNED']).select_related(
        'complaint', 'complaint__apartment', 'assigned_technician'
    ).order_by('scheduled_date', 'scheduled_time_slot')

    slots = TechnicianAvailabilitySlot.objects.filter(date__gte=today).select_related('technician', 'technician__user')[:20]

    return render(request, 'technicians/availability.html', {
        'technicians': technicians,
        'status_choices': TechnicianProfile.AvailabilityStatus.choices,
        'scheduled_visits': scheduled_visits,
        'slots': slots,
    })
