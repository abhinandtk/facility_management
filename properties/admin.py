from django.contrib import admin
from properties.models import Apartment, Building, Property, TenantProfile


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'property_type', 'city', 'is_active')
    list_filter = ('property_type', 'is_active', 'city')
    search_fields = ('name', 'code', 'address')
    filter_horizontal = ('supervisors',)


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'property', 'floors', 'is_active')
    list_filter = ('property', 'is_active')
    search_fields = ('name', 'code')


@admin.register(Apartment)
class ApartmentAdmin(admin.ModelAdmin):
    list_display = ('unit_number', 'building', 'floor', 'occupancy_status', 'is_active')
    list_filter = ('building__property', 'occupancy_status', 'is_active')
    search_fields = ('unit_number', 'building__name')


@admin.register(TenantProfile)
class TenantProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'apartment', 'is_primary_tenant', 'lease_start', 'lease_end')
    list_filter = ('is_primary_tenant',)
    search_fields = ('user__username', 'user__email', 'apartment__unit_number')
