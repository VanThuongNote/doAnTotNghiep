"""
Models của thư mục Quản lý Sự kiện (events/models.py):
- Định nghĩa trực tiếp các Model lõi của Sự kiện: Event, EventImage, EventAgenda, EventJobCategoryLinking, EventFeedback.
- Liên kết các Model từ các thư mục chức năng riêng biệt:
  + categories/models.py    : EventCategory, JobCategory
  + checkin/models.py       : EventMember, EventUserWishList
  + rewards/models.py       : UserCoin
  + accounts/models.py      : UserProfile, PasswordResetOTP
  + notifications/models.py : Notification, NotificationSetting
"""

from datetime import date, datetime, time, timedelta
import math
from django.db import models
from django.db.models import Avg
from django.urls import reverse
from django.utils import timezone
from mapbox_location_field.models import LocationField
from ckeditor_uploader.fields import RichTextUploadingField

from categories.models import EventCategory, JobCategory


class Event(models.Model):
    """Bảng trung tâm lưu thông tin Sự kiện, thời gian, địa điểm, tọa độ GPS và chỉ tiêu chỗ ngồi."""

    category = models.ForeignKey(EventCategory, on_delete=models.CASCADE)
    name = models.CharField(max_length=255, unique=True)
    uid = models.PositiveIntegerField(unique=True)
    description = RichTextUploadingField()
    job_category = models.ForeignKey(JobCategory, on_delete=models.CASCADE)
    select_scheduled_status = (
        ('yet to scheduled', 'Chưa lên lịch'),
        ('scheduled', 'Đã lên lịch')
    )
    scheduled_status = models.CharField(max_length=25, choices=select_scheduled_status)
    venue = models.CharField(max_length=255)
    start_date = models.DateField()
    end_date = models.DateField()
    location = LocationField()
    points = models.PositiveIntegerField()
    maximum_attende = models.PositiveIntegerField()
    created_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, blank=True, null=True, related_name='event_created_user')
    updated_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, blank=True, null=True, related_name='event_updated_user')
    created_date = models.DateField(auto_now_add=True)
    updated_date = models.DateField(auto_now_add=True)
    status_choice = (
        ('disabled', 'Vô hiệu hóa'),
        ('active', 'Đang hoạt động'),
        ('deleted', 'Đã xóa'),
        ('time out', 'Hết hạn'),
        ('completed', 'Đã hoàn thành'),
        ('cancel', 'Đã hủy'),
    )
    status = models.CharField(choices=status_choice, max_length=10)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('event-list')

    def created_updated(model, request):
        obj = model.objects.latest('pk')
        if obj.created_by is None:
            obj.created_by = request.user
        obj.updated_by = request.user
        obj.save()

    @property
    def registered_count(self):
        return self.eventmember_set.exclude(attend_status__in=['cancelled', 'waitlist']).count()

    @property
    def waitlist_count(self):
        return self.eventmember_set.filter(attend_status='waitlist').count()

    @property
    def remaining_seats(self):
        return max(0, int(self.maximum_attende or 0) - self.registered_count)

    @property
    def occupancy_percent(self):
        if not self.maximum_attende:
            return 0
        return min(100, round(self.registered_count / self.maximum_attende * 100))

    @property
    def is_full(self):
        return self.registered_count >= int(self.maximum_attende or 0)

    @property
    def is_expired(self):
        return (self.end_date and self.end_date < date.today()) or self.status in ('completed', 'time out', 'cancel', 'deleted', 'disabled')

    @property
    def can_register(self):
        return self.status == 'active' and not self.is_expired and not self.is_full

    @property
    def can_join_waitlist(self):
        return self.status == 'active' and not self.is_expired and self.is_full

    def distance_meters_from(self, user_lat: float, user_lng: float) -> float:
        """Tính khoảng cách địa lý (mét) theo công thức mặt cầu Haversine."""
        ev_lat, ev_lng = self.coords
        r_earth = 6371000.0
        phi1 = math.radians(ev_lat)
        phi2 = math.radians(float(user_lat))
        d_phi = math.radians(float(user_lat) - ev_lat)
        d_lambda = math.radians(float(user_lng) - ev_lng)
        a = (
            math.sin(d_phi / 2.0) ** 2
            + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
        )
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
        return round(r_earth * c, 1)

    def check_checkin_time_window(self, now_dt=None):
        """
        Kiểm tra khung giờ mở cổng Check-in:
        - Chỉ mở trước giờ bắt đầu sự kiện 60 phút cho đến khi kết thúc sự kiện.
        """
        if now_dt is None:
            now_dt = timezone.localtime() if timezone.is_aware(timezone.now()) else datetime.now()
        elif timezone.is_aware(now_dt):
            now_dt = timezone.localtime(now_dt)
        naive_now = now_dt.replace(tzinfo=None)

        first_ag = self.eventagenda_set.order_by('start_time').first()
        last_ag = self.eventagenda_set.order_by('-end_time').first()
        start_t = first_ag.start_time if (first_ag and first_ag.start_time) else time(8, 0)
        end_t = last_ag.end_time if (last_ag and last_ag.end_time) else time(23, 59)

        ev_start_dt = datetime.combine(self.start_date or date.today(), start_t)
        ev_end_dt = datetime.combine(self.end_date or self.start_date or date.today(), end_t)
        open_from = ev_start_dt - timedelta(minutes=60)
        close_at = ev_end_dt + timedelta(minutes=60)

        window_str = f"{open_from.strftime('%H:%M %d/%m/%Y')} → {close_at.strftime('%H:%M %d/%m/%Y')}"
        if naive_now < open_from:
            return (
                False,
                f"Cổng Check-in chưa mở! Chỉ mở trước giờ bắt đầu 60 phút (Khung giờ hợp lệ: {window_str})."
            )
        if naive_now > close_at:
            return (
                False,
                f"Cổng Check-in đã đóng! (Khung giờ hợp lệ: {window_str})."
            )
        return (True, f"Đang trong khung giờ mở cổng Check-in ({window_str}).")

    @property
    def average_rating(self):
        avg = self.feedbacks.aggregate(avg_val=Avg('rating'))['avg_val']
        return round(avg, 1) if avg else 0.0

    @property
    def feedback_count(self):
        return self.feedbacks.count()

    @property
    def coords(self):
        default_lat, default_lng = 16.047079, 108.220832
        if not self.location:
            return (default_lat, default_lng)
        try:
            parts = [float(p.strip()) for p in str(self.location).split(',')]
            if len(parts) == 2:
                a, b = parts[0], parts[1]
                if -90 <= a <= 90 and -180 <= b <= 180:
                    return (a, b)
                if -90 <= b <= 90 and -180 <= a <= 180:
                    return (b, a)
        except (ValueError, TypeError):
            pass
        return (default_lat, default_lng)

    @property
    def latitude(self):
        return self.coords[0]

    @property
    def longitude(self):
        return self.coords[1]


