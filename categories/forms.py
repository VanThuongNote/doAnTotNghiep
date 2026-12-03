from django import forms
from .models import EventCategory


class EventCategoryForm(forms.ModelForm):
    class Meta:
        model = EventCategory
        fields = ['name', 'code', 'image', 'priority', 'status']
        labels = {
            'name': 'Tên danh mục',
            'code': 'Mã danh mục',
            'image': 'Hình ảnh đại diện',
            'priority': 'Thứ tự ưu tiên',
            'status': 'Trạng thái hoạt động',
        }
