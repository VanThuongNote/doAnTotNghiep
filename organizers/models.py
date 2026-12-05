from datetime import time
from django.db import models


class EventOrganizer(models.Model):
    """
    Cơ quan / Đơn vị đứng ra tổ chức sự kiện (Khoa, Viện, CLB, Đoàn - Hội, Doanh nghiệp đối tác...).
    """

    UNIT_TYPE_CHOICES = (
        ('faculty', 'Khoa / Viện / Phòng ban Nhà trường'),
        ('club', 'CLB / Đoàn - Hội Sinh viên'),
        ('company', 'Doanh nghiệp / Tập đoàn Công nghệ'),
        ('agency', 'Cơ quan / Tổ chức bên ngoài'),
    )
    STATUS_CHOICES = (
        ('active', 'Đang hợp tác'),
        ('disabled', 'Ngừng hoạt động'),
    )

    name = models.CharField(max_length=255, unique=True, verbose_name='Tên cơ quan / đơn vị tổ chức')
    code = models.CharField(max_length=25, unique=True, verbose_name='Mã đơn vị')
    unit_type = models.CharField(
        max_length=20, choices=UNIT_TYPE_CHOICES, default='faculty', verbose_name='Loại hình đơn vị'
    )
    contact_person = models.CharField(max_length=150, verbose_name='Người đại diện / Phụ trách')
    phone = models.CharField(max_length=25, verbose_name='Số điện thoại liên hệ')
    email = models.EmailField(verbose_name='Email liên hệ')
    address = models.CharField(max_length=255, blank=True, default='', verbose_name='Địa chỉ liên hệ')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active', verbose_name='Trạng thái')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'events'
        verbose_name = 'Cơ quan / Đơn vị tổ chức'
        verbose_name_plural = 'Cơ quan / Đơn vị tổ chức'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.contact_person})"


class EventProposal(models.Model):
    """
    Yêu cầu / Đề xuất liên hệ Người quản lý để đăng ký tổ chức sự kiện kèm dự toán chi phí.
    Khi Người quản lý phê duyệt, hệ thống tự động khởi tạo Sự kiện chính thức.
    """

    STATUS_CHOICES = (
        ('pending', 'Chờ người quản lý duyệt'),
        ('approved', 'Đã phê duyệt & Đăng sự kiện'),
        ('rejected', 'Từ chối phê duyệt'),
    )

    organizer_name = models.CharField(max_length=255, verbose_name='Tên cơ quan / đơn vị muốn tổ chức')
    unit_type = models.CharField(
        max_length=20,
        choices=EventOrganizer.UNIT_TYPE_CHOICES,
        default='club',
        verbose_name='Loại hình đơn vị',
    )
    contact_person = models.CharField(max_length=150, verbose_name='Họ tên người đại diện liên hệ')
    contact_phone = models.CharField(max_length=25, verbose_name='Số điện thoại liên hệ')
    contact_email = models.EmailField(verbose_name='Email liên hệ')

    event_name = models.CharField(max_length=255, verbose_name='Tên sự kiện đề xuất tổ chức')
    category = models.ForeignKey(
        'events.EventCategory', on_delete=models.CASCADE, verbose_name='Danh mục sự kiện'
    )
    job_category = models.ForeignKey(
        'events.JobCategory',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name='Nhóm ngành nghề liên quan',
    )
    venue = models.CharField(max_length=255, verbose_name='Địa điểm / Hội trường mong muốn')
    start_date = models.DateField(verbose_name='Ngày bắt đầu')
    end_date = models.DateField(verbose_name='Ngày kết thúc')
    start_time = models.TimeField(default=time(8, 0), verbose_name='Giờ bắt đầu')
    end_time = models.TimeField(default=time(11, 30), verbose_name='Giờ kết thúc')
    expected_attendees = models.PositiveIntegerField(
        default=100, verbose_name='Quy mô số người tham gia dự kiến'
    )
    ticket_price = models.PositiveIntegerField(
        default=0, verbose_name='Phí vé thu người tham dự (VNĐ, 0 = Miễn phí)'
    )
    estimated_fee = models.PositiveIntegerField(
        default=0, verbose_name='Phí thuê địa điểm & dịch vụ tổ chức (VNĐ)'
    )
    speaker_info = models.CharField(
        max_length=255, blank=True, default='', verbose_name='Diễn giả / Khách mời dự kiến'
    )
    description = models.TextField(verbose_name='Nội dung chi tiết & Yêu cầu hậu cần')

    status = models.CharField(
        max_length=15, choices=STATUS_CHOICES, default='pending', verbose_name='Trạng thái duyệt'
    )
    FEE_PAYMENT_CHOICES = (
        ('free', 'Nội bộ / Miễn phí'),
        ('unpaid', 'Chưa nộp phí tổ chức'),
        ('paid', 'Đã nộp phí tổ chức'),
    )
    fee_payment_status = models.CharField(
        max_length=15, choices=FEE_PAYMENT_CHOICES, default='unpaid', verbose_name='Trạng thái nộp phí tổ chức'
    )
    manager_note = models.TextField(blank=True, default='', verbose_name='Ghi chú / Phản hồi của Người quản lý')
    requested_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_proposals',
        verbose_name='Tài khoản gửi yêu cầu',
    )
    reviewed_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_proposals',
        verbose_name='Người quản lý xét duyệt',
    )
    approved_event = models.OneToOneField(
        'events.Event',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='source_proposal',
        verbose_name='Sự kiện được tạo',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'events'
        verbose_name = 'Yêu cầu tổ chức sự kiện'
        verbose_name_plural = 'Yêu cầu tổ chức sự kiện'
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_status_display()}] {self.event_name} - {self.organizer_name}"

    def calculate_standard_hosting_fee(self) -> int:
        """
        Tính biểu phí dịch vụ & thuê hội trường tiêu chuẩn theo loại đơn vị và quy mô người tham gia:
        - Đơn vị nội bộ trường (Khoa/Viện/CLB): Hỗ trợ miễn phí hội trường (chỉ tính phí hậu cần nếu > 300 người: 1.000.000đ).
        - Doanh nghiệp / Cơ quan bên ngoài:
          + <= 100 chỗ : 2.000.000 VNĐ / buổi
          + 101 - 300 chỗ : 4.000.000 VNĐ / buổi
          + > 300 chỗ (Sự kiện lớn) : 7.000.000 VNĐ / buổi
        """
        cap = int(self.expected_attendees or 0)
        days = max(1, (self.end_date - self.start_date).days + 1) if (self.start_date and self.end_date and self.end_date >= self.start_date) else 1
        if self.unit_type in ('faculty', 'club'):
            base = 1000000 if cap > 300 else 0
        else:
            if cap <= 100:
                base = 2000000
            elif cap <= 300:
                base = 4000000
            else:
                base = 7000000
        return base * days

    @property
    def ticket_price_display(self) -> str:
        if not self.ticket_price:
            return "Miễn phí"
        return f"{int(self.ticket_price):,}".replace(",", ".") + " đ"

    @property
    def estimated_fee_display(self) -> str:
        if not self.estimated_fee:
            return "0 đ (Được tài trợ / Nội bộ)"
        return f"{int(self.estimated_fee):,}".replace(",", ".") + " đ"

