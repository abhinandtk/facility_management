from django.conf import settings
from django.db import models
from django.utils import timezone
from complaints.models import Complaint
from core.models import UUIDModel


class SLAConfiguration(UUIDModel):
    """Configurable SLA targets per complaint priority."""

    priority = models.CharField(
        max_length=20,
        choices=Complaint.Priority.choices,
        unique=True,
    )
    acknowledgement_minutes = models.PositiveIntegerField(default=15)
    response_minutes = models.PositiveIntegerField(default=120)
    assignment_minutes = models.PositiveIntegerField(default=180)
    arrival_minutes = models.PositiveIntegerField(default=480)
    resolution_minutes = models.PositiveIntegerField(default=1440)
    warning_threshold_percent = models.PositiveSmallIntegerField(default=75)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'SLA Configuration'
        verbose_name_plural = 'SLA Configurations'
        ordering = ['response_minutes']

    def __str__(self):
        return f'SLA ({self.get_priority_display()})'


class SLATracking(UUIDModel):
    """Live SLA deadlines, timestamps, pauses, and breach status for a complaint."""

    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name='sla_tracking',
    )
    sla_config = models.ForeignKey(
        SLAConfiguration,
        on_delete=models.PROTECT,
        related_name='trackings',
    )

    acknowledged_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    response_due_at = models.DateTimeField(null=True, blank=True)
    assignment_due_at = models.DateTimeField(null=True, blank=True)
    arrival_due_at = models.DateTimeField(null=True, blank=True)
    resolution_due_at = models.DateTimeField(null=True, blank=True, db_index=True)

    is_paused = models.BooleanField(default=False)
    paused_at = models.DateTimeField(null=True, blank=True)
    total_paused_minutes = models.PositiveIntegerField(default=0)

    response_breached = models.BooleanField(default=False)
    arrival_breached = models.BooleanField(default=False)
    resolution_breached = models.BooleanField(default=False)
    is_breached = models.BooleanField(default=False, db_index=True)
    breached_at = models.DateTimeField(null=True, blank=True)
    escalation_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'SLA Tracking'
        verbose_name_plural = 'SLA Trackings'
        ordering = ['resolution_due_at']

    def __str__(self):
        return f'SLA: {self.complaint.complaint_number}'

    @property
    def remaining_resolution_minutes(self):
        if self.resolved_at or not self.resolution_due_at:
            return None
        delta = self.resolution_due_at - timezone.now()
        return int(delta.total_seconds() // 60)

    @property
    def status_label(self):
        if self.resolved_at:
            return 'Breached (Resolved Late)' if self.resolution_breached else 'Met'
        if self.is_paused:
            return 'Paused'
        if self.is_breached:
            return 'Breached'
        rem = self.remaining_resolution_minutes
        if rem is not None and self.sla_config:
            total = self.sla_config.resolution_minutes
            elapsed_pct = ((total - rem) / total * 100) if total > 0 else 0
            if rem <= 0:
                return 'Breached'
            if elapsed_pct >= self.sla_config.warning_threshold_percent:
                return 'At Risk'
        return 'On Track'


class SLAPauseLog(UUIDModel):
    """Approved SLA pause intervals and reasons."""

    sla_tracking = models.ForeignKey(
        SLATracking,
        on_delete=models.CASCADE,
        related_name='pause_logs',
    )
    paused_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
    )
    reason = models.CharField(max_length=255)
    paused_at = models.DateTimeField(default=timezone.now)
    resumed_at = models.DateTimeField(null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-paused_at']

    def __str__(self):
        return f'Pause on {self.sla_tracking.complaint.complaint_number}: {self.reason}'
