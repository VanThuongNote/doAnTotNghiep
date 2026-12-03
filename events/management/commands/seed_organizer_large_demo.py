from datetime import date, time
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from events.models import (
    Event,
    EventAgenda,
    EventCategory,
    EventImage,
    EventMember,
    EventOrganizer,
    EventProposal,
    JobCategory,
    UserCoin,
    UserProfile,
)
from events.management.commands.seed_it_events import generate_tech_banner


LAST_NAMES = [
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng",
    "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Trương", "Mai", "Lương",
]
MIDDLE_NAMES = [
    "Văn", "Thị", "Minh", "Hoàng", "Quốc", "Đức", "Ngọc", "Thanh", "Gia", "Anh",
    "Xuân", "Hữu", "Tuấn", "Phương", "Thảo", "Bảo", "Khánh", "Nhật", "Trọng", "Hải",
]
FIRST_NAMES = [
    "An", "Bình", "Châu", "Dũng", "Đạt", "Giang", "Hà", "Hải", "Hiếu", "Hùng",
    "Hương", "Khang", "Khánh", "Khoa", "Kiên", "Lâm", "Linh", "Long", "Mai", "Minh",
    "Nam", "Nga", "Ngân", "Ngọc", "Nhân", "Nhi", "Phong", "Phúc", "Phương", "Quân",
    "Quang", "Quyên", "Sơn", "Tâm", "Tân", "Thắng", "Thảo", "Thịnh", "Thư", "Thương",
    "Tiến", "Toàn", "Trang", "Trí", "Trung", "Tú", "Tuấn", "Tùng", "Uyên", "Việt",
]


