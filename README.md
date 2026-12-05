# 🎓 Hệ Thống Quản Lý Sự Kiện (Event Management System)

Đề tài Đồ án Tốt nghiệp của sinh viên **Nguyễn Văn Thương** – MSSV: **2251220272** – Lớp **22CT4**  
**Trường Đại học Kiến Trúc Đà Nẵng (DAU)** – Khoa Công Nghệ Thông Tin  
**Giảng viên hướng dẫn:** TS. Đoàn Duy Bình

---

## 📌 Giới Thiệu

**Hệ Thống Quản Lý Sự Kiện** là nền tảng web được xây dựng bằng **Python / Django 6** và **MySQL**, giúp chuẩn hóa và tự động hóa toàn bộ quy trình tổ chức, tiếp nhận đề xuất tổ chức, phát hành vé QR và điểm danh sự kiện quy mô từ nhỏ đến lớn:

- **Cổng Sự kiện Công khai (Xem trước không cần đăng ký):** Khách vãng lai có thể xem ngay danh sách sự kiện nổi bật trên Trang chính (`/`), xem chi tiết, lọc theo chuyên đề / mức phí / quy mô, xem Lịch & Bản đồ tương tác; khi muốn đăng ký vé mới cần đăng nhập (tự động chuyển hướng về sự kiện vừa chọn qua `?next=`).
- **Quản lý Cơ quan Tổ chức, Biểu phí & Phê duyệt mở Sự kiện:** Cho phép cá nhân/đơn vị muốn tổ chức sự kiện liên hệ Người quản lý, tra cứu bảng biểu phí theo quy mô, gửi yêu cầu tổ chức (`EventProposal`) để Người quản lý (Admin) thẩm định và phê duyệt tạo sự kiện chính thức.
- **Kiểm soát xung đột Địa điểm & Khung giờ:** Tự động ngăn chặn đặt trùng **cùng địa điểm + trùng khung giờ** (`start_time` – `end_time`), nhưng vẫn cho phép tổ chức nhiều sự kiện tại **cùng 1 địa điểm nếu khác khung giờ** (ví dụ: ca sáng `08:00–11:30` và ca chiều `13:30–17:00`).
- **Quản lý Sự kiện quy mô lớn (hàng trăm – hàng nghìn người tham gia):** Gắn nhãn phân loại quy mô (`Quy mô lớn ≥200 chỗ`, `Đại sự kiện ≥500 chỗ`), chống lố chỗ ngồi khi đăng ký đồng thời bằng khóa giao dịch CSDL (`transaction.atomic` + `select_for_update`), tối ưu truy vấn (`Database Index` + `aggregate`/`annotate`), phân trang & tìm kiếm Server ở cả cổng Check-in lẫn Danh sách người tham dự.
- **Đăng ký & Hàng đợi thông minh (Smart Auto-Waitlist `FIFO`):** Đăng ký 1 chạm, tự động xếp hàng đợi khi hết chỗ và tự động đôn vé kèm thông báo khi có người hủy vé.
- **Vé điện tử QR Offline & Điểm danh Chống Gian Lận Kép:** Vé dạng *Boarding Pass* sinh QR cục bộ (`Base64 PNG`), quét Camera hoặc nhập mã kết hợp **GPS Geofencing** ($\le 200\text{m}$ theo công thức Haversine), **Khung giờ điểm danh** (mở trước 60 phút) và tự khóa QR khi bị đánh dấu Vắng mặt.
- **Điểm rèn luyện, Xếp hạng & Chứng nhận A4 (`SHA-256`):** Tự động cộng/thu hồi điểm thưởng, vinh danh Podium Top 3 và cấp Giấy chứng nhận điện tử chuẩn A4 có mã xác thực duy nhất.

---

## 🛠️ Công Nghệ Sử Dụng

