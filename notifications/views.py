"""
Views quản lý Trung tâm Thông báo In-app (Xem tất cả, Đánh dấu đã đọc, Xóa thông báo).
"""

from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from .models import Notification


@login_required(login_url='login')
def all_notifications(request):
    """Trang xem tất cả thông báo của user."""
    notifications = Notification.objects.filter(user=request.user).select_related('event')[:100]
    return render(request, 'notifications/notifications.html', {'notifications': notifications})


@login_required(login_url='login')
def mark_notification_read(request, pk):
    """AJAX: Đánh dấu 1 thông báo đã đọc."""
    if request.method == 'POST':
        try:
            notif = Notification.objects.get(pk=pk, user=request.user)
            notif.is_read = True
            notif.save()
            unread = Notification.objects.filter(user=request.user, is_read=False).count()
            return JsonResponse({'status': 'ok', 'unread_count': unread})
        except Notification.DoesNotExist:
            return JsonResponse({'status': 'error'}, status=404)
    return JsonResponse({'status': 'error'}, status=405)


@login_required(login_url='login')
def mark_all_notifications_read(request):
    """AJAX: Đánh dấu tất cả thông báo đã đọc."""
    if request.method == 'POST':
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return JsonResponse({'status': 'ok', 'unread_count': 0})
    return JsonResponse({'status': 'error'}, status=405)


@login_required(login_url='login')
def delete_notification(request, pk):
    """Xóa thông báo."""
    if request.method == 'POST':
        Notification.objects.filter(pk=pk, user=request.user).delete()
        unread = Notification.objects.filter(user=request.user, is_read=False).count()
        return JsonResponse({'status': 'ok', 'unread_count': unread})
    return JsonResponse({'status': 'error'}, status=405)

