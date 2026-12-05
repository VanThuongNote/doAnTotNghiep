"""
Views quản lý Đăng ký tham gia 1 chạm, Hàng đợi thông minh Auto-Waitlist (FIFO),
Vé Điện Tử QR Offline, Giấy chứng nhận A4 (SHA-256) và Cổng Quét QR Điểm danh chống gian lận kép.
"""

from datetime import date, timedelta
from urllib.parse import quote

from django.views.generic import ListView, CreateView, DeleteView
from django.urls import reverse, reverse_lazy
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Count, Sum
from django.utils import timezone

from .models import EventMember, EventUserWishList
from .forms import EventMemberForm, EventUserWishListForm
from categories.views import AdminRequiredMixin
from rewards.views import _award_or_revoke_event_points
from events.qr_utils import generate_qr_base64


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
    lên chính thức ('waiting'), cấp vé QR và gửi thông báo/Email.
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


@login_required(login_url='login')
def join_event_direct(request, pk):
    """
    Đăng ký tham gia sự kiện 1 chạm và phát vé QR:
    - Bọc khóa giao dịch (transaction.atomic + select_for_update) để chịu tải hàng trăm người đăng ký cùng lúc
      mà không bao giờ vượt quá giới hạn chỗ ngồi (Overbooking).
    - Tự động chuyển sang Hàng đợi thông minh Auto-Waitlist (FIFO) khi hết chỗ.
    """
    from events.models import Event

    with transaction.atomic():
        event = get_object_or_404(Event.objects.select_for_update(), pk=pk)
        existing = EventMember.objects.select_for_update().filter(event=event, user=request.user).first()

        if existing and existing.attend_status not in ('cancelled', 'waitlist'):
            messages.info(request, "Bạn đã đăng ký tham gia sự kiện này trước đó. Đây là vé QR của bạn.")
            return redirect('event-ticket', pk=existing.pk)

        if existing and existing.attend_status == 'waitlist':
            messages.info(
                request,
                f"⏳ Bạn đang ở vị trí #{existing.waitlist_position} trong Danh sách chờ của sự kiện '{event.name}'."
            )
            return redirect('event-ticket', pk=existing.pk)

        if event.status != 'active' or event.is_expired:
            messages.error(
                request,
                f"Rất tiếc! Sự kiện '{event.name}' hiện không mở đăng ký (đã kết thúc hoặc đã đóng)."
            )
            return redirect('event-detail', pk=event.pk)

        want_waitlist = request.GET.get('waitlist') == '1' or request.POST.get('waitlist') == '1'
        default_pay_status = 'free' if event.is_free else 'unpaid'
        if event.is_full:
            if not want_waitlist:
                messages.error(
                    request,
                    f"Rất tiếc! Sự kiện '{event.name}' đã đủ số lượng tối đa ({event.maximum_attende} người tham gia). "
                    f"Bạn có thể bấm 'Vào Danh Sách Chờ (Waitlist)' để được tự động đôn lên khi có người hủy vé!"
                )
                return redirect('event-detail', pk=event.pk)

            if existing:
                existing.attend_status = 'waitlist'
                existing.status = 'active'
                existing.payment_status = default_pay_status
                existing.paid_amount = 0
                existing.paid_at = None
                existing.updated_user = request.user
                existing.save()
                member = existing
            else:
                member = EventMember.objects.create(
                    event=event,
                    user=request.user,
                    attend_status='waitlist',
                    payment_status=default_pay_status,
                    status='active',
                    created_user=request.user,
                    updated_user=request.user,
                )

            pos = member.waitlist_position
            is_waitlisted_now = True
        else:
            is_waitlisted_now = False
            if existing and existing.attend_status == 'cancelled':
                existing.attend_status = 'waiting'
                existing.status = 'active'
                existing.payment_status = default_pay_status
                existing.paid_amount = 0
                existing.paid_at = None
                existing.updated_user = request.user
                existing.save()
                member = existing
            else:
                member = EventMember.objects.create(
                    event=event,
                    user=request.user,
                    attend_status='waiting',
                    payment_status=default_pay_status,
                    status='active',
                    created_user=request.user,
                    updated_user=request.user,
                )

    if is_waitlisted_now:
        messages.warning(
            request,
            f"⏳ Sự kiện hiện đã đủ chỗ. Bạn đã được xếp vào Danh sách chờ ở vị trí #{pos}! "
            f"Hệ thống sẽ tự động cấp vé QR cho bạn ngay khi có người hủy đăng ký."
        )
        from events.notifications import create_notification
        create_notification(
            user=request.user,
            title=f"⏳ Đã vào Danh sách chờ (#{pos}): {event.name}",
            message=(
                f"Bạn đang xếp vị trí #{pos} trong Danh sách chờ của sự kiện \"{event.name}\". "
                f"Khi có chỗ trống, hệ thống sẽ tự động đôn bạn lên danh sách chính thức và gửi vé QR."
            ),
            notif_type='registration',
            event=event,
            link=f'/events/ticket/{member.pk}/',
        )
        return redirect('event-ticket', pk=member.pk)

    if event.is_free:
        messages.success(request, f"🎉 Đăng ký thành công sự kiện: {event.name}! Đã phát hành vé điện tử QR cho bạn.")
    else:
        messages.warning(
            request,
            f"💳 Đã giữ chỗ cho sự kiện '{event.name}' (Lệ phí vé: {event.ticket_price_display}). "
            f"Vui lòng thanh toán lệ phí và chờ Quản lý xác nhận để mở khóa mã QR điểm danh!"
        )

    from events.notifications import create_notification, notify_admins_new_registration
    create_notification(
        user=request.user,
        title=f"Đăng ký thành công: {event.name}",
        message=(
            f"Bạn đã đăng ký tham gia sự kiện \"{event.name}\". Mã vé: {member.ticket_code}."
            + (f" Lệ phí cần đóng: {event.ticket_price_display}." if not event.is_free else "")
        ),
        notif_type='registration',
        event=event,
        link=f'/events/ticket/{member.pk}/',
    )
    notify_admins_new_registration(member)
    return redirect('event-ticket', pk=member.pk)


