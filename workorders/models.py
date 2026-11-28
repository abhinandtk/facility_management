from django.conf import settings
from django.db import models
from django.utils import timezone
from complaints.models import Complaint
from core.models import UUIDModel


class WorkOrder(UUIDModel):
    """Maintenance work order linked to a complaint (one complaint can have multiple work orders)."""

    class Status(models.TextChoices):
        CREATED = 'CREATED', 'Created'
        ASSIGNED = 'ASSIGNED', 'Assigned'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        EN_ROUTE = 'EN_ROUTE', 'En Route'
        ARRIVED = 'ARRIVED', 'Arrived'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        ON_HOLD = 'ON_HOLD', 'On Hold'
        PENDING_PARTS = 'PENDING_PARTS', 'Pending Parts'
        COMPLETED = 'COMPLETED', 'Completed / Pending Verification'
        VERIFIED = 'VERIFIED', 'Verified'
        CLOSED = 'CLOSED', 'Closed'
        REASSIGNED = 'REASSIGNED', 'Reassigned'

    ALLOWED_TRANSITIONS = {
        Status.CREATED: {Status.ASSIGNED, Status.REASSIGNED},
        Status.ASSIGNED: {Status.ACCEPTED, Status.SCHEDULED, Status.REASSIGNED},
        Status.ACCEPTED: {Status.SCHEDULED, Status.EN_ROUTE, Status.ARRIVED, Status.IN_PROGRESS, Status.REASSIGNED},
        Status.SCHEDULED: {Status.EN_ROUTE, Status.ARRIVED, Status.IN_PROGRESS, Status.REASSIGNED},
        Status.EN_ROUTE: {Status.ARRIVED, Status.REASSIGNED},
        Status.ARRIVED: {Status.IN_PROGRESS, Status.ON_HOLD, Status.REASSIGNED},
        Status.IN_PROGRESS: {Status.ON_HOLD, Status.PENDING_PARTS, Status.COMPLETED, Status.REASSIGNED},
        Status.ON_HOLD: {Status.IN_PROGRESS, Status.PENDING_PARTS, Status.REASSIGNED},
        Status.PENDING_PARTS: {Status.IN_PROGRESS, Status.ON_HOLD, Status.REASSIGNED},
        Status.COMPLETED: {Status.VERIFIED, Status.IN_PROGRESS},  # returned for additional repair
        Status.VERIFIED: {Status.CLOSED},
        Status.CLOSED: set(),
        Status.REASSIGNED: set(),
    }

    work_order_number = models.CharField(max_length=30, unique=True, db_index=True, editable=False)
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='work_orders',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_work_orders',
    )
    assigned_technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_work_orders',
    )
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.CREATED,
        db_index=True,
    )
    scheduled_date = models.DateField(null=True, blank=True, db_index=True)
    scheduled_time_slot = models.CharField(max_length=60, blank=True)
    estimated_duration_minutes = models.PositiveIntegerField(default=60)

    arrived_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='verified_work_orders',
    )

    diagnosis = models.TextField(blank=True)
    work_performed = models.TextField(blank=True)
    repair_description = models.TextField(blank=True)
    labor_minutes = models.PositiveIntegerField(default=0)
    completion_notes = models.TextField(blank=True)
    verification_notes = models.TextField(blank=True)
    return_reason = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'scheduled_date']),
            models.Index(fields=['assigned_technician', 'status']),
        ]

    def __str__(self):
        return f'{self.work_order_number} ({self.complaint.complaint_number})'

    def save(self, *args, **kwargs):
        if not self.work_order_number:
            self.work_order_number = self._generate_wo_number()
        super().save(*args, **kwargs)

    @classmethod
    def _generate_wo_number(cls):
        year = timezone.now().year
        prefix = f'WO-{year}-'
        last = (
            cls.objects.filter(work_order_number__startswith=prefix)
            .order_by('-work_order_number')
            .values_list('work_order_number', flat=True)
            .first()
        )
        seq = 1
        if last:
            try:
                seq = int(last.split('-')[-1]) + 1
            except (ValueError, IndexError):
                seq = cls.objects.filter(work_order_number__startswith=prefix).count() + 1
        return f'{prefix}{seq:05d}'

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    @property
    def before_photos(self):
        return self.work_logs.filter(photo_stage='BEFORE').exclude(photo='')

    @property
    def after_photos(self):
        return self.work_logs.filter(photo_stage='AFTER').exclude(photo='')


class WorkOrderAssignment(UUIDModel):
    """Assignment history and technician acceptance/decline tracking."""

    class ResponseStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending Acceptance'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        DECLINED = 'DECLINED', 'Declined'
        REASSIGNED = 'REASSIGNED', 'Reassigned'

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name='assignments',
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='work_order_assignments',
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='assignments_made',
    )
    status = models.CharField(
        max_length=20,
        choices=ResponseStatus.choices,
        default=ResponseStatus.PENDING,
        db_index=True,
    )
    decline_reason = models.TextField(blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.work_order.work_order_number} -> {self.technician} ({self.status})'


class WorkOrderStatusHistory(UUIDModel):
    """Immutable log of every work order status change."""

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
    )
    remarks = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Work Order Status Histories'
        ordering = ['created_at']

    def __str__(self):
        return f'{self.work_order.work_order_number}: {self.from_status} -> {self.to_status}'


class WorkLog(UUIDModel):
    """Technician progress updates, diagnosis notes, and before/after repair photos."""

    class LogType(models.TextChoices):
        PROGRESS = 'PROGRESS', 'Progress Update'
        DIAGNOSIS = 'DIAGNOSIS', 'Diagnosis'
        NOTE = 'NOTE', 'Work Note'
        PAUSE = 'PAUSE', 'On Hold / Pending Parts'
        PHOTO = 'PHOTO', 'Repair Photo'

    class PhotoStage(models.TextChoices):
        BEFORE = 'BEFORE', 'Before Repair'
        DURING = 'DURING', 'During Repair'
        AFTER = 'AFTER', 'After Repair'

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name='work_logs',
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
    )
    log_type = models.CharField(max_length=20, choices=LogType.choices, default=LogType.PROGRESS)
    progress_percent = models.PositiveSmallIntegerField(default=0)
    note = models.TextField(blank=True)
    photo = models.FileField(upload_to='workorders/%Y/%m/', null=True, blank=True)
    photo_stage = models.CharField(
        max_length=15,
        choices=PhotoStage.choices,
        blank=True,
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.work_order.work_order_number} - {self.log_type}'


class MaterialUsage(UUIDModel):
    """Parts and materials consumed during a work order."""

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name='materials',
    )
    item_name = models.CharField(max_length=150)
    part_number = models.CharField(max_length=60, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit = models.CharField(max_length=30, default='pcs')
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
    )

    class Meta:
        ordering = ['created_at']

    @property
    def total_cost(self):
        return self.quantity * self.unit_cost

    def __str__(self):
        return f'{self.item_name} ({self.quantity} {self.unit})'
