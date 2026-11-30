from django.conf import settings
from django.db import models
from core.models import UUIDModel
from properties.models import Property


class TechnicianSkill(UUIDModel):
    """Skill tags for matching technicians to complaint categories."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class TechnicianProfile(UUIDModel):
    """Profile, skills, property assignments, and live availability for a technician."""

    class AvailabilityStatus(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        BUSY = 'BUSY', 'Busy / On Job'
        ON_LEAVE = 'ON_LEAVE', 'On Leave'
        OFF_DUTY = 'OFF_DUTY', 'Off Duty'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='technician_profile',
    )
    employee_id = models.CharField(max_length=30, unique=True, db_index=True)
    skills = models.ManyToManyField(TechnicianSkill, related_name='technicians', blank=True)
    assigned_properties = models.ManyToManyField(
        Property,
        related_name='technicians',
        blank=True,
    )
    availability_status = models.CharField(
        max_length=20,
        choices=AvailabilityStatus.choices,
        default=AvailabilityStatus.AVAILABLE,
        db_index=True,
    )
    max_concurrent_jobs = models.PositiveSmallIntegerField(default=4)
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=5.00)
    total_completed = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['user__first_name', 'user__last_name']

    def __str__(self):
        return f'{self.user} ({self.employee_id})'

    @property
    def active_jobs_count(self):
        return self.user.assigned_work_orders.exclude(
            status__in=['VERIFIED', 'CLOSED', 'REASSIGNED']
        ).count()

    @property
    def is_overloaded(self):
        return self.active_jobs_count >= self.max_concurrent_jobs

    @property
    def capacity_label(self):
        if self.active_jobs_count > self.max_concurrent_jobs:
            return 'Overloaded'
        if self.active_jobs_count == self.max_concurrent_jobs:
            return 'At Limit'
        return ''