| Thành phần | Công nghệ / Thư viện |
|---|---|
| **Backend** | Python 3.12, Django 6.0.3 (`django-crispy-forms`, `crispy-bootstrap4`, `django-ckeditor`, `django-betterforms`, `python-dotenv`) |
| **Frontend** | HTML5, CSS3, JavaScript (ES6), Bootstrap 4, AdminLTE 3, FontAwesome 5 |
| **Cơ sở dữ liệu** | MySQL 8.x (`mysqlclient`) & hỗ trợ SQLite3 dự phòng (`DB_ENGINE=sqlite3`) |
| **Bản đồ & Lịch** | Leaflet.js + Bản đồ 3 lớp (**OpenStreetMap Chuẩn**, **Esri Đường phố**, **Esri Vệ tinh**), FullCalendar |
| **Mã QR & Chống gian lận** | Sinh mã QR Offline (`Pillow` / `events/qr_utils.py`), Quét Camera (`html5-qrcode`), Định vị GPS (`Geolocation API` + Haversine) |
| **Biểu đồ & Báo cáo** | Chart.js (Thống kê trực quan), OpenPyXL (Xuất báo cáo Excel `.xlsx`), iCalendar (`.ics`), In ấn / Xuất PDF A4 |
| **Công cụ phát triển** | Visual Studio Code, MySQL Workbench, Git / GitHub |

---

## ✨ Các Chức Năng Nổi Bật

### 1. Phân hệ Người quản lý / Ban tổ chức (Admin: `is_staff` / `is_superuser`)
- **Dashboard Điều hành Trực quan:** Thống kê theo thời gian thực (Tổng sự kiện, Đề xuất chờ duyệt, Vé đã phát, Tỷ lệ điểm danh), biểu đồ phân bố theo danh mục và bộ lọc sự kiện trên Trang chính.
- **Quản lý Đơn vị Tổ chức, Biểu phí & Duyệt Yêu cầu Mở Sự kiện (`/events/organizers/`, `/events/proposals/manage/`):**
  - Quản lý danh bạ cơ quan tổ chức (`EventOrganizer`: Khoa/Viện, CLB/Đoàn-Hội, Doanh nghiệp, Cơ quan ngoài).
  - Thẩm định đề xuất xin tổ chức (`EventProposal`), điều chỉnh/chốt mức phí dịch vụ, kiểm tra tự động xung đột địa điểm – khung giờ và phê duyệt để hệ thống tự khởi tạo `Event` + `EventAgenda` + ảnh banner công khai lên Trang chính.
- **Quản lý Danh mục & Sự kiện:** Tạo, sửa, xóa danh mục và sự kiện với CKEditor, ảnh bìa, lịch trình diễn giả (`EventAgenda`), quy mô chỗ ngồi, phí vé tham dự, phí tổ chức và ghim tọa độ bản đồ 3 lớp.
- **Cổng Quét QR Check-in tốc độ cao (`/events/checkin/`):**
  - Quét mã QR bằng Camera hoặc thao tác AJAX không tải lại trang, hỗ trợ phân trang **30 người/trang**, lọc theo sự kiện/trạng thái và tìm kiếm trực tiếp trên Server theo tên, tài khoản, email, mã vé.
  - Kiểm tra **GPS Geofencing** ($\le 200\text{m}$) và **Khung giờ điểm danh** (mở trước 60 phút, có nút *Admin Override* khi cần).
  - Chốt vắng mặt hàng loạt (`mark_all_waiting_absent`) chỉ với 1 cú click khi kết thúc sự kiện đông người.
- **Quản lý Người tham dự & Xuất Excel (`/events/join-event-list/`, `/events/export/excel/`):** Phân trang 15 người/trang, tìm kiếm Server xuyên suốt các trang, cộng/thu hồi điểm tự động và xuất danh sách ra file **Excel (`.xlsx`)** định dạng chuẩn.

### 2. Phân hệ Khách tham quan & Người dùng / Sinh viên (Guest / User)
- **Xem Sự kiện Tự do Không Cần Đăng Ký Tài Khoản:** Truy cập trực tiếp Trang chính (`/`), Danh sách sự kiện (`/events/event-list/`), Chi tiết sự kiện, Chuyên đề, Lịch & Bản đồ, và Danh bạ Đơn vị Tổ chức & Biểu phí.
- **Liên hệ Người quản lý để Mở Sự kiện Mới (`/events/proposals/create/`):** Cá nhân/đơn vị xem bảng biểu phí tham khảo, chọn địa điểm và khung giờ (tự kiểm tra trùng lịch), gửi đề xuất tới Ban Quản Lý và theo dõi kết quả duyệt tại `/events/proposals/my/`.
- **Đăng ký Vé 1 Chạm & Hàng đợi Tự động (`Smart Auto-Waitlist FIFO`):**
  - Khóa giao dịch CSDL chống vượt quá sức chứa khi hàng trăm người bấm đăng ký cùng lúc.
  - Khi đủ chỗ, người dùng có thể bấm **"Vào Danh Sách Chờ (Waitlist)"**; ngay khi có người hủy vé, hệ thống tự động đôn người xếp đầu (`FIFO`) lên vé chính thức và gửi thông báo.
