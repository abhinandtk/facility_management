from django import forms
from django.contrib import messages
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

    return render(request, 'technicians/technician_list.html', {
        'technicians': technicians,
        'form': form,
    })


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