@login_required(login_url='login')
def cancel_event_registration(request, pk):
    """Cho phép người dùng tự hủy đăng ký tham gia khi chưa điểm danh và tự động đôn người từ Waitlist lên."""
    member = get_object_or_404(EventMember, pk=pk)
    is_admin = request.user.is_staff or request.user.is_superuser

    if member.user != request.user and not is_admin:
        messages.error(request, "Bạn không có quyền hủy vé của người khác!")
        return redirect('my-tickets')

    if member.attend_status in ('attending', 'completed', 'present') and not is_admin:
        messages.warning(request, "Vé đã được điểm danh tham dự nên không thể hủy!")
        return redirect('event-ticket', pk=member.pk)

    event_name = member.event.name
    event_obj = member.event
    target_user = member.user
    was_official_seat = member.attend_status != 'waitlist'
    member.delete()

    from events.notifications import create_notification
    create_notification(
        user=target_user,
        title=f"Đã hủy đăng ký: {event_name}",
        message=f"Bạn đã hủy đăng ký tham gia sự kiện \"{event_name}\". Chỗ ngồi đã được hoàn trả cho hệ thống.",
        notif_type='system',
        event=event_obj,
        send_email=False,
    )

    promoted = None
    if was_official_seat:
        promoted = _promote_next_from_waitlist(event_obj)

    if promoted:
        messages.info(
            request,
            f"Đã hủy đăng ký '{event_name}'. Hệ thống đã tự động đôn thành viên '{promoted.user.username}' từ Danh sách chờ lên thay thế!"
        )
    else:
        messages.info(request, f"Đã hủy đăng ký tham gia sự kiện '{event_name}' thành công.")
    return redirect('my-tickets')


class AddEventMemberCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    login_url = 'login'
    model = EventMember
    form_class = EventMemberForm
    template_name = 'events/add_event_member.html'

    def form_valid(self, form):
        form.instance.created_user = self.request.user
        form.instance.updated_user = self.request.user
        return super().form_valid(form)


