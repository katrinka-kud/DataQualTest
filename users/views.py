import secrets

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy, reverse
from django.views.generic import CreateView, UpdateView

from data_analysis.models import Dataset, Analysis
from users.forms import UserRegisterForm, UserProfileForm, DatasetForm
from users.models import User

from config.settings import EMAIL_HOST_USER


class RegisterView(CreateView):
    model = User
    form_class = UserRegisterForm
    template_name = 'users/register.html'
    success_url = reverse_lazy('users:login')

    def form_valid(self, form):
        user = form.save(commit=False)
        user.is_active = False
        token = secrets.token_hex(32)
        user.token = token
        user.save()
        host = self.request.get_host()
        scheme = 'https' if self.request.is_secure() else 'http'
        url = f'{scheme}://{host}/users/email-confirm/{token}/'
        send_mail(
            subject='Подтверждение почты',
            message=f'Перейдите по ссылке для подтверждения почты: {url}',
            from_email=EMAIL_HOST_USER,
            recipient_list=[user.email],
            fail_silently=False,
        )
        return super().form_valid(form)


def email_verification(request, token):
    user = get_object_or_404(User, token=token)
    user.is_active = True
    user.token = None
    user.save()
    return redirect(reverse('users:login'))


def ru_plural(n, forms):
    """
    n — число, forms — список из трёх форм: ['набор', 'набора', 'наборов']
    Возвращает правильную форму слова для русского языка.
    """
    try:
        n = abs(int(n))
    except (TypeError, ValueError):
        return forms[2] if len(forms) == 3 else ''
    n_mod = n % 100
    n1 = n_mod % 10
    if 11 <= n_mod <= 19:
        return forms[2]
    if n1 == 1:
        return forms[0]
    if 2 <= n1 <= 4:
        return forms[1]
    return forms[2]


class ProfileView(LoginRequiredMixin, UpdateView):
    model = User
    form_class = UserProfileForm
    success_url = reverse_lazy('users:profile')

    def get_object(self, queryset=None):
        return self.request.user

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        datasets_count = user.datasets.count()
        analyses_count = Analysis.objects.filter(dataset__user=user).count()

        ctx['datasets_count'] = datasets_count
        ctx['analyses_count'] = analyses_count

        # правильные формы слов
        ctx['datasets_word'] = ru_plural(datasets_count, ['набор', 'набора', 'наборов'])
        ctx['analyses_word'] = ru_plural(analyses_count, ['анализ', 'анализа', 'анализов'])

        # форма для загрузки
        if 'dataset_form' not in ctx:
            ctx['dataset_form'] = DatasetForm()
        # список наборов
        ctx['datasets'] = Dataset.objects.filter(user=user).order_by('-upload_date')
        return ctx

    def post(self, request, *args, **kwargs):
        # Если отправлена форма профиля — пусть UpdateView обрабатывает её
        if 'profile_submit' in request.POST:
            return super().post(request, *args, **kwargs)

        # Если отправлена форма загрузки набора данных
        if 'dataset_submit' in request.POST:
            form = DatasetForm(request.POST, request.FILES)
            if form.is_valid():
                ds = form.save(commit=False)
                ds.user = request.user
                ds.save()
                messages.success(request, 'Набор данных загружен.')
                return redirect(self.success_url)
            else:
                # показать форму с ошибками; нужно вернуть тот же шаблон
                self.object = self.get_object()
                ctx = self.get_context_data(dataset_form=form)
                return render(request, self.template_name, ctx)

        # по умолчанию — редирект
        return redirect(self.success_url)
