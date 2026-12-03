from django.db import models
from django.urls import reverse


class EventCategory(models.Model):
    """
    Danh mục sự kiện.
    Mỗi sự kiện thuộc về một danh mục (VD: Công nghệ, Trí tuệ nhân tạo, An toàn thông tin...).
    """

    name = models.CharField(max_length=255, unique=True, verbose_name='Tên danh mục')
    code = models.CharField(max_length=6, unique=True, verbose_name='Mã danh mục')
    image = models.ImageField(upload_to='event_category/', verbose_name='Ảnh đại diện')
    priority = models.IntegerField(unique=True, verbose_name='Thứ tự ưu tiên')
    created_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='created_user')
    updated_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='updated_user')
    created_date = models.DateField(auto_now_add=True)
    updated_date = models.DateField(auto_now_add=True)
    status_choice = (
        ('disabled', 'Vô hiệu hóa'),
        ('active', 'Hoạt động'),
        ('deleted', 'Đã xóa'),
        ('blocked', 'Đã khóa'),
        ('completed', 'Hoàn thành'),
    )
    status = models.CharField(choices=status_choice, max_length=10, verbose_name='Trạng thái')

    class Meta:
        app_label = 'events'
        verbose_name = 'Danh mục sự kiện'
        verbose_name_plural = 'Danh mục sự kiện'
        ordering = ['priority']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('event-category-list')


class JobCategory(models.Model):
    """Nhóm ngành nghề / lĩnh vực chuyên môn gắn với sự kiện."""

    name = models.CharField(max_length=255, unique=True)

    class Meta:
        app_label = 'events'

    def __str__(self):
        return self.name

