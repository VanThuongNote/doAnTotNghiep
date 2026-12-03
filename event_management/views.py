"""
Views của thư mục Điều hành Trung tâm (event_management/views.py):
- Xử lý trực tiếp Trang chủ Tổng quan & Biểu đồ Thống kê (dashboard).
- Liên kết các Views từ các thư mục chức năng riêng biệt:
  + accounts/views.py      : Đăng nhập, Đăng ký, Quên mật khẩu OTP 6 số, Hồ sơ cá nhân & Cài đặt
  + notifications/views.py : Trung tâm Thông báo In-app
"""

from datetime import date as _date
import json
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Count

from events.models import (
    EventCategory,
    Event,
    EventMember,
    EventUserWishList,
    UserCoin,
)

from accounts.views import (
    login_page,
    logut_page,
    register_page,
    _send_otp_email_async,
    forgot_password_page,
    profile_page,
    settings_page,
)
from notifications.views import (
    all_notifications,
    mark_notification_read,
    mark_all_notifications_read,
    delete_notification,
)


@login_required(login_url='login')
def dashboard(request):
    """
    Trang tổng quan hệ thống.
    Hiển thị thống kê: số danh mục, số sự kiện, số người dùng, sự kiện hoàn thành,
    kèm biểu đồ thống kê thực tế (Chart.js) và danh sách sự kiện gần nhất.
    """
    user_count = User.objects.count()
    event_ctg = EventCategory.objects.count()
    event_count = Event.objects.count()
    complete_event = Event.objects.filter(status='completed').count()
    active_event = Event.objects.filter(status='active').count()
    events = Event.objects.select_related('category').order_by('-start_date')[:10]

    categories = EventCategory.objects.annotate(
        num_events=Count('event', distinct=True),
        num_members=Count('event__eventmember', distinct=True),
    ).order_by('priority')[:8]

    cat_labels = [c.name for c in categories]
    cat_event_counts = [c.num_events for c in categories]
    cat_member_counts = [c.num_members for c in categories]

    if request.user.is_staff or request.user.is_superuser:
        member_qs = EventMember.objects.all()
    else:
        member_qs = EventMember.objects.filter(user=request.user)

    attended_cnt = member_qs.filter(attend_status__in=['attending', 'completed', 'present']).count()
    waiting_cnt = member_qs.filter(attend_status='waiting').count()
    absent_cnt = member_qs.filter(attend_status='absent').count()

    is_admin = request.user.is_staff or request.user.is_superuser
    my_coin = UserCoin.objects.filter(user=request.user).first()
    upcoming_tickets = (
        EventMember.objects.filter(
            user=request.user,
            attend_status__in=['waiting', 'waitlist'],
            event__end_date__gte=_date.today(),
        )
        .select_related('event', 'event__category')
        .order_by('event__start_date')[:4]
    )

    context = {
        'is_admin': is_admin,
        'my_registered': EventMember.objects.filter(user=request.user).exclude(attend_status='cancelled').count(),
        'my_points': int(my_coin.gain_coin or 0) if my_coin else 0,
        'my_tier': my_coin.tier_info if my_coin else None,
        'my_wish_count': EventUserWishList.objects.filter(user=request.user).count(),
        'upcoming_tickets': upcoming_tickets,
        'user_count': user_count,
        'event_ctg': event_ctg,
        'event': event_count,
        'complete_event': complete_event,
        'active_event': active_event,
        'events': events,
        'chart_cat_labels': json.dumps(cat_labels, ensure_ascii=False),
        'chart_cat_events': json.dumps(cat_event_counts),
        'chart_cat_members': json.dumps(cat_member_counts),
        'chart_attend_data': json.dumps([attended_cnt, waiting_cnt, absent_cnt]),
        'attended_cnt': attended_cnt,
        'waiting_cnt': waiting_cnt,
        'absent_cnt': absent_cnt,
    }
    return render(request, 'dashboard.html', context)
