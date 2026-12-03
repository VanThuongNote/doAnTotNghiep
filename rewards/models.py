from django.db import models
from django.urls import reverse


class UserCoin(models.Model):
    """
    Ví điểm thưởng rèn luyện và Hệ thống phân hạng thành viên (Gamification Tiers).
    """

    user = models.OneToOneField('auth.User', on_delete=models.CASCADE)
    CHOICE_GAIN_TYPE = (
        ('event', 'Event'),
        ('others', 'Others'),
    )
    gain_type = models.CharField(max_length=6, choices=CHOICE_GAIN_TYPE)
    gain_coin = models.PositiveIntegerField()
    created_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='usercoin_created_user')
    updated_user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='usercoin_updated_user')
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

    def __str__(self):
        return str(self.user)

    def get_absolute_url(self):
        return reverse('user-mark')

    @property
    def tier_info(self):
        pts = int(self.gain_coin or 0)
        if pts >= 150:
            return {
                'name': 'Đại Sứ Công Nghệ',
                'icon': '💎',
                'color': '#6d28d9',
                'bg': '#ede9fe',
                'next_name': 'Hạng Tối Đa',
                'next_target': pts,
                'progress': 100,
                'remain': 0,
            }
        elif pts >= 80:
            return {
                'name': 'Chuyên Gia Sự Kiện',
                'icon': '🥇',
                'color': '#b45309',
                'bg': '#fef3c7',
                'next_name': 'Đại Sứ Công Nghệ (150 xu)',
                'next_target': 150,
                'progress': min(100, round((pts - 80) / 70 * 100)),
                'remain': 150 - pts,
            }
        elif pts >= 30:
            return {
                'name': 'Thành Viên Tích Cực',
                'icon': '🥈',
                'color': '#0369a1',
                'bg': '#e0f2fe',
                'next_name': 'Chuyên Gia Sự Kiện (80 xu)',
                'next_target': 80,
                'progress': min(100, round((pts - 30) / 50 * 100)),
                'remain': 80 - pts,
            }
        else:
            return {
                'name': 'Tân Binh CNTT',
                'icon': '🥉',
                'color': '#475569',
                'bg': '#f1f5f9',
                'next_name': 'Thành Viên Tích Cực (30 xu)',
                'next_target': 30,
                'progress': min(100, round(pts / 30 * 100)),
                'remain': 30 - pts,
            }

