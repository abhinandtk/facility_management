def portal_context(request):
    """Provide global portal navigation & notification counts to all templates."""
    ctx = {
        'unread_notifications_count': 0,
        'recent_notifications': [],
    }
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        qs = user.notifications.filter(is_read=False)
        ctx['unread_notifications_count'] = qs.count()
        ctx['recent_notifications'] = list(qs[:5])
    return ctx
