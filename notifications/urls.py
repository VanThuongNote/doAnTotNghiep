from django.urls import path
from .views import (
    all_notifications,
    mark_notification_read,
    mark_all_notifications_read,
    delete_notification,
)

urlpatterns = [
    path('notifications/', all_notifications, name='all-notifications'),
    path('notifications/<int:pk>/read/', mark_notification_read, name='mark-notification-read'),
    path('notifications/read-all/', mark_all_notifications_read, name='mark-all-notifications-read'),
    path('notifications/<int:pk>/delete/', delete_notification, name='delete-notification'),
]

