import builtins
import os
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from core.models import UUIDModel
from properties.models import Apartment, Building, Property


class ComplaintCategory(UUIDModel):
    """Maintenance complaint categories (Plumbing, Electrical, HVAC, etc.)."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, default='bi-tools')
    default_priority = models.CharField(max_length=20, default='MEDIUM')
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name_plural = 'Complaint Categories'
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class Complaint(UUIDModel):
    """Core tenant maintenance complaint entity."""

    class Priority(models.TextChoices):
        EMERGENCY = 'EMERGENCY', 'Emergency'
        HIGH = 'HIGH', 'High'
        MEDIUM = 'MEDIUM', 'Medium'
        LOW = 'LOW', 'Low'

    class Status(models.TextChoices):
        SUBMITTED = 'SUBMITTED', 'Submitted'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        AWAITING_INFORMATION = 'AWAITING_INFORMATION', 'Awaiting Information'
        APPROVED = 'APPROVED', 'Approved'
        ASSIGNED = 'ASSIGNED', 'Assigned'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        PENDING_VERIFICATION = 'PENDING_VERIFICATION', 'Pending Verification'
        RESOLVED = 'RESOLVED', 'Resolved'
        CLOSED = 'CLOSED', 'Closed'
        REOPENED = 'REOPENED', 'Reopened'
        REJECTED = 'REJECTED', 'Rejected'
        CANCELLED = 'CANCELLED', 'Cancelled'

    class AccessAvailability(models.TextChoices):
        ANYTIME = 'ANYTIME', 'Anytime (Key/Concierge Access)'
        TENANT_PRESENT = 'TENANT_PRESENT', 'Only When Tenant Present'

    ALLOWED_TRANSITIONS = {
        Status.SUBMITTED: {
            Status.UNDER_REVIEW,
            Status.APPROVED,
            Status.AWAITING_INFORMATION,
            Status.REJECTED,
            Status.CANCELLED,
        },
        Status.UNDER_REVIEW: {
            Status.APPROVED,
            Status.AWAITING_INFORMATION,
            Status.REJECTED,
            Status.CANCELLED,
        },
        Status.AWAITING_INFORMATION: {
            Status.UNDER_REVIEW,
            Status.APPROVED,
            Status.REJECTED,
            Status.CANCELLED,
        },
        Status.APPROVED: {
            Status.ASSIGNED,
            Status.CANCELLED,
        },
        Status.ASSIGNED: {
            Status.IN_PROGRESS,
            Status.APPROVED,  # e.g. declined & returned to pool
            Status.CANCELLED,
        },
        Status.IN_PROGRESS: {
            Status.PENDING_VERIFICATION,
            Status.ASSIGNED,
            Status.CANCELLED,
        },
        Status.PENDING_VERIFICATION: {
            Status.RESOLVED,
            Status.IN_PROGRESS,  # returned for additional repair
        },
        Status.RESOLVED: {
            Status.CLOSED,
            Status.REOPENED,
        },
        Status.REOPENED: {
            Status.UNDER_REVIEW,
            Status.APPROVED,
            Status.ASSIGNED,
        },
        Status.CLOSED: set(),
        Status.REJECTED: set(),
        Status.CANCELLED: set(),
    }

    complaint_number = models.CharField(max_length=30, unique=True, db_index=True, editable=False)
    tenant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='complaints',
    )
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='complaints')
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name='complaints')
    apartment = models.ForeignKey(Apartment, on_delete=models.CASCADE, related_name='complaints')
    location_within_apartment = models.CharField(
        max_length=120,
        help_text='e.g. Master Bathroom, Kitchen Sink, Living Room AC',
    )
    category = models.ForeignKey(
        ComplaintCategory,
        on_delete=models.PROTECT,
        related_name='complaints',
    )
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField()
    priority = models.CharField(
        max_length=20,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.SUBMITTED,
        db_index=True,
    )
    preferred_visit_date = models.DateField(null=True, blank=True)
    preferred_visit_start_time = models.TimeField(null=True, blank=True)
    preferred_visit_end_time = models.TimeField(null=True, blank=True)
    access_availability = models.CharField(
        max_length=30,
        choices=AccessAvailability.choices,
        default=AccessAvailability.TENANT_PRESENT,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_complaints',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    additional_info_request = models.TextField(blank=True)
    tenant_additional_info = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    auto_close_at = models.DateTimeField(null=True, blank=True)
    reopen_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'priority']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['property', 'status']),
        ]

    def __str__(self):
        return f'{self.complaint_number} - {self.category.name}'

    @builtins.property
    def preferred_visit_window(self):
        if self.preferred_visit_start_time and self.preferred_visit_end_time:
            return (
                f"{self.preferred_visit_start_time.strftime('%I:%M %p')} - "
                f"{self.preferred_visit_end_time.strftime('%I:%M %p')}"
            )
        return ''

    def save(self, *args, **kwargs):
        if not self.complaint_number:
            self.complaint_number = self._generate_complaint_number()
        if not self.title:
            self.title = f'{self.category.name} - {self.location_within_apartment}'[:200]
        super().save(*args, **kwargs)

    @classmethod
    def _generate_complaint_number(cls):
        year = timezone.now().year
        prefix = f'CMP-{year}-'
        last = (
            cls.objects.filter(complaint_number__startswith=prefix)
            .order_by('-complaint_number')
            .values_list('complaint_number', flat=True)
            .first()
        )
        seq = 1
        if last:
            try:
                seq = int(last.split('-')[-1]) + 1
            except (ValueError, IndexError):
                seq = cls.objects.filter(complaint_number__startswith=prefix).count() + 1
        return f'{prefix}{seq:05d}'

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    @builtins.property
    def active_work_order(self):
        return self.work_orders.exclude(status='REASSIGNED').order_by('-created_at').first()

    @builtins.property
    def is_open(self):
        return self.status not in (
            self.Status.CLOSED,
            self.Status.REJECTED,
            self.Status.CANCELLED,
        )


class ComplaintAttachment(UUIDModel):
    """Images or documents attached to a complaint."""

    class AttachmentType(models.TextChoices):
        INITIAL = 'INITIAL', 'Initial Submission'
        ADDITIONAL_INFO = 'ADDITIONAL_INFO', 'Additional Information'

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
    )
    file = models.FileField(upload_to='complaints/%Y/%m/')
    file_name = models.CharField(max_length=255, blank=True)
    file_size = models.PositiveIntegerField(default=0)
    attachment_type = models.CharField(
        max_length=20,
        choices=AttachmentType.choices,
        default=AttachmentType.INITIAL,
    )
    caption = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['created_at']

    def save(self, *args, **kwargs):
        if self.file and not self.file_name:
            self.file_name = os.path.basename(self.file.name)
        if self.file and not self.file_size:
            try:
                self.file_size = self.file.size
            except Exception:
                self.file_size = 0
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.complaint.complaint_number} - {self.file_name}'


class ComplaintStatusHistory(UUIDModel):
    """Immutable log of every complaint status change."""

    complaint = models.ForeignKey(
        Complaint,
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
        verbose_name_plural = 'Complaint Status Histories'
        ordering = ['created_at']

    def __str__(self):
        return f'{self.complaint.complaint_number}: {self.from_status} -> {self.to_status}'


class Approval(UUIDModel):
    """Supervisor review/approval record for complaints and completed work."""

    class Decision(models.TextChoices):
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        INFO_REQUESTED = 'INFO_REQUESTED', 'Additional Info Requested'
        WORK_VERIFIED = 'WORK_VERIFIED', 'Work Verified'
        WORK_RETURNED = 'WORK_RETURNED', 'Work Returned for Repair'

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='approvals',
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='approvals_given',
    )
    decision = models.CharField(max_length=20, choices=Decision.choices)
    priority_assigned = models.CharField(max_length=20, blank=True)
    remarks = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.complaint.complaint_number} - {self.decision}'


class Feedback(UUIDModel):
    """Tenant rating and feedback upon resolution."""

    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name='feedback',
    )
    tenant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='submitted_feedback',
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='received_feedback',
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    timeliness_rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        default=5,
    )
    quality_rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        default=5,
    )
    comments = models.TextField(blank=True)
    would_recommend = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.complaint.complaint_number} - {self.rating}/5'