class JoinEventListView(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventMember
    template_name = 'events/joinevent_list.html'
    context_object_name = 'eventmember'
    paginate_by = 15

    def get_base_queryset(self):
        qs = EventMember.objects.select_related('event', 'user').exclude(attend_status='cancelled').order_by('-id')
        if not self.request.user.is_staff and not self.request.user.is_superuser:
            qs = qs.filter(user=self.request.user)
        event_id = self.request.GET.get('event_id')
        if event_id and str(event_id).isdigit():
            qs = qs.filter(event_id=int(event_id))
        return qs

    def get_queryset(self):
        qs = self.get_base_queryset()
        attend_status = self.request.GET.get('attend_status', '').strip()
        if attend_status:
            if attend_status == 'attending':
                qs = qs.filter(attend_status__in=['attending', 'completed', 'present'])
            else:
                qs = qs.filter(attend_status=attend_status)
        q = self.request.GET.get('q', '').strip()
        if q:
            q_cond = (
                Q(user__username__icontains=q)
                | Q(user__first_name__icontains=q)
                | Q(user__last_name__icontains=q)
                | Q(user__email__icontains=q)
                | Q(event__name__icontains=q)
            )
            resolved = _resolve_member_from_code(q)
            if resolved:
                q_cond = q_cond | Q(pk=resolved.pk)
            qs = qs.filter(q_cond)
        return qs

    def get_context_data(self, **kwargs):
        from events.models import Event
        context = super().get_context_data(**kwargs)
        base_qs = self.get_base_queryset()
        event_id = self.request.GET.get('event_id', '')
        agg = base_qs.aggregate(
            total_c=Count('id'),
            attended_c=Count('id', filter=Q(attend_status__in=['attending', 'completed', 'present'])),
            waiting_c=Count('id', filter=Q(attend_status='waiting')),
            waitlist_c=Count('id', filter=Q(attend_status='waitlist')),
            absent_c=Count('id', filter=Q(attend_status='absent')),
        )
        context['events'] = Event.objects.all().order_by('-start_date', '-id')
        context['selected_event_id'] = int(event_id) if event_id and str(event_id).isdigit() else None
        context['selected_status'] = self.request.GET.get('attend_status', '').strip()
        context['search_q'] = self.request.GET.get('q', '').strip()
        context['total_count'] = agg['total_c'] or 0
        context['attended_count'] = agg['attended_c'] or 0
        context['waiting_count'] = agg['waiting_c'] or 0
        context['waitlist_count'] = agg['waitlist_c'] or 0
        context['absent_count'] = agg['absent_c'] or 0
        rev_agg = base_qs.aggregate(
            paid_sum=Sum('paid_amount', filter=Q(payment_status='paid')),
            unpaid_c=Count('id', filter=Q(event__ticket_price__gt=0, payment_status__in=['unpaid', 'pending_confirm'])),
        )
        paid_rev = int(rev_agg['paid_sum'] or 0)
        context['paid_revenue'] = f"{paid_rev:,}".replace(",", ".")
        context['unpaid_count'] = int(rev_agg['unpaid_c'] or 0)
        return context


class RemoveEventMemberDeleteView(LoginRequiredMixin, DeleteView):
    login_url = 'login'
    model = EventMember
    template_name = 'events/remove_event_member.html'
    success_url = reverse_lazy('join-event-list')

    def get_queryset(self):
        if self.request.user.is_staff or self.request.user.is_superuser:
            return EventMember.objects.all()
        return EventMember.objects.filter(user=self.request.user)

    def form_valid(self, form):
        event_obj = self.object.event
        response = super().form_valid(form)
        _promote_next_from_waitlist(event_obj)
        return response


class EventUserWishListView(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventUserWishList
    template_name = 'events/event_user_wish_list.html'
    context_object_name = 'eventwish'
    paginate_by = 15

    def get_queryset(self):
        qs = EventUserWishList.objects.select_related('event', 'user').order_by('-id')
        if not self.request.user.is_staff and not self.request.user.is_superuser:
            return qs.filter(user=self.request.user)
        return qs


class AddEventUserWishListCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    login_url = 'login'
    model = EventUserWishList
    form_class = EventUserWishListForm
    template_name = 'events/add_event_user_wish.html'

    def form_valid(self, form):
        form.instance.created_user = self.request.user
        form.instance.updated_user = self.request.user
        return super().form_valid(form)


class RemoveEventUserWishDeleteView(LoginRequiredMixin, DeleteView):
    login_url = 'login'
    model = EventUserWishList
    template_name = 'events/remove_event_user_wish.html'
    success_url = reverse_lazy('event-wish-list')

    def get_queryset(self):
        if self.request.user.is_staff or self.request.user.is_superuser:
            return EventUserWishList.objects.all()
        return EventUserWishList.objects.filter(user=self.request.user)


@login_required(login_url='login')
def toggle_event_wishlist(request, pk):
    """Thả tim / Bỏ yêu thích sự kiện chỉ với 1 chạm."""
    from events.models import Event
    event = get_object_or_404(Event, pk=pk)
    wish_obj = EventUserWishList.objects.filter(event=event, user=request.user).first()
    if wish_obj:
        wish_obj.delete()
        wished = False
        msg = f"Đã xóa '{event.name}' khỏi danh sách yêu thích."
    else:
        EventUserWishList.objects.create(
            event=event,
            user=request.user,
            status='active',
            created_user=request.user,
            updated_user=request.user,
        )
        wished = True
        msg = f"Đã thêm '{event.name}' vào danh sách sự kiện yêu thích ❤️"

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'status': 'ok', 'wished': wished, 'message': msg})

    messages.success(request, msg)
    next_url = request.META.get('HTTP_REFERER') or reverse('event-detail', args=[event.pk])
    return redirect(next_url)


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
    return render(request, 'events/event_ticket.html', context)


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
    """
    Cấp Giấy chứng nhận tham gia sự kiện (Certificate of Attendance) chuẩn A4 bảo mật SHA-256.
    """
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
    return render(request, 'events/event_certificate.html', context)


