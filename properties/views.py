from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.forms import SupervisorUserCreateForm, SupervisorUserEditForm
from accounts.models import User, UserProfile
from core.permissions import get_supervisor_properties, role_required
from core.services import AuditService
from properties.models import Apartment, Building, Property, TenantProfile


class PropertyForm(forms.ModelForm):
    class Meta:
        model = Property
        fields = ['name', 'code', 'property_type', 'address', 'city', 'state', 'postal_code', 'country', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'property_type': forms.Select(attrs={'class': 'form-select'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'city': forms.TextInput(attrs={'class': 'form-control'}),
            'state': forms.TextInput(attrs={'class': 'form-control'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-control'}),
            'country': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class BuildingForm(forms.ModelForm):
    class Meta:
        model = Building
        fields = ['property', 'name', 'code', 'floors', 'is_active']
        widgets = {
            'property': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'floors': forms.NumberInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ApartmentForm(forms.ModelForm):
    class Meta:
        model = Apartment
        fields = ['building', 'unit_number', 'floor', 'bedrooms', 'area_sqft', 'occupancy_status', 'is_active']
        widgets = {
            'building': forms.Select(attrs={'class': 'form-select'}),
            'unit_number': forms.TextInput(attrs={'class': 'form-control'}),
            'floor': forms.NumberInput(attrs={'class': 'form-control'}),
            'bedrooms': forms.NumberInput(attrs={'class': 'form-control'}),
            'area_sqft': forms.NumberInput(attrs={'class': 'form-control'}),
            'occupancy_status': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


@role_required('SUPERVISOR', 'ADMIN')
def property_list(request):
    props = Property.objects.all().order_by('name')
    if request.method == 'POST':
        form = PropertyForm(request.POST)
        if form.is_valid():
            prop = form.save()
            prop.supervisors.add(request.user)
            AuditService.log(request.user, 'PROPERTY_CREATED', 'Property', prop.id, f'Created property {prop}.', request=request)
            messages.success(request, f'Property "{prop.name}" created.')
            return redirect('properties:property_list')
    else:
        form = PropertyForm()
    page_obj = Paginator(props, 10).get_page(request.GET.get('page'))
    return render(request, 'properties/property_list.html', {'properties': page_obj, 'page_obj': page_obj, 'form': form})


@role_required('SUPERVISOR', 'ADMIN')
def property_edit(request, pk):
    prop = get_object_or_404(Property, pk=pk)
    if request.method == 'POST':
        form = PropertyForm(request.POST, instance=prop)
        if form.is_valid():
            form.save()
            AuditService.log(request.user, 'PROPERTY_UPDATED', 'Property', prop.id, f'Updated property {prop}.', request=request)
            messages.success(request, f'Property "{prop.name}" updated.')
        else:
            messages.error(request, 'Could not update property. Please check the form fields.')
    return redirect('properties:property_list')


@role_required('SUPERVISOR', 'ADMIN')
def property_toggle_active(request, pk):
    if request.method == 'POST':
        prop = get_object_or_404(Property, pk=pk)
        prop.is_active = not prop.is_active
        prop.save(update_fields=['is_active'])
        state = 'activated' if prop.is_active else 'deactivated'
        AuditService.log(request.user, f'PROPERTY_{state.upper()}', 'Property', prop.id, f'{state.title()} property {prop}.', request=request)
        messages.success(request, f'Property "{prop.name}" {state}.')
    return redirect('properties:property_list')


@role_required('SUPERVISOR', 'ADMIN')
def building_list(request):
    props = get_supervisor_properties(request.user)
    buildings = Building.objects.filter(property__in=props).select_related('property')
    if request.method == 'POST':
        form = BuildingForm(request.POST)
        if form.is_valid():
            b = form.save()
            AuditService.log(request.user, 'BUILDING_CREATED', 'Building', b.id, f'Created building {b}.', request=request)
            messages.success(request, f'Building "{b.name}" created.')
            return redirect('properties:building_list')
    else:
        form = BuildingForm()
        form.fields['property'].queryset = props
    page_obj = Paginator(buildings, 12).get_page(request.GET.get('page'))
    return render(request, 'properties/building_list.html', {'buildings': page_obj, 'page_obj': page_obj, 'form': form})


@role_required('SUPERVISOR', 'ADMIN')
def building_edit(request, pk):
    props = get_supervisor_properties(request.user)
    b = get_object_or_404(Building, pk=pk, property__in=props)
    if request.method == 'POST':
        form = BuildingForm(request.POST, instance=b)
        form.fields['property'].queryset = props
        if form.is_valid():
            form.save()
            AuditService.log(request.user, 'BUILDING_UPDATED', 'Building', b.id, f'Updated building {b}.', request=request)
            messages.success(request, f'Building "{b.name}" updated.')
        else:
            messages.error(request, 'Could not update building. Please check the form fields.')
    return redirect('properties:building_list')


@role_required('SUPERVISOR', 'ADMIN')
def building_toggle_active(request, pk):
    if request.method == 'POST':
        props = get_supervisor_properties(request.user)
        b = get_object_or_404(Building, pk=pk, property__in=props)
        b.is_active = not b.is_active
        b.save(update_fields=['is_active'])
        state = 'activated' if b.is_active else 'deactivated'
        AuditService.log(request.user, f'BUILDING_{state.upper()}', 'Building', b.id, f'{state.title()} building {b}.', request=request)
        messages.success(request, f'Building "{b.name}" {state}.')
    return redirect('properties:building_list')


@role_required('SUPERVISOR', 'ADMIN')
def apartment_list(request):
    props = get_supervisor_properties(request.user)
    apartments = Apartment.objects.filter(building__property__in=props).select_related('building', 'building__property')
    if request.method == 'POST':
        form = ApartmentForm(request.POST)
        if form.is_valid():
            apt = form.save()
            AuditService.log(request.user, 'APARTMENT_CREATED', 'Apartment', apt.id, f'Created apartment {apt}.', request=request)
            messages.success(request, f'Apartment "{apt.unit_number}" created.')
            return redirect('properties:apartment_list')
    else:
        form = ApartmentForm()
        form.fields['building'].queryset = Building.objects.filter(property__in=props)
    page_obj = Paginator(apartments, 15).get_page(request.GET.get('page'))
    return render(request, 'properties/apartment_list.html', {'apartments': page_obj, 'page_obj': page_obj, 'form': form})


@role_required('SUPERVISOR', 'ADMIN')
def apartment_edit(request, pk):
    props = get_supervisor_properties(request.user)
    apt = get_object_or_404(Apartment, pk=pk, building__property__in=props)
    if request.method == 'POST':
        form = ApartmentForm(request.POST, instance=apt)
        form.fields['building'].queryset = Building.objects.filter(property__in=props)
        if form.is_valid():
            form.save()
            AuditService.log(request.user, 'APARTMENT_UPDATED', 'Apartment', apt.id, f'Updated apartment {apt}.', request=request)
            messages.success(request, f'Apartment "{apt.unit_number}" updated.')
        else:
            messages.error(request, 'Could not update apartment. Please check the form fields.')
    return redirect('properties:apartment_list')


@role_required('SUPERVISOR', 'ADMIN')
def apartment_toggle_active(request, pk):
    if request.method == 'POST':
        props = get_supervisor_properties(request.user)
        apt = get_object_or_404(Apartment, pk=pk, building__property__in=props)
        apt.is_active = not apt.is_active
        apt.save(update_fields=['is_active'])
        state = 'activated' if apt.is_active else 'deactivated'
        AuditService.log(request.user, f'APARTMENT_{state.upper()}', 'Apartment', apt.id, f'{state.title()} apartment {apt}.', request=request)
        messages.success(request, f'Apartment "{apt.unit_number}" {state}.')
    return redirect('properties:apartment_list')


class TenantCreateForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=True,
    )
    apartment = forms.ModelChoiceField(
        queryset=Apartment.objects.none(),
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'phone', 'is_active']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, apartments=None, **kwargs):
        super().__init__(*args, **kwargs)
        if apartments is not None:
            self.fields['apartment'].queryset = apartments

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.TENANT
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
            UserProfile.objects.get_or_create(user=user)
            TenantProfile.objects.update_or_create(
                user=user,
                defaults={'apartment': self.cleaned_data['apartment']},
            )
        return user


@role_required('SUPERVISOR', 'ADMIN')
def tenant_list(request):
    props = get_supervisor_properties(request.user)
    apartments = Apartment.objects.filter(
        building__property__in=props,
        is_active=True,
    ).select_related('building', 'building__property')
    tenants = User.objects.filter(role=User.Role.TENANT).select_related(
        'tenant_profile__apartment__building__property'
    ).order_by('first_name', 'last_name', 'username')
    if request.method == 'POST':
        form = TenantCreateForm(request.POST, apartments=apartments)
        if form.is_valid():
            user = form.save()
            AuditService.log(request.user, 'TENANT_CREATED', 'User', user.id, f'Created tenant {user.username}.', request=request)
            messages.success(request, f'Tenant "{user.username}" created.')
            return redirect('properties:tenant_list')
    else:
        form = TenantCreateForm(apartments=apartments)
    page_obj = Paginator(tenants, 15).get_page(request.GET.get('page'))
    return render(request, 'properties/tenant_list.html', {
        'tenants': page_obj,
        'page_obj': page_obj,
        'form': form,
    })


class TenantEditForm(forms.ModelForm):
    apartment = forms.ModelChoiceField(
        queryset=Apartment.objects.none(),
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone', 'is_active']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, apartments=None, **kwargs):
        super().__init__(*args, **kwargs)
        if apartments is not None:
            self.fields['apartment'].queryset = apartments

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            TenantProfile.objects.update_or_create(
                user=user,
                defaults={'apartment': self.cleaned_data['apartment']},
            )
        return user


@role_required('SUPERVISOR', 'ADMIN')
def tenant_edit(request, pk):
    props = get_supervisor_properties(request.user)
    apartments = Apartment.objects.filter(
        building__property__in=props,
        is_active=True,
    ).select_related('building', 'building__property')
    tenant = get_object_or_404(User, pk=pk, role=User.Role.TENANT)
    if request.method == 'POST':
        form = TenantEditForm(request.POST, instance=tenant, apartments=apartments)
        if form.is_valid():
            form.save()
            AuditService.log(request.user, 'TENANT_UPDATED', 'User', tenant.id, f'Updated tenant {tenant.username}.', request=request)
            messages.success(request, f'Tenant "{tenant.username}" updated.')
        else:
            messages.error(request, 'Could not update tenant. Please check the form fields.')
    return redirect('properties:tenant_list')


@role_required('SUPERVISOR', 'ADMIN')
def tenant_toggle_active(request, pk):
    if request.method == 'POST':
        tenant = get_object_or_404(User, pk=pk, role=User.Role.TENANT)
        tenant.is_active = not tenant.is_active
        tenant.save(update_fields=['is_active'])
        state = 'activated' if tenant.is_active else 'deactivated'
        AuditService.log(request.user, f'TENANT_{state.upper()}', 'User', tenant.id, f'{state.title()} tenant {tenant.username}.', request=request)
        messages.success(request, f'Tenant "{tenant.username}" {state}.')
    return redirect('properties:tenant_list')


@role_required('SUPERVISOR', 'ADMIN')
def user_list(request):
    users = User.objects.exclude(
        role__in=[User.Role.TECHNICIAN, User.Role.TENANT]
    ).order_by('role', 'first_name')
    if request.method == 'POST':
        form = SupervisorUserCreateForm(request.POST)
        if form.is_valid():
            user = form.save()
            AuditService.log(request.user, 'USER_CREATED', 'User', user.id, f'Created {user.role} user {user.username}.', request=request)
            messages.success(request, f'User "{user.username}" created.')
            return redirect('properties:user_list')
    else:
        form = SupervisorUserCreateForm()
    page_obj = Paginator(users, 15).get_page(request.GET.get('page'))
    return render(request, 'properties/user_list.html', {
        'users': page_obj,
        'page_obj': page_obj,
        'form': form,
    })


@role_required('SUPERVISOR', 'ADMIN')
def user_edit(request, pk):
    target_user = get_object_or_404(
        User.objects.exclude(role__in=[User.Role.TECHNICIAN, User.Role.TENANT]),
        pk=pk,
    )
    if request.method == 'POST':
        form = SupervisorUserEditForm(request.POST, instance=target_user)
        if form.is_valid():
            form.save()
            AuditService.log(request.user, 'USER_UPDATED', 'User', target_user.id, f'Updated user {target_user.username}.', request=request)
            messages.success(request, f'User "{target_user.username}" updated.')
        else:
            messages.error(request, 'Could not update user. Please check the form fields.')
    return redirect('properties:user_list')


@role_required('SUPERVISOR', 'ADMIN')
def user_toggle_active(request, pk):
    if request.method == 'POST':
        target_user = get_object_or_404(
            User.objects.exclude(role__in=[User.Role.TECHNICIAN, User.Role.TENANT]),
            pk=pk,
        )
        target_user.is_active = not target_user.is_active
        target_user.save(update_fields=['is_active'])
        state = 'activated' if target_user.is_active else 'deactivated'
        AuditService.log(request.user, f'USER_{state.upper()}', 'User', target_user.id, f'{state.title()} user {target_user.username}.', request=request)
        messages.success(request, f'User "{target_user.username}" {state}.')
    return redirect('properties:user_list')
