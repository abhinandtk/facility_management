from datetime import timedelta
from django.utils import timezone
from notifications.models import Notification
from notifications.services import NotificationService
from sla.models import SLAConfiguration, SLAPauseLog, SLATracking


DEFAULT_SLA_RULES = {
    'EMERGENCY': {'ack': 5, 'resp': 5, 'assign': 15, 'arrival': 30, 'resolution': 240},
    'HIGH': {'ack': 15, 'resp': 30, 'assign': 60, 'arrival': 120, 'resolution': 480},
    'MEDIUM': {'ack': 30, 'resp': 120, 'assign': 240, 'arrival': 480, 'resolution': 1440},
    'LOW': {'ack': 60, 'resp': 480, 'assign': 720, 'arrival': 1440, 'resolution': 4320},
}


class SLAService:
    @staticmethod
    def ensure_default_configs():
        for priority, vals in DEFAULT_SLA_RULES.items():
            SLAConfiguration.objects.get_or_create(
                priority=priority,
                defaults={
                    'acknowledgement_minutes': vals['ack'],
                    'response_minutes': vals['resp'],
                    'assignment_minutes': vals['assign'],
                    'arrival_minutes': vals['arrival'],
                    'resolution_minutes': vals['resolution'],
                    'warning_threshold_percent': 75,
                },
            )

    @staticmethod
    def get_config_for_priority(priority: str) -> SLAConfiguration:
        config = SLAConfiguration.objects.filter(priority=priority, is_active=True).first()
        if not config:
            SLAService.ensure_default_configs()
            config = SLAConfiguration.objects.get(priority=priority)
        return config

    @staticmethod
    def initialize_tracking(complaint) -> SLATracking:
        config = SLAService.get_config_for_priority(complaint.priority)
        base_time = complaint.created_at or timezone.now()
        tracking, created = SLATracking.objects.get_or_create(
            complaint=complaint,
            defaults={
                'sla_config': config,
                'response_due_at': base_time + timedelta(minutes=config.response_minutes),
                'assignment_due_at': base_time + timedelta(minutes=config.assignment_minutes),
                'arrival_due_at': base_time + timedelta(minutes=config.arrival_minutes),
                'resolution_due_at': base_time + timedelta(minutes=config.resolution_minutes),
            },
        )
        if not created:
            SLAService.recalculate_deadlines(tracking, config)
        return tracking

    @staticmethod
    def recalculate_deadlines(tracking: SLATracking, new_config: SLAConfiguration = None):
        config = new_config or tracking.sla_config
        tracking.sla_config = config
        base_time = tracking.complaint.created_at or timezone.now()
        pause_offset = timedelta(minutes=tracking.total_paused_minutes)
        tracking.response_due_at = base_time + timedelta(minutes=config.response_minutes) + pause_offset
        tracking.assignment_due_at = base_time + timedelta(minutes=config.assignment_minutes) + pause_offset
        tracking.arrival_due_at = base_time + timedelta(minutes=config.arrival_minutes) + pause_offset
        tracking.resolution_due_at = base_time + timedelta(minutes=config.resolution_minutes) + pause_offset
        tracking.save()

    @staticmethod
    def mark_responded(complaint):
        tracking = getattr(complaint, 'sla_tracking', None)
        if not tracking:
            tracking = SLAService.initialize_tracking(complaint)
        now = timezone.now()
        if not tracking.acknowledged_at:
            tracking.acknowledged_at = now
        if not tracking.responded_at:
            tracking.responded_at = now
            if tracking.response_due_at and now > tracking.response_due_at:
                tracking.response_breached = True
                tracking.is_breached = True
                tracking.breached_at = tracking.breached_at or now
            tracking.save()

    @staticmethod
    def mark_assigned(complaint):
        tracking = getattr(complaint, 'sla_tracking', None)
        if not tracking:
            tracking = SLAService.initialize_tracking(complaint)
        if not tracking.assigned_at:
            tracking.assigned_at = timezone.now()
            tracking.save()

    @staticmethod
    def mark_arrived(complaint):
        tracking = getattr(complaint, 'sla_tracking', None)
        if not tracking:
            tracking = SLAService.initialize_tracking(complaint)
        now = timezone.now()
        if not tracking.arrived_at:
            tracking.arrived_at = now
            if tracking.arrival_due_at and now > tracking.arrival_due_at:
                tracking.arrival_breached = True
                tracking.is_breached = True
                tracking.breached_at = tracking.breached_at or now
            tracking.save()

    @staticmethod
    def mark_resolved(complaint):
        tracking = getattr(complaint, 'sla_tracking', None)
        if not tracking:
            tracking = SLAService.initialize_tracking(complaint)
        now = timezone.now()
        tracking.resolved_at = now
        if tracking.resolution_due_at and now > tracking.resolution_due_at:
            tracking.resolution_breached = True
            tracking.is_breached = True
            tracking.breached_at = tracking.breached_at or now
        tracking.save()

    @staticmethod
    def pause_sla(complaint, user, reason: str):
        tracking = getattr(complaint, 'sla_tracking', None)
        if not tracking or tracking.is_paused:
            return tracking
        now = timezone.now()
        tracking.is_paused = True
        tracking.paused_at = now
        tracking.save()
        SLAPauseLog.objects.create(
            sla_tracking=tracking,
            paused_by=user,
            reason=reason,
            paused_at=now,
        )
        return tracking

    @staticmethod
    def resume_sla(complaint):
        tracking = getattr(complaint, 'sla_tracking', None)
        if not tracking or not tracking.is_paused:
            return tracking
        now = timezone.now()
        paused_mins = 0
        if tracking.paused_at:
            paused_mins = max(1, int((now - tracking.paused_at).total_seconds() // 60))
        tracking.total_paused_minutes += paused_mins
        tracking.is_paused = False
        tracking.paused_at = None
        # Extend due dates by paused duration
        delta = timedelta(minutes=paused_mins)
        if tracking.response_due_at and not tracking.responded_at:
            tracking.response_due_at += delta
        if tracking.assignment_due_at and not tracking.assigned_at:
            tracking.assignment_due_at += delta
        if tracking.arrival_due_at and not tracking.arrived_at:
            tracking.arrival_due_at += delta
        if tracking.resolution_due_at and not tracking.resolved_at:
            tracking.resolution_due_at += delta
        tracking.save()
        active_log = tracking.pause_logs.filter(resumed_at__isnull=True).first()
        if active_log:
            active_log.resumed_at = now
            active_log.duration_minutes = paused_mins
            active_log.save()
        return tracking

    @staticmethod
    def check_and_escalate_breaches():
        """Scan open SLA trackings for breaches and send escalation notifications."""
        now = timezone.now()
        open_trackings = SLATracking.objects.select_related('complaint', 'complaint__property', 'sla_config').filter(
            resolved_at__isnull=True,
            is_paused=False,
            complaint__status__in=[
                'SUBMITTED', 'UNDER_REVIEW', 'AWAITING_INFORMATION',
                'APPROVED', 'ASSIGNED', 'IN_PROGRESS', 'PENDING_VERIFICATION', 'REOPENED',
            ],
        )
        breached_count = 0
        for t in open_trackings:
            changed = False
            if t.response_due_at and not t.responded_at and now > t.response_due_at and not t.response_breached:
                t.response_breached = True
                changed = True
            if t.arrival_due_at and not t.arrived_at and now > t.arrival_due_at and not t.arrival_breached:
                t.arrival_breached = True
                changed = True
            if t.resolution_due_at and not t.resolved_at and now > t.resolution_due_at and not t.resolution_breached:
                t.resolution_breached = True
                changed = True

            if changed:
                t.is_breached = True
                t.breached_at = t.breached_at or now
                if not t.escalation_sent_at:
                    t.escalation_sent_at = now
                    NotificationService.notify_supervisors_of_property(
                        t.complaint.property,
                        title=f'SLA Breached: {t.complaint.complaint_number}',
                        message=f'Complaint {t.complaint.complaint_number} ({t.complaint.get_priority_display()}) has breached its SLA deadline.',
                        notification_type=Notification.NotificationType.SLA_BREACHED,
                        complaint=t.complaint,
                        action_url=f'/supervisor/complaints/{t.complaint.id}/',
                    )
                t.save()
                breached_count += 1
        return breached_count
