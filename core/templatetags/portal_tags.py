from django import template

register = template.Library()

STATUS_BADGE_MAP = {
    # Complaint statuses
    'SUBMITTED': 'badge-soft-blue',
    'UNDER_REVIEW': 'badge-soft-indigo',
    'AWAITING_INFORMATION': 'badge-soft-amber',
    'APPROVED': 'badge-soft-teal',
    'ASSIGNED': 'badge-soft-cyan',
    'IN_PROGRESS': 'badge-soft-blue',
    'PENDING_VERIFICATION': 'badge-soft-purple',
    'RESOLVED': 'badge-soft-emerald',
    'CLOSED': 'badge-soft-slate',
    'REOPENED': 'badge-soft-orange',
    'REJECTED': 'badge-soft-rose',
    'CANCELLED': 'badge-soft-slate',
    # WorkOrder statuses
    'CREATED': 'badge-soft-slate',
    'ACCEPTED': 'badge-soft-teal',
    'SCHEDULED': 'badge-soft-indigo',
    'EN_ROUTE': 'badge-soft-cyan',
    'ARRIVED': 'badge-soft-purple',
    'ON_HOLD': 'badge-soft-amber',
    'PENDING_PARTS': 'badge-soft-amber',
    'COMPLETED': 'badge-soft-purple',
    'VERIFIED': 'badge-soft-emerald',
    'REASSIGNED': 'badge-soft-slate',
    # Technician availability
    'AVAILABLE': 'badge-soft-emerald',
    'BUSY': 'badge-soft-amber',
    'ON_LEAVE': 'badge-soft-rose',
    'OFF_DUTY': 'badge-soft-slate',
}

PRIORITY_BADGE_MAP = {
    'EMERGENCY': 'badge-priority-emergency',
    'HIGH': 'badge-priority-high',
    'MEDIUM': 'badge-priority-medium',
    'LOW': 'badge-priority-low',
}


@register.filter
def status_badge(value):
    return STATUS_BADGE_MAP.get(value, 'badge-soft-slate')


@register.filter
def priority_badge(value):
    return PRIORITY_BADGE_MAP.get(value, 'badge-priority-medium')


@register.filter
def sla_badge(label):
    if label in ('Breached', 'Breached (Resolved Late)'):
        return 'badge-soft-rose'
    if label == 'At Risk':
        return 'badge-soft-amber'
    if label == 'Paused':
        return 'badge-soft-slate'
    if label in ('Met', 'On Track'):
        return 'badge-soft-emerald'
    return 'badge-soft-slate'


@register.filter
def format_minutes(minutes):
    if minutes is None:
        return '—'
    minutes = int(minutes)
    sign = '-' if minutes < 0 else ''
    minutes = abs(minutes)
    if minutes < 60:
        return f'{sign}{minutes}m'
    hours, rem = divmod(minutes, 60)
    if hours < 24:
        return f'{sign}{hours}h {rem}m' if rem else f'{sign}{hours}h'
    days, rem_h = divmod(hours, 24)
    return f'{sign}{days}d {rem_h}h' if rem_h else f'{sign}{days}d'
