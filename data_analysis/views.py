import json
import numpy as np
import pandas as pd
import logging

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView, ListView, DetailView
from django.utils.safestring import mark_safe
from django.shortcuts import get_object_or_404, render, redirect
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.contrib import messages

from data_analysis.forms import DatasetUploadForm, TTestForm, ChiSquareForm, AnovaOneWayForm
from data_analysis.models import Dataset, Analysis, TestTemplate
from data_analysis.services.test_runner import run_test_template

logger = logging.getLogger(__name__)


class HomePageView(LoginRequiredMixin, TemplateView):
    template_name = 'home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['datasets_count'] = Dataset.objects.filter(user=user).count()
        context['analyses_count'] = Analysis.objects.filter(dataset__user=user).count()
        context['recent_datasets'] = Dataset.objects.filter(user=user).order_by('-upload_date')[:5]
        context['recent_analyses'] = Analysis.objects.filter(dataset__user=user).order_by('-created_at')[:5]
        context['available_tests'] = TestTemplate.objects.all()
        context['t_test_form'] = TTestForm()
        context['chi_square_form'] = ChiSquareForm()
        context['anova_form'] = AnovaOneWayForm()
        return context


class DatasetListView(LoginRequiredMixin, ListView):
    model = Dataset
    template_name = 'datasets_list.html'
    context_object_name = 'datasets'

    def get_queryset(self):
        return Dataset.objects.filter(user=self.request.user)


class AnalysisDetailView(DetailView):
    model = Analysis
    template_name = 'analysis_detail.html'
    context_object_name = 'analysis'

    def get_object(self, queryset=None):
        return get_object_or_404(Analysis, pk=self.kwargs['pk'], dataset__user=self.request.user)

    def get_queryset(self):
        return Analysis.objects.filter(dataset__user=self.request.user)

    def _from_other_stats(self, other):
        """
        Попробовать извлечь метки/значения из other_stats.
        Поддерживаем форматы:
         - {'bins': [...], 'counts': [...]}
         - {'labels': [...], 'values': [...]}
         - {'expected_freq': [[...]], 'row_labels': [...], 'col_labels': [...]} (chi2 heatmap)
        Возвращает tuple (labels, values, chart_type, extra) где:
         chart_type: 'bar'|'heatmap'|'none'
         extra: дополнительная информация (например col_labels для heatmap)
        """
        if not isinstance(other, dict):
            return [], [], 'none', None

        # прямые пары bins/counts
        if 'bins' in other and 'counts' in other:
            labels = other.get('bins') or []
            values = other.get('counts') or []
            return labels, values, 'bar', None

        # альтернативные ключи
        if 'labels' in other and 'values' in other:
            labels = other.get('labels') or []
            values = other.get('values') or []
            return labels, values, 'bar', None

        # chi2: expected_freq matrix
        if 'expected_freq' in other:
            matrix = other.get('expected_freq') or []
            row_labels = other.get('row_labels') or []
            col_labels = other.get('col_labels') or []
            return row_labels or col_labels or [], matrix, 'heatmap', {'row_labels': row_labels,
                                                                       'col_labels': col_labels}

        return [], [], 'none', None

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        other_raw = getattr(self.object, 'other_stats', None)
        try:
            other_parsed = json.loads(other_raw) if other_raw else None
        except Exception:
            other_parsed = None
        ctx['other_stats_parsed'] = other_parsed

        labels, values, chart_type, extra = self._from_other_stats(other_parsed or {})

        if chart_type == 'none' or not labels:
            labels = []
            values = []
            try:
                df = self.object.dataset.load_data()
            except Exception:
                df = None

            col = getattr(self.object, 'column_name', None)
            if df is not None and col in df.columns:
                try:
                    series = pd.to_numeric(df[col], errors='coerce').dropna()
                    if not series.empty:
                        counts, bins = np.histogram(series, bins=10)
                        labels = [f"{bins[i]:.2f}–{bins[i + 1]:.2f}" for i in range(len(bins) - 1)]
                        values = counts.tolist()
                        chart_type = 'bar'
                except Exception:
                    labels = []
                    values = []
                    chart_type = 'none'

        plot_cfg = None
        if chart_type == 'bar' and labels and values:
            plot_cfg = {
                "type": "bar",
                "data": {
                    "labels": labels,
                    "datasets": [{
                        "label": getattr(self.object, 'column_name', ''),
                        "data": values,
                        "backgroundColor": "rgba(54,162,235,0.5)",
                        "borderColor": "rgba(54,162,235,1)",
                        "borderWidth": 1
                    }]
                },
                "options": {
                    "responsive": True,
                    "maintainAspectRatio": False
                }
            }
        elif chart_type == 'heatmap':
            plot_cfg = {
                "type": "bar",
                "data": {"labels": labels, "datasets": [{"label": "", "data": values}]}
            }
        # else: plot_cfg останется None

        ctx['chart_type'] = chart_type
        ctx['chart_labels_json'] = json.dumps(labels, ensure_ascii=False)
        ctx['chart_values_json'] = json.dumps(values, ensure_ascii=False)
        ctx['chart_extra'] = extra

        ctx['plot_data_json'] = json.dumps(plot_cfg, ensure_ascii=False) if plot_cfg is not None else None

        report = getattr(self.object, 'report', '')
        ctx['report_html'] = mark_safe(report) if report and '<' in report else report

        return ctx