@login_required(login_url='login')
def my_tickets(request):
    tickets = (
        EventMember.objects.filter(user=request.user)
        .exclude(attend_status='cancelled')
        .select_related('event', 'event__category', 'event__eventimage')
        .order_by('-created_date', '-id')
    )
    return render(request, 'events/my_tickets.html', {'tickets': tickets})


@login_required(login_url='login')
def self_checkin_gps(request, pk):
    """
    Check-in Chống gian lận (GPS Geofencing <= 200m + Kiểm tra Khung giờ Check-in 60 phút).
    """
    member = get_object_or_404(EventMember.objects.select_related('event', 'user'), pk=pk)
    is_admin = request.user.is_staff or request.user.is_superuser
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    if member.user != request.user and not is_admin:
        err_msg = "❌ Bạn chỉ có thể tự điểm danh GPS cho vé của chính mình!"
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
        messages.error(request, err_msg)
        return redirect('my-tickets')

    if member.attend_status == 'waitlist':
        err_msg = "❌ Bạn đang trong Danh sách chờ (Waitlist), chưa có vé chính thức để điểm danh!"
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
        messages.error(request, err_msg)
        return redirect('event-ticket', pk=member.pk)

    if member.attend_status == 'absent':
        err_msg = f"❌ Vé #{member.ticket_code} đã bị khóa do đánh dấu VẮNG MẶT!"
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
        messages.error(request, err_msg)
        return redirect('event-ticket', pk=member.pk)

    if not member.is_payment_settled:
        err_msg = f"💳 Vé #{member.ticket_code} chưa hoàn tất lệ phí ({member.event.ticket_price_display})! Vui lòng thanh toán và chờ Quản lý xác nhận."
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'unpaid'}, status=400)
        messages.error(request, err_msg)
        return redirect('event-ticket', pk=member.pk)

    if member.is_checked_in:
        msg = f"✅ Vé #{member.ticket_code} đã được điểm danh trước đó!"
        if is_ajax:
            return JsonResponse({'status': 'ok', 'message': msg})
        messages.info(request, msg)
        return redirect('event-ticket', pk=member.pk)

    bypass_time = request.POST.get('bypass_time_window') == '1'
    is_window_open, window_msg = member.event.check_checkin_time_window()
    if not is_window_open and not bypass_time:
        err_msg = f"⏰ Chưa thể Check-in: {window_msg}"
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'time_window'}, status=400)
        messages.error(request, err_msg)
        return redirect('event-ticket', pk=member.pk)

    lat_raw = request.POST.get('lat') or request.GET.get('lat')
    lng_raw = request.POST.get('lng') or request.GET.get('lng')
    try:
        user_lat = float(str(lat_raw).replace(',', '.'))
        user_lng = float(str(lng_raw).replace(',', '.'))
    except (TypeError, ValueError):
        err_msg = "📍 Không lấy được tọa độ GPS từ thiết bị! Vui lòng bật định vị (Location) để điểm danh."
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'no_gps'}, status=400)
        messages.error(request, err_msg)
        return redirect('event-ticket', pk=member.pk)

    distance_m = member.event.distance_meters_from(user_lat, user_lng)
    max_radius_m = 200.0
    if distance_m > max_radius_m:
        err_msg = (
            f"❌ Gian lận vị trí bị chặn! Tọa độ GPS hiện tại của bạn cách địa điểm tổ chức "
            f"{distance_m:.1f}m (vượt quá bán kính cho phép tối đa {int(max_radius_m)}m)."
        )
        if is_ajax:
            return JsonResponse({
                'status': 'error',
                'message': err_msg,
                'reason': 'geofence',
                'distance_m': distance_m,
                'max_radius_m': max_radius_m,
            }, status=400)
        messages.error(request, err_msg)
        return redirect('event-ticket', pk=member.pk)

    member.attend_status = 'attending'
    member.updated_user = request.user
    member.save()
    points_delta = _award_or_revoke_event_points(member, request.user, revoke=False)

    from events.notifications import create_notification
    pts_note = f" Bạn nhận được +{points_delta} điểm thưởng!" if points_delta > 0 else ""
    create_notification(
        user=member.user,
        title=f"📍 Điểm danh GPS thành công: {member.event.name}",
        message=(
            f"Bạn đã xác thực vị trí GPS ({distance_m:.1f}m ≤ 200m) và điểm danh sự kiện "
            f"\"{member.event.name}\" thành công. Mã vé: {member.ticket_code}.{pts_note}"
        ),
        notif_type='checkin',
        event=member.event,
        link=f'/events/certificate/{member.pk}/',
    )

    ok_msg = (
        f"✅ Điểm danh GPS chống gian lận thành công! "
        f"Khoảng cách xác thực: {distance_m:.1f}m (≤ 200m). "
        f"{f'Đã cộng +{points_delta} xu thưởng!' if points_delta > 0 else ''}"
    )
    if is_ajax:
        return JsonResponse({
            'status': 'ok',
            'message': ok_msg,
            'distance_m': distance_m,
            'points_delta': points_delta,
        })
    messages.success(request, ok_msg)
    return redirect('event-ticket', pk=member.pk)


