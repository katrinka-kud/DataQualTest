from django.contrib import admin
from data_analysis.models import Dataset, TestTemplate, Analysis


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'upload_date')
    list_filter = 'upload_date',
    search_fields = 'name',


@admin.register(TestTemplate)
class TestTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'description')
    list_filter = 'name',
    search_fields = 'name',


@admin.register(Analysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display = ('id', 'dataset', 'created_at', 'test_name', 'result', 'report')
    list_filter = 'created_at',
    search_fields = 'dataset',