class Command(BaseCommand):
    help = (
        "Đóng vai các Đơn vị tổ chức gửi đề xuất & tạo 3 sự kiện mới (kèm 1 đề xuất chờ duyệt) "
        "và tạo sẵn 250 người tham gia mẫu cho sự kiện quy mô lớn."
    )

    def handle(self, *args, **options):
        admin_user = (
            User.objects.filter(is_superuser=True).first()
            or User.objects.filter(is_staff=True).first()
        )
        if not admin_user:
            admin_user = User.objects.create_superuser("admin", "admin@dau.edu.vn", "admin123")

        # Đảm bảo có sẵn các tài khoản đại diện đơn vị gửi đề xuất (user1..user4)
        pw_hash = make_password("123456azz")
        rep_specs = [
            ("user1", "Lê Hoàng", "Nam", "namlh@fsoft.com.vn"),
            ("user2", "Trần Minh", "Quân", "quantm@viettel.com.vn"),
            ("user3", "Nguyễn Văn", "Thương", "clbit@dau.edu.vn"),
            ("user4", "Phạm Gia", "Hưng", "hungpg@vngcloud.vn"),
        ]
        rep_users = {}
        for uname, last_n, first_n, mail in rep_specs:
            u, created = User.objects.get_or_create(
                username=uname,
                defaults={
                    "first_name": first_n,
                    "last_name": last_n,
                    "email": mail,
                    "password": pw_hash,
                },
            )
            if not u.first_name:
                u.first_name = first_n
                u.last_name = last_n
                u.email = mail
                u.save(update_fields=["first_name", "last_name", "email"])
            UserProfile.objects.get_or_create(user=u, defaults={"phone": "0905123888"})
            rep_users[uname] = u

        # Lấy danh mục & nhóm ngành
        cat_ai = (
            EventCategory.objects.filter(code__in=["ITAID", "AILMM", "IT-AI"]).first()
            or EventCategory.objects.first()
        )
        cat_sec = (
            EventCategory.objects.filter(code__in=["ITSEC", "IT-SEC"]).first()
            or cat_ai
        )
        cat_hck = (
            EventCategory.objects.filter(code__in=["ITHCK", "IT-DEV"]).first()
            or cat_ai
        )
        cat_ops = (
            EventCategory.objects.filter(code__in=["ITOPS", "IT-OPS"]).first()
            or cat_ai
        )
        if not cat_ai:
            cat_ai = EventCategory.objects.create(
                name="Trí tuệ Nhân tạo & Phần mềm",
                code="ITAID",
                priority=1,
                created_user=admin_user,
                updated_user=admin_user,
                status="active",
            )
            cat_sec = cat_hck = cat_ops = cat_ai

        job_cat = JobCategory.objects.first()
        if not job_cat:
            job_cat = JobCategory.objects.create(name="Kỹ thuật Phần mềm & Trí tuệ Nhân tạo")

        # ------------------------------------------------------------------
        # PHẦN 1: Đóng vai 3 Đơn vị tổ chức gửi đề xuất & được Admin duyệt tạo 3 Sự kiện mới
        # Đặc biệt Sự kiện #1 (Ca sáng 08:00-11:30) và Sự kiện #2 (Ca chiều 13:30-17:00)
        # diễn ra CÙNG NGÀY 15/01/2027, CÙNG HỘI TRƯỜNG LỚN KHU A nhưng KHÁC KHUNG GIỜ!
        # ------------------------------------------------------------------
        organizer_events_spec = [
            {
                "uid": 2027101,
                "req_user": rep_users["user1"],
                "org_code": "FSOFT-MT",
                "org_name": "Tập đoàn Công nghệ FPT Software Miền Trung",
                "unit_type": "company",
                "contact_person": "ThS. Lê Hoàng Nam - Giám đốc Đào tạo & Tuyển dụng",
                "contact_phone": "0905123888",
                "contact_email": "namlh@fsoft.com.vn",
                "org_address": "Khu Đô thị Công nghệ FPT City, Ngũ Hành Sơn, Đà Nẵng",
                "event_name": "Ngày hội Trí tuệ Nhân tạo & Tuyển dụng Kỹ sư Phần mềm FPT TechDay 2027",
                "category": cat_ai,
                "venue": "Hội trường Lớn Khu A - ĐH Kiến Trúc Đà Nẵng (566 Núi Thành)",
                "location": "108.220832,16.047079",
                "start_date": date(2027, 1, 15),
                "end_date": date(2027, 1, 15),
                "start_time": time(8, 0),
                "end_time": time(11, 30),
                "maximum_attende": 260,
                "ticket_price": 0,
                "organization_fee": 4000000,
                "points": 30,
                "speaker_info": "TS. Đặng Minh Tuấn (AI Director FPT) & ThS. Lê Hoàng Nam",
                "description": (
                    "<p><strong>Đơn vị tổ chức:</strong> Tập đoàn Công nghệ FPT Software Miền Trung phối hợp cùng Ban Quản lý Sự kiện Nhà trường.</p>"
                    "<p>Sự kiện quy mô lớn dành cho <strong>260 sinh viên ngành CNTT</strong>: Trải nghiệm hệ sinh thái AI Agents trong phát triển phần mềm, "
                    "phỏng vấn tuyển dụng thực tập sinh hưởng lương (OJT) ngay tại hội trường và bốc thăm học bổng tài năng công nghệ.</p>"
                ),
                "agendas": [
                    ("Đón tiếp sinh viên & Quét QR Check-in tự động tại cổng", "Ban Tổ Chức FPT & DAU", time(7, 30), time(8, 15)),
                    ("Keynote: Kỷ nguyên AI Software Engineer 2027", "TS. Đặng Minh Tuấn - AI Director FPT", time(8, 15), time(9, 45)),
                    ("Phỏng vấn nhanh OJT & Giao lưu hỏi đáp doanh nghiệp", "ThS. Lê Hoàng Nam", time(9, 45), time(11, 30)),
                ],
                "banner_file": "event_image/org_demo_fpt_techday_2027.jpg",
                "banner_sub": "Đơn vị tổ chức: FPT Software Miền Trung  •  Quy mô lớn 260 chỗ  •  Ca sáng 08:00 - 11:30",
                "palette": ((15, 23, 42), (30, 64, 175), (56, 189, 248)),
                "manager_note": "Đã kiểm tra Hội trường Lớn Khu A sáng 15/01/2027 trống lịch, xác nhận phí dịch vụ doanh nghiệp 4.000.000đ.",
            },
            {
                "uid": 2027102,
                "req_user": rep_users["user2"],
                "org_code": "VT-CYBER",
                "org_name": "Trung tâm Không gian mạng Viettel Cyber Security",
                "unit_type": "company",
                "contact_person": "KS. Trần Minh Quân - Trưởng nhóm Red Team",
                "contact_phone": "0988776655",
                "contact_email": "quantm@viettel.com.vn",
                "org_address": "Tòa nhà Viettel Đà Nẵng, Hải Châu, Đà Nẵng",
                "event_name": "Bootcamp Thực chiến An ninh Mạng & Phòng thủ Hệ thống Cloud 2027",
                "category": cat_sec,
                "venue": "Hội trường Lớn Khu A - ĐH Kiến Trúc Đà Nẵng (566 Núi Thành)",
                "location": "108.221450,16.047620",
                "start_date": date(2027, 1, 15),
                "end_date": date(2027, 1, 15),
                "start_time": time(13, 30),
                "end_time": time(17, 0),
                "maximum_attende": 100,
                "ticket_price": 50000,
                "organization_fee": 2000000,
                "points": 25,
                "speaker_info": "KS. Trần Minh Quân & Chuyên gia SOC Viettel Cyber Security",
                "description": (
                    "<p><strong>Đơn vị tổ chức:</strong> Trung tâm Không gian mạng Viettel Cyber Security.</p>"
                    "<p><em>Lưu ý lịch hội trường:</em> Tổ chức cùng ngày 15/01/2027 tại <strong>Hội trường Lớn Khu A</strong> nhưng ở "
                    "<strong>Khung giờ Chiều (13:30 - 17:00)</strong> nên hoàn toàn không xung đột với sự kiện ca sáng của FPT Software.</p>"
                    "<p>Phí vé tham dự <strong>50.000 đ/sinh viên</strong> bao gồm tài khoản Cloud Lab thực hành tấn công - phòng thủ trực tiếp và Teabreak.</p>"
                ),
                "agendas": [
                    ("Check-in QR & Cấp tài khoản Cloud Cyber Range", "Đội ngũ Kỹ thuật Viettel", time(13, 30), time(14, 0)),
                    ("Thực hành phát hiện & ngăn chặn tấn công Web/API hiện đại", "KS. Trần Minh Quân", time(14, 0), time(16, 0)),
                    ("Mini CTF tốc độ & Trao chứng nhận hoàn thành Bootcamp", "Chuyên gia SOC Viettel", time(16, 0), time(17, 0)),
                ],
                "banner_file": "event_image/org_demo_viettel_cyber_2027.jpg",
                "banner_sub": "Đơn vị tổ chức: Viettel Cyber Security  •  Phí vé: 50.000đ  •  Ca chiều 13:30 - 17:00",
                "palette": ((17, 24, 39), (153, 27, 27), (251, 146, 60)),
                "manager_note": "Cùng Hội trường Lớn Khu A ngày 15/01/2027 nhưng khác khung giờ (Ca chiều 13:30-17:00) -> Hợp lệ, đã duyệt!",
            },
            {
                "uid": 2027103,
                "req_user": rep_users["user3"],
                "org_code": "CLB-ITDAU",
                "org_name": "CLB Tin học & Trí tuệ Nhân tạo DAU",
                "unit_type": "club",
                "contact_person": "Nguyễn Văn Thương - Chủ nhiệm CLB",
                "contact_phone": "0912345678",
                "contact_email": "clbit@dau.edu.vn",
                "org_address": "Phòng Đoàn - Hội Khoa CNTT, ĐH Kiến Trúc Đà Nẵng",
                "event_name": "Chung kết Cuộc thi Sáng tạo Phần mềm & AI Mở rộng - DAU Open Innovation 2027",
                "category": cat_hck,
                "venue": "Sảnh Chính & Hội trường Đa năng - ĐH Kiến Trúc Đà Nẵng",
                "location": "108.220150,16.046510",
                "start_date": date(2027, 1, 20),
                "end_date": date(2027, 1, 20),
                "start_time": time(8, 0),
                "end_time": time(11, 30),
                "maximum_attende": 500,
                "ticket_price": 0,
                "organization_fee": 1000000,
                "points": 35,
                "speaker_info": "Hội đồng Giám khảo Khoa CNTT & Doanh nghiệp Đối tác",
                "description": (
                    "<p><strong>Đơn vị tổ chức:</strong> CLB Tin học & Trí tuệ Nhân tạo DAU (Đơn vị nội bộ Nhà trường).</p>"
                    "<p>Đại sự kiện quy mô <strong>500 chỗ ngồi</strong> vinh danh các sản phẩm phần mềm, IoT và AI xuất sắc nhất của sinh viên. "
                    "Được Nhà trường miễn phí thuê hội trường (chỉ thu 1.000.000đ chi phí hậu cần âm thanh ánh sáng sự kiện lớn).</p>"
                ),
                "agendas": [
                    ("Triển lãm 15 gian hàng Demo sản phẩm Công nghệ Sinh viên", "Các đội thi Chung kết", time(8, 0), time(9, 15)),
                    ("Trình bày Pitching Top 6 dự án trước Hội đồng Giám khảo", "Ban Giám khảo Khoa CNTT", time(9, 15), time(10, 45)),
                    ("Lễ trao giải Chung cuộc & Vinh danh Quán quân", "Ban Chủ nhiệm Khoa CNTT", time(10, 45), time(11, 30)),
                ],
                "banner_file": "event_image/org_demo_dau_innovation_2027.jpg",
                "banner_sub": "Đơn vị tổ chức: CLB Tin học & AI DAU  •  Đại sự kiện 500 chỗ  •  Miễn phí tham dự",
                "palette": ((30, 27, 75), (109, 40, 217), (52, 211, 153)),
                "manager_note": "Đơn vị CLB nội bộ trường tổ chức đại sự kiện 500 chỗ: hỗ trợ miễn phí hội trường, phụ phí hậu cần 1.000.000đ.",
            },
        ]

        created_events = []
        with transaction.atomic():
            for spec in organizer_events_spec:
                org_obj, _ = EventOrganizer.objects.update_or_create(
                    name=spec["org_name"],
                    defaults={
                        "code": spec["org_code"],
                        "unit_type": spec["unit_type"],
                        "contact_person": spec["contact_person"],
                        "phone": spec["contact_phone"],
                        "email": spec["contact_email"],
                        "address": spec["org_address"],
                        "status": "active",
                    },
                )

                ev_obj, _ = Event.objects.update_or_create(
                    uid=spec["uid"],
                    defaults={
                        "category": spec["category"],
                        "organizer": org_obj,
                        "organizer_name": org_obj.name,
                        "contact_phone": spec["contact_phone"],
                        "contact_email": spec["contact_email"],
                        "name": spec["event_name"],
                        "description": spec["description"],
                        "job_category": job_cat,
                        "scheduled_status": "scheduled",
                        "venue": spec["venue"],
                        "start_date": spec["start_date"],
                        "end_date": spec["end_date"],
                        "start_time": spec["start_time"],
                        "end_time": spec["end_time"],
                        "location": spec["location"],
                        "points": spec["points"],
                        "maximum_attende": spec["maximum_attende"],
                        "ticket_price": spec["ticket_price"],
                        "organization_fee": spec["organization_fee"],
                        "created_user": admin_user,
                        "updated_user": admin_user,
                        "status": "active",
                    },
                )

                rel_img = generate_tech_banner(
                    rel_path=spec["banner_file"],
                    title=spec["event_name"],
                    subtitle=spec["banner_sub"],
                    tag=spec["category"].code,
                    palette=spec["palette"],
                )
                EventImage.objects.update_or_create(event=ev_obj, defaults={"image": rel_img})

                EventAgenda.objects.filter(event=ev_obj).delete()
                for s_name, spk, st_t, ed_t in spec["agendas"]:
                    EventAgenda.objects.create(
                        event=ev_obj,
                        session_name=s_name,
                        speaker_name=spk,
                        start_time=st_t,
                        end_time=ed_t,
                        venue_name=spec["venue"],
                    )

                EventProposal.objects.update_or_create(
                    event_name=spec["event_name"],
                    defaults={
                        "organizer_name": org_obj.name,
                        "unit_type": spec["unit_type"],
                        "contact_person": spec["contact_person"],
                        "contact_phone": spec["contact_phone"],
                        "contact_email": spec["contact_email"],
                        "category": spec["category"],
                        "job_category": job_cat,
                        "venue": spec["venue"],
                        "start_date": spec["start_date"],
                        "end_date": spec["end_date"],
                        "start_time": spec["start_time"],
                        "end_time": spec["end_time"],
                        "expected_attendees": spec["maximum_attende"],
                        "ticket_price": spec["ticket_price"],
                        "estimated_fee": spec["organization_fee"],
                        "speaker_info": spec["speaker_info"],
                        "description": spec["description"],
                        "status": "approved",
                        "manager_note": spec["manager_note"],
                        "requested_by": spec["req_user"],
                        "reviewed_by": admin_user,
                        "approved_event": ev_obj,
                    },
                )
                created_events.append(ev_obj)

            # Tạo thêm 1 Đề xuất #4 ở trạng thái CHỜ DUYỆT (pending) để Admin bấm Duyệt trực tiếp khi demo
            EventProposal.objects.update_or_create(
                event_name="Hội thảo Kiến trúc Hệ thống Chịu tải Lớn với Cloud Native & Kubernetes 2027",
                defaults={
                    "organizer_name": "Công ty Cổ phần VNG Digital Business (VNG Cloud)",
                    "unit_type": "company",
                    "contact_person": "KS. Phạm Gia Hưng - Cloud Solutions Architect",
                    "contact_phone": "0935668899",
                    "contact_email": "hungpg@vngcloud.vn",
                    "category": cat_ops,
                    "job_category": job_cat,
                    "venue": "Phòng Hội thảo 305 - ĐH Kiến Trúc Đà Nẵng",
                    "start_date": date(2027, 1, 22),
                    "end_date": date(2027, 1, 22),
                    "start_time": time(8, 30),
                    "end_time": time(11, 30),
                    "expected_attendees": 150,
                    "ticket_price": 0,
                    "estimated_fee": 4000000,
                    "speaker_info": "KS. Phạm Gia Hưng - VNG Cloud",
                    "description": (
                        "Đề xuất phối hợp tổ chức hội thảo chuyên đề thiết kế hệ thống phân tán chịu tải hàng triệu kết nối đồng thời "
                        "cho sinh viên năm 3-4 Khoa CNTT. Kính đề nghị Ban Quản lý xét duyệt hội trường và xác nhận biểu phí."
                    ),
                    "status": "pending",
                    "manager_note": "",
                    "requested_by": rep_users["user4"],
                    "reviewed_by": None,
                    "approved_event": None,
                },
            )

        # ------------------------------------------------------------------
        # PHẦN 2: Tạo sẵn 250 sinh viên tham gia mẫu vào Sự kiện Quy mô lớn #1 (FPT TechDay 2027 - 260 chỗ)
        # và ~25-40 người tham gia mẫu cho Sự kiện #2 & #3
        # ------------------------------------------------------------------
        large_event = created_events[0]  # 260 chỗ -> nạp 250 sinh viên (96% lấp đầy, còn 10 chỗ trống!)
        evt_bootcamp = created_events[1]  # 100 chỗ -> nạp 18 sinh viên
        evt_innovation = created_events[2]  # 500 chỗ -> nạp 36 sinh viên

        total_students = 250
        existing_usernames = set(
            User.objects.filter(username__startswith="sv22ct").values_list("username", flat=True)
        )
        new_users = []
        for idx in range(1, total_students + 1):
            uname = f"sv22ct{idx:03d}"
            if uname in existing_usernames:
                continue
            ln = LAST_NAMES[(idx * 3) % len(LAST_NAMES)]
            mn = MIDDLE_NAMES[(idx * 7) % len(MIDDLE_NAMES)]
            fn = FIRST_NAMES[(idx * 11) % len(FIRST_NAMES)]
            mssv = f"225122{idx:04d}"
            new_users.append(
                User(
                    username=uname,
                    last_name=f"{ln} {mn}",
                    first_name=fn,
                    email=f"{mssv}@dau.edu.vn",
                    password=pw_hash,
                    is_active=True,
                )
            )
        if new_users:
            User.objects.bulk_create(new_users, batch_size=250)

        student_users = list(
            User.objects.filter(username__startswith="sv22ct").order_by("username")[:total_students]
        )

        # Bổ sung UserProfile cho các sinh viên chưa có
        existing_profile_uids = set(
            UserProfile.objects.filter(user__in=student_users).values_list("user_id", flat=True)
        )
        new_profiles = [
            UserProfile(
                user=u,
                phone=f"0905{u.id % 1000000:06d}",
                address="Khoa CNTT - ĐH Kiến Trúc Đà Nẵng",
            )
            for u in student_users
            if u.id not in existing_profile_uids
        ]
        if new_profiles:
            UserProfile.objects.bulk_create(new_profiles, batch_size=250)

        # Nạp 250 sinh viên vào Sự kiện lớn #1 (FPT TechDay 2027):
        # - 180 người Đã điểm danh QR ('attending')
        # - 58 người Chờ điểm danh ('waiting')
        # - 12 người Vắng mặt ('absent')
        with transaction.atomic():
            EventMember.objects.filter(event=large_event).delete()
            large_members = []
            for idx, stu in enumerate(student_users, start=1):
                if idx <= 180:
                    a_status = "attending"
                elif idx <= 238:
                    a_status = "waiting"
                else:
                    a_status = "absent"
                large_members.append(
                    EventMember(
                        event=large_event,
                        user=stu,
                        attend_status=a_status,
                        status="active",
                        created_user=admin_user,
                        updated_user=admin_user,
                    )
                )
            EventMember.objects.bulk_create(large_members, batch_size=250)

            # Cộng điểm thưởng rèn luyện cho 30 sinh viên tiêu biểu đầu tiên để bảng điểm cũng sinh động
            existing_coin_uids = set(
                UserCoin.objects.filter(user__in=student_users[:30]).values_list("user_id", flat=True)
            )
            new_coins = [
                UserCoin(
                    user=stu,
                    gain_type="event",
                    gain_coin=large_event.points,
                    status="active",
                    created_user=admin_user,
                    updated_user=admin_user,
                )
                for stu in student_users[:30]
                if stu.id not in existing_coin_uids
            ]
            if new_coins:
                UserCoin.objects.bulk_create(new_coins, batch_size=100)

            # Nạp 18 sinh viên mẫu vào Sự kiện #2 (Viettel Bootcamp)
            EventMember.objects.filter(event=evt_bootcamp).delete()
            EventMember.objects.bulk_create(
                [
                    EventMember(
                        event=evt_bootcamp,
                        user=stu,
                        attend_status="attending" if i <= 10 else "waiting",
                        status="active",
                        created_user=admin_user,
                        updated_user=admin_user,
                    )
                    for i, stu in enumerate(student_users[:18], start=1)
                ]
            )

            # Nạp 36 sinh viên mẫu vào Sự kiện #3 (DAU Open Innovation 500 chỗ)
            EventMember.objects.filter(event=evt_innovation).delete()
            EventMember.objects.bulk_create(
                [
                    EventMember(
                        event=evt_innovation,
                        user=stu,
                        attend_status="attending" if i <= 22 else "waiting",
                        status="active",
                        created_user=admin_user,
                        updated_user=admin_user,
                    )
                    for i, stu in enumerate(student_users[20:56], start=1)
                ]
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Hoàn tất! Đã tạo 3 sự kiện từ Đơn vị tổ chức (+1 đề xuất chờ duyệt):\n"
                f"  1) [ID={large_event.id}] {large_event.name} -> {large_event.registered_count}/{large_event.maximum_attende} chỗ "
                f"({large_event.occupancy_percent}% lấp đầy: 180 Đã điểm danh, 58 Chờ điểm danh, 12 Vắng mặt)\n"
                f"  2) [ID={evt_bootcamp.id}] {evt_bootcamp.name} -> {evt_bootcamp.registered_count}/{evt_bootcamp.maximum_attende} chỗ "
                f"(Cùng địa điểm ngày 15/01/2027 nhưng Ca chiều 13:30-17:00, phí vé 50.000đ)\n"
                f"  3) [ID={evt_innovation.id}] {evt_innovation.name} -> {evt_innovation.registered_count}/{evt_innovation.maximum_attende} chỗ "
                f"(Đại sự kiện 500 chỗ - CLB nội bộ trường)"
            )
        )
