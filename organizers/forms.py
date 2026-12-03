from datetime import time
from django import forms

from .models import EventOrganizer, EventProposal
from events.models import Event


class EventOrganizerForm(forms.ModelForm):
    class Meta:
        model = EventOrganizer
        fields = ['name', 'code', 'unit_type', 'contact_person', 'phone', 'email', 'address', 'status']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'VD: Đoàn Khoa CNTT / Công ty FPT Software'}),
            'code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'VD: ORG-CNTT01'}),
            'unit_type': forms.Select(attrs={'class': 'form-control'}),
            'contact_person': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Họ tên người phụ trách'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '0905xxxxxx'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'lienhe@donvi.vn'}),
            'address': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Địa chỉ cơ quan / văn phòng'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
        }


class EventProposalForm(forms.ModelForm):
    class Meta:
        model = EventProposal
        fields = [
            'organizer_name', 'unit_type', 'contact_person', 'contact_phone', 'contact_email',
            'event_name', 'category', 'job_category', 'venue',
            'start_date', 'end_date', 'start_time', 'end_time',
            'expected_attendees', 'ticket_price', 'estimated_fee',
            'speaker_info', 'description',
        ]
        widgets = {
            'organizer_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'VD: CLB Tin học Sinh viên / Công ty Phần mềm ABC'}),
            'unit_type': forms.Select(attrs={'class': 'form-control', 'id': 'id_unit_type'}),
            'contact_person': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Họ và tên người đại diện làm việc với Quản lý'}),
            'contact_phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Số điện thoại liên hệ trực tiếp'}),
            'contact_email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email nhận phản hồi phê duyệt'}),
            'event_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tên hội thảo / sự kiện dự kiến tổ chức'}),
            'category': forms.Select(attrs={'class': 'form-control'}),
            'job_category': forms.Select(attrs={'class': 'form-control'}),
            'venue': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'VD: Hội trường A - ĐH Kiến Trúc Đà Nẵng'}),
            'start_date': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'start_time': forms.TimeInput(format='%H:%M', attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'class': 'form-control', 'type': 'time'}),
            'expected_attendees': forms.NumberInput(attrs={'class': 'form-control', 'min': 10, 'id': 'id_expected_attendees'}),
            'ticket_price': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'placeholder': 'Nhập 0 nếu sự kiện Miễn phí'}),
            'estimated_fee': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'id': 'id_estimated_fee', 'placeholder': 'Để 0 hệ thống sẽ tự tính theo biểu phí quy mô'}),
            'speaker_info': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'VD: TS. Nguyễn Văn A - Chuyên gia AI'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Mô tả mục đích, kịch bản chương trình, yêu cầu âm thanh/máy chiếu...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['ticket_price'].required = False
        self.fields['estimated_fee'].required = False
        self.fields['job_category'].required = False

    def clean_ticket_price(self):
        return int(self.cleaned_data.get('ticket_price') or 0)

    def clean_estimated_fee(self):
        return int(self.cleaned_data.get('estimated_fee') or 0)

    def clean(self):
        cleaned = super().clean()
        start_date = cleaned.get('start_date')
        end_date = cleaned.get('end_date')
        start_time_val = cleaned.get('start_time') or time(8, 0)
        end_time_val = cleaned.get('end_time') or time(11, 30)

        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'Ngày kết thúc không được nhỏ hơn ngày bắt đầu!')
            return cleaned

        if end_time_val <= start_time_val:
            self.add_error('end_time', 'Giờ kết thúc phải lớn hơn giờ bắt đầu!')
            return cleaned

        venue = cleaned.get('venue')
        if venue and start_date and end_date:
            conflicts = Event.find_venue_time_conflicts(
                venue=venue,
                start_date=start_date,
                end_date=end_date,
                start_time=start_time_val,
                end_time=end_time_val,
            )
            if conflicts:
                c = conflicts[0]
                c_start = (c.start_time or time(8, 0)).strftime('%H:%M')
                c_end = (c.end_time or time(11, 30)).strftime('%H:%M')
                msg = (
                    f"Địa điểm '{c.venue}' đã được đặt cho sự kiện '{c.name}' "
                    f"trong khung giờ {c_start} - {c_end} ngày {c.start_date.strftime('%d/%m/%Y')}. "
                    f"Vui lòng chọn khung giờ khác hoặc địa điểm khác!"
                )
                self.add_error('venue', msg)
                self.add_error('start_time', msg)

        return cleaned

