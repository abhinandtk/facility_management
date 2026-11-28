from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from notifications.models import Notification
from notifications.services import NotificationService


@login_required
def notification_list(request):
    qs = request.user.notifications.all()
    if request.method == 'POST' and request.POST.get('action') == 'mark_all_read':
        NotificationService.mark_all_read(request.user)
        messages.success(request, 'All notifications marked as read.')
        return redirect('notifications:list')

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'notifications/list.html', {'page_obj': page_obj})


@login_required
def read_and_go(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=['is_read', 'read_at'])
    if notif.action_url:
        return redirect(notif.action_url)
    return redirect('notifications:list')
