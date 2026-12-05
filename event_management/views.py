"""
Views của thư mục Điều hành Trung tâm (event_management/views.py):
- Xử lý Trang Chính / Cổng Sự Kiện Công Khai & Bảng điều khiển (dashboard).
  + Hỗ trợ Khách chưa đăng nhập xem trực tiếp các sự kiện trên Trang chính mà không cần đăng ký tài khoản.
  + Hỗ trợ lọc nhanh sự kiện theo Danh mục / Mức phí / Quy mô ngay trên Trang chính.
  + Giữ đầy đủ thống kê & biểu đồ điều hành cho Quản trị viên và Thành viên đã đăng nhập.
"""

from datetime import date as _date
import json
from django.shortcuts import render
from django.contrib.auth.models import User
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When

from events.models import (
    EventCategory,
    Event,
    EventMember,
    EventUserWishList,
    UserCoin,
    EventProposal,
    EventOrganizer,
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


def dashboard(request):
    """
    Trang chính hệ thống (Public Portal + Role-based Dashboard):
    - Khách vãng lai (chưa đăng nhập): Xem ngay các Sự kiện nổi bật trên Trang chính, lọc theo chuyên đề,
      xem mức phí & cơ quan tổ chức; khi thích mới bấm Đăng nhập để đăng ký tham gia.
    - Sinh viên / Thành viên: Xem Sự kiện nổi bật + Vé QR sắp tới + Hạng & Điểm thưởng cá nhân.
    - Quản trị viên (Admin): Xem Sự kiện trên trang chính + Số liệu điều hành, Yêu cầu xin tổ chức chờ duyệt & Biểu đồ.
    """
    is_auth = request.user.is_authenticated
    is_admin = is_auth and (request.user.is_staff or request.user.is_superuser)

    selected_cat = request.GET.get('cat', '').strip()
    fee_filter = request.GET.get('fee', '').strip()

    # Truy vấn tối ưu 1 lần với annotate (chịu tải tốt cho sự kiện đông người tham gia)
    events_base_qs = (
        Event.objects.select_related('category', 'organizer', 'eventimage')
        .annotate(
            is_active_order=Case(
                When(status='active', then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            ),
            annotated_registered=Count(
                'eventmember',
                filter=~Q(eventmember__attend_status__in=['cancelled', 'waitlist']),
                distinct=True,
            ),
            annotated_waitlist=Count(
                'eventmember',
                filter=Q(eventmember__attend_status='waitlist'),
                distinct=True,
            ),
        )
        .order_by('is_active_order', '-start_date', '-id')
    )

    featured_qs = events_base_qs.exclude(status__in=['deleted', 'disabled', 'cancel'])
    if selected_cat.isdigit():
        featured_qs = featured_qs.filter(category_id=int(selected_cat))
    if fee_filter == 'free':
        featured_qs = featured_qs.filter(ticket_price=0)
    elif fee_filter == 'paid':
        featured_qs = featured_qs.filter(ticket_price__gt=0)
    elif fee_filter == 'large':
        featured_qs = featured_qs.filter(maximum_attende__gte=200)

    featured_events = list(featured_qs[:9])
    recent_events = list(events_base_qs[:10])

    categories = EventCategory.objects.annotate(
        num_events=Count('event', distinct=True),
        num_members=Count('event__eventmember', distinct=True),
    ).order_by('priority')

    cat_chart = list(categories[:8])
    cat_labels = [c.name for c in cat_chart]
    cat_event_counts = [c.num_events for c in cat_chart]
    cat_member_counts = [c.num_members for c in cat_chart]

    user_count = User.objects.count()
    event_ctg = categories.count()
    event_count = Event.objects.count()
    complete_event = Event.objects.filter(status='completed').count()
    active_event = Event.objects.filter(status='active').count()
    organizer_count = EventOrganizer.objects.filter(status='active').count()
    pending_proposals_count = EventProposal.objects.filter(status='pending').count() if is_admin else 0

    if is_admin:
        member_qs = EventMember.objects.all()
    elif is_auth:
        member_qs = EventMember.objects.filter(user=request.user)
    else:
        member_qs = EventMember.objects.all()

    agg_stats = member_qs.aggregate(
        att=Count('id', filter=Q(attend_status__in=['attending', 'completed', 'present'])),
        wait=Count('id', filter=Q(attend_status='waiting')),
        abs=Count('id', filter=Q(attend_status='absent')),
        paid_rev=Sum('paid_amount', filter=Q(payment_status='paid')),
        unpaid_cnt=Count('id', filter=Q(event__ticket_price__gt=0, payment_status__in=['unpaid', 'pending_confirm'])),
    )
    attended_cnt = agg_stats['att'] or 0
    waiting_cnt = agg_stats['wait'] or 0
    absent_cnt = agg_stats['abs'] or 0
    ticket_revenue_collected = int(agg_stats['paid_rev'] or 0) if is_admin else 0
    unpaid_tickets_count = int(agg_stats['unpaid_cnt'] or 0) if is_admin else 0
    organizer_fee_collected = (
        int(EventProposal.objects.filter(status='approved', fee_payment_status='paid').aggregate(s=Sum('estimated_fee'))['s'] or 0)
        if is_admin else 0
    )
    total_revenue_collected = ticket_revenue_collected + organizer_fee_collected

    if is_auth:
        my_coin = UserCoin.objects.filter(user=request.user).first()
        my_registered = EventMember.objects.filter(user=request.user).exclude(attend_status='cancelled').count()
        my_points = int(my_coin.gain_coin or 0) if my_coin else 0
        my_tier = my_coin.tier_info if my_coin else None
        my_wish_count = EventUserWishList.objects.filter(user=request.user).count()
        upcoming_tickets = (
            EventMember.objects.filter(
                user=request.user,
                attend_status__in=['waiting', 'waitlist'],
                event__end_date__gte=_date.today(),
            )
            .select_related('event', 'event__category')
            .order_by('event__start_date')[:4]
        )
        wished_event_ids = set(
            EventUserWishList.objects.filter(user=request.user).values_list('event_id', flat=True)
        )
        joined_event_ids = set(
            EventMember.objects.filter(user=request.user)
            .exclude(attend_status__in=['cancelled', 'waitlist'])
            .values_list('event_id', flat=True)
        )
        waitlist_event_ids = set(
            EventMember.objects.filter(user=request.user, attend_status='waitlist')
            .values_list('event_id', flat=True)
        )
    else:
        my_registered = 0
        my_points = 0
        my_tier = None
        my_wish_count = 0
        upcoming_tickets = []
        wished_event_ids = set()
        joined_event_ids = set()
        waitlist_event_ids = set()

    context = {
        'is_admin': is_admin,
        'featured_events': featured_events,
        'categories_all': categories,
        'selected_cat': int(selected_cat) if selected_cat.isdigit() else None,
        'fee_filter': fee_filter,
        'wished_event_ids': wished_event_ids,
        'joined_event_ids': joined_event_ids,
        'waitlist_event_ids': waitlist_event_ids,
        'organizer_count': organizer_count,
        'pending_proposals_count': pending_proposals_count,
        'ticket_revenue_collected': f"{ticket_revenue_collected:,}".replace(",", "."),
        'organizer_fee_collected': f"{organizer_fee_collected:,}".replace(",", "."),
        'total_revenue_collected': f"{total_revenue_collected:,}".replace(",", "."),
        'unpaid_tickets_count': unpaid_tickets_count,
        'my_registered': my_registered,
        'my_points': my_points,
        'my_tier': my_tier,
        'my_wish_count': my_wish_count,
        'upcoming_tickets': upcoming_tickets,
        'user_count': user_count,
        'event_ctg': event_ctg,
        'event': event_count,
        'complete_event': complete_event,
        'active_event': active_event,
        'events': recent_events,
        'chart_cat_labels': json.dumps(cat_labels, ensure_ascii=False),
        'chart_cat_events': json.dumps(cat_event_counts),
        'chart_cat_members': json.dumps(cat_member_counts),
        'chart_attend_data': json.dumps([attended_cnt, waiting_cnt, absent_cnt]),
        'attended_cnt': attended_cnt,
        'waiting_cnt': waiting_cnt,
        'absent_cnt': absent_cnt,
    }
    return render(request, 'dashboard.html', context)
