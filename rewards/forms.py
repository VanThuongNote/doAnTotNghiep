from django import forms
from .models import UserCoin


class UserCoinForm(forms.ModelForm):
    class Meta:
        model = UserCoin
        fields = ['user', 'gain_type', 'gain_coin', 'status']
        labels = {
            'user': 'Người dùng',
            'gain_type': 'Loại tích điểm',
            'gain_coin': 'Số điểm thưởng cộng thêm (Xu)',
            'status': 'Trạng thái',
        }

    def validate_unique(self):
        # Cho phép chọn user đã có bản ghi UserCoin để cộng dồn điểm
        exclude = self._get_validation_exclusions()
        if isinstance(exclude, set):
            exclude.add('user')
        elif 'user' not in exclude:
            exclude.append('user')
        try:
            self.instance.validate_unique(exclude=exclude)
        except forms.ValidationError as e:
            self._update_errors(e)
