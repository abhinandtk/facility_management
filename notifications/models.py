from django.conf import settings
from django.db import models
from complaints.models import Complaint
from core.models import UUIDModel
from workorders.models import WorkOrder


class Notification(UUIDModel):
    """In-app notification for Tenants, Supervisors, and Technicians."""

    class NotificationType(models.TextChoices):
        COMPLAINT_SUBMITTED = 'COMPLAINT_SUBMITTED', 'Complaint Submitted'
        COMPLAINT_REVIEWED = 'COMPLAINT_REVIEWED', 'Complaint Reviewed'
        WORK_ORDER_ASSIGNED = 'WORK_ORDER_ASSIGNED', 'Work Order Assigned'
        ASSIGNMENT_RESPONSE = 'ASSIGNMENT_RESPONSE', 'Assignment Response'
        TECHNICIAN_ARRIVED = 'TECHNICIAN_ARRIVED', 'Technician Arrived'
        WORK_STARTED = 'WORK_STARTED', 'Work Started'
        WORK_COMPLETED = 'WORK_COMPLETED', 'Work Completed'
        WORK_VERIFIED = 'WORK_VERIFIED', 'Work Verified'
        WORK_RETURNED = 'WORK_RETURNED', 'Work Returned'
        COMPLAINT_RESOLVED = 'COMPLAINT_RESOLVED', 'Complaint Resolved'
        COMPLAINT_CLOSED = 'COMPLAINT_CLOSED', 'Complaint Closed'
        COMPLAINT_REOPENED = 'COMPLAINT_REOPENED', 'Complaint Reopened'
        SLA_WARNING = 'SLA_WARNING', 'SLA Warning'
        SLA_BREACHED = 'SLA_BREACHED', 'SLA Breached'
        SYSTEM = 'SYSTEM', 'System'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=30,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM,
        db_index=True,
    )
    related_complaint = models.ForeignKey(
        Complaint,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    related_work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    action_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', 'created_at']),
        ]

    def __str__(self):
        return f'{self.recipient}: {self.title}'
