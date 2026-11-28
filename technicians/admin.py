from django.contrib import admin
from technicians.models import TechnicianAvailabilitySlot, TechnicianProfile, TechnicianSkill


@admin.register(TechnicianSkill)
class TechnicianSkillAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(TechnicianProfile)
class TechnicianProfileAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'user', 'availability_status', 'max_concurrent_jobs', 'rating_avg', 'total_completed')
    list_filter = ('availability_status',)
    search_fields = ('employee_id', 'user__username', 'user__first_name', 'user__last_name')
    filter_horizontal = ('skills', 'assigned_properties')


@admin.register(TechnicianAvailabilitySlot)
class TechnicianAvailabilitySlotAdmin(admin.ModelAdmin):
    list_display = ('technician', 'date', 'start_time', 'end_time', 'is_available')
    list_filter = ('is_available', 'date')