class EventImage(models.Model):
    """Ảnh bìa (Banner) của sự kiện."""

    event = models.OneToOneField(Event, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='event_image/')


class EventAgenda(models.Model):
    """Lịch trình các phiên báo cáo và diễn giả của sự kiện."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    session_name = models.CharField(max_length=120)
    speaker_name = models.CharField(max_length=120)
    start_time = models.TimeField()
    end_time = models.TimeField()
    venue_name = models.CharField(max_length=255)


class EventJobCategoryLinking(models.Model):
    """Bảng liên kết giữa Sự kiện và Nhóm ngành nghề."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    job_category = models.ForeignKey(JobCategory, on_delete=models.CASCADE)
    status_choice = (
        ('disabled', 'Vô hiệu hóa'),
        ('active', 'Hoạt động'),
        ('deleted', 'Đã xóa'),
        ('blocked', 'Đã khóa'),
        ('completed', 'Hoàn thành'),
    )
    status = models.CharField(choices=status_choice, max_length=10)

    def __str__(self):
        return str(self.event)


class EventFeedback(models.Model):
    """Đánh giá sao (1-5 sao) & Phản hồi của người tham dự đối với sự kiện."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='feedbacks', verbose_name='Sự kiện')
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='event_feedbacks', verbose_name='Người đánh giá')
    rating = models.PositiveSmallIntegerField(default=5, verbose_name='Số sao (1-5)')
    comment = models.TextField(verbose_name='Nhận xét / Góp ý')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Ngày đánh giá')

    class Meta:
        verbose_name = 'Đánh giá sự kiện'
        verbose_name_plural = 'Đánh giá sự kiện'
        unique_together = ['event', 'user']
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.event.name} ({self.rating}★)"


# Liên kết các Model từ các thư mục chức năng riêng biệt để Django ORM nhận diện đầy đủ
from checkin.models import EventMember, EventUserWishList
from rewards.models import UserCoin
from accounts.models import UserProfile, PasswordResetOTP
from notifications.models import Notification, NotificationSetting

__all__ = [
    'EventCategory',
    'JobCategory',
    'Event',
    'EventImage',
    'EventAgenda',
    'EventJobCategoryLinking',
    'EventFeedback',
    'EventMember',
    'EventUserWishList',
    'UserCoin',
    'UserProfile',
    'PasswordResetOTP',
    'Notification',
    'NotificationSetting',
]