@login_required(login_url='login')
def checkin_view(request):
    """
    Cổng Điểm danh QR dành cho Quản trị viên / Ban tổ chức (/events/checkin/).
    """
    from events.models import Event
    event_id = request.GET.get('event_id') or request.POST.get('event_id')
    search_ticket = request.GET.get('ticket', '').strip()
    is_admin = request.user.is_staff or request.user.is_superuser
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    if not is_admin:
        err_msg = "❌ Chỉ Quản trị viên / Ban tổ chức mới có quyền truy cập cổng Điểm danh QR!"
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
        messages.error(request, err_msg)
        return redirect('my-tickets')

    if request.method == 'POST':
        action = request.POST.get('action', 'checkin')
        member_id = request.POST.get('member_id')
        code_input = request.POST.get('ticket_code', '').strip()
        next_url = request.POST.get('next', '').strip()

        if action == 'mark_all_waiting_absent':
            if not is_admin:
                err_msg = "❌ Chỉ Quản trị viên (Admin) mới có quyền đánh dấu vắng mặt hàng loạt!"
                if is_ajax:
                    return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
                messages.error(request, err_msg)
                return redirect(next_url or 'event-checkin')

            waiting_qs = EventMember.objects.filter(attend_status='waiting')
            if event_id and str(event_id).isdigit():
                waiting_qs = waiting_qs.filter(event_id=int(event_id))
            updated_count = waiting_qs.update(attend_status='absent')
            ok_msg = f"⚠️ Đã đánh dấu VẮNG MẶT cho {updated_count} thành viên chưa điểm danh!"
            if is_ajax:
                stats = _compute_checkin_stats(request.user, is_admin, event_id=event_id)
                return JsonResponse({'status': 'ok', 'message': ok_msg, 'stats': stats})
            messages.warning(request, ok_msg)
            if next_url:
                return redirect(next_url)
            return redirect(f"{request.path}?event_id={event_id}" if event_id else request.path)

        target_member = None
        if member_id and str(member_id).isdigit():
            target_member = EventMember.objects.select_related('event', 'user').filter(pk=int(member_id)).first()
        elif code_input:
            target_member = _resolve_member_from_code(code_input)

        if not target_member:
            err_msg = "Không tìm thấy mã vé hoặc thành viên hợp lệ!"
            if is_ajax:
                return JsonResponse({'status': 'error', 'message': err_msg}, status=404)
            messages.error(request, err_msg)
        else:
            if not is_admin and target_member.user != request.user:
                err_msg = "❌ Bạn chỉ có thể điểm danh vé cho chính tài khoản của bạn!"
                if is_ajax:
                    return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
                messages.error(request, err_msg)
                return redirect('event-checkin')

            was_checked_in = target_member.attend_status in ('attending', 'completed', 'present')
            points_delta = 0

            if action == 'cancel_checkin':
                if not is_admin:
                    err_msg = "❌ Chỉ Quản trị viên (Admin) mới có thể đặt lại trạng thái chờ!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
                    messages.error(request, err_msg)
                    return redirect('event-checkin')

                target_member.attend_status = 'waiting'
                target_member.updated_user = request.user
                target_member.save()
                if was_checked_in:
                    points_delta = _award_or_revoke_event_points(target_member, request.user, revoke=True)
                ok_msg = f"Đã chuyển về trạng thái Chờ điểm danh cho: {target_member.user.get_full_name() or target_member.user.username}"
                if not is_ajax:
                    messages.info(request, ok_msg)

            elif action == 'mark_absent':
                if not is_admin:
                    err_msg = "❌ Chỉ Quản trị viên (Admin) mới có thể đánh dấu vắng mặt!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
                    messages.error(request, err_msg)
                    return redirect('event-checkin')

                target_member.attend_status = 'absent'
                target_member.updated_user = request.user
                target_member.save()
                if was_checked_in:
                    points_delta = _award_or_revoke_event_points(target_member, request.user, revoke=True)
                ok_msg = f"⚠️ Đã đánh dấu VẮNG MẶT cho: {target_member.user.get_full_name() or target_member.user.username} (Vé #{target_member.ticket_code})"
                if not is_ajax:
                    messages.warning(request, ok_msg)

            elif action == 'confirm_payment':
                if not is_admin:
                    err_msg = "❌ Chỉ Quản trị viên (Admin) mới có thể xác nhận thu lệ phí!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
                    messages.error(request, err_msg)
                    return redirect('event-checkin')
                _, ok_msg = _apply_member_payment_status(target_member, 'confirm_payment', request.user)
                if not is_ajax:
                    messages.success(request, ok_msg)

            elif action == 'revoke_payment':
                if not is_admin:
                    err_msg = "❌ Chỉ Quản trị viên (Admin) mới có thể hoàn tác trạng thái thu phí!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=403)
                    messages.error(request, err_msg)
                    return redirect('event-checkin')
                _, ok_msg = _apply_member_payment_status(target_member, 'revoke_payment', request.user)
                if not is_ajax:
                    messages.info(request, ok_msg)

            else:
                allow_override = request.POST.get('allow_override') == '1'
                if target_member.attend_status == 'absent' and not allow_override:
                    err_msg = (
                        f"❌ Vé #{target_member.ticket_code} ({target_member.user.get_full_name() or target_member.user.username}) "
                        f"đã bị vô hiệu hóa do chốt VẮNG MẶT! Không thể quét QR điểm danh."
                    )
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
                    messages.error(request, err_msg)
                    if next_url:
                        return redirect(next_url)
                    return redirect(f"{request.path}?event_id={target_member.event.id}")

                if target_member.attend_status == 'cancelled':
                    err_msg = f"❌ Vé #{target_member.ticket_code} đã bị hủy đăng ký, không còn hiệu lực điểm danh!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
                    messages.error(request, err_msg)
                    if next_url:
                        return redirect(next_url)
                    return redirect(f"{request.path}?event_id={target_member.event.id}")

                if target_member.attend_status == 'waitlist':
                    err_msg = f"❌ Vé #{target_member.ticket_code} vẫn đang trong Danh sách chờ (Waitlist), chưa có suất chính thức để quét QR!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
                    messages.error(request, err_msg)
                    if next_url:
                        return redirect(next_url)
                    return redirect(f"{request.path}?event_id={target_member.event.id}")

                if not target_member.is_payment_settled and request.POST.get('allow_unpaid') != '1':
                    err_msg = (
                        f"💳 Vé #{target_member.ticket_code} ({target_member.user.get_full_name() or target_member.user.username}) "
                        f"chưa hoàn tất lệ phí ({target_member.event.ticket_price_display})! "
                        f"Vui lòng bấm 'Thu phí' để xác nhận đã đóng tiền trước khi quét QR điểm danh."
                    )
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'unpaid'}, status=400)
                    messages.error(request, err_msg)
                    if next_url:
                        return redirect(next_url)
                    return redirect(f"{request.path}?event_id={target_member.event.id}")

                if request.POST.get('enforce_time_window') == '1':
                    is_open, win_msg = target_member.event.check_checkin_time_window()
                    if not is_open:
                        err_msg = f"⏰ Quét QR bị từ chối: {win_msg}"
                        if is_ajax:
                            return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'time_window'}, status=400)
                        messages.error(request, err_msg)
                        return redirect(f"{request.path}?event_id={target_member.event.id}")

                verified_dist_m = None
                lat_in = request.POST.get('lat')
                lng_in = request.POST.get('lng')
                if lat_in and lng_in:
                    try:
                        u_lat = float(str(lat_in).replace(',', '.'))
                        u_lng = float(str(lng_in).replace(',', '.'))
                        dist_m = target_member.event.distance_meters_from(u_lat, u_lng)
                        if dist_m > 200.0:
                            err_msg = (
                                f"❌ Quét QR bị chặn do sai vị trí GPS! Thiết bị quét cách hội trường "
                                f"{dist_m:.1f}m (vượt quá bán kính cho phép ≤ 200m)."
                            )
                            if is_ajax:
                                return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'geofence', 'distance_m': dist_m}, status=400)
                            messages.error(request, err_msg)
                            return redirect(f"{request.path}?event_id={target_member.event.id}")
                        verified_dist_m = dist_m
                    except (TypeError, ValueError):
                        pass

                target_member.attend_status = 'attending'
                target_member.updated_user = request.user
                target_member.save()

                if not was_checked_in:
                    points_delta = _award_or_revoke_event_points(target_member, request.user, revoke=False)
                    from events.notifications import create_notification
                    pts_note = f" Bạn nhận được +{points_delta} điểm thưởng!" if points_delta > 0 else ""
                    gps_note = f" (GPS Haversine: {verified_dist_m:.1f}m ≤ 200m)" if verified_dist_m is not None else ""
                    create_notification(
                        user=target_member.user,
                        title=f"Điểm danh thành công: {target_member.event.name}",
                        message=(
                            f"Bạn đã điểm danh sự kiện \"{target_member.event.name}\" thành công{gps_note}. "
                            f"Mã vé: {target_member.ticket_code}.{pts_note}"
                        ),
                        notif_type='checkin',
                        event=target_member.event,
                        link=f'/events/certificate/{target_member.pk}/',
                    )
                pts_str = f" (+{points_delta} điểm thưởng)" if points_delta > 0 else ""
                member_name = target_member.user.get_full_name() or target_member.user.username
                if verified_dist_m is not None:
                    ok_msg = (
                        f"✅ Điểm danh GPS chống gian lận thành công! "
                        f"Khoảng cách xác thực Haversine: {verified_dist_m:.1f}m (≤ 200m) • "
                        f"{member_name} - Vé #{target_member.ticket_code}{pts_str}"
                    )
                else:
                    ok_msg = (
                        f"✅ Điểm danh thành công! "
                        f"{member_name} - Vé #{target_member.ticket_code}{pts_str}"
                    )
                if not is_ajax:
                    messages.success(request, ok_msg)

            if is_ajax:
                stats = _compute_checkin_stats(request.user, is_admin, event_id=event_id)
                return JsonResponse({
                    'status': 'ok',
                    'message': ok_msg,
                    'member': {
                        'id': target_member.id,
                        'ticket_code': target_member.ticket_code,
                        'full_name': target_member.user.get_full_name() or target_member.user.username,
                        'username': target_member.user.username,
                        'event_name': target_member.event.name,
                        'attend_status': target_member.attend_status,
                        'payment_status': target_member.payment_status,
                        'is_payment_settled': target_member.is_payment_settled,
                        'ticket_price_display': target_member.event.ticket_price_display,
                        'points_delta': points_delta,
                    },
                    'stats': stats,
                })

            if next_url:
                return redirect(next_url)
            return redirect(f"{request.path}?event_id={target_member.event.id}" if target_member else request.path)

    scanned_member = None
    if search_ticket:
        scanned_member = _resolve_member_from_code(search_ticket)
        if scanned_member and not is_admin and scanned_member.user != request.user:
            scanned_member = None
            messages.error(request, "❌ Bạn không thể quét hoặc điểm danh vé của tài khoản khác.")

    if is_admin:
        queryset = EventMember.objects.select_related('event', 'user').exclude(attend_status='cancelled')
        events = Event.objects.all().order_by('-start_date', '-id')
    else:
        queryset = EventMember.objects.select_related('event', 'user').filter(user=request.user).exclude(attend_status='cancelled')
        events = Event.objects.filter(eventmember__user=request.user).distinct()

    if event_id and str(event_id).isdigit():
        queryset = queryset.filter(event_id=int(event_id))

    # Hỗ trợ lọc trạng thái & tìm kiếm nhanh cho sự kiện đông người tham gia (500 - 5000+ người)
    member_query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('attend_status', '').strip()
    if status_filter:
        if status_filter == 'attending':
            queryset = queryset.filter(attend_status__in=['attending', 'completed', 'present'])
        else:
            queryset = queryset.filter(attend_status=status_filter)

    if member_query:
        q_cond = (
            Q(user__username__icontains=member_query)
            | Q(user__first_name__icontains=member_query)
            | Q(user__last_name__icontains=member_query)
            | Q(user__email__icontains=member_query)
            | Q(event__name__icontains=member_query)
        )
        resolved_m = _resolve_member_from_code(member_query)
        if resolved_m:
            q_cond = q_cond | Q(pk=resolved_m.pk)
        queryset = queryset.filter(q_cond)

    ordered_qs = queryset.order_by('-id')
    paginator = Paginator(ordered_qs, 30)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    stats = _compute_checkin_stats(request.user, is_admin, event_id=event_id)

    context = {
        'event_members': page_obj,
        'page_obj': page_obj,
        'filtered_count': paginator.count,
        'member_query': member_query,
        'status_filter': status_filter,
        'events': events,
        'selected_event_id': int(event_id) if event_id and str(event_id).isdigit() else None,
        'scanned_member': scanned_member,
        'search_ticket': search_ticket,
        'total_registered': stats['total_registered'],
        'total_attended': stats['total_attended'],
        'total_waiting': stats['total_waiting'],
        'total_absent': stats['total_absent'],
        'total_waitlist': stats['total_waitlist'],
        'attendance_rate': stats['attendance_rate'],
        'is_admin': is_admin,
    }
    return render(request, 'events/checkin.html', context)


