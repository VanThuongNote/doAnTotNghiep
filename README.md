# 🎓 Hệ Thống Quản Lý Sự Kiện (Event Management System)

Đề tài Đồ án Tốt nghiệp của sinh viên **Nguyễn Văn Thương** – MSSV: **2251220272** – Lớp **22CT4**  
**Trường Đại học Kiến Trúc Đà Nẵng (DAU)** – Khoa Công Nghệ Thông Tin  
**Giảng viên hướng dẫn:** TS. Đoàn Duy Bình

---

## 📌 Giới Thiệu

**Hệ Thống Quản Lý Sự Kiện** là nền tảng web toàn diện được xây dựng bằng **Python / Django 6** và **MySQL**, giúp chuẩn hóa và tự động hóa toàn bộ quy trình tổ chức sự kiện tại trường đại học hoặc doanh nghiệp:

- **Quản lý sự kiện trọn vòng đời:** Lập kế hoạch, tạo lịch trình diễn giả (Agenda), định vị tọa độ bản đồ số, kiểm soát chỉ tiêu chỗ ngồi và trạng thái sự kiện.
- **Đăng ký & Hàng đợi thông minh (Smart Auto-Waitlist):** Đăng ký 1 chạm, tự động xếp hàng đợi khi hết chỗ và tự động đôn vé (`FIFO`) kèm thông báo Email/In-app ngay khi có người hủy vé.
- **Vé điện tử QR Offline:** Tự động phát hành vé dạng thẻ lên máy bay (*Boarding Pass*) đính kèm mã QR sinh cục bộ (`Base64 PNG`), hoạt động 100% không phụ thuộc API bên thứ ba.
- **Điểm danh QR Chống Gian Lận Kép (Anti-Cheat Check-in):** Quét mã QR qua Camera hoặc nhập mã trực tiếp, tích hợp kiểm tra vị trí **GPS Geofencing** (bán kính $\le 200\text{m}$ theo công thức Haversine) và **Khung giờ điểm danh hợp lệ** (mở cổng trước 60 phút), đồng thời tự động khóa mã QR đối với vé bị đánh dấu Vắng mặt.
- **Cộng điểm rèn luyện, Phân hạng thành viên & Cấp chứng nhận:** Tự động cộng/thu hồi điểm thưởng khi điểm danh, vinh danh Top 3 trên Bảng xếp hạng và cấp **Giấy chứng nhận điện tử (Certificate of Attendance)** chuẩn A4 bảo mật bằng mã băm `SHA-256`.

---

## 🛠️ Công Nghệ Sử Dụng

| Thành phần | Công nghệ / Thư viện |
|---|---|
| **Backend** | Python 3.12, Django 6.0.3 (`django-crispy-forms`, `django-ckeditor`, `django-TempMail` / SMTP) |
| **Frontend** | HTML5, CSS3, JavaScript (ES6), Bootstrap 4, AdminLTE 3, FontAwesome 5 |
| **Cơ sở dữ liệu** | MySQL 8.x (`mysqlclient`) & hỗ trợ SQLite3 dự phòng (`DB_ENGINE=sqlite3`) |
| **Bản đồ & Lịch** | Leaflet.js + Đa lớp bản đồ (CartoDB Voyager, Esri Satellite, OpenStreetMap), FullCalendar |
| **Mã QR & Chống gian lận** | Sinh mã QR Offline (`Pillow` / ma trận QR nội bộ), Quét Camera (`html5-qrcode`), Định vị GPS (`Geolocation API` + Haversine) |
| **Biểu đồ & Báo cáo** | Chart.js (Thống kê trực quan), OpenPyXL (Xuất báo cáo Excel `.xlsx`), iCalendar (`.ics`), In ấn / Xuất PDF A4 |
| **Công cụ phát triển** | Visual Studio Code, MySQL Workbench, Git / GitHub |

---

## ✨ Các Chức Năng Nổi Bật

### 1. Phân hệ Quản trị viên / Ban tổ chức (Admin)
- **Dashboard Điều hành Trực quan:** Thống kê tổng quan theo thời gian thực, biểu đồ phân bố sự kiện theo danh mục, tỷ lệ điểm danh/vắng mặt và danh sách sự kiện sắp diễn ra.
- **Quản lý Danh mục & Sự kiện:** Tạo, chỉnh sửa, xóa danh mục và sự kiện với trình soạn thảo văn bản phong phú (CKEditor), upload ảnh bìa, thiết lập lịch trình các phiên diễn giả (`EventAgenda`) và ghim tọa độ trực tiếp trên bản đồ 3 lớp (*Đường phố / Vệ tinh / OSM Chuẩn*).
- **Cổng Điểm danh QR Chống Gian Lận (`/events/checkin/`):**
  - Quét mã QR trực tiếp bằng Camera điện thoại/laptop hoặc chọn từ danh sách theo sự kiện (AJAX không tải lại trang, có âm báo thành công/cảnh báo).
  - **Kiểm tra GPS Geofencing:** Đối chiếu khoảng cách thực tế từ thiết bị đến tọa độ sự kiện ($\le 200\text{m}$).
  - **Kiểm tra Khung giờ (Time Window):** Chỉ mở điểm danh tự động từ 60 phút trước giờ bắt đầu đến khi kết thúc sự kiện (hỗ trợ nút *Admin Override* cho Ban tổ chức trong trường hợp đặc biệt).
  - Quản lý trạng thái linh hoạt: *Check-in*, *Đánh dấu Vắng mặt*, *Hủy Check-in / Khôi phục chờ* hoặc *Đánh dấu Vắng mặt hàng loạt* cho những người không đến.
