from datetime import time
from django import forms
from betterforms.multiform import MultiModelForm

from .models import (
    Event,
    EventImage,
    EventAgenda,
    EventFeedback,
)
from categories.forms import EventCategoryForm
from checkin.forms import EventMemberForm, EventUserWishListForm
from rewards.forms import UserCoinForm


class EventForm(forms.ModelForm):

    class Meta:
        model = Event
        fields = [
            'category', 'organizer', 'organizer_name', 'contact_phone', 'contact_email',
            'name', 'uid', 'description', 'job_category',
            'scheduled_status', 'venue', 'start_date', 'end_date',
            'start_time', 'end_time', 'location',
            'points', 'maximum_attende', 'ticket_price', 'organization_fee', 'status'
        ]
        labels = {
            'category': 'Danh mục sự kiện',
            'organizer': 'Chọn cơ quan / đơn vị tổ chức (nếu có sẵn)',
            'organizer_name': 'Tên cơ quan / đơn vị tổ chức',
            'contact_phone': 'SĐT liên hệ Ban tổ chức',
            'contact_email': 'Email liên hệ Ban tổ chức',
            'name': 'Tên sự kiện',
            'uid': 'Mã UID sự kiện',
            'description': 'Mô tả sự kiện',
            'job_category': 'Danh mục ngành nghề',
            'scheduled_status': 'Trạng thái lên lịch',
            'venue': 'Địa điểm / Hội trường tổ chức',
            'start_date': 'Ngày bắt đầu',
            'end_date': 'Ngày kết thúc',
            'start_time': 'Giờ bắt đầu khung giờ',
            'end_time': 'Giờ kết thúc khung giờ',
            'location': 'Vị trí bản đồ (Tọa độ)',
            'points': 'Điểm thưởng tham gia',
            'maximum_attende': 'Số người tham gia tối đa (Quy mô)',
            'ticket_price': 'Phí vé tham dự (VNĐ - Nhập 0 nếu Miễn phí)',
            'organization_fee': 'Chi phí thuê & dịch vụ tổ chức (VNĐ)',
            'status': 'Trạng thái hoạt động',
        }
        widgets = {
            'start_date': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'start_time': forms.TimeInput(format='%H:%M', attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'class': 'form-control', 'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        optional_fields = [
            'location', 'organizer', 'organizer_name', 'contact_phone',
            'contact_email', 'start_time', 'end_time', 'ticket_price', 'organization_fee',
        ]
        for fname in optional_fields:
            if fname in self.fields:
                self.fields[fname].required = False

        if not self.initial.get('location') and not getattr(self.instance, 'location', None):
            self.fields['location'].initial = '108.220832,16.047079'
        if not self.initial.get('start_time') and not getattr(self.instance, 'pk', None):
            self.fields['start_time'].initial = '08:00'
        if not self.initial.get('end_time') and not getattr(self.instance, 'pk', None):
            self.fields['end_time'].initial = '11:30'
        if not self.initial.get('ticket_price') and not getattr(self.instance, 'pk', None):
            self.fields['ticket_price'].initial = 0
        if not self.initial.get('organization_fee') and not getattr(self.instance, 'pk', None):
            self.fields['organization_fee'].initial = 0

        self.fields['location'].widget.attrs.pop('readonly', None)
        self.fields['location'].widget.attrs['placeholder'] = '108.220832,16.047079 (Mặc định: ĐH Kiến Trúc Đà Nẵng)'
        self.fields['venue'].widget.attrs['placeholder'] = 'VD: Hội trường A - ĐH Kiến Trúc Đà Nẵng'

    def clean_location(self):
        location = self.cleaned_data.get('location')
        if not location:
            return '108.220832,16.047079'
        return location

    def clean_start_time(self):
        return self.cleaned_data.get('start_time') or time(8, 0)

    def clean_end_time(self):
        return self.cleaned_data.get('end_time') or time(11, 30)

    def clean_ticket_price(self):
        val = self.cleaned_data.get('ticket_price')
        return int(val) if val is not None else 0

    def clean_organization_fee(self):
        val = self.cleaned_data.get('organization_fee')
        return int(val) if val is not None else 0

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        start_time_val = cleaned_data.get('start_time') or time(8, 0)
        end_time_val = cleaned_data.get('end_time') or time(11, 30)
        cleaned_data['start_time'] = start_time_val
        cleaned_data['end_time'] = end_time_val

        organizer_obj = cleaned_data.get('organizer')
        if organizer_obj:
            if not cleaned_data.get('organizer_name'):
                cleaned_data['organizer_name'] = organizer_obj.name
            if not cleaned_data.get('contact_phone'):
                cleaned_data['contact_phone'] = organizer_obj.phone
            if not cleaned_data.get('contact_email'):
                cleaned_data['contact_email'] = organizer_obj.email
        else:
            if not cleaned_data.get('organizer_name'):
                cleaned_data['organizer_name'] = 'Khoa Công Nghệ Thông Tin - ĐH Kiến Trúc Đà Nẵng'
            if not cleaned_data.get('contact_phone'):
                cleaned_data['contact_phone'] = '0236 3880 888'
            if not cleaned_data.get('contact_email'):
                cleaned_data['contact_email'] = 'cntt@dau.edu.vn'

        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'Ngày kết thúc không được nhỏ hơn ngày bắt đầu!')
            return cleaned_data

        if end_time_val <= start_time_val:
            self.add_error('end_time', 'Giờ kết thúc khung giờ phải sau giờ bắt đầu!')
            return cleaned_data

        # Kiểm tra KHÔNG cho phép 2 sự kiện trùng Địa điểm + trùng Ngày + giao nhau Khung giờ
        venue = cleaned_data.get('venue')
        status_val = cleaned_data.get('status') or 'active'
        if venue and start_date and end_date and status_val == 'active':
            conflicts = Event.find_venue_time_conflicts(
                venue=venue,
                start_date=start_date,
                end_date=end_date,
                start_time=start_time_val,
                end_time=end_time_val,
                exclude_pk=self.instance.pk,
            )
            if conflicts:
                c = conflicts[0]
                c_start = (c.start_time or time(8, 0)).strftime('%H:%M')
                c_end = (c.end_time or time(11, 30)).strftime('%H:%M')
                c_date = (
                    f"{c.start_date.strftime('%d/%m/%Y')}"
                    if c.start_date == c.end_date
                    else f"{c.start_date.strftime('%d/%m/%Y')} - {c.end_date.strftime('%d/%m/%Y')}"
                )
                conflict_msg = (
                    f"❌ Trùng địa điểm & khung giờ! Tại '{c.venue}' đã có sự kiện "
                    f"'{c.name}' diễn ra trong khung giờ {c_start} - {c_end} ({c_date}). "
                    f"Vui lòng chọn khung giờ khác (không giao với {c_start}-{c_end}) hoặc chọn địa điểm khác!"
                )
                self.add_error('venue', conflict_msg)
                self.add_error('start_time', conflict_msg)

        return cleaned_data