- **Vé Điện Tử `Boarding Pass` & Giấy Chứng Nhận A4 (`SHA-256`):**
  - Quản lý vé cá nhân tại `/events/my-tickets/`, tự động làm mờ và khóa QR nếu vé ở trạng thái *Vắng mặt*.
  - Đồng bộ **Google Calendar**, tải lịch **`.ics`**, nhận **Giấy chứng nhận điện tử** chuẩn A4 sau khi điểm danh thành công.
- **Hạng Thành Viên, Wishlist & Bảo mật:** Tích điểm thăng hạng (*Tân Binh CNTT* $\rightarrow$ *Thành Viên Tích Cực* $\rightarrow$ *Chuyên Gia Sự Kiện* $\rightarrow$ *Đại Sứ Công Nghệ*), Bảng vinh danh Top 3, Đánh giá 1–5 sao, Thông báo In-app và Khôi phục mật khẩu bằng **OTP 6 số qua Email**.

---

## ⚙️ Hướng Dẫn Cài Đặt & Chạy Dự Án

### Yêu cầu hệ thống
- **Python:** 3.10 trở lên (khuyến nghị Python 3.12)
- **Cơ sở dữ liệu:** MySQL Server 8.x & MySQL Workbench (hoặc dùng SQLite3 có sẵn để chạy thử nhanh)

### Bước 1: Clone mã nguồn từ GitHub

```bash
git clone https://github.com/VanThuongNote/doAnTotNghiep.git
cd doAnTotNghiep
```

### Bước 2: Tạo môi trường ảo và cài đặt thư viện

```bash
# Tạo môi trường ảo (khuyến nghị)
python -m venv venv

# Kích hoạt môi trường ảo trên Windows (PowerShell / CMD)
venv\Scripts\activate

# Hoặc trên macOS / Linux
source venv/bin/activate

# Cài đặt đầy đủ các thư viện trong requirements.txt
pip install -r requirements.txt
```

### Bước 3: Khởi tạo Cơ sở dữ liệu

#### Cách A: Sử dụng MySQL (Mặc định)
1. Mở **MySQL Workbench** và chạy lệnh SQL sau để tạo database:
   ```sql
   CREATE DATABASE quanlysukien
   CHARACTER SET utf8mb4
   COLLATE utf8mb4_unicode_ci;
   ```
2. Cấu hình thông tin kết nối MySQL bằng biến môi trường `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` (hoặc chỉnh trực tiếp trong `event_management/settings.py`; mặc định `NAME='quanlysukien'`, `USER='root'`, `PASSWORD=''`, `HOST='localhost'`, `PORT='3306'`).

#### Cách B: Sử dụng SQLite3 (Chạy thử nhanh không cần cài MySQL)
Đặt biến môi trường `DB_ENGINE=sqlite3` trước khi chạy lệnh:
```powershell
$env:DB_ENGINE="sqlite3"
```

### Bước 4: Chạy Migrations để khởi tạo bảng dữ liệu

```bash
python manage.py migrate
```

### Bước 5: Tạo dữ liệu mẫu tự động (Khuyến nghị khi Demo)

- Khởi tạo **10+ danh mục CNTT/AI**, **14+ sự kiện công nghệ**, cơ quan tổ chức mẫu, ảnh banner, tọa độ bản đồ và 4 tài khoản sinh viên mẫu (`user1`..`user4`):
  ```bash
  python manage.py seed_it_events
  ```
- *(Tùy chọn cho kịch bản Đơn vị tổ chức & Sự kiện đông người)* Đóng vai 3 Đơn vị tổ chức tạo **3 sự kiện mới** (gồm 2 sự kiện cùng hội trường nhưng khác khung giờ sáng/chiều), **1 đề xuất đang chờ duyệt** và nạp sẵn **250 sinh viên tham gia mẫu** (`sv22ct001`..`sv22ct250`) để trình diễn phân trang & xuất Excel:
  ```bash
  python manage.py seed_organizer_large_demo
  ```
- Nếu muốn tạo tài khoản Quản trị viên (Superuser) riêng:
  ```bash
  python manage.py createsuperuser
  ```

