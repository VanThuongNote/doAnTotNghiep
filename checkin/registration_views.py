"""
Views quản lý Đăng ký tham gia 1 chạm, Hủy đăng ký, Hàng đợi FIFO
và Danh sách quản lý người tham dự (hỗ trợ phân trang & tìm kiếm Server).
"""

from django.views.generic import ListView, CreateView, DeleteView
from django.urls import reverse_lazy
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Q, Count, Sum

from .models import EventMember
from .forms import EventMemberForm
from .helpers import _promote_next_from_waitlist, _resolve_member_from_code
from categories.views import AdminRequiredMixin


@login_required(login_url='login')
def join_event_direct(request, pk):
    """
    Đăng ký tham gia sự kiện 1 chạm và phát vé QR:
    - Bọc khóa giao dịch (transaction.atomic + select_for_update) để chịu tải hàng trăm người đăng ký cùng lúc.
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
    template_name = 'checkin/add_event_member.html'

    def form_valid(self, form):
        form.instance.created_user = self.request.user
        form.instance.updated_user = self.request.user
        return super().form_valid(form)


class JoinEventListView(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = EventMember
    template_name = 'checkin/joinevent_list.html'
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
    template_name = 'checkin/remove_event_member.html'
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

