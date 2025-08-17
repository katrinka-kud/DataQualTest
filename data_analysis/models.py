import os

import pandas as pd
from io import StringIO, BytesIO
from unidecode import unidecode

from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from users.models import User


class Dataset(models.Model):
    """Модель, представляющая загруженный набор данных.

       Поля:
       - user: владелец набора данных (ForeignKey на модель пользователя).
       - name: название набора данных.
       - upload: файл с данными (FileField), загружаемый в папку 'datasets/'.
       - upload_date: дата и время загрузки (по умолчанию текущее время).
       - description: необязательное текстовое описание набора данных.

       Дополнительно:
       - Meta задаёт человекочитаемые имена и порядок по дате загрузки (по убыванию).
       - Метод load_data позволяет безопасно загрузить содержимое FileField в pandas.DataFrame,
         поддерживает Excel (xls/xlsx/xlsm) и CSV, включая чтение из удалённых хранилищ (через storage).
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='datasets', verbose_name='Пользователь')
    name = models.CharField(max_length=255, verbose_name='Название набора данных')
    upload = models.FileField(upload_to='datasets/', verbose_name='Файл данных')
    upload_date = models.DateTimeField(default=timezone.now, verbose_name='Дата загрузки')
    description = models.TextField(blank=True, null=True, verbose_name='Описание')

    class Meta:
        verbose_name = 'Набор данных'
        verbose_name_plural = 'Наборы данных'
        ordering = ['-upload_date']

    def __str__(self):
        return f"{self.name}"

    def load_data(self):
        # Попробовать найти FileField (имя может быть 'file' или 'upload')
        f = getattr(self, 'file', None) or getattr(self, 'upload', None)
        if not f:
            raise FileNotFoundError("Dataset не содержит FileField (ожидалось 'file' или 'upload').")

        # 1) Если есть путь на диске и файл существует — читать по пути
        try:
            if hasattr(f, 'path') and f.path and os.path.exists(f.path):
                path = f.path
                ext = os.path.splitext(path)[1].lower()
                if ext in ('.xls', '.xlsx', '.xlsm'):
                    return pd.read_excel(path, engine='openpyxl')
                else:
                    return pd.read_csv(path, encoding='utf-8')
        except Exception:
            # не прерываем — попробуем через storage.open()
            pass

        # 2) Открыть через storage (работает для S3 и др.)
        try:
            with f.open('rb') as fh:
                raw = fh.read()
        except Exception as e:
            raise RuntimeError(f"Не удалось открыть файл через storage: {e}") from e

        bio = BytesIO(raw)

        # 3) Попытка распознать как Excel
        try:
            return pd.read_excel(bio, engine='openpyxl')
        except Exception:
            # не Excel — попробовать как текст/CSV
            pass

        # 4) Попытка распарсить как текстовый CSV с fallback по кодировке
        try:
            try:
                text = raw.decode('utf-8')
            except UnicodeDecodeError:
                text = raw.decode('cp1251', errors='replace')
            return pd.read_csv(StringIO(text))
        except Exception as e:
            raise RuntimeError(f"Не удалось распарсить файл как Excel или CSV: {e}") from e


class TestTemplate(models.Model):
    """Модель шаблона теста.

        Поля:
        - name: человекочитаемое название шаблона (уникально).
        - description: подробное описание шаблона (опционально).
        - parameters: JSON-поле для хранения параметров теста (опционально).
        - created_at: метка времени создания записи.
        - code_name: машинно-удобное имя (код) теста, генерируется автоматически из name при необходимости, уникально и индексировано.

        Поведение:
        - Метод _normalize_name_for_code переводит строку в латиницу (транслитерация), приводит к безопасному slug-формату,
          заменяет дефисы на нижние подчёркивания и обрезает до безопасной длины (макс 90 символов).
        - При сохранении (save) автоматически генерируется уникальный code_name, если он не задан.
          В случае конфликта добавляется суффикс _1, _2 и т.д.; при проверке уникальности текущий объект исключается по pk.
        - Реализован человекочитаемый __str__ для отображения имени шаблона.
    """
    name = models.CharField(max_length=100, verbose_name='Название теста', unique=True)
    description = models.TextField(verbose_name='Описание теста', blank=True, null=True)
    parameters = models.JSONField(blank=True, null=True, verbose_name='Параметры теста')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')
    code_name = models.CharField(max_length=100, verbose_name='Код теста', unique=True, blank=False, null=False,
                                 db_index=True)

    class Meta:
        verbose_name = 'Шаблон теста'
        verbose_name_plural = 'Шаблоны тестов'
        ordering = ['name']

    def __str__(self):
        return self.name

    @staticmethod
    def _normalize_name_for_code(name):
        # транслитерация кириллицы -&gt; латиница, затем slugify
        if not name:
            return ''
        txt = unidecode(name)
        s = slugify(txt).lower()
        # дополнительно удалим лишние символы и сократим
        s = s.replace('-', '_')
        s = s[:90]
        return s or ''

    def save(self, *args, **kwargs):
        # автогенерация code_name для новых/обновляемых записей, если не задан
        if not self.code_name and self.name:
            base = self._normalize_name_for_code(self.name) or 'template'
            code = base
            i = 1
            # избегаем конфликтов (исключаем текущий объект по pk)
            while TestTemplate.objects.filter(code_name=code).exclude(pk=self.pk).exists():
                code = f"{base}_{i}"
                i += 1
            self.code_name = code
        super().save(*args, **kwargs)


class Analysis(models.Model):
    """Модель результата статистического анализа.

        Поля:
        - dataset: связь с загруженным набором данных.
        - created_at: время проведения/создания записи анализа.
        - column_name: имя/метка столбца из набора данных, к которому применён тест.
        - test_name: человекочитаемое или кодовое название применённого теста.
        - statistic: числовое значение статистики теста (например, t, chi2 и т.п.).
        - p_value: p-значение теста.
        - result: строковое краткое заключение (напр., "значимо"/"не значимо" или текстовое описание).
        - other_stats: JSON-поле для дополнительных метрик (например, доверительные интервалы, степени свободы и т.п.).
        - report: текстовый подробный отчёт (лог, интерпретация, таблицы и т.п.).

        Поведение:
        - Человекочитаемое представление возвращает название теста, имя столбца и имя набора данных.
        - Можно расширить модель методами для сериализации результата, генерации отчетов и валидации p_value/statistic.
    """
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='analyses', verbose_name='Набор данных')
    created_at = models.DateTimeField(default=timezone.now, verbose_name='Дата анализа')
    column_name = models.CharField(max_length=255, verbose_name='Имя столбца')
    test_name = models.CharField(max_length=100, verbose_name='Название теста')
    statistic = models.FloatField(verbose_name='Статистика теста')
    p_value = models.FloatField(verbose_name='P-значение')
    result = models.CharField(max_length=255, verbose_name='Результат')
    other_stats = models.JSONField(blank=True, null=True, verbose_name='Дополнительные статистики')
    report = models.TextField(blank=True, null=True, verbose_name='Отчет')

    class Meta:
        verbose_name = 'Анализ'
        verbose_name_plural = 'Анализы'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.test_name} по {self.column_name} ({self.dataset.name})"