class EventImageForm(forms.ModelForm):
    image = forms.ImageField(required=False, label='Hình ảnh banner sự kiện')

    class Meta:
        model = EventImage
        fields = ['image']
        labels = {
            'image': 'Hình ảnh banner sự kiện',
        }


class EventAgendaForm(forms.ModelForm):

    class Meta:
        model = EventAgenda
        fields = ['session_name', 'speaker_name', 'start_time', 'end_time', 'venue_name']
        labels = {
            'session_name': 'Tên phiên / Chủ đề',
            'speaker_name': 'Tên diễn giả',
            'start_time': 'Giờ bắt đầu phiên',
            'end_time': 'Giờ kết thúc phiên',
            'venue_name': 'Tên địa điểm / Phòng họp',
        }
        widgets = {
            'start_time': forms.TimeInput(format='%H:%M', attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'class': 'form-control', 'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False

    def clean(self):
        cleaned_data = super().clean()
        fields = ['session_name', 'speaker_name', 'start_time', 'end_time', 'venue_name']
        has_any = any(cleaned_data.get(f) for f in fields)
        if has_any:
            for f in fields:
                if not cleaned_data.get(f):
                    self.add_error(f, 'Vui lòng điền đầy đủ thông tin lịch trình hoặc để trống tất cả.')
        return cleaned_data


class EventCreateMultiForm(MultiModelForm):
    form_classes = {
        'event': EventForm,
        'event_image': EventImageForm,
        'event_agenda': EventAgendaForm,
    }


class EventFeedbackForm(forms.ModelForm):
    class Meta:
        model = EventFeedback
        fields = ['rating', 'comment']
        labels = {
            'rating': 'Đánh giá chất lượng (1 - 5 sao)',
            'comment': 'Nhận xét & góp ý của bạn',
        }
        widgets = {
            'rating': forms.Select(
                choices=[
                    (5, '⭐⭐⭐⭐⭐ (5 sao - Tuyệt vời)'),
                    (4, '⭐⭐⭐⭐ (4 sao - Rất tốt)'),
                    (3, '⭐⭐⭐ (3 sao - Bình thường)'),
                    (2, '⭐⭐ (2 sao - Cần cải thiện)'),
                    (1, '⭐ (1 sao - Chưa hài lòng)'),
                ],
                attrs={'class': 'form-control'}
            ),
            'comment': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Chia sẻ cảm nhận của bạn về nội dung, diễn giả, công tác tổ chức...'
            }),
        }


__all__ = [
    'EventForm',
    'EventImageForm',
    'EventAgendaForm',
    'EventCreateMultiForm',
    'EventFeedbackForm',
    'EventCategoryForm',
    'EventMemberForm',
    'EventUserWishListForm',
    'UserCoinForm',
]
