from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from complaints.models import Approval, Complaint
from complaints.services import ComplaintService
from core.services import AuditService
from notifications.models import Notification
from notifications.services import NotificationService
from sla.services import SLAService
from workorders.models import (
    MaterialUsage,
    WorkLog,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderStatusHistory,
)


class WorkOrderService:
    @staticmethod
    @transaction.atomic
    def assign_technician(
        complaint: Complaint,
        technician,
        supervisor,
        scheduled_date=None,
        scheduled_time_slot='',
        estimated_duration_minutes=60,
        notes='',
        request=None,
    ) -> WorkOrder:
        # Block assignment if technician has reached max concurrent jobs
        existing_wo = complaint.active_work_order
        is_same_open_tech = (
            existing_wo
            and existing_wo.status not in (
                WorkOrder.Status.VERIFIED,
                WorkOrder.Status.CLOSED,
                WorkOrder.Status.REASSIGNED,
            )
            and existing_wo.assigned_technician_id == technician.id
        )
        tp = getattr(technician, 'technician_profile', None)
        if tp and not is_same_open_tech and tp.is_overloaded:
            raise ValidationError(
                f'{technician} has reached their maximum concurrent job limit '
                f'({tp.active_jobs_count}/{tp.max_concurrent_jobs}). '
                'Please increase their max concurrent jobs limit or assign another technician.'
            )

        # Mark any previous active work orders as REASSIGNED if reassigning
        if existing_wo and existing_wo.status not in (
            WorkOrder.Status.VERIFIED,
            WorkOrder.Status.CLOSED,
            WorkOrder.Status.REASSIGNED,
        ):
            existing_wo.assignments.filter(is_active=True).update(
                is_active=False, status=WorkOrderAssignment.ResponseStatus.REASSIGNED
            )
            WorkOrderService.transition_status(
                existing_wo, WorkOrder.Status.REASSIGNED, supervisor, f'Reassigned to {technician}.', request
            )

        wo = WorkOrder.objects.create(
            complaint=complaint,
            created_by=supervisor,
            assigned_technician=technician,
            status=WorkOrder.Status.ASSIGNED,
            scheduled_date=scheduled_date,
            scheduled_time_slot=scheduled_time_slot,
            estimated_duration_minutes=estimated_duration_minutes,
        )

        WorkOrderAssignment.objects.create(
            work_order=wo,
            technician=technician,
            assigned_by=supervisor,
            status=WorkOrderAssignment.ResponseStatus.PENDING,
            is_active=True,
        )

        WorkOrderStatusHistory.objects.create(
            work_order=wo,
            from_status='',
            to_status=WorkOrder.Status.ASSIGNED,
            changed_by=supervisor,
            remarks=notes or f'Assigned to {technician}.',
        )

        if complaint.status in (Complaint.Status.APPROVED, Complaint.Status.REOPENED, Complaint.Status.UNDER_REVIEW):
            if complaint.status == Complaint.Status.UNDER_REVIEW:
                ComplaintService.transition_status(complaint, Complaint.Status.APPROVED, supervisor, 'Auto-approved on assignment.', request)
            ComplaintService.transition_status(
                complaint, Complaint.Status.ASSIGNED, supervisor, f'Assigned to {technician} ({wo.work_order_number}).', request
            )

        SLAService.mark_assigned(complaint)

        NotificationService.notify(
            recipient=technician,
            title=f'New Work Order: {wo.work_order_number}',
            message=f'Assigned {complaint.category.name} at {complaint.apartment}. Scheduled: {scheduled_date or "TBD"} {scheduled_time_slot}.',
            notification_type=Notification.NotificationType.WORK_ORDER_ASSIGNED,
            complaint=complaint,
            work_order=wo,
            action_url=f'/technician/work-orders/{wo.id}/',
        )
        NotificationService.notify(
            recipient=complaint.tenant,
            title=f'Technician Assigned: {complaint.complaint_number}',
            message=f'{technician} has been assigned to your complaint. Visit: {scheduled_date or "TBD"} {scheduled_time_slot}.',
            notification_type=Notification.NotificationType.WORK_ORDER_ASSIGNED,
            complaint=complaint,
            work_order=wo,
            action_url=f'/tenant/complaints/{complaint.id}/',
        )

        AuditService.log(
            user=supervisor,
            action='WORK_ORDER_ASSIGNED',
            entity_type='WorkOrder',
            entity_id=wo.id,
            description=f'Assigned {wo.work_order_number} to {technician}',
            request=request,
        )
        return wo

    @staticmethod
    @transaction.atomic
    def transition_status(work_order: WorkOrder, new_status: str, user, remarks: str = '', request=None):
        if work_order.status == new_status:
            return work_order
        if not work_order.can_transition_to(new_status):
            raise ValidationError(
                f'Invalid work order status transition from {work_order.status} to {new_status}.'
            )
        old_status = work_order.status
        work_order.status = new_status
        work_order.save()

        WorkOrderStatusHistory.objects.create(
            work_order=work_order,
            from_status=old_status,
            to_status=new_status,
            changed_by=user,
            remarks=remarks,
        )
        AuditService.log(
            user=user,
            action='WORK_ORDER_STATUS_CHANGED',
            entity_type='WorkOrder',
            entity_id=work_order.id,
            description=f'{work_order.work_order_number}: {old_status} -> {new_status}',
            request=request,
        )
        return work_order

    @staticmethod
    @transaction.atomic
    def respond_to_assignment(work_order: WorkOrder, technician, accept: bool, decline_reason: str = '', request=None):
        assignment = work_order.assignments.filter(technician=technician, is_active=True).first()
        if not assignment:
            raise ValidationError('No active assignment found for this technician.')

        assignment.responded_at = timezone.now()
        if accept:
            assignment.status = WorkOrderAssignment.ResponseStatus.ACCEPTED
            assignment.save(update_fields=['status', 'responded_at'])
            target_status = WorkOrder.Status.SCHEDULED if work_order.scheduled_date else WorkOrder.Status.ACCEPTED
            WorkOrderService.transition_status(work_order, target_status, technician, 'Assignment accepted by technician.', request)
            NotificationService.notify_supervisors_of_property(
                work_order.complaint.property,
                title=f'Assignment Accepted: {work_order.work_order_number}',
                message=f'{technician} accepted {work_order.work_order_number}.',
                notification_type=Notification.NotificationType.ASSIGNMENT_RESPONSE,
                complaint=work_order.complaint,
                work_order=work_order,
                action_url=f'/supervisor/work-orders/{work_order.id}/',
            )
        else:
            if not decline_reason:
                raise ValidationError('A reason is required when declining an assignment.')
            assignment.status = WorkOrderAssignment.ResponseStatus.DECLINED
            assignment.decline_reason = decline_reason
            assignment.is_active = False
            assignment.save(update_fields=['status', 'decline_reason', 'responded_at', 'is_active'])
            WorkOrderService.transition_status(
                work_order, WorkOrder.Status.REASSIGNED, technician, f'Declined: {decline_reason}', request
            )
            if work_order.complaint.can_transition_to(Complaint.Status.APPROVED):
                ComplaintService.transition_status(
                    work_order.complaint, Complaint.Status.APPROVED, technician, f'Technician declined: {decline_reason}', request
                )
            NotificationService.notify_supervisors_of_property(
                work_order.complaint.property,
                title=f'Assignment Declined: {work_order.work_order_number}',
                message=f'{technician} declined {work_order.work_order_number}: {decline_reason}',
                notification_type=Notification.NotificationType.ASSIGNMENT_RESPONSE,
                complaint=work_order.complaint,
                work_order=work_order,
                action_url=f'/supervisor/complaints/{work_order.complaint.id}/assign/',
            )
        return work_order

    @staticmethod
    @transaction.atomic
    def record_arrival(work_order: WorkOrder, technician, request=None):
        work_order.arrived_at = timezone.now()
        work_order.save(update_fields=['arrived_at'])
        WorkOrderService.transition_status(
            work_order, WorkOrder.Status.ARRIVED, technician, 'Technician arrived at property.', request
        )
        SLAService.mark_arrived(work_order.complaint)

        NotificationService.notify_supervisors_of_property(
            work_order.complaint.property,
            title=f'Technician Arrived: {work_order.work_order_number}',
            message=f'{technician} checked in at {work_order.complaint.apartment}.',
            notification_type=Notification.NotificationType.TECHNICIAN_ARRIVED,
            complaint=work_order.complaint,
            work_order=work_order,
            action_url=f'/supervisor/work-orders/{work_order.id}/',
        )
        NotificationService.notify(
            recipient=work_order.complaint.tenant,
            title=f'Technician Arrived: {work_order.complaint.complaint_number}',
            message=f'{technician} has arrived at your property for maintenance.',
            notification_type=Notification.NotificationType.TECHNICIAN_ARRIVED,
            complaint=work_order.complaint,
            work_order=work_order,
            action_url=f'/tenant/complaints/{work_order.complaint.id}/',
        )
        return work_order

    @staticmethod
    @transaction.atomic
    def start_work(work_order: WorkOrder, technician, diagnosis: str = '', request=None):
        if not work_order.started_at:
            work_order.started_at = timezone.now()
        if diagnosis:
            work_order.diagnosis = diagnosis
        work_order.save(update_fields=['started_at', 'diagnosis'])

        WorkOrderService.transition_status(
            work_order, WorkOrder.Status.IN_PROGRESS, technician, 'Maintenance work started.', request
        )
        if work_order.complaint.can_transition_to(Complaint.Status.IN_PROGRESS):
            ComplaintService.transition_status(
                work_order.complaint, Complaint.Status.IN_PROGRESS, technician, 'Technician started work.', request
            )

        if hasattr(technician, 'technician_profile'):
            technician.technician_profile.availability_status = 'BUSY'
            technician.technician_profile.save(update_fields=['availability_status'])

        if diagnosis:
            WorkLog.objects.create(
                work_order=work_order,
                technician=technician,
                log_type=WorkLog.LogType.DIAGNOSIS,
                note=diagnosis,
            )
        return work_order

    @staticmethod
    @transaction.atomic
    def submit_completion(
        work_order: WorkOrder,
        technician,
        work_performed: str,
        repair_description: str,
        labor_minutes: int,
        completion_notes: str = '',
        after_photos=None,
        request=None,
    ):
        work_order.work_performed = work_performed
        work_order.repair_description = repair_description
        work_order.labor_minutes = labor_minutes
        work_order.completion_notes = completion_notes
        work_order.completed_at = timezone.now()
        work_order.save()

        if after_photos:
            for photo in after_photos:
                WorkLog.objects.create(
                    work_order=work_order,
                    technician=technician,
                    log_type=WorkLog.LogType.PHOTO,
                    photo=photo,
                    photo_stage=WorkLog.PhotoStage.AFTER,
                    note='After-repair photo',
                )

        WorkOrderService.transition_status(
            work_order, WorkOrder.Status.COMPLETED, technician, 'Work completed and submitted for verification.', request
        )
        if work_order.complaint.can_transition_to(Complaint.Status.PENDING_VERIFICATION):
            ComplaintService.transition_status(
                work_order.complaint,
                Complaint.Status.PENDING_VERIFICATION,
                technician,
                f'Work order {work_order.work_order_number} pending supervisor verification.',
                request,
            )

        if hasattr(technician, 'technician_profile'):
            technician.technician_profile.availability_status = 'AVAILABLE'
            technician.technician_profile.save(update_fields=['availability_status'])

        NotificationService.notify_supervisors_of_property(
            work_order.complaint.property,
            title=f'Work Completed: {work_order.work_order_number}',
            message=f'{technician} submitted completion report for {work_order.complaint.complaint_number}. Ready for verification.',
            notification_type=Notification.NotificationType.WORK_COMPLETED,
            complaint=work_order.complaint,
            work_order=work_order,
            action_url=f'/supervisor/work-orders/{work_order.id}/',
        )
        return work_order

    @staticmethod
    @transaction.atomic
    def verify_work(work_order: WorkOrder, supervisor, approved: bool, notes: str = '', request=None):
        if work_order.status != WorkOrder.Status.COMPLETED:
            raise ValidationError('Only completed work orders can be verified.')

        if approved:
            work_order.verified_at = timezone.now()
            work_order.verified_by = supervisor
            work_order.verification_notes = notes
            work_order.save(update_fields=['verified_at', 'verified_by', 'verification_notes'])

            WorkOrderService.transition_status(
                work_order, WorkOrder.Status.VERIFIED, supervisor, notes or 'Work verified by supervisor.', request
            )

            tech = work_order.assigned_technician
            if tech and hasattr(tech, 'technician_profile'):
                tech.technician_profile.total_completed += 1
                tech.technician_profile.save(update_fields=['total_completed'])

            Approval.objects.create(
                complaint=work_order.complaint,
                approved_by=supervisor,
                decision=Approval.Decision.WORK_VERIFIED,
                remarks=notes,
            )

            ComplaintService.mark_resolved(work_order.complaint, supervisor, request)

            if tech:
                NotificationService.notify(
                    recipient=tech,
                    title=f'Work Verified: {work_order.work_order_number}',
                    message=f'Your work on {work_order.work_order_number} was verified and approved.',
                    notification_type=Notification.NotificationType.WORK_VERIFIED,
                    complaint=work_order.complaint,
                    work_order=work_order,
                    action_url=f'/technician/work-orders/{work_order.id}/',
                )
        else:
            if not notes:
                raise ValidationError('Please provide a reason for returning the work.')
            work_order.return_reason = notes
            work_order.save(update_fields=['return_reason'])

            WorkOrderService.transition_status(
                work_order, WorkOrder.Status.IN_PROGRESS, supervisor, f'Returned for repair: {notes}', request
            )
            if work_order.complaint.can_transition_to(Complaint.Status.IN_PROGRESS):
                ComplaintService.transition_status(
                    work_order.complaint, Complaint.Status.IN_PROGRESS, supervisor, f'Work returned: {notes}', request
                )

            Approval.objects.create(
                complaint=work_order.complaint,
                approved_by=supervisor,
                decision=Approval.Decision.WORK_RETURNED,
                remarks=notes,
            )

            if work_order.assigned_technician:
                NotificationService.notify(
                    recipient=work_order.assigned_technician,
                    title=f'Work Returned: {work_order.work_order_number}',
                    message=f'Returned by supervisor: {notes}',
                    notification_type=Notification.NotificationType.WORK_RETURNED,
                    complaint=work_order.complaint,
                    work_order=work_order,
                    action_url=f'/technician/work-orders/{work_order.id}/',
                )
        return work_order
