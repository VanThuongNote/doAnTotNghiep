import hashlib
from django.db import models
from django.urls import reverse
from django.utils import timezone


class EventMember(models.Model):
    """
    Quản lý đăng ký tham gia sự kiện, Vé điện tử QR, Hàng đợi (Auto-Waitlist FIFO)
    và Giấy chứng nhận tham dự (SHA-256).
    """

    event = models.ForeignKey('events.Event', on_delete=models.CASCADE)
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    attend_status_choice = (
        ('waiting', 'Chờ điểm danh'),
        ('waitlist', 'Danh sách chờ'),
        ('attending', 'Đã điểm danh'),
        ('completed', 'Hoàn thành'),
        ('absent', 'Vắng mặt'),
        ('cancelled', 'Đã hủy'),
    )
    attend_status = models.CharField(choices=attend_status_choice, max_length=10)
    PAYMENT_STATUS_CHOICES = (
        ('free', 'Miễn phí'),
        ('unpaid', 'Chờ thanh toán'),
        ('pending_confirm', 'Chờ xác nhận CK'),
        ('paid', 'Đã thanh toán'),
    )
    payment_status = models.CharField(
        choices=PAYMENT_STATUS_CHOICES, max_length=20, default='free', verbose_name='Trạng thái lệ phí'
    )
    paid_amount = models.PositiveIntegerField(default=0, verbose_name='Số tiền đã thu (VNĐ)')
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name='Thời gian xác nhận thu phí')
    created_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='eventmember_created_user')
    updated_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='eventmember_updated_user')
    created_date = models.DateField(auto_now_add=True)
    updated_date = models.DateField(auto_now_add=True)
    status_choice = (
        ('disabled', 'Vô hiệu hóa'),
        ('active', 'Hoạt động'),
        ('deleted', 'Đã xóa'),
        ('blocked', 'Đã khóa'),
        ('completed', 'Hoàn thành'),
    )
    status = models.CharField(choices=status_choice, max_length=10)

    class Meta:
        app_label = 'events'
        unique_together = ['event', 'user']
        indexes = [
            models.Index(fields=['event', 'attend_status'], name='evmem_evt_status_idx'),
            models.Index(fields=['attend_status'], name='evmem_status_idx'),
        ]

    def __str__(self):
        return str(self.user)

    def get_absolute_url(self):
        return reverse('join-event-list')

    @property
    def security_token(self):
        raw = f"DAU-EVT-{self.event_id}-MEM-{self.id}-USR-{self.user_id}"
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:4].upper()

    @property
    def ticket_code(self):
        return f"EVT{self.event.id:04d}-MEM{self.id:04d}"

    @property
    def secure_ticket_code(self):
        return f"EVT{self.event.id:04d}-MEM{self.id:04d}-{self.security_token}"

    @property
    def certificate_code(self):
        return f"CERT-DAU-{self.event.id:04d}-{self.id:04d}-{self.security_token}"

    @property
    def is_checked_in(self):
        return self.attend_status in ('attending', 'completed', 'present')

    @property
    def is_payment_settled(self):
        return (int(self.event.ticket_price or 0) <= 0) or (self.payment_status in ('free', 'paid'))

    @property
    def requires_payment(self):
        return (int(self.event.ticket_price or 0) > 0) and (self.payment_status in ('unpaid', 'pending_confirm'))

    @property
    def paid_amount_display(self):
        val = int(self.paid_amount or self.event.ticket_price or 0)
        return f"{val:,}".replace(",", ".") + " đ" if val > 0 else "Miễn phí"

    @property
    def waitlist_position(self):
        if self.attend_status != 'waitlist':
            return 0
        return EventMember.objects.filter(
            event_id=self.event_id,
            attend_status='waitlist',
            id__lte=self.id,
        ).count()


class EventUserWishList(models.Model):
    """Danh sách sự kiện yêu thích (Wishlist) của người dùng."""

    event = models.ForeignKey('events.Event', on_delete=models.CASCADE)
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    created_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='eventwishlist_created_user')
    updated_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='eventwishlist_updated_user')
    created_date = models.DateField(auto_now_add=True)
    updated_date = models.DateField(auto_now_add=True)
    status_choice = (
        ('disabled', 'Disabled'),
        ('active', 'Active'),
        ('deleted', 'Deleted'),
        ('blocked', 'Blocked'),
        ('completed', 'Completed'),
    )
    status = models.CharField(choices=status_choice, max_length=10)

    class Meta:
        app_label = 'events'
        unique_together = ['event', 'user']

    def __str__(self):
        return str(self.event)

    def get_absolute_url(self):
        return reverse('event-wish-list')

