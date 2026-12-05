"""
Views của thư mục Quản lý Sự kiện (events/views.py):
- Xử lý trực tiếp các chức năng Sự kiện: Tạo, Sửa, Xóa, Chi tiết, Tìm kiếm, Lịch FullCalendar,
  Bản đồ GIS 3 lớp, Đánh giá sao, Xuất lịch (.ics) và Xuất báo cáo Excel (.xlsx).
- Các nhóm chức năng khác được tách ra các thư mục riêng biệt:
  + categories/views.py : Quản lý Danh mục Sự kiện
  + checkin/views.py    : Đăng ký vé, Hàng đợi FIFO, Vé QR, Điểm danh chống gian lận & Chứng nhận A4
  + rewards/views.py    : Điểm thưởng rèn luyện (UserCoin) & Bảng vinh danh Top 3
"""

from datetime import date, datetime, timedelta
import io
import json
from urllib.parse import quote

from django.views.generic import ListView, CreateView, UpdateView, DetailView, DeleteView
from django.conf import settings
from django.urls import reverse, reverse_lazy
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q, Count

from .models import (
    EventCategory,
    Event,
    EventMember,
    EventUserWishList,
    EventImage,
    EventAgenda,
    EventFeedback,
)
from .forms import (
    EventForm,
    EventImageForm,
    EventAgendaForm,
    EventCreateMultiForm,
    EventFeedbackForm,
)
from categories.views import (
    AdminRequiredMixin,
    admin_required,
    EventCategoryListView,
    EventCategoryCreateView,
    EventCategoryUpdateView,
    EventCategoryDeleteView,
    search_event_category,
)
from checkin.views import (
    _promote_next_from_waitlist,
    join_event_direct,
    cancel_event_registration,
    AddEventMemberCreateView,
    JoinEventListView,
    RemoveEventMemberDeleteView,
    EventUserWishListView,
    AddEventUserWishListCreateView,
    RemoveEventUserWishDeleteView,
    toggle_event_wishlist,
    _resolve_member_from_code,
    _compute_checkin_stats,
    event_ticket,
    event_certificate,
    my_tickets,
    self_checkin_gps,
    checkin_view,
    AbsenseUserList,
    CompleteEventUserList,
)
from rewards.views import (
    _award_or_revoke_event_points,
    CreateUserMark,
    UserMarkList,
)


def _build_google_calendar_url(event: Event) -> str:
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


class EventCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    login_url = 'login'
    form_class = EventCreateMultiForm
    template_name = 'events/create_event.html'
    success_url = reverse_lazy('event-list')

    def form_valid(self, form):
        evt = form['event'].save(commit=False)
        evt.created_user = self.request.user
        evt.updated_user = self.request.user
        evt.save()

        image_form = form['event_image']
        if image_form.cleaned_data.get('image'):
            event_image = image_form.save(commit=False)
            event_image.event = evt
            event_image.save()

        agenda_form = form['event_agenda']
        if agenda_form.cleaned_data.get('session_name'):
            event_agenda = agenda_form.save(commit=False)
            event_agenda.event = evt
            event_agenda.save()

        self.object = evt
        messages.success(self.request, f"Đã tạo sự kiện '{evt.name}' thành công!")
        return redirect(self.get_success_url())

    def form_invalid(self, form):
        error_details = []
        for subform in form.forms.values():
            for field_name, errs in subform.errors.items():
                label = subform.fields[field_name].label if field_name in subform.fields else field_name
                for err in errs:
                    error_details.append(f"{label}: {err}")
        if error_details:
            messages.error(self.request, "Không thể tạo sự kiện — " + " | ".join(error_details))
        else:
            messages.error(
                self.request,
                "Không thể tạo sự kiện. Vui lòng kiểm tra lại các trường thông tin bị lỗi bên dưới.",
            )
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['ctg'] = EventCategory.objects.all()
        context['mapbox_key'] = getattr(settings, 'MAPBOX_KEY', '')
        return context


