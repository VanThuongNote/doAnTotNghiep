"""
Views quản lý Điểm thưởng rèn luyện (UserCoin), Tự động cộng/thu hồi điểm khi điểm danh,
Phân hạng Thành viên (Gamification Tiers) và Bảng Vinh danh Top 3.
"""

from django.views.generic import ListView, CreateView
from django.shortcuts import redirect
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin

from .models import UserCoin
from .forms import UserCoinForm
from categories.views import AdminRequiredMixin


def _award_or_revoke_event_points(member, actor_user, revoke: bool = False) -> int:
    """
    Tự động cộng hoặc thu hồi điểm thưởng (UserCoin) khi điểm danh / hủy điểm danh.
    Trả về số điểm thay đổi.
    """
    points = int(member.event.points or 0)
    if points <= 0:
        return 0

    coin_obj, _ = UserCoin.objects.get_or_create(
        user=member.user,
        defaults={
            'gain_type': 'event',
            'gain_coin': 0,
            'status': 'active',
            'created_user': actor_user,
            'updated_user': actor_user,
        }
    )
    if revoke:
        coin_obj.gain_coin = max(0, int(coin_obj.gain_coin or 0) - points)
        coin_obj.updated_user = actor_user
        coin_obj.save()
        return -points
    else:
        coin_obj.gain_coin = int(coin_obj.gain_coin or 0) + points
        coin_obj.gain_type = 'event'
        coin_obj.status = 'active'
        coin_obj.updated_user = actor_user
        coin_obj.save()
        return points


class CreateUserMark(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    login_url = 'login'
    model = UserCoin
    form_class = UserCoinForm
    template_name = 'rewards/create_user_mark.html'

    def form_valid(self, form):
        target_user = form.cleaned_data['user']
        added_coins = int(form.cleaned_data.get('gain_coin') or 0)
        gain_type = form.cleaned_data.get('gain_type')
        status_val = form.cleaned_data.get('status')

        coin_obj, created = UserCoin.objects.get_or_create(
            user=target_user,
            defaults={
                'gain_type': gain_type,
                'gain_coin': added_coins,
                'status': status_val,
                'created_user': self.request.user,
                'updated_user': self.request.user,
            },
        )
        if not created:
            coin_obj.gain_coin = int(coin_obj.gain_coin or 0) + added_coins
            coin_obj.gain_type = gain_type
            coin_obj.status = status_val
            coin_obj.updated_user = self.request.user
            coin_obj.save()

        self.object = coin_obj
        messages.success(
            self.request,
            f"Đã cộng +{added_coins} điểm thưởng cho {target_user.username} (Tổng: {coin_obj.gain_coin} xu)!",
        )
        return redirect('user-mark')


class UserMarkList(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = UserCoin
    template_name = 'rewards/user_mark_list.html'
    context_object_name = 'usermark'

    def get_queryset(self):
        return UserCoin.objects.select_related('user').order_by('-gain_coin', 'id')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_coins = list(self.get_queryset())
        my_coin = None
        my_rank = None
        for idx, c in enumerate(all_coins, start=1):
            if c.user_id == self.request.user.id:
                my_coin = c
                my_rank = idx
                break
        context['my_coin'] = my_coin
        context['my_rank'] = my_rank
        context['my_points'] = int(my_coin.gain_coin or 0) if my_coin else 0
        context['top3'] = all_coins[:3]
        return context

