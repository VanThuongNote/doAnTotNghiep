from django import forms
from .models import EventMember, EventUserWishList


class EventMemberForm(forms.ModelForm):
    class Meta:
        model = EventMember
        fields = ['event', 'user', 'attend_status', 'status']
        labels = {
            'event': 'Chọn sự kiện',
            'user': 'Chọn người dùng / thành viên',
            'attend_status': 'Trạng thái điểm danh',
            'status': 'Trạng thái tài khoản',
        }


class EventUserWishListForm(forms.ModelForm):
    class Meta:
        model = EventUserWishList
        fields = ['event', 'user', 'status']
        labels = {
            'event': 'Sự kiện yêu thích',
            'user': 'Người dùng',
            'status': 'Trạng thái',
        }
