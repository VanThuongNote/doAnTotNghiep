from django.db import models


class Notification(models.Model):
    """
    Thông báo hệ thống In-app cho người dùng.
    Được tạo tự động khi đăng ký tham gia, đôn vé hàng đợi FIFO, điểm danh, v.v.
    """

    NOTIF_TYPE_CHOICES = (
        ('registration', 'Đăng ký sự kiện'),
        ('reminder', 'Nhắc nhở sự kiện'),
        ('checkin', 'Điểm danh'),
        ('system', 'Hệ thống'),
        ('event_new', 'Sự kiện mới'),
    )

    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255, verbose_name='Tiêu đề')
    message = models.TextField(verbose_name='Nội dung')
    notif_type = models.CharField(max_length=20, choices=NOTIF_TYPE_CHOICES, default='system', verbose_name='Loại')
    is_read = models.BooleanField(default=False, verbose_name='Đã đọc')
    link = models.CharField(max_length=500, blank=True, null=True, verbose_name='Đường dẫn')
    event = models.ForeignKey('events.Event', on_delete=models.SET_NULL, blank=True, null=True, verbose_name='Sự kiện liên quan')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Ngày tạo')

    class Meta:
        app_label = 'events'
        verbose_name = 'Thông báo'
        verbose_name_plural = 'Thông báo'
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_notif_type_display()}] {self.title} → {self.user.username}"


class NotificationSetting(models.Model):
    """
    Cài đặt nhận thông báo email cho từng người dùng.
    """

    user = models.OneToOneField('auth.User', on_delete=models.CASCADE, related_name='notification_setting')
    email_notification = models.BooleanField(default=True, verbose_name='Thông báo email')
    event_reminder = models.BooleanField(default=True, verbose_name='Nhắc nhở sự kiện')
    points_notification = models.BooleanField(default=False, verbose_name='Thông báo điểm thưởng')

    class Meta:
        app_label = 'events'
        verbose_name = 'Cài đặt thông báo'
        verbose_name_plural = 'Cài đặt thông báo'

    def __str__(self):
        return f"NotifSetting of {self.user.username}"

