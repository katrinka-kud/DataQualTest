from django.db import models
from django.contrib.auth.models import AbstractUser
from phonenumber_field.modelfields import PhoneNumberField


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True, verbose_name='email')

    phone_number = PhoneNumberField(blank=True, verbose_name='номер телефона', help_text='Введите номер телефона')
    tg_name = models.CharField(max_length=50, verbose_name='Телеграм-ник', blank=True, null=True,
                               help_text='Введите телеграм-ник')
    avatar = models.ImageField(upload_to='users/avatars/', verbose_name='Аватар', blank=True, null=True,
                               help_text='Загрузите свое фото')

    token = models.CharField(max_length=100, verbose_name='токен', blank=True, null=True, unique=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def __str__(self):
        return self.email