- **Quản lý Thành viên, Điểm thưởng & Xuất báo cáo:**
  - Tự động cộng điểm thưởng (`points`) khi Check-in và tự động thu hồi điểm nếu hủy Check-in hoặc chuyển sang Vắng mặt.
  - Xuất danh sách người tham gia, trạng thái điểm danh và thông tin liên hệ ra file **Excel (`.xlsx`)** định dạng chuẩn.

### 2. Phân hệ Người dùng / Sinh viên (User)
- **Khám phá Sự kiện Đa chiều:** Tìm kiếm theo từ khóa, lọc theo danh mục/trạng thái, xem trên **Lịch sự kiện (FullCalendar)** hoặc **Bản đồ sự kiện tương tác**.
- **Đăng ký 1 chạm & Hàng đợi Tự động (Smart Auto-Waitlist):**
  - Tự động kiểm tra giới hạn chỗ ngồi (`maximum_attende`) và hạn đăng ký.
  - Khi sự kiện đã đủ chỗ, sinh viên có thể bấm **"Đăng ký vào Hàng đợi (Waitlist)"**. Ngay khi có người hủy vé chính thức, hệ thống tự động đôn người đầu tiên trong hàng đợi lên danh sách chính thức và gửi thông báo.
- **Quản lý Vé của tôi (`Boarding Pass` UI):**
  - Giao diện vé máy bay hiện đại với bộ lọc nhanh (*Tất cả, Chờ điểm danh, Đã điểm danh, Hàng đợi, Vắng mặt*).
  - **Khóa QR an toàn:** Vé ở trạng thái *Vắng mặt* sẽ tự động bị làm mờ và đóng dấu khóa mã QR để ngăn chặn quét lại trái phép.
  - Hỗ trợ đồng bộ lịch sự kiện vào **Google Calendar**, tải tệp **iCalendar (`.ics`)** hoặc in vé nhanh.
- **Giấy Chứng nhận Điện tử (`SHA-256` Certificate):** Sinh viên hoàn thành điểm danh (`attending`) được cấp ngay Giấy chứng nhận chuẩn A4 có mã xác thực `CERT-...` duy nhất, hỗ trợ in màu hoặc lưu PDF.
- **Hạng Thành viên & Bảng Vinh danh (Gamification):**
  - Tích lũy điểm sự kiện để thăng hạng: **Tân Binh CNTT** $\rightarrow$ **Thành Viên Tích Cực** ($\ge 100$ điểm) $\rightarrow$ **Chuyên Gia Sự Kiện** ($\ge 300$ điểm) $\rightarrow$ **Đại Sứ Công Nghệ** ($\ge 500$ điểm).
  - Bảng xếp hạng vinh danh **Podium Top 3** sinh viên tích cực nhất.
- **Tiện ích Cá nhân & Bảo mật:** Danh sách yêu thích (Wishlist), đánh giá 1–5 sao & bình luận sau sự kiện, trung tâm thông báo In-app, cập nhật hồ sơ cá nhân và khôi phục mật khẩu bằng **mã OTP 6 số qua Email**.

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
2. Cấu hình thông tin kết nối MySQL trong `event_management/settings.py` (hoặc đặt biến môi trường `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`):
   - Mặc định: `NAME='quanlysukien'`, `USER='root'`, `PASSWORD='2111'`, `HOST='127.0.0.1'`, `PORT='3306'`.

#### Cách B: Sử dụng SQLite3 (Chạy thử nhanh không cần cài MySQL)
Chỉ cần đặt biến môi trường `DB_ENGINE=sqlite3` trước khi chạy lệnh:
```powershell
$env:DB_ENGINE="sqlite3"
```

### Bước 4: Chạy Migrations để khởi tạo bảng dữ liệu

```bash
python manage.py migrate
```

### Bước 5: Tạo dữ liệu mẫu tự động (Khuyến nghị khi Demo)

Dự án tích hợp sẵn lệnh `seed_it_events` giúp khởi tạo tự động **10 danh mục CNTT/AI**, **14+ sự kiện công nghệ** (kèm ảnh banner, tọa độ bản đồ, lịch trình diễn giả) và **4 tài khoản sinh viên mẫu**:

```bash
python manage.py seed_it_events
```

Nếu muốn tạo thêm tài khoản Quản trị viên (Superuser) riêng:
```bash
python manage.py createsuperuser
```

