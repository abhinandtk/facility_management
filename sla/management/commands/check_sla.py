from django.core.management.base import BaseCommand
from complaints.services import ComplaintService
from sla.services import SLAService


class Command(BaseCommand):
    help = 'Check SLA breaches, send escalation notifications, and auto-close expired resolved complaints.'

    def handle(self, *args, **options):
        breached = SLAService.check_and_escalate_breaches()
        closed = ComplaintService.auto_close_expired_complaints()
        self.stdout.write(self.style.SUCCESS(f'SLA check complete: {breached} breached, {closed} auto-closed.'))
