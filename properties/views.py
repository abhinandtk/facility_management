from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render

from accounts.forms import SupervisorUserCreateForm
from accounts.models import User
from core.permissions import get_supervisor_properties, role_required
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
    props = get_supervisor_properties(request.user)
    if request.method == 'POST':
        form = PropertyForm(request.POST)
        if form.is_valid():
            prop = form.save()
            prop.supervisors.add(request.user)
            messages.success(request, f'Property "{prop.name}" created.')
            return redirect('properties:property_list')
    else:
        form = PropertyForm()
    return render(request, 'properties/property_list.html', {'properties': props, 'form': form})


@role_required('SUPERVISOR', 'ADMIN')
def building_list(request):
    props = get_supervisor_properties(request.user)
    buildings = Building.objects.filter(property__in=props).select_related('property')
    if request.method == 'POST':
        form = BuildingForm(request.POST)
        if form.is_valid():
            b = form.save()
            messages.success(request, f'Building "{b.name}" created.')
            return redirect('properties:building_list')
    else:
        form = BuildingForm()
        form.fields['property'].queryset = props
    return render(request, 'properties/building_list.html', {'buildings': buildings, 'form': form})


@role_required('SUPERVISOR', 'ADMIN')
def apartment_list(request):
    props = get_supervisor_properties(request.user)
    apartments = Apartment.objects.filter(building__property__in=props).select_related('building', 'building__property')
    if request.method == 'POST':
        form = ApartmentForm(request.POST)
        if form.is_valid():
            apt = form.save()
            messages.success(request, f'Apartment "{apt.unit_number}" created.')
            return redirect('properties:apartment_list')
    else:
        form = ApartmentForm()
        form.fields['building'].queryset = Building.objects.filter(property__in=props)
    return render(request, 'properties/apartment_list.html', {'apartments': apartments, 'form': form})


@role_required('SUPERVISOR', 'ADMIN')
def user_list(request):
    props = get_supervisor_properties(request.user)
    users = User.objects.all().order_by('role', 'first_name')
    apartments = Apartment.objects.filter(building__property__in=props).select_related('building')
    if request.method == 'POST':
        form = SupervisorUserCreateForm(request.POST)
        apt_id = request.POST.get('apartment_id')
        if form.is_valid():
            user = form.save()
            if user.role == User.Role.TENANT and apt_id:
                apt = Apartment.objects.filter(pk=apt_id).first()
                TenantProfile.objects.update_or_create(user=user, defaults={'apartment': apt})
            messages.success(request, f'User "{user.username}" created.')
            return redirect('properties:user_list')
    else:
        form = SupervisorUserCreateForm()
    return render(request, 'properties/user_list.html', {
        'users': users,
        'form': form,
        'apartments': apartments,
    })
