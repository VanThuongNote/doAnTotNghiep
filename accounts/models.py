from datetime import timedelta
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
    """Hồ sơ cá nhân mở rộng của người dùng (Ảnh đại diện, SĐT, Địa chỉ)."""

    user = models.OneToOneField('auth.User', on_delete=models.CASCADE, related_name='profile')
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        app_label = 'events'

    def __str__(self):
        return f"Profile of {self.user.username}"

    @property
    def avatar_url(self):
        if self.avatar and hasattr(self.avatar, 'url'):
            try:
                return self.avatar.url
            except ValueError:
                pass
        return '/static/img/user.jpg'


class PasswordResetOTP(models.Model):
    """
    Mã xác thực OTP 6 chữ số gửi qua email khi người dùng quên mật khẩu (hiệu lực 10 phút).
    """

    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='reset_otps', verbose_name='Người dùng')
    otp_code = models.CharField(max_length=6, verbose_name='Mã OTP')
    is_used = models.BooleanField(default=False, verbose_name='Đã sử dụng')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Thời gian tạo')

    class Meta:
        app_label = 'events'
        verbose_name = 'Mã OTP đặt lại mật khẩu'
        verbose_name_plural = 'Mã OTP đặt lại mật khẩu'
        ordering = ['-created_at']

    def is_valid(self):
        return (not self.is_used) and (timezone.now() - self.created_at <= timedelta(minutes=10))

    def __str__(self):
        return f"OTP {self.otp_code} cho {self.user.username}"