def parse_bool(value):
    """Надёжно конвертирует строковое значение в булево."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).lower() in ('true', '1', 'on', 'yes')


@login_required
def run_analysis_view(request, dataset_id, test_template_id):
    dataset = get_object_or_404(Dataset, pk=dataset_id, user=request.user)
    test_template = get_object_or_404(TestTemplate, pk=test_template_id)

    if request.method == 'POST':
        parameters = {
            'group_col': request.POST.get('group_col'),
            'value_col': request.POST.get('value_col'),
            'group1': request.POST.get('group1'),
            'group2': request.POST.get('group2'),
            'equal_var': parse_bool(request.POST.get('equal_var')),
            'col1': request.POST.get('col1'),
            'col2': request.POST.get('col2'),
        }
        # удаляем пустые параметры
        parameters = {k: v for k, v in parameters.items() if v not in (None, '')}

        try:
            analysis = run_test_template(test_template, dataset, parameters)
        except Exception as e:
            messages.error(request, f'Ошибка при запуске теста: {e}')
            return render(request, 'data_analysis/run_analysis.html', {
                'dataset': dataset,
                'test_template': test_template,
            })

        return redirect('data_analysis:analysis_detail', pk=analysis.id)

    return render(request, 'data_analysis/run_analysis.html', {
        'dataset': dataset,
        'test_template': test_template,
    })


@login_required
def upload_dataset(request):
    if request.method == 'POST':
        form = DatasetUploadForm(request.POST, request.FILES)
        if form.is_valid():
            dataset = form.save(commit=False)
            dataset.user = request.user
            dataset.save()
            return redirect('data_analysis:datasets_list')
    else:
        form = DatasetUploadForm()
    return render(request, 'data_analysis/upload_dataset.html', {'form': form})


TEST_FORM_MAP = {
    # t-test
    't-test': (TTestForm, 'run_t_test.html'),
    'ttest': (TTestForm, 'run_t_test.html'),
    't_test': (TTestForm, 'run_t_test.html'),
    't test': (TTestForm, 'run_t_test.html'),

    # chi-square
    'chi-square': (ChiSquareForm, 'run_chi_square.html'),
    'chisquare': (ChiSquareForm, 'run_chi_square.html'),
    'chi_square': (ChiSquareForm, 'run_chi_square.html'),
    'chi square': (ChiSquareForm, 'run_chi_square.html'),

    # anova oneway
    'anova-oneway': (AnovaOneWayForm, 'run_anova_oneway.html'),
    'anova-one-way': (AnovaOneWayForm, 'run_anova_oneway.html'),
    'anovaoneway': (AnovaOneWayForm, 'run_anova_oneway.html'),
    'anova_oneway': (AnovaOneWayForm, 'run_anova_oneway.html'),
    'anova oneway': (AnovaOneWayForm, 'run_anova_oneway.html'),
    'anova': (AnovaOneWayForm, 'run_anova_oneway.html'),
}


def _normalize_test_key(raw):
    if not raw:
        return ''
    s = str(raw).strip().lower()
    s = s.replace('\u2013', '-').replace('\u2014', '-').replace('\u2212', '-')
    s = s.replace('_', '-').replace(' ', '-')
    return s


def get_test_mapping(code_name):
    key = _normalize_test_key(code_name)
    # пробуем варианты: с дефисом, без дефиса, с подчеркиванием
    candidates = [key, key.replace('-', ''), key.replace('-', '_'), key.replace('-', ' ')]
    for c in candidates:
        if c in TEST_FORM_MAP:
            return TEST_FORM_MAP[c]
    import logging
    logging.error("Unsupported test selected: %r. Available keys: %r", code_name, list(TEST_FORM_MAP.keys()))
    return None


@login_required
def run_analysis_select_dataset(request, test_code):
    # Найти TestTemplate по PK или по code_name (обратная совместимость)
    if str(test_code).isdigit():
        test = get_object_or_404(TestTemplate, pk=int(test_code))
    else:
        test = get_object_or_404(TestTemplate, code_name=test_code)

    datasets = Dataset.objects.filter(user=request.user)

    # Определяем целевой view/имя маршрута по TEST_FORM_MAP
    mapping = get_test_mapping(test.code_name)
    if not mapping:
        # на всякий случай логируем, что именно ищется
        logger.error(
            "run_analysis_select_dataset: mapping not found for code_name=%r (test id=%s). Available keys: %r",
            test.code_name, test.id, list(TEST_FORM_MAP.keys()))
        messages.error(request, f'Неподдерживаемый тест выбран: "{test.name}" (code_name="{test.code_name}").')
        return redirect('data_analysis:home')

    form_class, _template_name = mapping[0], mapping[1] if len(mapping) > 1 else None

    if form_class is TTestForm:
        target_view_name = 'data_analysis:run_t_test'
    elif form_class is ChiSquareForm:
        target_view_name = 'data_analysis:run_chi_square'
    elif form_class is AnovaOneWayForm:
        target_view_name = 'data_analysis:run_anova_oneway'
    else:
        messages.error(request, 'Неподдерживаемый тип теста.')
        return redirect('data_analysis:home')

    if request.method == 'POST':
        # Логируем POST и код теста для отладки (смотрите вывод в консоли/логи сервера)
        import logging
        logging.debug("run_analysis_select_dataset POST: test_code=%r, POST=%r", test.code_name, dict(request.POST))

        dataset_id = request.POST.get('dataset_id')
        if not dataset_id:
            # Вернём страницу с ошибкой (чтобы пользователь увидел сообщение),
            # сообщения показываются только если шаблон их выводит.
            messages.error(request, 'Набор данных не выбран.')
            return render(request, 'select_dataset.html', {'test': test, 'datasets': datasets})

        try:
            dataset_id = int(dataset_id)
        except (TypeError, ValueError):
            messages.error(request, 'Неверный идентификатор набора данных.')
            return render(request, 'select_dataset.html', {'test': test, 'datasets': datasets})

        if not datasets.filter(id=dataset_id).exists():
            messages.error(request, 'У вас нет доступа к выбранному набору данных.')
            return render(request, 'select_dataset.html', {'test': test, 'datasets': datasets})

        # Надёжный редирект — передаем именованные аргументы в соответствии с urls.py
        # передаём test.code_name (строка) — run_* обработает и PK, и code_name
        return redirect(target_view_name, test_id=test.code_name, dataset_id=dataset_id)

    return render(request, 'select_dataset.html', {'test': test, 'datasets': datasets})


@login_required
def run_test_generic(request, test_code, dataset_id):
    # Поддерживаем передачу test_code как PK (обратная совместимость) или как code_name
    if str(test_code).isdigit():
        test_template = get_object_or_404(TestTemplate, pk=int(test_code))
    else:
        test_template = get_object_or_404(TestTemplate, code_name=test_code)

    dataset = get_object_or_404(Dataset, id=dataset_id, user=request.user)

    # Централизованный поиск mapping с нормализацией
    mapping = get_test_mapping(test_template.code_name)
    if not mapping:
        # Логируем для отладки, какие ключи доступны и что искали
        import logging
        logging.error("run_test_generic: mapping not found for code_name=%r (test id=%s). Available keys: %r",
                      test_template.code_name, test_template.id, list(TEST_FORM_MAP.keys()))
        messages.error(request,
                       f'Неподдерживаемый тест выбран: "{test_template.name}" (code_name="{test_template.code_name}").')
        return redirect('data_analysis:home')

    # mapping может быть (form_class, template_name) или (form_class,)
    form_class = mapping[0]
    template_name = mapping[1] if len(mapping) > 1 else 'select_dataset.html'  # запасной шаблон при отсутствии

    if request.method == 'POST':
        # Логируем POST и код теста
        import logging
        logging.debug("run_test_generic POST: test_code=%r, dataset_id=%r, POST=%r", test_template.code_name,
                      dataset_id, dict(request.POST))

        form = form_class(request.POST)
        if form.is_valid():
            params = {k: v for k, v in form.cleaned_data.items() if v not in (None, '')}
            if 'equal_var' in params:
                params['equal_var'] = parse_bool(params['equal_var'])
            try:
                analysis = run_test_template(test_template, dataset, params)
            except Exception as e:
                logging.exception("Ошибка при запуске теста %r для dataset_id=%r", test_template.code_name, dataset_id)
                messages.error(request, f'Ошибка при запуске теста: {e}')
                return render(request, template_name,
                              {'form': form, 'test_template': test_template, 'dataset': dataset})
            return redirect('data_analysis:analysis_detail', pk=analysis.id)
    else:
        form = form_class()

    return render(request, template_name, {'form': form, 'test_template': test_template, 'dataset': dataset})


@login_required
def run_t_test(request, test_id, dataset_id):
    # Поддерживаем и PK, и code_name. Если test_id выглядит как число — ищем по pk,
    # иначе считаем, что это code_name.
    if str(test_id).isdigit():
        test = get_object_or_404(TestTemplate, id=int(test_id))
        code = test.code_name
    else:
        code = str(test_id)
    return run_test_generic(request, code, dataset_id)


@login_required
def run_chi_square(request, test_id, dataset_id):
    if str(test_id).isdigit():
        test = get_object_or_404(TestTemplate, id=int(test_id))
        code = test.code_name
    else:
        code = str(test_id)
    return run_test_generic(request, code, dataset_id)


@login_required
def run_anova_oneway(request, test_id, dataset_id):
    if str(test_id).isdigit():
        test = get_object_or_404(TestTemplate, id=int(test_id))
        code = test.code_name
    else:
        code = str(test_id)
    return run_test_generic(request, code, dataset_id)


@login_required
@require_POST
def delete_dataset(request, pk):
    ds = get_object_or_404(Dataset, pk=pk, user=request.user)
    if ds.upload:
        ds.upload.delete(save=False)
    ds.delete()
    messages.success(request, 'Набор данных удалён.')
    return redirect('users:profile')
