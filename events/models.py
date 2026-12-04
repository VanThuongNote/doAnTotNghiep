"""
Models của thư mục Quản lý Sự kiện (events/models.py):
- Định nghĩa trực tiếp các Model lõi của Sự kiện: Event, EventImage, EventAgenda, EventJobCategoryLinking, EventFeedback.
- Liên kết các Model từ các thư mục chức năng riêng biệt:
  + categories/models.py    : EventCategory, JobCategory
  + organizers/models.py    : EventOrganizer, EventProposal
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
from organizers.models import EventOrganizer, EventProposal


def normalize_venue_name(venue_str: str) -> str:
    """Chuẩn hóa tên địa điểm để so sánh chống trùng lịch chính xác."""
    if not venue_str:
        return ''
    return ' '.join(str(venue_str).strip().lower().split())


class Event(models.Model):
    """
    Bảng trung tâm lưu thông tin Sự kiện, Cơ quan tổ chức, Lệ phí,
    Ngày & Khung giờ tổ chức, Địa điểm, Tọa độ GPS và Chỉ tiêu chỗ ngồi.
    """

    category = models.ForeignKey(EventCategory, on_delete=models.CASCADE)
    organizer = models.ForeignKey(
        EventOrganizer,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='events',
        verbose_name='Cơ quan / Đơn vị tổ chức',
    )
    organizer_name = models.CharField(
        max_length=255,
        blank=True,
        default='Khoa Công Nghệ Thông Tin - ĐH Kiến Trúc Đà Nẵng',
        verbose_name='Tên cơ quan / đơn vị tổ chức',
    )
    contact_phone = models.CharField(
        max_length=25,
        blank=True,
        default='0236 3880 888',
        verbose_name='SĐT liên hệ BTC',
    )
    contact_email = models.EmailField(
        blank=True,
        default='cntt@dau.edu.vn',
        verbose_name='Email liên hệ BTC',
    )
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
    start_time = models.TimeField(default=time(8, 0), verbose_name='Giờ bắt đầu')
    end_time = models.TimeField(default=time(11, 30), verbose_name='Giờ kết thúc')
    location = LocationField()
    points = models.PositiveIntegerField()
    maximum_attende = models.PositiveIntegerField()
    ticket_price = models.PositiveIntegerField(default=0, verbose_name='Phí tham dự / Giá vé (VNĐ)')
    organization_fee = models.PositiveIntegerField(default=0, verbose_name='Chi phí thuê & tổ chức (VNĐ)')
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

    class Meta:
        indexes = [
            models.Index(fields=['status', 'start_date'], name='evt_status_start_idx'),
            models.Index(fields=['venue', 'start_date'], name='evt_venue_start_idx'),
        ]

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

    @classmethod
    def find_venue_time_conflicts(cls, venue, start_date, end_date, start_time, end_time, exclude_pk=None):
        """
        Kiểm tra xung đột Địa điểm & Khung giờ:
        - Nếu chung 1 địa điểm (venue) + giao nhau về ngày + giao nhau về khung giờ -> Trả về danh sách sự kiện bị trùng.
        - Nếu chung 1 địa điểm nhưng KHÁC khung giờ (VD: sáng 08:00-11:00 và chiều 13:30-17:00) -> Trả về rỗng (Hợp lệ).
        """
        norm_venue = normalize_venue_name(venue)
        if not norm_venue or not start_date or not end_date or not start_time or not end_time:
            return []

        qs = cls.objects.filter(
            status='active',
            start_date__lte=end_date,
            end_date__gte=start_date,
        )
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)

        conflicts = []
        for other in qs:
            if normalize_venue_name(other.venue) != norm_venue:
                continue
            other_start = other.start_time or time(8, 0)
            other_end = other.end_time or time(11, 30)
            # Hai khoảng giờ [start_time, end_time] và [other_start, other_end] giao nhau khi:
            # start_time < other_end VÀ end_time > other_start
            if start_time < other_end and end_time > other_start:
                conflicts.append(other)
        return conflicts

    @property
    def display_organizer(self) -> str:
        if self.organizer_id and self.organizer:
            return self.organizer.name
        return self.organizer_name or "Khoa CNTT - ĐH Kiến Trúc Đà Nẵng"

    @property
    def is_free(self) -> bool:
        return int(self.ticket_price or 0) == 0

    @property
    def ticket_price_display(self) -> str:
        price = int(self.ticket_price or 0)
        if price <= 0:
            return "Miễn phí"
        return f"{price:,}".replace(",", ".") + " đ"

    @property
    def organization_fee_display(self) -> str:
        fee = int(self.organization_fee or 0)
        if fee <= 0:
            return "Nội bộ / Tài trợ"
        return f"{fee:,}".replace(",", ".") + " đ"

    @property
    def scale_badge(self) -> dict:
        cap = int(self.maximum_attende or 0)
        if cap >= 500:
            return {'label': 'Đại sự kiện (≥500 chỗ)', 'color': '#be123c', 'bg': '#ffe4e6'}
        if cap >= 200:
            return {'label': 'Quy mô lớn (≥200 chỗ)', 'color': '#b45309', 'bg': '#fef3c7'}
        return {'label': 'Quy mô tiêu chuẩn', 'color': '#0369a1', 'bg': '#e0f2fe'}

    @property
    def registered_count(self):
        annotated_val = getattr(self, 'annotated_registered', None)
        if annotated_val is not None:
            return int(annotated_val)
        return self.eventmember_set.exclude(attend_status__in=['cancelled', 'waitlist']).count()

    @property
    def waitlist_count(self):
        annotated_val = getattr(self, 'annotated_waitlist', None)
        if annotated_val is not None:
            return int(annotated_val)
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
        start_t = first_ag.start_time if (first_ag and first_ag.start_time) else (self.start_time or time(8, 0))
        end_t = last_ag.end_time if (last_ag and last_ag.end_time) else (self.end_time or time(23, 59))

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
            # LocationField (mapbox) trả về tuple (lat, lng) khi đọc từ CSDL; chuỗi nhập tay có thể
            # có dạng "lng,lat", "lat, lng" hoặc "(lat, lng)" (copy từ Google Maps) -> chuẩn hóa hết.
            if isinstance(self.location, (tuple, list)):
                raw_parts = list(self.location)
            else:
                raw_parts = str(self.location).strip().strip('()[]').split(',')
            parts = [float(str(p).strip()) for p in raw_parts]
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
    'EventOrganizer',
    'EventProposal',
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
    'normalize_venue_name',
]
