from data_analysis.models import Dataset, Analysis, TestTemplate
from django import forms


class BootstrapFormMixin:
    """Миксин для добавления CSS-класса bootstrap к виджетам формы."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            css_class = field.widget.attrs.get('class', '')
            if css_class:
                css_class += ' '
            field.widget.attrs['class'] = css_class + 'form-control'


class DatasetForm(BootstrapFormMixin, forms.ModelForm):
    """ModelForm для модели Dataset.

       Поля:
       - name: название набора данных;
       - upload: файл набора данных;
       - description: текстовое описание (textarea, 4 строки).
       """

    class Meta:
        model = Dataset
        fields = ['name', 'upload', 'description']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
        }


class AnalysisForm(BootstrapFormMixin, forms.ModelForm):
    """ModelForm для модели Analysis.

       Используется для отображения и редактирования результатов анализа:
       - dataset: ссылка на набор данных;
       - column_name: имя анализируемого столбца;
       - test_name: название теста;
       - statistic, p_value, result: результаты теста;
       - other_stats: дополнительные статистики (textarea, 3 строки);
       - report: текстовый отчет (textarea, 5 строк).
    """

    class Meta:
        model = Analysis
        fields = ['dataset', 'column_name', 'test_name', 'statistic', 'p_value', 'result', 'other_stats', 'report']
        widgets = {
            'report': forms.Textarea(attrs={'rows': 5}),
            'other_stats': forms.Textarea(attrs={'rows': 3}),
        }


class DatasetUploadForm(forms.ModelForm):
    """Упрощённая форма для загрузки набора данных.

       Предназначена для страниц/модальных окон, где требуется только имя, описание и файл загрузки.
    """

    class Meta:
        model = Dataset
        fields = ['name', 'description', 'upload']


class TTestForm(BootstrapFormMixin, forms.Form):
    """Форма для параметров T-теста.

        Поля:
        - group_col: название столбца, содержащего группы;
        - value_col: название столбца со значениями;
        - group1, group2: имена групп (необязательные — при пустых полях берутся автоматически);
        - equal_var: выбор, считать ли дисперсии равными (True/False).
    """
    group_col = forms.CharField(label='Столбец с группами')
    value_col = forms.CharField(label='Столбец со значениями')
    group1 = forms.CharField(label='Группа 1', required=False)
    group2 = forms.CharField(label='Группа 2', required=False)
    equal_var = forms.ChoiceField(
        label='Равенство дисперсий',
        choices=[('true', 'Да'), ('false', 'Нет')],
        initial='true'
    )


class ChiSquareForm(BootstrapFormMixin, forms.Form):
    """Форма для параметров критерия хи-квадрат (Chi-square).

        Поля:
        - col1, col2: названия двух категориальных столбцов для проверки независимости.
    """
    col1 = forms.CharField(label='Столбец 1')
    col2 = forms.CharField(label='Столбец 2')


class AnovaOneWayForm(BootstrapFormMixin, forms.Form):
    """Форма для параметров однофакторного ANOVA.

       Поля:
       - group_col: название столбца с группами;
       - value_col: название столбца со значениями.
    """
    group_col = forms.CharField(label='Столбец с группами')
    value_col = forms.CharField(label='Столбец со значениями')


class RunTestForm(BootstrapFormMixin, forms.Form):
    """Форма для выбора теста из шаблонов TestTemplate.

    Поле:
    - test: выбор шаблона теста (ModelChoiceField), идентифицируемый по полю code_name.
    """
    test = forms.ModelChoiceField(
        queryset=TestTemplate.objects.all(),
        to_field_name='code_name',
        empty_label=None,
        label='Тест'
    )
