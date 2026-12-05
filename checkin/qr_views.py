"""
Views xử lý Cổng Quét QR Điểm danh chống gian lận, Tự điểm danh GPS (Geofencing <= 200m),
Danh sách vắng mặt và Danh sách sự kiện đã tham gia hoàn tất.
"""

from datetime import date

from django.views.generic import ListView
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Q

from .models import EventMember
from .helpers import _resolve_member_from_code, _compute_checkin_stats
from .ticket_views import _apply_member_payment_status
from rewards.views import _award_or_revoke_event_points


@login_required(login_url='login')
def self_checkin_gps(request, pk):
    """Check-in Chống gian lận (GPS Geofencing <= 200m + Kiểm tra Khung giờ Check-in 60 phút)."""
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
    """Cổng Điểm danh QR dành cho Quản trị viên / Ban tổ chức (/events/checkin/)."""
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
            was_checked_in = target_member.attend_status in ('attending', 'completed', 'present')
            points_delta = 0

            if action == 'cancel_checkin':
                target_member.attend_status = 'waiting'
                target_member.updated_user = request.user
                target_member.save()
                if was_checked_in:
                    points_delta = _award_or_revoke_event_points(target_member, request.user, revoke=True)
                ok_msg = f"Đã chuyển về trạng thái Chờ điểm danh cho: {target_member.user.get_full_name() or target_member.user.username}"
                if not is_ajax:
                    messages.info(request, ok_msg)

            elif action == 'mark_absent':
                target_member.attend_status = 'absent'
                target_member.updated_user = request.user
                target_member.save()
                if was_checked_in:
                    points_delta = _award_or_revoke_event_points(target_member, request.user, revoke=True)
                ok_msg = f"⚠️ Đã đánh dấu VẮNG MẶT cho: {target_member.user.get_full_name() or target_member.user.username} (Vé #{target_member.ticket_code})"
                if not is_ajax:
                    messages.warning(request, ok_msg)

            elif action == 'confirm_payment':
                _, ok_msg = _apply_member_payment_status(target_member, 'confirm_payment', request.user)
                if not is_ajax:
                    messages.success(request, ok_msg)

            elif action == 'revoke_payment':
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
                    return redirect(next_url or f"{request.path}?event_id={target_member.event.id}")

                if target_member.attend_status == 'cancelled':
                    err_msg = f"❌ Vé #{target_member.ticket_code} đã bị hủy đăng ký, không còn hiệu lực điểm danh!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
                    messages.error(request, err_msg)
                    return redirect(next_url or f"{request.path}?event_id={target_member.event.id}")

                if target_member.attend_status == 'waitlist':
                    err_msg = f"❌ Vé #{target_member.ticket_code} vẫn đang trong Danh sách chờ (Waitlist), chưa có suất chính thức để quét QR!"
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
                    messages.error(request, err_msg)
                    return redirect(next_url or f"{request.path}?event_id={target_member.event.id}")

                if not target_member.is_payment_settled and request.POST.get('allow_unpaid') != '1':
                    err_msg = (
                        f"💳 Vé #{target_member.ticket_code} ({target_member.user.get_full_name() or target_member.user.username}) "
                        f"chưa hoàn tất lệ phí ({target_member.event.ticket_price_display})! "
                        f"Vui lòng bấm 'Thu phí' để xác nhận đã đóng tiền trước khi quét QR điểm danh."
                    )
                    if is_ajax:
                        return JsonResponse({'status': 'error', 'message': err_msg, 'reason': 'unpaid'}, status=400)
                    messages.error(request, err_msg)
                    return redirect(next_url or f"{request.path}?event_id={target_member.event.id}")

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

    queryset = EventMember.objects.select_related('event', 'user').exclude(attend_status='cancelled')
    events = Event.objects.all().order_by('-start_date', '-id')

    if event_id and str(event_id).isdigit():
        queryset = queryset.filter(event_id=int(event_id))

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
    return render(request, 'checkin/checkin.html', context)


class AbsenseUserList(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventMember
    template_name = 'checkin/absense_user_list.html'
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
    template_name = 'checkin/complete_event_user_list.html'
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

