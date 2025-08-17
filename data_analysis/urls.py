from django.urls import path
from data_analysis.apps import DataAnalysisConfig
from data_analysis.views import HomePageView, DatasetListView, AnalysisDetailView, upload_dataset, \
    run_analysis_select_dataset, run_t_test, run_chi_square, run_anova_oneway

app_name = DataAnalysisConfig.name

urlpatterns = [
    path('', HomePageView.as_view(), name='home'),
    path('datasets/', DatasetListView.as_view(), name='datasets_list'),
    path('datasets/upload/', upload_dataset, name='upload_dataset'),
    path('analysis/<int:pk>/', AnalysisDetailView.as_view(), name='analysis_detail'),
    path('run-analysis/select-dataset/<str:test_code>/', run_analysis_select_dataset,
         name='run_analysis_select_dataset'),
    path('run-analysis/t-test/<str:test_id>/<int:dataset_id>/', run_t_test, name='run_t_test'),
    path('run-analysis/chi-square/<str:test_id>/<int:dataset_id>/', run_chi_square, name='run_chi_square'),
    path('run-analysis/anova-oneway/<str:test_id>/<int:dataset_id>/', run_anova_oneway, name='run_anova_oneway'),
]
