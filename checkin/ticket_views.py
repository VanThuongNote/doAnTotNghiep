"""
Views quản lý Vé điện tử QR (Boarding Pass), Thanh toán lệ phí Techcombank QR,
Giấy chứng nhận A4 (SHA-256) và Ví vé của tôi.
"""

from datetime import date

from django.urls import reverse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.utils import timezone

from .models import EventMember
from .helpers import _build_google_calendar_url
from events.qr_utils import generate_qr_base64


@login_required(login_url='login')
def event_ticket(request, pk):
    member = get_object_or_404(EventMember.objects.select_related('event', 'event__category', 'user'), pk=pk)
    if member.user != request.user and not request.user.is_staff and not request.user.is_superuser:
        messages.error(request, "Bạn không có quyền xem vé này.")
        return redirect('event-list')

    checkin_url = f"{request.scheme}://{request.get_host()}{reverse('event-checkin')}?ticket={member.ticket_code}"
    qr_code_base64 = generate_qr_base64(checkin_url, box_size=8, border=3)
    payment_qr_base64 = ""
    if member.requires_payment:
        pay_payload = (
            f"CHUYEN KHOAN TECHCOMBANK\n"
            f"STK: 11111179797979\n"
            f"Nguoi nhan: NGUYEN VAN THUONG\n"
            f"Ma ve: {member.ticket_code}\n"
            f"So tien: {member.event.ticket_price} VND\n"
            f"Su kien: {member.event.name[:60]}"
        )
        payment_qr_base64 = generate_qr_base64(pay_payload, box_size=7, border=2)
    is_window_open, window_msg = member.event.check_checkin_time_window()

    context = {
        'member': member,
        'event': member.event,
        'ticket_code': member.ticket_code,
        'secure_ticket_code': member.secure_ticket_code,
        'qr_code_base64': qr_code_base64,
        'payment_qr_base64': payment_qr_base64,
        'google_calendar_url': _build_google_calendar_url(member.event),
        'is_window_open': is_window_open,
        'window_msg': window_msg,
        'debug_mode': True,
    }
    return render(request, 'checkin/event_ticket.html', context)


def _apply_member_payment_status(member, action: str, actor_user):
    """Cập nhật trạng thái thanh toán vé và gửi thông báo tương ứng."""
    from django.contrib.auth.models import User
    from events.notifications import create_notification

    if action == 'mark_transferred':
        if member.event.is_free:
            return False, "Sự kiện này miễn phí, không cần thanh toán."
        member.payment_status = 'pending_confirm'
        member.updated_user = actor_user
        member.save(update_fields=['payment_status', 'updated_user'])
        for adm in User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)):
            create_notification(
                user=adm,
                title=f"💳 Chờ duyệt thu phí: {member.ticket_code}",
                message=(
                    f"{member.user.get_full_name() or member.user.username} báo đã chuyển khoản lệ phí "
                    f"{member.event.ticket_price_display} cho sự kiện \"{member.event.name}\"."
                ),
                notif_type='registration',
                event=member.event,
                link=f'/events/join-event-list/?event_id={member.event_id}',
                send_email=False,
            )
        return True, (
            f"⏳ Đã gửi thông báo đã chuyển khoản ({member.event.ticket_price_display})! "
            f"Vui lòng chờ Người quản lý xác nhận để mở khóa mã QR."
        )

    if action == 'confirm_payment':
        price = int(member.event.ticket_price or 0)
        member.payment_status = 'free' if price <= 0 else 'paid'
        member.paid_amount = price
        member.paid_at = timezone.now()
        member.updated_user = actor_user
        member.save(update_fields=['payment_status', 'paid_amount', 'paid_at', 'updated_user'])
        create_notification(
            user=member.user,
            title=f"✅ Đã xác nhận thu lệ phí: {member.event.name}",
            message=(
                f"Ban Quản Lý đã xác nhận thanh toán {member.event.ticket_price_display} cho vé "
                f"#{member.ticket_code}. Mã QR điểm danh của bạn đã được kích hoạt!"
            ),
            notif_type='checkin',
            event=member.event,
            link=f'/events/ticket/{member.pk}/',
            send_email=False,
        )
        return True, (
            f"💳 Đã xác nhận THU PHÍ ({member.event.ticket_price_display}) cho "
            f"{member.user.get_full_name() or member.user.username} - Vé #{member.ticket_code}!"
        )

    if action == 'revoke_payment':
        member.payment_status = 'free' if member.event.is_free else 'unpaid'
        member.paid_amount = 0
        member.paid_at = None
        member.updated_user = actor_user
        member.save(update_fields=['payment_status', 'paid_amount', 'paid_at', 'updated_user'])
        return True, f"Đã đặt lại trạng thái Chờ thanh toán cho vé #{member.ticket_code}."

    return False, "Thao tác thanh toán không hợp lệ."


@login_required(login_url='login')
def ticket_payment_action(request, pk):
    """Xử lý báo chuyển khoản của Sinh viên và Xác nhận thu phí của Người quản lý."""
    member = get_object_or_404(EventMember.objects.select_related('event', 'user'), pk=pk)
    is_admin = request.user.is_staff or request.user.is_superuser
    if member.user != request.user and not is_admin:
        messages.error(request, "Bạn không có quyền thao tác lệ phí cho vé này.")
        return redirect('my-tickets')

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action in ('confirm_payment', 'revoke_payment') and not is_admin:
            messages.error(request, "❌ Chỉ Người quản lý (Admin) mới có quyền xác nhận thu lệ phí!")
            return redirect('event-ticket', pk=member.pk)
        ok, msg = _apply_member_payment_status(member, action, request.user)
        if ok:
            messages.success(request, msg)
        else:
            messages.warning(request, msg)

    next_url = request.POST.get('next', '').strip()
    if next_url:
        return redirect(next_url)
    return redirect('event-ticket', pk=member.pk)


@login_required(login_url='login')
def event_certificate(request, pk):
    """Cấp Giấy chứng nhận tham gia sự kiện (Certificate of Attendance) chuẩn A4 bảo mật SHA-256."""
    member = get_object_or_404(EventMember.objects.select_related('event', 'event__category', 'user'), pk=pk)
    if member.user != request.user and not request.user.is_staff and not request.user.is_superuser:
        messages.error(request, "Bạn không có quyền truy cập giấy chứng nhận này.")
        return redirect('my-tickets')

    if not member.is_checked_in:
        messages.warning(
            request,
            "Giấy chứng nhận chỉ được cấp sau khi bạn đã điểm danh tham dự sự kiện!"
        )
        return redirect('event-ticket', pk=member.pk)

    verify_url = f"{request.scheme}://{request.get_host()}{reverse('event-certificate', args=[member.pk])}"
    qr_code_base64 = generate_qr_base64(verify_url, box_size=6, border=2)

    context = {
        'member': member,
        'event': member.event,
        'certificate_code': member.certificate_code,
        'qr_code_base64': qr_code_base64,
        'issued_date': member.updated_date or date.today(),
    }
    return render(request, 'checkin/event_certificate.html', context)


@login_required(login_url='login')
def my_tickets(request):
    tickets = (
        EventMember.objects.filter(user=request.user)
        .exclude(attend_status='cancelled')
        .select_related('event', 'event__category', 'event__eventimage')
        .order_by('-created_date', '-id')
    )
    return render(request, 'checkin/my_tickets.html', {'tickets': tickets})

