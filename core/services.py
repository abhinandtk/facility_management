from core.models import AuditLog


def get_client_ip(request):
    if not request:
        return None
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class AuditService:
    @staticmethod
    def log(user, action, entity_type, entity_id, description, request=None, metadata=None):
        return AuditLog.objects.create(
            user=user if (user and getattr(user, 'is_authenticated', False)) else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            description=description,
            ip_address=get_client_ip(request),
            metadata=metadata or {},
        )
