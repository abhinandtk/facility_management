from django.utils import timezone
from notifications.models import Notification


class NotificationService:
    @staticmethod
    def notify(
        recipient,
        title,
        message,
        notification_type=Notification.NotificationType.SYSTEM,
        complaint=None,
        work_order=None,
        action_url='',
    ):
        if not recipient:
            return None
        return Notification.objects.create(
            recipient=recipient,
            title=title,
            message=message,
            notification_type=notification_type,
            related_complaint=complaint,
            related_work_order=work_order,
            action_url=action_url,
        )

    @staticmethod
    def notify_supervisors_of_property(
        prop,
        title,
        message,
        notification_type=Notification.NotificationType.COMPLAINT_SUBMITTED,
        complaint=None,
        work_order=None,
        action_url='',
    ):
        from accounts.models import User

        supervisors = prop.supervisors.filter(is_active=True)
        if not supervisors.exists():
            supervisors = User.objects.filter(role__in=[User.Role.SUPERVISOR, User.Role.ADMIN], is_active=True)
        created = []
        for sup in supervisors:
            created.append(
                NotificationService.notify(
                    recipient=sup,
                    title=title,
                    message=message,
                    notification_type=notification_type,
                    complaint=complaint,
                    work_order=work_order,
                    action_url=action_url,
                )
            )
        return created

    @staticmethod
    def mark_all_read(user):
        return user.notifications.filter(is_read=False).update(
            is_read=True,
            read_at=timezone.now(),
        )
