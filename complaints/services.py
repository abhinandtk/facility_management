from datetime import datetime, timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from complaints.models import (
    Approval,
    Complaint,
    ComplaintAttachment,
    ComplaintStatusHistory,
    Feedback,
)
from core.models import SystemSetting
from core.services import AuditService
from notifications.models import Notification
from notifications.services import NotificationService
from sla.services import SLAService


def parse_visit_time_slot(slot: str):
    """Parse 'HH:MM AM - HH:MM PM' slot string into (start_time, end_time)."""
    if not slot or '-' not in slot:
        return None, None
    parts = [p.strip() for p in slot.split('-', 1)]
    if len(parts) != 2:
        return None, None
    try:
        start_t = datetime.strptime(parts[0], '%I:%M %p').time()
        end_t = datetime.strptime(parts[1], '%I:%M %p').time()
        return start_t, end_t
    except ValueError:
        return None, None


class ComplaintService:
    @staticmethod
    @transaction.atomic
    def create_complaint(
        tenant,
        apartment,
        category,
        location_within_apartment,
        description,
        preferred_visit_date=None,
        preferred_visit_start_time=None,
        preferred_visit_end_time=None,
        access_availability=Complaint.AccessAvailability.TENANT_PRESENT,
        attachments=None,
        request=None,
    ) -> Complaint:
        complaint = Complaint.objects.create(
            tenant=tenant,
            property=apartment.building.property,
            building=apartment.building,
            apartment=apartment,
            location_within_apartment=location_within_apartment,
            category=category,
            description=description,
            priority=category.default_priority or Complaint.Priority.MEDIUM,
            status=Complaint.Status.SUBMITTED,
            preferred_visit_date=preferred_visit_date,
            preferred_visit_start_time=preferred_visit_start_time,
            preferred_visit_end_time=preferred_visit_end_time,
            access_availability=access_availability,
        )

        ComplaintStatusHistory.objects.create(
            complaint=complaint,
            from_status='',
            to_status=Complaint.Status.SUBMITTED,
            changed_by=tenant,
            remarks='Complaint submitted by tenant.',
        )

        if attachments:
            for f in attachments:
                ComplaintAttachment.objects.create(
                    complaint=complaint,
                    uploaded_by=tenant,
                    file=f,
                    attachment_type=ComplaintAttachment.AttachmentType.INITIAL,
                )

        SLAService.initialize_tracking(complaint)

        NotificationService.notify_supervisors_of_property(
            complaint.property,
            title=f'New Complaint: {complaint.complaint_number}',
            message=f'{tenant} reported {category.name} in {apartment}.',
            notification_type=Notification.NotificationType.COMPLAINT_SUBMITTED,
            complaint=complaint,
            action_url=f'/supervisor/complaints/{complaint.id}/',
        )

        AuditService.log(
            user=tenant,
            action='COMPLAINT_CREATED',
            entity_type='Complaint',
            entity_id=complaint.id,
            description=f'Created complaint {complaint.complaint_number}',
            request=request,
        )
        return complaint

    @staticmethod
    @transaction.atomic
    def transition_status(complaint: Complaint, new_status: str, user, remarks: str = '', request=None):
        if complaint.status == new_status:
            return complaint
        if not complaint.can_transition_to(new_status):
            raise ValidationError(
                f'Invalid complaint status transition from {complaint.status} to {new_status}.'
            )
        old_status = complaint.status
        complaint.status = new_status
        complaint.save()

        ComplaintStatusHistory.objects.create(
            complaint=complaint,
            from_status=old_status,
            to_status=new_status,
            changed_by=user,
            remarks=remarks,
        )
        AuditService.log(
            user=user,
            action='COMPLAINT_STATUS_CHANGED',
            entity_type='Complaint',
            entity_id=complaint.id,
            description=f'{complaint.complaint_number}: {old_status} -> {new_status}',
            request=request,
            metadata={'from': old_status, 'to': new_status, 'remarks': remarks},
        )
        return complaint

    @staticmethod
    @transaction.atomic
    def review_complaint(complaint: Complaint, supervisor, decision: str, priority: str = None, remarks: str = '', request=None):
        SLAService.mark_responded(complaint)

        if priority and priority in Complaint.Priority.values and priority != complaint.priority:
            complaint.priority = priority
            complaint.save(update_fields=['priority'])
            if hasattr(complaint, 'sla_tracking'):
                config = SLAService.get_config_for_priority(priority)
                SLAService.recalculate_deadlines(complaint.sla_tracking, config)

        complaint.reviewed_by = supervisor
        complaint.reviewed_at = timezone.now()

        if decision == Approval.Decision.APPROVED:
            if complaint.status == Complaint.Status.SUBMITTED:
                ComplaintService.transition_status(
                    complaint, Complaint.Status.UNDER_REVIEW, supervisor, 'Opened for supervisor review.', request
                )
            ComplaintService.transition_status(
                complaint, Complaint.Status.APPROVED, supervisor, remarks or 'Complaint approved.', request
            )
            if hasattr(complaint, 'sla_tracking') and complaint.sla_tracking.is_paused:
                SLAService.resume_sla(complaint)
            NotificationService.notify(
                recipient=complaint.tenant,
                title=f'Complaint Approved: {complaint.complaint_number}',
                message=f'Your complaint has been approved with {complaint.get_priority_display()} priority.',
                notification_type=Notification.NotificationType.COMPLAINT_REVIEWED,
                complaint=complaint,
                action_url=f'/tenant/complaints/{complaint.id}/',
            )
        elif decision == Approval.Decision.REJECTED:
            complaint.rejection_reason = remarks
            complaint.save(update_fields=['rejection_reason'])
            ComplaintService.transition_status(
                complaint, Complaint.Status.REJECTED, supervisor, remarks or 'Complaint rejected.', request
            )
            NotificationService.notify(
                recipient=complaint.tenant,
                title=f'Complaint Rejected: {complaint.complaint_number}',
                message=f'Reason: {remarks}',
                notification_type=Notification.NotificationType.COMPLAINT_REVIEWED,
                complaint=complaint,
                action_url=f'/tenant/complaints/{complaint.id}/',
            )
        elif decision == Approval.Decision.INFO_REQUESTED:
            complaint.additional_info_request = remarks
            complaint.save(update_fields=['additional_info_request'])
            ComplaintService.transition_status(
                complaint, Complaint.Status.AWAITING_INFORMATION, supervisor, remarks or 'Additional information requested.', request
            )
            SLAService.pause_sla(complaint, supervisor, 'Awaiting additional information from tenant')
            NotificationService.notify(
                recipient=complaint.tenant,
                title=f'Information Requested: {complaint.complaint_number}',
                message=remarks or 'Supervisor requested additional details for your complaint.',
                notification_type=Notification.NotificationType.COMPLAINT_REVIEWED,
                complaint=complaint,
                action_url=f'/tenant/complaints/{complaint.id}/',
            )
        else:
            raise ValidationError('Unsupported review decision.')

        Approval.objects.create(
            complaint=complaint,
            approved_by=supervisor,
            decision=decision,
            priority_assigned=complaint.priority,
            remarks=remarks,
        )
        return complaint

    @staticmethod
    @transaction.atomic
    def submit_additional_info(complaint: Complaint, tenant, info_text: str, attachments=None, request=None):
        complaint.tenant_additional_info = (
            f'{complaint.tenant_additional_info}\n\n[{timezone.now():%Y-%m-%d %H:%M}] {info_text}'.strip()
            if complaint.tenant_additional_info
            else info_text
        )
        complaint.save(update_fields=['tenant_additional_info'])

        if attachments:
            for f in attachments:
                ComplaintAttachment.objects.create(
                    complaint=complaint,
                    uploaded_by=tenant,
                    file=f,
                    attachment_type=ComplaintAttachment.AttachmentType.ADDITIONAL_INFO,
                )

        if complaint.status == Complaint.Status.AWAITING_INFORMATION:
            ComplaintService.transition_status(
                complaint, Complaint.Status.UNDER_REVIEW, tenant, 'Tenant provided additional information.', request
            )
            SLAService.resume_sla(complaint)

        NotificationService.notify_supervisors_of_property(
            complaint.property,
            title=f'Additional Info Added: {complaint.complaint_number}',
            message=f'{tenant} added details to {complaint.complaint_number}.',
            notification_type=Notification.NotificationType.COMPLAINT_REVIEWED,
            complaint=complaint,
            action_url=f'/supervisor/complaints/{complaint.id}/',
        )
        return complaint

    @staticmethod
    @transaction.atomic
    def mark_resolved(complaint: Complaint, supervisor, request=None):
        auto_days = SystemSetting.get_int('AUTO_CLOSE_DAYS', getattr(settings, 'AUTO_CLOSE_DAYS', 7))
        now = timezone.now()
        complaint.resolved_at = now
        complaint.auto_close_at = now + timedelta(days=auto_days)
        complaint.save(update_fields=['resolved_at', 'auto_close_at'])

        ComplaintService.transition_status(
            complaint, Complaint.Status.RESOLVED, supervisor, 'Work verified and complaint resolved.', request
        )
        SLAService.mark_resolved(complaint)

        NotificationService.notify(
            recipient=complaint.tenant,
            title=f'Complaint Resolved: {complaint.complaint_number}',
            message='Maintenance work has been verified. Please confirm resolution and share your feedback.',
            notification_type=Notification.NotificationType.COMPLAINT_RESOLVED,
            complaint=complaint,
            action_url=f'/tenant/complaints/{complaint.id}/',
        )
        return complaint

    @staticmethod
    @transaction.atomic
    def confirm_and_close(
        complaint: Complaint,
        tenant,
        rating: int,
        timeliness_rating: int = 5,
        quality_rating: int = 5,
        comments: str = '',
        would_recommend: bool = True,
        request=None,
    ):
        if complaint.status != Complaint.Status.RESOLVED:
            raise ValidationError('Only resolved complaints can be confirmed and closed.')

        active_wo = complaint.active_work_order
        tech = active_wo.assigned_technician if active_wo else None

        Feedback.objects.update_or_create(
            complaint=complaint,
            defaults={
                'tenant': tenant,
                'technician': tech,
                'rating': rating,
                'timeliness_rating': timeliness_rating,
                'quality_rating': quality_rating,
                'comments': comments,
                'would_recommend': would_recommend,
            },
        )

        # Update technician average rating
        if tech and hasattr(tech, 'technician_profile'):
            from django.db.models import Avg
            avg = Feedback.objects.filter(technician=tech).aggregate(avg=Avg('rating'))['avg']
            if avg is not None:
                tech.technician_profile.rating_avg = round(avg, 2)
                tech.technician_profile.save(update_fields=['rating_avg'])

        complaint.closed_at = timezone.now()
        complaint.save(update_fields=['closed_at'])

        if active_wo and active_wo.status == 'VERIFIED':
            from workorders.services import WorkOrderService
            WorkOrderService.transition_status(active_wo, 'CLOSED', tenant, 'Tenant confirmed resolution.', request)

        ComplaintService.transition_status(
            complaint, Complaint.Status.CLOSED, tenant, f'Confirmed and closed by tenant (Rating: {rating}/5).', request
        )

        NotificationService.notify_supervisors_of_property(
            complaint.property,
            title=f'Complaint Closed: {complaint.complaint_number}',
            message=f'Tenant confirmed resolution with {rating}/5 rating.',
            notification_type=Notification.NotificationType.COMPLAINT_CLOSED,
            complaint=complaint,
            action_url=f'/supervisor/complaints/{complaint.id}/',
        )
        return complaint

    @staticmethod
    @transaction.atomic
    def reopen_complaint(complaint: Complaint, tenant, reason: str, request=None):
        if complaint.status != Complaint.Status.RESOLVED:
            raise ValidationError('Only resolved complaints can be reopened.')
        complaint.reopen_count += 1
        complaint.resolved_at = None
        complaint.auto_close_at = None
        complaint.save(update_fields=['reopen_count', 'resolved_at', 'auto_close_at'])

        ComplaintService.transition_status(
            complaint, Complaint.Status.REOPENED, tenant, f'Reopened by tenant: {reason}', request
        )

        NotificationService.notify_supervisors_of_property(
            complaint.property,
            title=f'Complaint Reopened: {complaint.complaint_number}',
            message=f'Tenant reopened {complaint.complaint_number}: {reason}',
            notification_type=Notification.NotificationType.COMPLAINT_REOPENED,
            complaint=complaint,
            action_url=f'/supervisor/complaints/{complaint.id}/',
        )
        return complaint

    @staticmethod
    def auto_close_expired_complaints():
        """Close resolved complaints where tenant did not respond within AUTO_CLOSE_DAYS."""
        now = timezone.now()
        expired = Complaint.objects.filter(
            status=Complaint.Status.RESOLVED,
            auto_close_at__isnull=False,
            auto_close_at__lte=now,
        )
        count = 0
        for c in expired:
            c.closed_at = now
            c.save(update_fields=['closed_at'])
            ComplaintService.transition_status(
                c, Complaint.Status.CLOSED, None, 'Automatically closed after configured confirmation window.'
            )
            count += 1
        return count