class AbsenseUserList(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventMember
    template_name = 'events/absense_user_list.html'
    context_object_name = 'absenseuser'
    paginate_by = 15

    def get_queryset(self):
        qs = EventMember.objects.select_related('event', 'user').filter(attend_status='absent').order_by('-id')
        if not self.request.user.is_staff and not self.request.user.is_superuser:
            qs = qs.filter(user=self.request.user)
        event_id = self.request.GET.get('event_id')
        if event_id and str(event_id).isdigit():
            qs = qs.filter(event_id=int(event_id))
        return qs

    def get_context_data(self, **kwargs):
        from events.models import Event
        context = super().get_context_data(**kwargs)
        event_id = self.request.GET.get('event_id', '')
        context['events'] = Event.objects.all().order_by('-start_date', '-id')
        context['selected_event_id'] = int(event_id) if event_id and str(event_id).isdigit() else None
        return context


class CompleteEventUserList(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventMember
    template_name = 'events/complete_event_user_list.html'
    context_object_name = 'completeuser'
    paginate_by = 15

    def get_queryset(self):
        qs = EventMember.objects.select_related('event', 'user').filter(
            Q(attend_status__iexact='completed') |
            Q(attend_status__iexact='attending') |
            Q(attend_status__iexact='present') |
            Q(attend_status__icontains='hoàn thành') |
            Q(attend_status__icontains='điểm danh') |
            Q(status__iexact='completed') |
            Q(event__status__iexact='completed') |
            Q(event__status__iexact='time out') |
            Q(event__end_date__lte=date.today())
        ).distinct().order_by('-id')
        if not self.request.user.is_staff and not self.request.user.is_superuser:
            qs = qs.filter(user=self.request.user)
        return qs