### Bước 6: Khởi động Server & Chạy kiểm thử

```bash
python manage.py runserver
```

Truy cập ứng dụng tại: **http://127.0.0.1:8000/**

Chạy bộ kiểm thử tự động (Unit Tests):
```powershell
$env:DB_ENGINE="sqlite3"; python manage.py test
```

> 💡 **Mẹo quét QR bằng điện thoại:** Khi triển khai lên Cloud / HTTPS hoặc dùng `ngrok http 8000`, bạn có thể mở trang `/events/checkin/` trực tiếp trên điện thoại để quét mã QR trên vé của người tham dự bằng Camera sau.

---

## 🔑 Tài Khoản Dùng Thử (Sau khi chạy lệnh `seed`)

| Vai trò | Tên đăng nhập (`username`) | Mật khẩu (`password`) | Ghi chú dữ liệu mẫu |
|---|---|---|---|
| **Người quản lý (Admin)** | *(Tạo bằng `createsuperuser`)* | *(Do bạn đặt)* | Toàn quyền duyệt yêu cầu tổ chức, tạo sự kiện, quét QR điểm danh, xuất Excel |
| **Thành viên / Đại diện ĐV 1** | `user1` | `123456azz` | Có sẵn vé Đã điểm danh (Chứng nhận A4), Chờ điểm danh, Vắng mặt & đề xuất đã gửi |
| **Thành viên / Đại diện ĐV 2–4** | `user2`, `user3`, `user4` | `123456azz` | Dữ liệu vé tham gia sự kiện, điểm thưởng xếp hạng & đề xuất tổ chức |
| **250 Sinh viên demo quy mô lớn** | `sv22ct001` .. `sv22ct250` | `123456azz` | Được tạo khi chạy `seed_organizer_large_demo` cho sự kiện 260 chỗ |

---

## 📂 Cấu Trúc Thư Mục Dự Án

Mã nguồn được tổ chức theo mô hình module hóa theo từng nhóm chức năng nghiệp vụ rõ ràng (giữ nguyên `app_label = 'events'` ở tầng Model để bảo toàn toàn bộ bảng dữ liệu & migrations MySQL):

