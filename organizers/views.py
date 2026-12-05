"""
Views quản lý Cơ quan / Đơn vị tổ chức sự kiện, Biểu phí dịch vụ,
Liên hệ đăng ký tổ chức sự kiện và Phê duyệt tạo sự kiện của Người quản lý (Admin).
"""

from datetime import time
import random
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q

from .models import EventOrganizer, EventProposal
from .forms import EventOrganizerForm, EventProposalForm
from categories.models import JobCategory
from categories.views import admin_required
from events.models import Event, EventAgenda, EventImage


def organizer_directory_view(request):
    """
    Trang danh bạ Cơ quan / Đơn vị quản lý & tổ chức sự kiện + Bảng biểu phí dịch vụ.
    Công khai để cá nhân/đơn vị muốn tổ chức sự kiện dễ dàng tra cứu & liên hệ.
    Admin có thể thêm mới cơ quan tổ chức ngay tại trang này.
    """
    is_admin = request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser)
    form = EventOrganizerForm(request.POST or None)

    if request.method == 'POST':
        if not is_admin:
            messages.error(request, "Chỉ Người quản lý (Admin) mới có quyền thêm đơn vị tổ chức chính thức!")
            return redirect('organizer-directory')
        if form.is_valid():
            org = form.save()
            messages.success(request, f"✅ Đã thêm cơ quan/đơn vị tổ chức '{org.name}' thành công!")
            return redirect('organizer-directory')

    organizers = EventOrganizer.objects.annotate(total_events=Count('events')).order_by('name')
    managers = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).order_by('id')[:5]

    return render(request, 'organizers/organizer_directory.html', {
        'organizers': organizers,
        'managers': managers,
        'form': form,
        'is_admin': is_admin,
    })


def submit_event_proposal(request):
    """
    Trang Liên hệ Người quản lý / Gửi Yêu cầu Đăng ký Tổ chức Sự kiện.
    - Khách chưa đăng nhập có thể xem đầy đủ thông tin Người quản lý, quy trình & biểu phí.
    - Khi bấm Gửi yêu cầu: Yêu cầu đăng nhập (hoặc tự điền thông tin tài khoản hiện tại) để theo dõi tiến độ duyệt.
    """
    if request.method == 'POST' and not request.user.is_authenticated:
        messages.info(request, "Vui lòng đăng nhập (hoặc tạo tài khoản nhanh) để gửi yêu cầu tổ chức sự kiện và nhận thông báo phê duyệt!")
        return redirect(f"/login/?next={request.path}")

    initial = {}
    if request.user.is_authenticated:
        initial['contact_person'] = request.user.get_full_name() or request.user.username
        initial['contact_email'] = request.user.email or ''
        if hasattr(request.user, 'profile') and request.user.profile.phone:
            initial['contact_phone'] = request.user.profile.phone

    form = EventProposalForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        proposal = form.save(commit=False)
        proposal.requested_by = request.user
        if not proposal.estimated_fee:
            proposal.estimated_fee = proposal.calculate_standard_hosting_fee()
        proposal.save()

        # Gửi thông báo cho tất cả Người quản lý (Admin)
        from events.notifications import create_notification
        admins = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True))
        for adm in admins:
            create_notification(
                user=adm,
                title=f"📩 Yêu cầu tổ chức sự kiện mới: {proposal.event_name}",
                message=(
                    f"Đơn vị '{proposal.organizer_name}' ({proposal.contact_person} - {proposal.contact_phone}) "
                    f"đề xuất tổ chức sự kiện tại {proposal.venue} ngày {proposal.start_date.strftime('%d/%m/%Y')} "
                    f"({proposal.start_time.strftime('%H:%M')} - {proposal.end_time.strftime('%H:%M')})."
                ),
                notif_type='event_new',
                link='/events/proposals/manage/',
                send_email=False,
            )

        messages.success(
            request,
            f"🎉 Đã gửi yêu cầu tổ chức sự kiện '{proposal.event_name}' tới Ban Quản Lý! "
            f"Dự toán phí dịch vụ: {proposal.estimated_fee_display}. Vui lòng chờ phản hồi phê duyệt."
        )
        return redirect('my-event-proposals')

    managers = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).order_by('id')[:4]
    return render(request, 'organizers/proposal_submit.html', {
        'form': form,
        'managers': managers,
    })


@login_required(login_url='login')
def my_event_proposals(request):
    """Danh sách các yêu cầu đăng ký tổ chức sự kiện của người dùng hiện tại."""
    proposals = EventProposal.objects.filter(requested_by=request.user).select_related(
        'category', 'approved_event'
    ).order_by('-created_at')
    return render(request, 'organizers/my_proposals.html', {'proposals': proposals})


