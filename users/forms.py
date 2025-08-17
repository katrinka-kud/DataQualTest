from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django import forms

from data_analysis.forms import BootstrapFormMixin
from data_analysis.models import Dataset
from users.models import User


class UserRegisterForm(BootstrapFormMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ('email', 'password1', 'password2')
        help_texts = {
            'email': 'Введите корректный адрес электронной почты.',
            'password1': 'Пароль должен содержать минимум 8 символов.',
            'password2': 'Введите тот же пароль, что и выше для подтверждения.',
        }
        error_messages = {
            'email': {
                'invalid': 'Пожалуйста, введите корректный email.',
                'unique': 'Пользователь с таким email уже существует.',
            },
            'password1': {
                'min_length': 'Пароль слишком короткий, минимум 8 символов.',
            },
        }


class UserProfileForm(BootstrapFormMixin, UserChangeForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'phone_number', 'avatar')
        help_texts = {
            'first_name': 'Ваше имя.',
            'last_name': 'Ваша фамилия.',
            'email': 'Изменить адрес электронной почты.',
            'phone': 'Телефон в формате +7XXXXXXXXXX.',
            'avatar': 'Загрузите изображение профиля (необязательно).',
        }
        error_messages = {
            'email': {
                'invalid': 'Введите корректный email адрес.',
            },
            'phone': {
                'invalid': 'Введите телефон в правильном формате.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['password'].widget = forms.HiddenInput()


class DatasetForm(forms.ModelForm):
    class Meta:
        model = Dataset
        fields = ['name', 'upload', 'description']

    def clean_upload(self):
        f = self.cleaned_data.get('upload')
        if not f:
            return f
        max_size = 50 * 1024 * 1024
        if f.size > max_size:
            raise forms.ValidationError('Файл слишком большой (макс 50 MB).')
        valid_ext = ['.csv', '.txt', '.xls', '.xlsx']
        import os
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in valid_ext:
            raise forms.ValidationError('Неподдерживаемый формат файла.')
        return f