class EventListView(ListView):
    """Công khai danh sách sự kiện để người dùng xem trước mà không cần đăng nhập."""
    model = Event
    template_name = 'events/event_list.html'
    context_object_name = 'events'
    paginate_by = 12

    def get_queryset(self):
        return (
            Event.objects.select_related('category', 'organizer', 'eventimage')
            .annotate(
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
            .order_by('-start_date', '-id')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            context['wished_event_ids'] = set(
                EventUserWishList.objects.filter(user=self.request.user).values_list('event_id', flat=True)
            )
            context['joined_event_ids'] = set(
                EventMember.objects.filter(user=self.request.user)
                .exclude(attend_status__in=['cancelled', 'waitlist'])
                .values_list('event_id', flat=True)
            )
            context['waitlist_event_ids'] = set(
                EventMember.objects.filter(user=self.request.user, attend_status='waitlist')
                .values_list('event_id', flat=True)
            )
        else:
            context['wished_event_ids'] = set()
            context['joined_event_ids'] = set()
            context['waitlist_event_ids'] = set()
        return context


class EventUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    login_url = 'login'
    model = Event
    form_class = EventForm
    template_name = 'events/edit_event.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        event_image_instance = EventImage.objects.filter(event=self.object).first()
        event_agenda_instance = EventAgenda.objects.filter(event=self.object).first()
        if self.request.POST:
            context['image_form'] = EventImageForm(
                self.request.POST, self.request.FILES, instance=event_image_instance, prefix='img'
            )
            context['agenda_form'] = EventAgendaForm(
                self.request.POST, instance=event_agenda_instance, prefix='agd'
            )
        else:
            context['image_form'] = EventImageForm(instance=event_image_instance, prefix='img')
            context['agenda_form'] = EventAgendaForm(instance=event_agenda_instance, prefix='agd')
        return context

    def form_valid(self, form):
        form.instance.updated_user = self.request.user
        response = super().form_valid(form)

        event_image_instance = EventImage.objects.filter(event=self.object).first()
        if 'img-image' in self.request.FILES:
            img_form = EventImageForm(
                self.request.POST, self.request.FILES, instance=event_image_instance, prefix='img'
            )
            if img_form.is_valid():
                img_obj = img_form.save(commit=False)
                img_obj.event = self.object
                img_obj.save()

        if any(k.startswith('agd-') for k in self.request.POST.keys()):
            event_agenda_instance = EventAgenda.objects.filter(event=self.object).first()
            agenda_form = EventAgendaForm(self.request.POST, instance=event_agenda_instance, prefix='agd')
            if agenda_form.is_valid():
                agd_obj = agenda_form.save(commit=False)
                agd_obj.event = self.object
                agd_obj.save()

        messages.success(self.request, f"Đã cập nhật sự kiện '{self.object.name}' thành công!")
        return response


class EventDetailView(DetailView):
    """Công khai chi tiết sự kiện; khi người dùng thích và bấm Đăng ký mới yêu cầu đăng nhập."""
    model = Event
    template_name = 'events/event_detail.html'
    context_object_name = 'event'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        event = self.object
        user = self.request.user

        if user.is_authenticated:
            user_member = EventMember.objects.filter(
                event=event, user=user
            ).exclude(attend_status='cancelled').first()
            is_wished = EventUserWishList.objects.filter(event=event, user=user).exists()
            user_fb = EventFeedback.objects.filter(event=event, user=user).first()
        else:
            user_member = None
            is_wished = False
            user_fb = None

        context['agendas'] = EventAgenda.objects.filter(event=event)
        context['user_member'] = user_member
        context['is_joined'] = user_member is not None and user_member.attend_status != 'waitlist'
        context['is_waitlisted'] = user_member is not None and user_member.attend_status == 'waitlist'
        context['is_wished'] = is_wished
        context['feedbacks'] = EventFeedback.objects.filter(event=event).select_related('user')
        context['user_feedback'] = user_fb
        context['feedback_form'] = EventFeedbackForm(instance=user_fb)
        context['google_calendar_url'] = _build_google_calendar_url(event)
        return context


class EventDeleteView(LoginRequiredMixin, AdminRequiredMixin, DeleteView):
    login_url = 'login'
    model = Event
    template_name = 'events/delete_event.html'
    success_url = reverse_lazy('event-list')


class UpdateEventStatusView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    login_url = 'login'
    model = Event
    fields = ['status']
    template_name = 'events/update_event_status.html'

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"✅ Đã cập nhật trạng thái sự kiện '{self.object.name}' thành công!")
        if self.object.status in ['completed', 'time out']:
            return redirect('complete-event')
        return response


class CompleteEventList(LoginRequiredMixin, ListView):
    login_url = 'login'
    model = Event
    template_name = 'events/complete_event_list.html'
    context_object_name = 'events'
    paginate_by = 12

    def get_queryset(self):
        return Event.objects.filter(
            Q(status__iexact='completed') |
            Q(status__iexact='time out') |
            Q(status__icontains='hoàn thành') |
            Q(end_date__lte=date.today()) |
            Q(eventmember__attend_status__in=['completed', 'attending', 'present'])
        ).distinct().order_by('-id')


def search_event(request):
    data = (request.POST.get('search') or request.GET.get('search') or '').strip()
    base_qs = Event.objects.select_related('category', 'organizer', 'eventimage').annotate(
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
    if data:
        events = base_qs.filter(
            Q(name__icontains=data)
            | Q(venue__icontains=data)
            | Q(organizer_name__icontains=data)
            | Q(category__name__icontains=data)
            | Q(job_category__name__icontains=data)
            | Q(description__icontains=data)
        ).distinct().order_by('-start_date', '-id')
    else:
        events = base_qs.order_by('-start_date', '-id')

    if request.user.is_authenticated:
        wished_ids = set(
            EventUserWishList.objects.filter(user=request.user).values_list('event_id', flat=True)
        )
        joined_ids = set(
            EventMember.objects.filter(user=request.user)
            .exclude(attend_status__in=['cancelled', 'waitlist'])
            .values_list('event_id', flat=True)
        )
        waitlist_ids = set(
            EventMember.objects.filter(user=request.user, attend_status='waitlist')
            .values_list('event_id', flat=True)
        )
    else:
        wished_ids = set()
        joined_ids = set()
        waitlist_ids = set()

    return render(request, 'events/event_list.html', {
        'events': events,
        'search_query': data,
        'wished_event_ids': wished_ids,
        'joined_event_ids': joined_ids,
        'waitlist_event_ids': waitlist_ids,
    })


@login_required(login_url='login')
def export_event_members_excel(request):
    """Xuất danh sách người đăng ký & điểm danh ra file Excel (.xlsx) phục vụ báo cáo."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    event_id = request.GET.get('event_id')
    is_admin = request.user.is_staff or request.user.is_superuser

    if is_admin:
        qs = EventMember.objects.select_related('event', 'event__category', 'user').all().order_by('event_id', 'id')
    else:
        qs = EventMember.objects.select_related('event', 'event__category', 'user').filter(user=request.user).order_by('-id')

    selected_event = None
    if event_id and str(event_id).isdigit():
        selected_event = Event.objects.filter(pk=int(event_id)).first()
        qs = qs.filter(event_id=int(event_id))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Danh sach diem danh"

    title_font = Font(name='Arial', size=14, bold=True, color='FFFFFF')
    title_fill = PatternFill(start_color='4F46E5', end_color='4F46E5', fill_type='solid')
    header_font = Font(name='Arial', size=11, bold=True, color='1E293B')
    header_fill = PatternFill(start_color='E0E7FF', end_color='E0E7FF', fill_type='solid')
    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1'),
    )

    ws.merge_cells('A1:L1')
    report_title = (
        f"BÁO CÁO DANH SÁCH ĐĂNG KÝ, LỆ PHÍ & ĐIỂM DANH - {selected_event.name.upper()}"
        if selected_event
        else "BÁO CÁO TỔNG HỢP DANH SÁCH ĐĂNG KÝ, LỆ PHÍ & ĐIỂM DANH SỰ KIỆN"
    )
    ws['A1'] = report_title
    ws['A1'].font = title_font
    ws['A1'].fill = title_fill
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 30

    ws.merge_cells('A2:L2')
    ws['A2'] = f"Ngày xuất báo cáo: {datetime.now().strftime('%d/%m/%Y %H:%M')} | Người xuất: {request.user.get_full_name() or request.user.username}"
    ws['A2'].font = Font(name='Arial', size=10, italic=True, color='475569')
    ws['A2'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[2].height = 20

    headers = [
        'STT', 'Mã Vé', 'Họ và Tên', 'Tài khoản', 'Email',
        'Sự kiện', 'Danh mục', 'Ngày bắt đầu', 'Lệ phí vé (VNĐ)', 'Thanh toán', 'Trạng thái điểm danh', 'Ngày đăng ký'
    ]
    ws.append([])
    ws.append(headers)
    ws.row_dimensions[4].height = 24

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    status_map = {
        'waiting': 'Chờ điểm danh',
        'waitlist': 'Danh sách chờ',
        'attending': 'Đã điểm danh',
        'completed': 'Hoàn thành',
        'present': 'Đã điểm danh',
        'absent': 'Vắng mặt',
        'cancelled': 'Đã hủy',
    }
    pay_map = {
        'free': 'Miễn phí',
        'unpaid': 'Chờ thanh toán',
        'pending_confirm': 'Chờ xác nhận CK',
        'paid': 'Đã thanh toán',
    }

    for idx, m in enumerate(qs, start=1):
        fee_val = int(m.paid_amount or m.event.ticket_price or 0) if m.payment_status == 'paid' else int(m.event.ticket_price or 0)
        row_data = [
            idx,
            m.ticket_code,
            m.user.get_full_name() or m.user.username,
            m.user.username,
            m.user.email or '',
            m.event.name,
            m.event.category.name if m.event.category else '',
            m.event.start_date.strftime('%d/%m/%Y') if m.event.start_date else '',
            fee_val,
            pay_map.get(m.payment_status, 'Miễn phí' if m.event.is_free else 'Chờ thanh toán'),
            status_map.get(m.attend_status, m.attend_status),
            m.created_date.strftime('%d/%m/%Y') if m.created_date else '',
        ]
        ws.append(row_data)
        row_num = 4 + idx
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_num, column=col_idx)
            c.border = thin_border
            c.font = Font(name='Arial', size=10)
            if col_idx in (1, 2, 8, 9, 10, 11, 12):
                c.alignment = Alignment(horizontal='center', vertical='center')

    col_widths = [6, 18, 24, 16, 26, 32, 18, 14, 16, 18, 18, 14]
    for i, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = f"diem_danh_su_kien_{selected_event.id}.xlsx" if selected_event else "danh_sach_diem_danh_su_kien.xlsx"
    response = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def export_event_ics(request, pk):
    """Xuất file lịch chuẩn iCalendar (.ics)."""
    event = get_object_or_404(Event, pk=pk)
    dt_start = event.start_date.strftime('%Y%m%d') if event.start_date else date.today().strftime('%Y%m%d')
    dt_end = ((event.end_date or event.start_date) + timedelta(days=1)).strftime('%Y%m%d')
    now_stamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DAU Event Management//VN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:event-{event.id}-uid-{event.uid}@dau-events.local",
        f"DTSTAMP:{now_stamp}",
        f"DTSTART;VALUE=DATE:{dt_start}",
        f"DTEND;VALUE=DATE:{dt_end}",
        f"SUMMARY:{event.name}",
        f"LOCATION:{event.venue}",
        f"DESCRIPTION:Sự kiện: {event.name} - Địa điểm: {event.venue} (+{event.points} điểm thưởng)",
        "STATUS:CONFIRMED",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    ics_content = "\r\n".join(ics_lines)
    response = HttpResponse(ics_content, content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="event_{event.id}.ics"'
    return response


@login_required(login_url='login')
def submit_event_feedback(request, pk):
    """Gửi hoặc cập nhật đánh giá sao & nhận xét cho sự kiện."""
    event = get_object_or_404(Event, pk=pk)
    if request.method == 'POST':
        existing_fb = EventFeedback.objects.filter(event=event, user=request.user).first()
        form = EventFeedbackForm(request.POST, instance=existing_fb)
        if form.is_valid():
            fb = form.save(commit=False)
            fb.event = event
            fb.user = request.user
            fb.save()
            messages.success(request, f"⭐ Cảm ơn bạn đã gửi đánh giá ({fb.rating} sao) cho sự kiện '{event.name}'!")
        else:
            messages.error(request, "Vui lòng kiểm tra lại thông tin đánh giá.")
    return redirect('event-detail', pk=event.pk)


def event_calendar_view(request):
    """Trang Lịch Sự Kiện Tương Tác (FullCalendar) & Bản Đồ Tổng Thể (Công khai cho cả khách chưa đăng nhập)."""
    events_qs = Event.objects.select_related('category', 'job_category', 'organizer', 'eventimage').order_by('start_date', 'id')
    categories = EventCategory.objects.filter(status='active').order_by('priority', 'id')

    if request.user.is_authenticated:
        joined_ids = set(
            EventMember.objects.filter(user=request.user)
            .exclude(attend_status='cancelled')
            .values_list('event_id', flat=True)
        )
        wished_ids = set(
            EventUserWishList.objects.filter(user=request.user).values_list('event_id', flat=True)
        )
    else:
        joined_ids = set()
        wished_ids = set()

    palette = [
        '#4f46e5', '#0ea5e9', '#10b981', '#8b5cf6',
        '#f59e0b', '#ec4899', '#ef4444', '#14b8a6',
    ]
    cat_colors = {}
    for idx, cat in enumerate(categories):
        cat_colors[cat.id] = palette[idx % len(palette)]

    events_data = []
    for idx, ev in enumerate(events_qs):
        color = cat_colors.get(ev.category_id, palette[idx % len(palette)])
        start_str = ev.start_date.strftime('%Y-%m-%d') if ev.start_date else date.today().strftime('%Y-%m-%d')
        end_exclusive = ((ev.end_date or ev.start_date or date.today()) + timedelta(days=1)).strftime('%Y-%m-%d')
        img_url = ''
        try:
            if hasattr(ev, 'eventimage') and ev.eventimage and ev.eventimage.image:
                img_url = ev.eventimage.image.url
        except Exception:
            img_url = ''

        lat, lng = ev.latitude, ev.longitude
        if abs(lat - 16.047079) < 0.0001 and abs(lng - 108.220832) < 0.0001 and idx > 0:
            offsets = [
                (0.0, 0.0), (0.0045, 0.0035), (-0.0038, 0.0042), (0.0052, -0.0030),
                (-0.0045, -0.0038), (0.0070, 0.0015), (-0.0060, 0.0025), (0.0025, -0.0055),
            ]
            dlat, dlng = offsets[idx % len(offsets)]
            lat = round(lat + dlat, 6)
            lng = round(lng + dlng, 6)

        events_data.append({
            'id': ev.id,
            'title': ev.name,
            'start': start_str,
            'end': end_exclusive,
            'start_display': ev.start_date.strftime('%d/%m/%Y') if ev.start_date else '',
            'end_display': ev.end_date.strftime('%d/%m/%Y') if ev.end_date else '',
            'category_id': ev.category_id,
            'category_name': ev.category.name if ev.category else 'Khác',
            'category_code': ev.category.code if ev.category else 'EVT',
            'color': color,
            'venue': ev.venue,
            'lat': lat,
            'lng': lng,
            'points': ev.points,
            'registered_count': ev.registered_count,
            'maximum_attende': ev.maximum_attende,
            'remaining_seats': ev.remaining_seats,
            'is_full': ev.is_full,
            'is_expired': ev.is_expired,
            'can_register': ev.can_register,
            'status': ev.status,
            'is_joined': ev.id in joined_ids,
            'is_wished': ev.id in wished_ids,
            'image_url': img_url,
            'detail_url': reverse('event-detail', args=[ev.id]),
            'join_url': reverse('join-event', args=[ev.id]),
            'ics_url': reverse('export-event-ics', args=[ev.id]),
            'google_calendar_url': _build_google_calendar_url(ev),
            'maps_url': f"https://www.google.com/maps/search/?api=1&query={lat},{lng}",
        })

    if request.GET.get('format') == 'json':
        return JsonResponse({'events': events_data})

    context = {
        'events': events_qs,
        'categories': categories,
        'events_json': json.dumps(events_data, ensure_ascii=False),
        'total_events': len(events_data),
        'open_events_count': sum(1 for e in events_data if e['can_register']),
        'joined_events_count': len(joined_ids),
    }
    return render(request, 'events/event_calendar.html', context)
