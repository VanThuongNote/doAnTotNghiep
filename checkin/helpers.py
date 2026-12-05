"""
Các hàm dùng chung trong phân hệ checkin:
- Hàng đợi tự động FIFO (_promote_next_from_waitlist)
- Giải mã mã vé (_resolve_member_from_code)
- Thống kê điểm danh 1 truy vấn (_compute_checkin_stats)
- Tạo link Google Calendar (_build_google_calendar_url)
"""

from datetime import date, timedelta
from urllib.parse import quote
from django.db.models import Q, Count

from .models import EventMember


def _build_google_calendar_url(event) -> str:
    """Tạo link thêm nhanh sự kiện vào Google Calendar."""
    start_str = event.start_date.strftime('%Y%m%d') if event.start_date else ''
    end_dt = (event.end_date + timedelta(days=1)) if event.end_date else date.today()
    end_str = end_dt.strftime('%Y%m%d')
    title = quote(event.name or 'Sự kiện')
    location = quote(event.venue or '')
    details = quote(f"Sự kiện: {event.name} | Địa điểm: {event.venue}")
    return (
        f"https://calendar.google.com/calendar/render?action=TEMPLATE"
        f"&text={title}&dates={start_str}/{end_str}&details={details}&location={location}"
    )


def _promote_next_from_waitlist(event):
    """
    Hàng đợi thông minh (Auto-Waitlist FIFO):
    Khi có 1 chỗ trống (do có người hủy vé), tự động đôn người đầu tiên trong danh sách chờ ('waitlist')
    lên chính thức ('waiting'), cấp vé QR và gửi thông báo.
    """
    if event.is_full or event.is_expired or event.status != 'active':
        return None

    next_in_line = (
        EventMember.objects.select_related('user', 'event')
        .filter(event=event, attend_status='waitlist')
        .order_by('id')
        .first()
    )
    if not next_in_line:
        return None

    next_in_line.attend_status = 'waiting'
    next_in_line.status = 'active'
    next_in_line.save()

    from events.notifications import create_notification
    create_notification(
        user=next_in_line.user,
        title=f"🎉 Bạn đã có vé chính thức: {event.name}",
        message=(
            f"Tin vui! Đã có chỗ trống tại sự kiện \"{event.name}\" và hệ thống đã tự động đôn bạn "
            f"từ Danh sách chờ lên danh sách tham dự chính thức. Mã vé QR của bạn: {next_in_line.ticket_code}."
        ),
        notif_type='registration',
        event=event,
        link=f'/events/ticket/{next_in_line.pk}/',
    )
    return next_in_line


def _resolve_member_from_code(code_input: str):
    """Tìm EventMember từ mã vé dạng EVT0001-MEM0005(-XXXX) hoặc ID số."""
    if not code_input:
        return None
    raw = code_input.strip().upper()
    if 'MEM' in raw:
        after_mem = raw.split('MEM')[-1]
        num_part = after_mem.split('-')[0]
        if num_part.isdigit():
            return EventMember.objects.select_related('event', 'user').filter(pk=int(num_part)).first()
    if raw.isdigit():
        return EventMember.objects.select_related('event', 'user').filter(pk=int(raw)).first()
    return None


def _compute_checkin_stats(user, is_admin: bool, event_id=None):
    """Tính thống kê điểm danh trong 1 truy vấn SQL aggregate duy nhất (chịu tải tốt cho sự kiện hàng nghìn người)."""
    if is_admin:
        qs = EventMember.objects.exclude(attend_status='cancelled')
    else:
        qs = EventMember.objects.filter(user=user).exclude(attend_status='cancelled')
    if event_id and str(event_id).isdigit():
        qs = qs.filter(event_id=int(event_id))

    agg = qs.aggregate(
        total_reg=Count('id', filter=~Q(attend_status='waitlist')),
        total_att=Count('id', filter=Q(attend_status__in=['attending', 'completed', 'present'])),
        total_wait=Count('id', filter=Q(attend_status='waiting')),
        total_abs=Count('id', filter=Q(attend_status='absent')),
        total_wl=Count('id', filter=Q(attend_status='waitlist')),
    )
    total_reg = agg['total_reg'] or 0
    total_att = agg['total_att'] or 0
    total_wait = agg['total_wait'] or 0
    total_abs = agg['total_abs'] or 0
    total_wl = agg['total_wl'] or 0
    rate = round((total_att / total_reg * 100), 1) if total_reg > 0 else 0
    return {
        'total_registered': total_reg,
        'total_attended': total_att,
        'total_waiting': total_wait,
        'total_absent': total_abs,
        'total_waitlist': total_wl,
        'attendance_rate': rate,
    }