### Bước 6: Khởi động Server

```bash
python manage.py runserver
```

Truy cập ứng dụng tại: **http://127.0.0.1:8000/**

> 💡 **Mẹo quét QR bằng điện thoại:** Khi chạy trên mạng LAN hoặc triển khai lên Cloud (Render, Railway, VPS) / dùng `ngrok http 8000` có giao thức **HTTPS**, bạn có thể dùng điện thoại mở trực tiếp trang `/events/checkin/` để quét mã QR trên vé của người tham dự bằng Camera sau.

---

## 🔑 Tài Khoản Dùng Thử (Sau khi chạy `seed_it_events`)

| Vai trò | Tên đăng nhập (`username`) | Mật khẩu (`password`) | Ghi chú dữ liệu mẫu |
|---|---|---|---|
| **Quản trị viên (Admin)** | *(Tạo bằng `createsuperuser`)* | *(Do bạn đặt)* | Toàn quyền quản lý sự kiện, quét QR điểm danh, xuất Excel |
| **Sinh viên mẫu 1** | `user1` | `123456azz` | Có sẵn vé Đã điểm danh (kèm Chứng nhận A4), Chờ điểm danh & Vắng mặt |
| **Sinh viên mẫu 2** | `user2` | `123456azz` | Có sẵn vé Đã điểm danh, Chờ điểm danh & Điểm thưởng tích lũy |
| **Sinh viên mẫu 3** | `user3` | `123456azz` | Có sẵn vé tham gia các sự kiện AI / Cloud / Cybersecurity |
| **Sinh viên mẫu 4** | `user4` | `123456azz` | Có sẵn vé tham gia sự kiện & điểm xếp hạng trên Bảng vinh danh |

---

## 📂 Cấu Trúc Thư Mục Dự Án

```text
DATN/
├── event_management/                  # Cấu hình lõi của dự án Django
│   ├── settings.py                    # Cấu hình Database, Email SMTP, Static/Media, Bảo mật
│   ├── urls.py                        # Định tuyến URL gốc (Auth, Dashboard, OTP, Events)
│   ├── views.py                       # Xử lý Dashboard phân quyền, Đăng nhập/Đăng ký, OTP Email, Hồ sơ
│   └── forms.py                       # Biểu mẫu Đăng nhập, Đăng ký, Cập nhật Profile
├── events/                            # Ứng dụng chính quản lý sự kiện
│   ├── management/commands/
│   │   └── seed_it_events.py          # Lệnh tự động sinh dữ liệu mẫu CNTT/AI & tài khoản demo
│   ├── migrations/                    # Lịch sử khởi tạo và nâng cấp bảng CSDL (0001 -> 0007)
│   ├── models.py                      # Định nghĩa 13 Models (Event, EventMember, UserCoin, OTP, v.v.)
│   ├── views.py                       # Logic sự kiện, Check-in QR chống gian lận, Auto-Waitlist, Xuất Excel
│   ├── qrcode_utils.py                # Bộ sinh mã QR Offline (Base64 PNG) không cần mạng ngoài
│   ├── forms.py                       # Biểu mẫu tạo/sửa Sự kiện, Hình ảnh, Lịch trình (Agenda)
│   ├── admin.py                       # Cấu hình trang quản trị Django Admin
│   ├── urls.py                        # Định tuyến chi tiết cho phân hệ `/events/`
│   └── tests.py                       # Bộ kiểm thử tự động (Unit Tests)
├── templates/                         # Giao diện người dùng (HTML5 / Django Templates / AdminLTE 3)
│   ├── base/                          # Khung giao diện chung (base, header, navbar, sidebar, footer, js)
│   ├── events/                        # Giao diện sự kiện, Vé QR, Cổng Check-in, Bản đồ, Chứng nhận A4
│   ├── dashboard.html                 # Bảng điều khiển cá nhân hóa theo quyền Admin / Sinh viên
│   ├── login.html / register.html     # Giao diện xác thực người dùng
│   ├── forgot_password.html           # Giao diện khôi phục mật khẩu bằng OTP 6 số
│   └── profile.html                   # Giao diện quản lý hồ sơ cá nhân
├── static/                            # Tài nguyên tĩnh (CSS, JavaScript, Fonts, Plugins)
├── media/                             # Tài nguyên tải lên (Banner sự kiện, Avatar người dùng)
├── manage.py                          # Công cụ dòng lệnh quản lý dự án Django
└── requirements.txt                   # Danh sách các gói thư viện Python của dự án
```

---

## 👨‍💻 Thông Tin Tác Giả

- **Sinh viên thực hiện:** Nguyễn Văn Thương
- **MSSV:** 2251220272 – **Lớp:** 22CT4 – **Khóa:** 2022–2026
- **Email:** [Thuong_2251220272@dau.edu.vn](mailto:Thuong_2251220272@dau.edu.vn)
- **Đơn vị:** Khoa Công Nghệ Thông Tin – Trường Đại học Kiến Trúc Đà Nẵng (DAU)
