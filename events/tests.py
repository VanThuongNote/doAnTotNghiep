from datetime import date, timedelta
import io
import openpyxl

from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User

from .models import (
    EventCategory,
    JobCategory,
    Event,
    EventAgenda,
    EventMember,
    EventUserWishList,
    UserCoin,
    EventFeedback,
    PasswordResetOTP,
    EventOrganizer,
    EventProposal,
)
from .qr_utils import generate_qr_base64


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class EventManagementAllPhasesTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='admin_test', email='admin@dau.edu.vn', password='password123'
        )
        self.user1 = User.objects.create_user(
            username='sv_thuong', email='thuong@dau.edu.vn', password='password123',
            first_name='Văn Thương', last_name='Nguyễn'
        )
        self.user2 = User.objects.create_user(
            username='sv_hai', email='hai@dau.edu.vn', password='password123'
        )

        self.cat = EventCategory.objects.create(
            name='Hội thảo CNTT',
            code='IT01',
            image='event_category/test.jpg',
            priority=1,
            created_user=self.admin,
            updated_user=self.admin,
            status='active',
        )
        self.job_cat = JobCategory.objects.create(name='Công nghệ phần mềm')

        self.event = Event.objects.create(
            category=self.cat,
            name='Hội thảo AI & Cloud 2026',
            uid=1001,
            description='<p>Hội thảo chuyên đề AI</p>',
            job_category=self.job_cat,
            scheduled_status='scheduled',
            venue='Hội trường A - ĐH Kiến Trúc Đà Nẵng',
            start_date=date.today() + timedelta(days=2),
            end_date=date.today() + timedelta(days=3),
            location='108.220832,16.047079',
            points=25,
            maximum_attende=1,  # Giới hạn 1 chỗ để kiểm thử chống Overbooking
            created_user=self.admin,
            updated_user=self.admin,
            status='active',
        )
        self.agenda = EventAgenda.objects.create(
            event=self.event,
            session_name='Khai mạc & Keynote AI',
            speaker_name='TS. Đoàn Duy Bình',
            start_time='08:00',
            end_time='10:00',
            venue_name='Phòng 301',
        )

    def test_phase1_offline_qr_and_overbooking_and_cancel(self):
        # 1. Kiểm tra tạo QR offline Base64
        qr_uri = generate_qr_base64("EVT0001-MEM0001")
        self.assertTrue(qr_uri.startswith("data:image/png;base64,"))

        # 2. User 1 đăng ký thành công (1/1 chỗ)
        self.client.login(username='sv_thuong', password='password123')
        res = self.client.get(reverse('join-event', args=[self.event.pk]))
        self.assertEqual(res.status_code, 302)
        self.assertEqual(self.event.registered_count, 1)
        self.assertTrue(self.event.is_full)

        # 3. User 2 đăng ký khi đã đầy (1/1) -> bị chặn Overbooking
        self.client.login(username='sv_hai', password='password123')
        res2 = self.client.get(reverse('join-event', args=[self.event.pk]))
        self.assertEqual(EventMember.objects.filter(event=self.event).count(), 1)

        # 4. User 1 tự hủy đăng ký -> nhường chỗ
        self.client.login(username='sv_thuong', password='password123')
        mem1 = EventMember.objects.get(event=self.event, user=self.user1)
        self.client.get(reverse('cancel-event-registration', args=[mem1.pk]))
        self.assertEqual(self.event.registered_count, 0)

    def test_phase1_and_2_ajax_checkin_and_auto_points(self):
        mem = EventMember.objects.create(
            event=self.event, user=self.user1, attend_status='waiting',
            status='active', created_user=self.user1, updated_user=self.user1
        )
        self.client.login(username='admin_test', password='password123')

        # AJAX Check-in
        res = self.client.post(
            reverse('event-checkin'),
            {'action': 'checkin', 'ticket_code': mem.ticket_code},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['stats']['total_attended'], 1)

        # Kiểm tra tự động cộng 25 điểm vào UserCoin
        coin = UserCoin.objects.get(user=self.user1)
        self.assertEqual(coin.gain_coin, 25)

        # Admin đánh dấu Vắng mặt (mark_absent) -> tự động thu hồi 25 điểm
        res_abs = self.client.post(
            reverse('event-checkin'),
            {'action': 'mark_absent', 'member_id': mem.id},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res_abs.status_code, 200)
        mem.refresh_from_db()
        self.assertEqual(mem.attend_status, 'absent')
        coin.refresh_from_db()
        self.assertEqual(coin.gain_coin, 0)

        # Thử quét mã QR của vé đã bị đánh dấu Vắng mặt -> phải bị CHẶN (400), không được cộng điểm
        blocked_res = self.client.post(
            reverse('event-checkin'),
            {'action': 'checkin', 'ticket_code': mem.ticket_code},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(blocked_res.status_code, 400)
        mem.refresh_from_db()
        self.assertEqual(mem.attend_status, 'absent')

        # Admin điểm danh bù (allow_override=1) -> cộng lại 25 điểm
        self.client.post(
            reverse('event-checkin'),
            {'action': 'checkin', 'member_id': mem.id, 'allow_override': '1'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        coin.refresh_from_db()
        self.assertEqual(coin.gain_coin, 25)

        # Admin cộng thêm 15 điểm qua CreateUserMark (không bị lỗi trùng OneToOne)
        res_mark = self.client.post(reverse('create-user-mark'), {
            'user': self.user1.id,
            'gain_type': 'others',
            'gain_coin': 15,
            'status': 'active',
        })
        self.assertEqual(res_mark.status_code, 302)
        coin.refresh_from_db()
        self.assertEqual(coin.gain_coin, 40)

    def test_phase3_certificate_excel_ics_feedback_and_otp(self):
        mem = EventMember.objects.create(
            event=self.event, user=self.user1, attend_status='attending',
            status='active', created_user=self.user1, updated_user=self.user1
        )
        self.client.login(username='sv_thuong', password='password123')

        # 1. Xem Giấy chứng nhận
        cert_res = self.client.get(reverse('event-certificate', args=[mem.pk]))
        self.assertEqual(cert_res.status_code, 200)
        self.assertContains(cert_res, 'GIẤY CHỨNG NHẬN')
        self.assertContains(cert_res, mem.certificate_code)

        # 2. Xuất file lịch .ICS
        ics_res = self.client.get(reverse('export-event-ics', args=[self.event.pk]))
        self.assertEqual(ics_res.status_code, 200)
        self.assertIn(b'BEGIN:VCALENDAR', ics_res.content)

        # 3. Gửi đánh giá 5 sao (Feedback)
        fb_res = self.client.post(reverse('submit-event-feedback', args=[self.event.pk]), {
            'rating': 5,
            'comment': 'Sự kiện rất bổ ích và chuyên nghiệp!'
        })
        self.assertEqual(fb_res.status_code, 302)
        self.assertEqual(self.event.average_rating, 5.0)
        self.assertEqual(self.event.feedback_count, 1)

        # 4. Xuất báo cáo Excel (.xlsx)
        self.client.login(username='admin_test', password='password123')
        xls_res = self.client.get(reverse('export-event-members-excel'))
        self.assertEqual(xls_res.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(xls_res.content))
        ws = wb.active
        self.assertEqual(ws['B5'].value, mem.ticket_code)

        # 5. Quên mật khẩu bảo mật 2 bước bằng OTP
        self.client.logout()
        step1 = self.client.post(reverse('forgot-password'), {
            'step': 'request_otp',
            'username': 'sv_thuong',
            'email': 'thuong@dau.edu.vn',
        })
        self.assertEqual(step1.status_code, 200)
        otp_obj = PasswordResetOTP.objects.filter(user=self.user1, is_used=False).first()
        self.assertIsNotNone(otp_obj)

        step2 = self.client.post(reverse('forgot-password'), {
            'step': 'verify_otp',
            'username': 'sv_thuong',
            'email': 'thuong@dau.edu.vn',
            'otp_code': otp_obj.otp_code,
            'new_password': 'newpassword999',
            'confirm_password': 'newpassword999',
        })
        self.assertEqual(step2.status_code, 302)
        self.user1.refresh_from_db()
        self.assertTrue(self.user1.check_password('newpassword999'))

    def test_create_event_with_and_without_optional_fields(self):
        self.client.login(username='admin_test', password='password123')

        # 1. GET trang tạo sự kiện
        get_res = self.client.get(reverse('event-create'))
        self.assertEqual(get_res.status_code, 200)

        # 2. POST tạo sự kiện không cần ảnh, không cần location, không cần agenda
        res = self.client.post(reverse('event-create'), {
            'event-category': self.cat.id,
            'event-name': 'Sự kiện Test Tạo Thành Công',
            'event-uid': 202601,
            'event-description': '<p>Nội dung mô tả sự kiện test</p>',
            'event-job_category': self.job_cat.id,
            'event-scheduled_status': 'scheduled',
            'event-venue': 'Phòng 401 - ĐH Kiến Trúc Đà Nẵng',
            'event-start_date': (date.today() + timedelta(days=5)).strftime('%Y-%m-%d'),
            'event-end_date': (date.today() + timedelta(days=6)).strftime('%Y-%m-%d'),
            'event-location': '',
            'event-points': 30,
            'event-maximum_attende': 100,
            'event-status': 'active',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Event.objects.filter(name='Sự kiện Test Tạo Thành Công').exists())
        self.assertContains(res, "Đã tạo sự kiện &#x27;Sự kiện Test Tạo Thành Công&#x27; thành công!")

        # 3. Kiểm tra trang Lịch & Bản đồ sự kiện (/events/calendar/) và JSON API
        cal_res = self.client.get(reverse('event-calendar'))
        self.assertEqual(cal_res.status_code, 200)
        self.assertContains(cal_res, 'Sự kiện Test Tạo Thành Công')
        cal_json = self.client.get(reverse('event-calendar') + '?format=json')
        self.assertEqual(cal_json.status_code, 200)
        self.assertGreaterEqual(len(cal_json.json()['events']), 2)

    def test_auto_waitlist_and_gps_geofence_checkin(self):
        # 1. User 1 đăng ký lấy chỗ duy nhất (1/1)
        self.client.login(username='sv_thuong', password='password123')
        self.client.get(reverse('join-event', args=[self.event.pk]))
        self.assertTrue(self.event.is_full)

        # 2. User 2 đăng ký vào Danh sách chờ (Auto-Waitlist: ?waitlist=1)
        self.client.login(username='sv_hai', password='password123')
        res_wl = self.client.get(reverse('join-event', args=[self.event.pk]) + '?waitlist=1')
        self.assertEqual(res_wl.status_code, 302)
        mem2 = EventMember.objects.get(event=self.event, user=self.user2)
        self.assertEqual(mem2.attend_status, 'waitlist')
        self.assertEqual(mem2.waitlist_position, 1)
        self.assertEqual(self.event.waitlist_count, 1)

        # 3. User 1 hủy vé -> Hệ thống tự động đôn User 2 từ 'waitlist' lên 'waiting'
        self.client.login(username='sv_thuong', password='password123')
        mem1 = EventMember.objects.get(event=self.event, user=self.user1)
        self.client.get(reverse('cancel-event-registration', args=[mem1.pk]))
        mem2.refresh_from_db()
        self.assertEqual(mem2.attend_status, 'waiting')
        self.assertEqual(self.event.waitlist_count, 0)
        self.assertEqual(self.event.registered_count, 1)

        # 4. Kiểm tra Check-in chống gian lận (Khung giờ + GPS Geofencing <= 200m)
        self.client.login(username='sv_hai', password='password123')
        # 4a. Ngoài khung giờ check-in (sự kiện còn 2 ngày nữa mới bắt đầu) -> bị chặn
        res_time = self.client.post(
            reverse('self-checkin-gps', args=[mem2.pk]),
            {'lat': self.event.latitude, 'lng': self.event.longitude},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res_time.status_code, 400)
        self.assertEqual(res_time.json()['reason'], 'time_window')

        # 4b. Tọa độ GPS ở xa hội trường (~1.8km > 200m) -> bị chặn gian lận vị trí
        res_far = self.client.post(
            reverse('self-checkin-gps', args=[mem2.pk]),
            {
                'lat': self.event.latitude + 0.015,
                'lng': self.event.longitude + 0.012,
                'bypass_time_window': '1',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res_far.status_code, 400)
        self.assertEqual(res_far.json()['reason'], 'geofence')
        mem2.refresh_from_db()
        self.assertEqual(mem2.attend_status, 'waiting')

        # 4c. Tọa độ GPS ngay tại hội trường (~15m <= 200m) -> điểm danh thành công & cộng 25 xu
        res_near = self.client.post(
            reverse('self-checkin-gps', args=[mem2.pk]),
            {
                'lat': self.event.latitude + 0.0001,
                'lng': self.event.longitude + 0.0001,
                'bypass_time_window': '1',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res_near.status_code, 200)
        mem2.refresh_from_db()
        self.assertEqual(mem2.attend_status, 'attending')
        self.assertEqual(UserCoin.objects.get(user=self.user2).gain_coin, 25)

    def test_public_guest_access_and_homepage_events(self):
        """Kiểm tra khách chưa đăng nhập xem tự do Trang chính, Danh sách & Chi tiết sự kiện, chỉ đăng nhập khi muốn đăng ký."""
        guest = Client()
        # 1. Trang chính công khai & có hiển thị sự kiện nổi bật
        home_res = guest.get(reverse('dashboard'))
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, 'Hội thảo AI &amp; Cloud 2026')

        # 2. Danh sách sự kiện, Chi tiết sự kiện, Lịch & Danh bạ cơ quan tổ chức công khai
        self.assertEqual(guest.get(reverse('event-list')).status_code, 200)
        detail_res = guest.get(reverse('event-detail', args=[self.event.pk]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, 'ĐĂNG NHẬP ĐỂ ĐĂNG KÝ THAM GIA')
        self.assertEqual(guest.get(reverse('organizer-directory')).status_code, 200)
        self.assertEqual(guest.get(reverse('submit-event-proposal')).status_code, 200)

        # 3. Khi khách bấm nút Đăng ký sự kiện -> chuyển hướng sang /login/?next=...
        join_redirect = guest.get(reverse('join-event', args=[self.event.pk]))
        self.assertEqual(join_redirect.status_code, 302)
        self.assertIn('/login/', join_redirect.url)

        # 4. Đăng nhập kèm tham số next -> quay về đúng trang sự kiện vừa xem
        target_next = reverse('event-detail', args=[self.event.pk])
        login_res = guest.post(reverse('login'), {
            'username': 'sv_thuong',
            'password': 'password123',
            'next': target_next,
        })
        self.assertEqual(login_res.status_code, 302)
        self.assertEqual(login_res.url, target_next)

    def test_venue_same_timeslot_blocked_but_different_timeslot_allowed(self):
        """Kiểm tra chung 1 địa điểm + trùng khung giờ bị chặn, nhưng chung 1 địa điểm + khác khung giờ được phép."""
        self.client.login(username='admin_test', password='password123')
        test_day = (date.today() + timedelta(days=10)).strftime('%Y-%m-%d')

        # 1. Tạo sự kiện Ca Sáng (08:00 - 11:00) tại Hội trường B
        res_morning = self.client.post(reverse('event-create'), {
            'event-category': self.cat.id,
            'event-name': 'Hội thảo Ca Sáng',
            'event-uid': 3001,
            'event-description': '<p>Ca sáng</p>',
            'event-job_category': self.job_cat.id,
            'event-scheduled_status': 'scheduled',
            'event-venue': 'Hội trường B - ĐH Kiến Trúc Đà Nẵng',
            'event-start_date': test_day,
            'event-end_date': test_day,
            'event-start_time': '08:00',
            'event-end_time': '11:00',
            'event-points': 20,
            'event-maximum_attende': 150,
            'event-status': 'active',
        })
        self.assertEqual(res_morning.status_code, 302)
        self.assertTrue(Event.objects.filter(uid=3001).exists())

        # 2. Tạo sự kiện trùng Hội trường B + giao khung giờ (09:30 - 11:30) cùng ngày -> PHẢI BỊ CHẶN
        res_conflict = self.client.post(reverse('event-create'), {
            'event-category': self.cat.id,
            'event-name': 'Hội thảo Trùng Giờ',
            'event-uid': 3002,
            'event-description': '<p>Trùng giờ</p>',
            'event-job_category': self.job_cat.id,
            'event-scheduled_status': 'scheduled',
            'event-venue': 'hội trường b - đh kiến trúc đà nẵng',
            'event-start_date': test_day,
            'event-end_date': test_day,
            'event-start_time': '09:30',
            'event-end_time': '11:30',
            'event-points': 20,
            'event-maximum_attende': 150,
            'event-status': 'active',
        })
        self.assertEqual(res_conflict.status_code, 200)  # Trả lại form kèm lỗi
        self.assertFalse(Event.objects.filter(uid=3002).exists())

        # 3. Tạo sự kiện Ca Chiều (13:30 - 17:00) cùng Hội trường B cùng ngày -> KHÁC KHUNG GIỜ NÊN ĐƯỢC PHÉP
        res_afternoon = self.client.post(reverse('event-create'), {
            'event-category': self.cat.id,
            'event-name': 'Hội thảo Ca Chiều Hợp Lệ',
            'event-uid': 3003,
            'event-description': '<p>Ca chiều</p>',
            'event-job_category': self.job_cat.id,
            'event-scheduled_status': 'scheduled',
            'event-venue': 'Hội trường B - ĐH Kiến Trúc Đà Nẵng',
            'event-start_date': test_day,
            'event-end_date': test_day,
            'event-start_time': '13:30',
            'event-end_time': '17:00',
            'event-points': 20,
            'event-maximum_attende': 150,
            'event-status': 'active',
        })
        self.assertEqual(res_afternoon.status_code, 302)
        self.assertTrue(Event.objects.filter(uid=3003).exists())

    def test_organizer_proposal_fee_and_large_event_pagination(self):
        """Kiểm tra luồng Liên hệ đăng ký tổ chức sự kiện, tính phí tự động, duyệt sự kiện & phân trang sự kiện đông người."""
        # 1. Người dùng gửi yêu cầu xin tổ chức sự kiện quy mô lớn (500 người, doanh nghiệp đối tác)
        self.client.login(username='sv_thuong', password='password123')
        prop_day = (date.today() + timedelta(days=15)).strftime('%Y-%m-%d')
        sub_res = self.client.post(reverse('submit-event-proposal'), {
            'organizer_name': 'Tập đoàn Công nghệ FPT Software',
            'unit_type': 'company',
            'contact_person': 'Nguyễn Văn Thương',
            'contact_phone': '0332966524',
            'contact_email': 'thuong@fpt.com',
            'event_name': 'Ngày hội Tuyển dụng Đại sự kiện AI 2026',
            'category': self.cat.id,
            'job_category': self.job_cat.id,
            'venue': 'Hội trường Lớn Khu A',
            'start_date': prop_day,
            'end_date': prop_day,
            'start_time': '08:00',
            'end_time': '12:00',
            'expected_attendees': 500,
            'ticket_price': 50000,
            'estimated_fee': 0,
            'speaker_info': 'Giám đốc Công nghệ FPT',
            'description': 'Ngày hội tuyển dụng quy mô 500 sinh viên.',
        })
        self.assertEqual(sub_res.status_code, 302)
        proposal = EventProposal.objects.get(event_name='Ngày hội Tuyển dụng Đại sự kiện AI 2026')
        self.assertEqual(proposal.status, 'pending')
        self.assertEqual(proposal.estimated_fee, 7000000)  # Tự động áp biểu phí Đại sự kiện >300 chỗ

        # 2. Người quản lý (Admin) phê duyệt yêu cầu -> Tự động tạo EventOrganizer & Event chính thức
        self.client.login(username='admin_test', password='password123')
        app_res = self.client.post(reverse('manage-event-proposals'), {
            'proposal_id': proposal.id,
            'action': 'approve',
            'final_fee': '7000000',
            'manager_note': 'Đồng ý cấp Hội trường Lớn Khu A.',
        })
        self.assertEqual(app_res.status_code, 302)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, 'approved')
        self.assertIsNotNone(proposal.approved_event)
        approved_ev = proposal.approved_event
        self.assertEqual(approved_ev.ticket_price, 50000)
        self.assertEqual(approved_ev.organization_fee, 7000000)
        self.assertTrue(EventOrganizer.objects.filter(name='Tập đoàn Công nghệ FPT Software').exists())

        # 3. Kiểm tra quản lý sự kiện đông người tham gia (tạo 40 người tham dự -> phân trang 30 người/trang & tìm kiếm)
        bulk_users = [
            User(username=f'attendee_{i}', email=f'att{i}@dau.edu.vn')
            for i in range(40)
        ]
        User.objects.bulk_create(bulk_users)
        created_users = list(User.objects.filter(username__startswith='attendee_'))
        EventMember.objects.bulk_create([
            EventMember(
                event=approved_ev,
                user=u,
                attend_status='waiting',
                status='active',
                created_user=self.admin,
                updated_user=self.admin,
            )
            for u in created_users
        ])

        checkin_p1 = self.client.get(reverse('event-checkin') + f'?event_id={approved_ev.id}')
        self.assertEqual(checkin_p1.status_code, 200)
        self.assertEqual(len(checkin_p1.context['event_members']), 30)
        self.assertEqual(checkin_p1.context['filtered_count'], 40)

        checkin_p2 = self.client.get(reverse('event-checkin') + f'?event_id={approved_ev.id}&page=2')
        self.assertEqual(checkin_p2.status_code, 200)
        self.assertEqual(len(checkin_p2.context['event_members']), 10)

        search_res = self.client.get(reverse('event-checkin') + f'?event_id={approved_ev.id}&q=attendee_15')
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual(search_res.context['filtered_count'], 1)

    def test_paid_event_payment_verification_and_checkin_guard(self):
        """Kiểm tra luồng thu phí vé (Chờ thanh toán -> Báo chuyển khoản -> Admin xác nhận -> Mở khóa QR & Thống kê doanh thu)."""
        paid_ev = Event.objects.create(
            category=self.cat,
            name='Workshop Thu Phí Cloud 2026',
            uid=4001,
            description='<p>Sự kiện có thu phí</p>',
            job_category=self.job_cat,
            scheduled_status='scheduled',
            venue='Phòng Lab 302',
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=5),
            maximum_attende=50,
            ticket_price=50000,
            organization_fee=2000000,
            points=20,
            created_user=self.admin,
            updated_user=self.admin,
            status='active',
        )

        # 1. Sinh viên đăng ký sự kiện thu phí -> tạo vé ở trạng thái 'unpaid'
        self.client.login(username='sv_thuong', password='password123')
        res_join = self.client.get(reverse('join-event', args=[paid_ev.pk]))
        self.assertEqual(res_join.status_code, 302)
        mem = EventMember.objects.get(event=paid_ev, user=self.user1)
        self.assertEqual(mem.payment_status, 'unpaid')
        self.assertTrue(mem.requires_payment)

        # Trang vé hiển thị khung thanh toán & mã QR thanh toán
        t_res = self.client.get(reverse('event-ticket', args=[mem.pk]))
        self.assertEqual(t_res.status_code, 200)
        self.assertContains(t_res, '50.000 đ')
        self.assertContains(t_res, 'TẠM KHÓA QR')

        # 2. Sinh viên bấm 'Tôi đã chuyển khoản' -> chuyển sang 'pending_confirm'
        self.client.post(reverse('ticket-payment-action', args=[mem.pk]), {'action': 'mark_transferred'})
        mem.refresh_from_db()
        self.assertEqual(mem.payment_status, 'pending_confirm')

        # 3. Nếu chưa được Admin xác nhận thu phí, quét QR Check-in phải bị chặn
        self.client.login(username='admin_test', password='password123')
        blocked_res = self.client.post(
            reverse('event-checkin'),
            {'action': 'checkin', 'ticket_code': mem.ticket_code},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(blocked_res.status_code, 400)
        self.assertEqual(blocked_res.json().get('reason'), 'unpaid')

        # 4. Admin xác nhận đã thu phí -> payment_status='paid', paid_amount=50000 -> cho phép quét QR thành công
        pay_res = self.client.post(
            reverse('event-checkin'),
            {'action': 'confirm_payment', 'member_id': mem.id},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(pay_res.status_code, 200)
        mem.refresh_from_db()
        self.assertEqual(mem.payment_status, 'paid')
        self.assertEqual(mem.paid_amount, 50000)

        ok_res = self.client.post(
            reverse('event-checkin'),
            {'action': 'checkin', 'ticket_code': mem.ticket_code},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(ok_res.status_code, 200)
        mem.refresh_from_db()
        self.assertEqual(mem.attend_status, 'attending')

        # 5. Kiểm tra Dashboard Admin hiển thị đúng doanh thu thu được & xuất Excel có cột Thanh toán
        dash = self.client.get(reverse('dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, '50.000')
        xl = self.client.get(reverse('export-event-members-excel') + f'?event_id={paid_ev.id}')
        self.assertEqual(xl.status_code, 200)


