import json
import pandas as pd
from scipy import stats
from django.utils import timezone
from data_analysis.models import Analysis


def _get_df(dataset):
    if isinstance(dataset, pd.DataFrame):
        return dataset, None
    if hasattr(dataset, 'load_data') and callable(dataset.load_data):
        return dataset.load_data(), dataset
    raise ValueError("Dataset должен быть pandas.DataFrame или иметь метод load_data()")


def run_ttest_ind(data, group_col, value_col, params):
    g1 = data[data[group_col] == params['group1']][value_col].dropna().astype(float)
    g2 = data[data[group_col] == params['group2']][value_col].dropna().astype(float)
    stat, p = stats.ttest_ind(g1, g2, equal_var=params.get('equal_var', False))
    res = 'статистически значимо' if p < 0.05 else 'не значимо'
    rpt = f"Двухвыборочный t-тест: stat={stat:.4f}, p-value={p:.4f}. Результат: {res}."
    return float(stat), float(p), res, rpt


def run_anova_oneway(data, group_col, value_col, params):
    groups = [g[value_col].dropna().astype(float).values for _, g in data.groupby(group_col)]
    stat, p = stats.f_oneway(*groups)
    res = 'статистически значимо' if p < 0.05 else 'не значимо'
    rpt = f"Однофакторный ANOVA: stat={stat:.4f}, p-value={p:.4f}. Результат: {res}."
    return float(stat), float(p), res, rpt


def run_chi2_contingency(data, col1, col2, params):
    table = pd.crosstab(data[col1], data[col2])
    stat, p, dof, expected = stats.chi2_contingency(table)
    res = 'статистически значимо' if p < 0.05 else 'не значимо'
    other = {'degrees_of_freedom': int(dof), 'expected_freq': expected.tolist()}
    rpt = f"Хи-квадрат тест: stat={stat:.4f}, p-value={p:.4f}. Результат: {res}."
    return float(stat), float(p), res, rpt, other


TEST_RUNNERS = {
    'ttest_ind': run_ttest_ind,
    'anova_oneway': run_anova_oneway,
    'anova': run_anova_oneway,
    'chi2_contingency': run_chi2_contingency,
}


def run_test_template(test_template, dataset, parameters):
    import re
    import logging
    df, ds_obj = _get_df(dataset)

    code = getattr(test_template, 'code_name', None)
    if not code:
        raise ValueError("У TestTemplate должен быть атрибут code_name")

    def _normalize_key(k):
        k = str(k).lower().strip()
        k = re.sub(r'[^a-z0-9]+', '_', k).strip('_')
        return k

    ALIASES = {
        'chi_square': 'chi2_contingency',
        'chi-square': 'chi2_contingency',
        'chisquare': 'chi2_contingency',
        'chi2': 'chi2_contingency',
        'anova-oneway': 'anova_oneway',
        'anovaoneway': 'anova_oneway',
        'anova': 'anova_oneway',
        'ttest': 'ttest_ind',
        't-test': 'ttest_ind',
    }

    lookup_candidates = []
    lookup_candidates.append(code)
    norm = _normalize_key(code)
    lookup_candidates.append(norm)
    lookup_candidates.append(norm.replace('_', ''))
    lookup_candidates.append(norm.replace('_', '-'))

    for c in list(lookup_candidates):
        if c in ALIASES:
            lookup_candidates.append(ALIASES[c])

    for k, v in ALIASES.items():
        if k not in lookup_candidates:
            lookup_candidates.append(k)
        if v not in lookup_candidates:
            lookup_candidates.append(v)

    runner = None
    found_key = None
    for key in lookup_candidates:
        if key in TEST_RUNNERS:
            runner = TEST_RUNNERS[key]
            found_key = key
            break

    if runner is None:
        logging.error("run_test_template: unsupported code=%r; TEST_RUNNERS keys=%r", code, list(TEST_RUNNERS.keys()))
        raise ValueError(f"Тест с кодом {code} не поддерживается")

    code_key = found_key

    if code_key == 'chi2_contingency':
        col1 = parameters.get('col1')
        col2 = parameters.get('col2')
        if not col1 or not col2:
            raise ValueError("Для chi2_contingency требуются 'col1' и 'col2'")
        raw = runner(df, col1, col2, parameters)
        column_name = f"{col1} vs {col2}"
    else:
        group_col = parameters.get('group_col')
        value_col = parameters.get('value_col')
        if not group_col or not value_col:
            raise ValueError("Требуются 'group_col' и 'value_col'")
        raw = runner(df, group_col, value_col, parameters)
        column_name = value_col

    if not isinstance(raw, (list, tuple)) or len(raw) not in (4, 5):
        raise ValueError("Runner должен возвращать 4 или 5 элементов")

    stat, p, result_text, report = raw[:4]
    other_stats = raw[4] if len(raw) == 5 else None
    other_json = json.dumps(other_stats, default=str, ensure_ascii=False) if other_stats is not None else None

    analysis = Analysis.objects.create(
        dataset=ds_obj,
        created_at=timezone.now(),
        column_name=column_name,
        test_name=getattr(test_template, 'name', str(code)),
        statistic=stat,
        p_value=p,
        result=result_text,
        other_stats=other_json,
        report=report
    )
    return analysis