```text
DATN/
├── event_management/                  # Cấu hình lõi & Điều hành Trang chính
│   ├── settings.py                    # Cấu hình MySQL/SQLite, SMTP Email, Static/Media, Bảo mật
│   ├── urls.py                        # Định tuyến URL gốc (Dashboard, Accounts, Notifications, Events)
│   ├── views.py                       # Trang chính Công khai (/) + Dashboard điều hành theo quyền
│   └── forms.py                       # Re-export các biểu mẫu dùng chung
├── events/                            # Phân hệ lõi Sự kiện & Tiện ích chung (app_label='events')
│   ├── migrations/                    # Lịch sử khởi tạo và nâng cấp bảng CSDL (0001 -> 0009)
│   ├── models.py                      # Định nghĩa Event, EventImage, EventAgenda, EventFeedback (& re-export 16 Models)
│   ├── views.py                       # Tạo/Sửa/Xóa sự kiện, Chi tiết, Tìm kiếm, Lịch & Bản đồ, Xuất Excel/.ics
│   ├── forms.py                       # EventForm (kiểm tra trùng Địa điểm + Khung giờ, phí vé/phí tổ chức)
│   ├── qr_utils.py                    # Bộ sinh mã QR Offline (Base64 PNG) không cần API ngoài
│   ├── banner_utils.py                # Bộ sinh ảnh banner công nghệ cho sự kiện mới duyệt
│   ├── notifications.py               # Hàm tạo & gửi thông báo In-app / Email
│   ├── context_processors.py          # Đưa số thông báo chưa đọc vào toàn bộ giao diện
│   ├── admin.py                       # Cấu hình Django Admin cho Event & kết nối admin các phân hệ
│   ├── urls.py                        # Định tuyến riêng phân hệ Sự kiện (/events/event-create/, detail/, calendar/...)
│   └── tests.py                       # Bộ kiểm thử tự động (Unit Tests)
├── organizers/                        # Phân hệ Cơ quan Tổ chức, Biểu phí & Duyệt Đề xuất
│   ├── models.py / admin.py           # EventOrganizer, EventProposal + cấu hình Django Admin
│   ├── views.py                       # Danh bạ & Biểu phí, Gửi yêu cầu, Admin duyệt/từ chối & xác nhận phí TC
│   ├── forms.py                       # EventOrganizerForm, EventProposalForm (kiểm tra trùng lịch)
│   └── urls.py                        # /events/organizers/, /events/proposals/...
├── checkin/                           # Phân hệ Đăng ký Vé, Thanh toán QR, Auto-Waitlist & Check-in GPS
│   ├── models.py / admin.py           # EventMember, EventUserWishList (kèm Index & trạng thái thanh toán)
│   ├── helpers.py                     # Auto-Waitlist FIFO, giải mã vé, thống kê 1 truy vấn SQL
│   ├── registration_views.py          # Đăng ký khóa giao dịch atomic, Hủy vé, Quản lý người tham dự
│   ├── ticket_views.py                # Vé QR, Thanh toán Techcombank QR, Chứng nhận A4 SHA-256
│   ├── qr_views.py                    # Cổng Quét QR Check-in phân trang/AJAX & Điểm danh GPS Haversine
│   ├── wishlist_views.py              # Danh sách sự kiện yêu thích (Wishlist)
│   ├── views.py / forms.py / urls.py  # Xuất views, biểu mẫu & định tuyến phân hệ checkin
├── categories/                        # Phân hệ Danh mục Sự kiện & Phân quyền Admin
│   ├── models.py / admin.py           # EventCategory, JobCategory
│   ├── views.py / forms.py / urls.py  # AdminRequiredMixin, @admin_required & CRUD Danh mục
├── rewards/                           # Phân hệ Điểm rèn luyện & Bảng vinh danh
│   ├── models.py / admin.py           # UserCoin
│   ├── views.py / forms.py / urls.py  # Cộng/thu hồi điểm tự động, Hạng thành viên & Podium Top 3
├── accounts/                          # Phân hệ Tài khoản, Hồ sơ & Khôi phục mật khẩu OTP
│   ├── models.py / admin.py           # UserProfile, PasswordResetOTP
│   ├── views.py / forms.py / urls.py  # Đăng nhập (?next=), Đăng ký, Quên mật khẩu OTP 6 số, Hồ sơ
├── notifications/                     # Phân hệ Thông báo In-app & Cấu hình Email
│   ├── models.py / admin.py           # Notification, NotificationSetting
│   ├── views.py / urls.py             # Xem, đánh dấu đã đọc, xóa thông báo
├── templates/                         # Giao diện HTML5 / Django Templates tách riêng theo từng phân hệ
│   ├── base/                          # Khung giao diện chung (base, header, navbar, sidebar, footer, js)
│   ├── accounts/                      # login, register, forgot_password, profile, settings
│   ├── categories/                    # Danh sách, tạo, sửa, xóa Danh mục
│   ├── checkin/                       # Cổng Check-in QR, Vé điện tử QR, Chứng nhận A4, Wishlist
│   ├── events/                        # Danh sách, Chi tiết, Tạo/Sửa/Xóa sự kiện, Lịch & Bản đồ
│   ├── notifications/                 # Trung tâm thông báo
│   ├── organizers/                    # Danh bạ đơn vị, Biểu phí, Gửi & Duyệt đề xuất tổ chức
│   ├── rewards/                       # Bảng vinh danh & Điểm rèn luyện
│   └── dashboard.html                 # Trang chính Công khai & Dashboard điều hành
├── docs/                              # Tài liệu mô tả các phân hệ (Authentication, Dashboard, Event, QR Check-in)
├── static/                            # Tài nguyên tĩnh (CSS, JavaScript, Fonts, Plugins)
├── media/                             # Tài nguyên tải lên (Banner sự kiện, Avatar người dùng)
├── manage.py                          # Công cụ dòng lệnh Django
└── requirements.txt                   # Danh sách thư viện Python
```

---

## 👨‍💻 Thông Tin Tác Giả

- **Sinh viên thực hiện:** Nguyễn Văn Thương
- **MSSV:** 2251220272 – **Lớp:** 22CT4 – **Khóa:** 2022–2026
- **Email:** [Thuong_2251220272@dau.edu.vn](mailto:Thuong_2251220272@dau.edu.vn)
- **Đơn vị:** Khoa Công Nghệ Thông Tin – Trường Đại học Kiến Trúc Đà Nẵng (DAU)