@admin_required
def manage_event_proposals(request):
    """
    Trang dành cho Người quản lý (Admin) xét duyệt các yêu cầu xin tổ chức sự kiện:
    - Phê duyệt (approve): Kiểm tra chống trùng Địa điểm & Khung giờ -> Tự động tạo EventOrganizer + Event chính thức!
    - Từ chối (reject): Cập nhật lý do phản hồi và gửi thông báo cho người đề xuất.
    """
    if request.method == 'POST':
        proposal_id = request.POST.get('proposal_id')
        action = request.POST.get('action')
        manager_note = request.POST.get('manager_note', '').strip()
        final_fee_raw = request.POST.get('final_fee', '').strip()

        proposal = get_object_or_404(EventProposal, pk=proposal_id)

        if action == 'approve':
            if proposal.status == 'approved' and proposal.approved_event_id:
                messages.info(request, "Yêu cầu này đã được phê duyệt và tạo sự kiện trước đó.")
                return redirect('manage-event-proposals')

            conflicts = Event.find_venue_time_conflicts(
                venue=proposal.venue,
                start_date=proposal.start_date,
                end_date=proposal.end_date,
                start_time=proposal.start_time,
                end_time=proposal.end_time,
            )
            if conflicts:
                c = conflicts[0]
                messages.error(
                    request,
                    f"❌ Không thể phê duyệt! Địa điểm '{c.venue}' đã bị trùng khung giờ với sự kiện "
                    f"'{c.name}' ({c.start_time.strftime('%H:%M')} - {c.end_time.strftime('%H:%M')} ngày {c.start_date.strftime('%d/%m/%Y')})."
                )
                return redirect('manage-event-proposals')

            if final_fee_raw.isdigit():
                proposal.estimated_fee = int(final_fee_raw)

            with transaction.atomic():
                # 1. Tạo hoặc lấy Cơ quan tổ chức (EventOrganizer)
                org_obj = EventOrganizer.objects.filter(name__iexact=proposal.organizer_name.strip()).first()
                if not org_obj:
                    code_candidate = f"ORG{random.randint(1000, 9999)}"
                    while EventOrganizer.objects.filter(code=code_candidate).exists():
                        code_candidate = f"ORG{random.randint(1000, 9999)}"
                    org_obj = EventOrganizer.objects.create(
                        name=proposal.organizer_name.strip(),
                        code=code_candidate,
                        unit_type=proposal.unit_type,
                        contact_person=proposal.contact_person,
                        phone=proposal.contact_phone,
                        email=proposal.contact_email,
                        status='active',
                    )

                # 2. Sinh mã UID sự kiện không trùng & đảm bảo tên sự kiện không trùng
                uid_val = random.randint(2026200, 2026999)
                while Event.objects.filter(uid=uid_val).exists():
                    uid_val = random.randint(2026200, 2026999)

                ev_name = proposal.event_name.strip()
                if Event.objects.filter(name=ev_name).exists():
                    ev_name = f"{ev_name} ({proposal.start_date.strftime('%d/%m/%Y')})"

                job_cat = proposal.job_category or JobCategory.objects.first()
                if not job_cat:
                    job_cat = JobCategory.objects.create(name='Công nghệ & Đổi mới sáng tạo')

                new_event = Event.objects.create(
                    category=proposal.category,
                    organizer=org_obj,
                    organizer_name=org_obj.name,
                    contact_phone=proposal.contact_phone,
                    contact_email=proposal.contact_email,
                    name=ev_name,
                    uid=uid_val,
                    description=f"<p>{proposal.description}</p>",
                    job_category=job_cat,
                    scheduled_status='scheduled',
                    venue=proposal.venue,
                    start_date=proposal.start_date,
                    end_date=proposal.end_date,
                    start_time=proposal.start_time or time(8, 0),
                    end_time=proposal.end_time or time(11, 30),
                    location='108.220832,16.047079',
                    points=25,
                    maximum_attende=proposal.expected_attendees,
                    ticket_price=proposal.ticket_price,
                    organization_fee=proposal.estimated_fee,
                    created_user=request.user,
                    updated_user=request.user,
                    status='active',
                )

                EventAgenda.objects.create(
                    event=new_event,
                    session_name=f"Chương trình chính: {ev_name[:80]}",
                    speaker_name=proposal.speaker_info or proposal.contact_person,
                    start_time=proposal.start_time or time(8, 0),
                    end_time=proposal.end_time or time(11, 30),
                    venue_name=proposal.venue,
                )

                try:
                    from events.banner_utils import generate_tech_banner
                    palettes = [
                        ((15, 23, 42), (30, 64, 175), (56, 189, 248)),
                        ((17, 24, 39), (6, 95, 70), (52, 211, 153)),
                        ((30, 27, 75), (109, 40, 217), (192, 132, 252)),
                        ((23, 37, 84), (15, 118, 110), (45, 212, 191)),
                    ]
                    rel_banner = generate_tech_banner(
                        rel_path=f"event_image/proposal_evt_{new_event.id}.jpg",
                        title=ev_name,
                        subtitle=f"Đơn vị tổ chức: {org_obj.name}  •  {proposal.venue}",
                        tag=proposal.category.code if proposal.category else "EVENT",
                        palette=palettes[new_event.id % len(palettes)],
                    )
                    EventImage.objects.update_or_create(event=new_event, defaults={'image': rel_banner})
                except Exception:
                    pass

                proposal.status = 'approved'
                proposal.fee_payment_status = 'free' if int(proposal.estimated_fee or 0) <= 0 else 'unpaid'
                proposal.reviewed_by = request.user
                proposal.approved_event = new_event
                proposal.manager_note = manager_note or "Đã phê duyệt lịch tổ chức & địa điểm."
                proposal.save()

            if proposal.requested_by:
                from events.notifications import create_notification
                create_notification(
                    user=proposal.requested_by,
                    title=f"✅ Đã duyệt tổ chức sự kiện: {new_event.name}",
                    message=(
                        f"Ban Quản Lý đã phê duyệt yêu cầu tổ chức sự kiện \"{new_event.name}\" của đơn vị "
                        f"{proposal.organizer_name}. Phí tổ chức xác nhận: {proposal.estimated_fee_display}. "
                        f"Sự kiện đã được đăng công khai lên Trang chính!"
                    ),
                    notif_type='event_new',
                    event=new_event,
                    link=f'/events/detail/{new_event.pk}',
                )

            messages.success(
                request,
                f"✅ Đã phê duyệt và tự động đăng sự kiện '{new_event.name}' lên hệ thống!"
            )
            return redirect('manage-event-proposals')

        elif action == 'reject':
            proposal.status = 'rejected'
            proposal.reviewed_by = request.user
            proposal.manager_note = manager_note or "Khung giờ hoặc yêu cầu chưa phù hợp, vui lòng liên hệ lại Ban Quản Lý."
            proposal.save()

            if proposal.requested_by:
                from events.notifications import create_notification
                create_notification(
                    user=proposal.requested_by,
                    title=f"⚠️ Phản hồi yêu cầu tổ chức: {proposal.event_name}",
                    message=f"Yêu cầu tổ chức sự kiện \"{proposal.event_name}\" chưa được duyệt. Lý do: {proposal.manager_note}",
                    notif_type='system',
                    link='/events/proposals/my/',
                )
            messages.warning(request, f"Đã từ chối yêu cầu '{proposal.event_name}'.")
            return redirect('manage-event-proposals')

        elif action == 'confirm_proposal_fee':
            proposal.fee_payment_status = 'free' if int(proposal.estimated_fee or 0) <= 0 else 'paid'
            proposal.save(update_fields=['fee_payment_status'])
            messages.success(
                request,
                f"💳 Đã xác nhận ĐÃ THU PHÍ TỔ CHỨC ({proposal.estimated_fee_display}) từ đơn vị '{proposal.organizer_name}'!"
            )
            return redirect('manage-event-proposals')

        elif action == 'revoke_proposal_fee':
            proposal.fee_payment_status = 'free' if int(proposal.estimated_fee or 0) <= 0 else 'unpaid'
            proposal.save(update_fields=['fee_payment_status'])
            messages.info(request, f"Đã đặt lại trạng thái Chưa nộp phí tổ chức cho '{proposal.event_name}'.")
            return redirect('manage-event-proposals')

    status_filter = request.GET.get('status', '').strip()
    qs = EventProposal.objects.select_related('category', 'requested_by', 'approved_event').order_by('-created_at')
    if status_filter in ('pending', 'approved', 'rejected'):
        qs = qs.filter(status=status_filter)

    context = {
        'proposals': qs,
        'selected_status': status_filter,
        'pending_count': EventProposal.objects.filter(status='pending').count(),
        'approved_count': EventProposal.objects.filter(status='approved').count(),
        'rejected_count': EventProposal.objects.filter(status='rejected').count(),
    }
    return render(request, 'organizers/manage_proposals.html', context)

