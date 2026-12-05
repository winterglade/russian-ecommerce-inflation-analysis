from argparse import ArgumentParser
from pathlib import Path
import os
import re

import pandas as pd


DATA = Path(__file__).resolve().parents[1] / 'data'
RAW = Path(os.environ.get('ECOMMERCE_RAW_DIR', DATA / 'raw')).expanduser().resolve()
KEY = ['region', 'year']
YEARS = range(2018, 2026)
ONLINE = 'Исходные данные_2026.xlsx'
RETAIL = 'Оборот розничной торговли, млн руб.xls'
POPULATION = 'Численность постоянного населения в среднем за год.xls'
CPI_SERVICES = 'ИПЦ услуг и общий, % исх.xlsx'
CPI_GOODS = 'ИПЦ продовольственных и непродовольственных товаров исх..xlsx'
REAL_INCOME = 'Реальные_располагаемые_денежные_доходы_2018_2025.xls'
INCOME = 'Среднедушевые денежные доходы, руб. на мес.xlsx'
PPI = 'ИПЦ обрабатывающих производст, % исходный.xlsx'
RETAIL_VOLUME = 'ИФО оборота розничной торговли, % к предыдущему году.xls'
UNEMPLOYMENT = 'Уровень безработицы, % исх.xlsx'

ALIASES = {
    'Город Москва столица Российской Федерации город федерального значения': 'Москва',
    'Город Санкт-Петербург город федерального значения': 'Санкт-Петербург',
    'Город федерального значения Севастополь': 'Севастополь',
    'Республика Адыгея (Адыгея)': 'Республика Адыгея',
    'Республика Татарстан (Татарстан)': 'Республика Татарстан',
    'Чувашская Республика - Чувашия': 'Чувашская Республика',
    'Республика Северная Осетия-Алания': 'Республика Северная Осетия – Алания',
    'Ханты-Мансийский автономный округ - Югра': 'Ханты-Мансийский автономный округ — Югра',
}


def region_key(value):
    name = ' '.join(str(value).strip().split())
    if name in {'Архангельская область', 'Тюменская область'}:
        return None
    short = re.sub(r' \((кроме .+|Архангельская область|Тюменская область)\)$', '', name)
    return ALIASES.get(short, short)


def source(file, **kwargs):
    return pd.read_excel(RAW / file, **kwargs)


def wide_values(rows, columns, region_col, value_name):
    years = {col: year for col, year in columns.items() if year in YEARS}
    return (rows[[region_col, *years]].rename(columns={region_col: 'region', **years})
            .melt(id_vars='region', var_name='year', value_name=value_name))


def annual_xls(file, region_col, value_name, filters, period=None):
    grid = source(file, header=None)
    years = grid.iloc[2].ffill()
    row_start = 3 if period is None else 4
    columns = {col: int(year) for col, year in years.items()
               if pd.notna(year) and (period is None or grid.iloc[3, col] == period)}
    rows = grid.iloc[row_start:]
    for col, value in filters.items():
        rows = rows.loc[rows[col].eq(value)]
    return wide_values(rows, columns, region_col, value_name)


def cpi_services():
    grid = source(CPI_SERVICES, header=None)
    columns = {col: int(year) for col, year in grid.iloc[2].items() if pd.notna(year)}
    categories = {'Все товары и услуги': 'cpi_total_pct', 'Услуги': 'cpi_services_pct'}
    return [wide_values(grid.loc[grid[1].eq(category)], columns, 0, name)
            for category, name in categories.items()]


def values_by_category(file, categories):
    rows = source(file, header=None, skiprows=1)
    return [rows.loc[rows[2].eq(category), [0, 1, 3]].set_axis([*KEY, name], axis=1)
            for category, name in categories.items()]


def prepare(block, roster):
    block = block.assign(region=block.region.map(region_key))
    block = block.loc[block.region.isin(roster)]
    return indexed(block).apply(pd.to_numeric, errors='raise')


def indexed(frame):
    result = frame.set_index(KEY)
    if not result.index.is_unique:
        raise ValueError('Повторяются пары «регион — год».')
    return result


def build_panel():
    online = source(ONLINE).set_axis([*KEY, 'ecommerce_turnover'], axis=1)
    base = indexed(online).sort_index()
    roster = base.index.unique('region')
    expected = pd.MultiIndex.from_product([roster, YEARS], names=KEY)
    if len(roster) != 85 or not base.index.equals(expected):
        raise ValueError('Не совпал состав исходной панели организаторов.')

    ppi = source(PPI, header=None)
    ppi_years = {col: int(year) for col, year in ppi.iloc[0, 1:].items()}
    ppi = wide_values(ppi.iloc[1:], ppi_years, 0, 'ppi_manufacturing_pct')
    unemployment = source(UNEMPLOYMENT, header=None, skiprows=1)
    unemployment = unemployment.loc[unemployment[2].eq('15 лет и старше') &
                                    unemployment[3].eq('Значение за год'), [0, 1, 4]]
    unemployment.columns = [*KEY, 'unemployment_pct']
    goods_cpi = values_by_category(CPI_GOODS, {'Продовольственные товары': 'cpi_food_pct',
                                               'Непродовольственные товары': 'cpi_nonfood_pct'})
    total_cpi, services_cpi = cpi_services()
    blocks = [
        annual_xls(RETAIL, 0, 'retail_turnover_mln_rub', {1: 'Всего'}, 'январь-декабрь'),
        annual_xls(POPULATION, 1, 'population_avg_persons', {0: 'Все население'}),
        total_cpi, *goods_cpi, services_cpi,
        annual_xls(REAL_INCOME, 0, 'real_disposable_income_index_pct', {}, 'значение показателя за год'),
        ppi,
        annual_xls(RETAIL_VOLUME, 1, 'retail_volume_index_pct',
                   {0: 'К соответствующему периоду предыдущего года', 2: 'Всего'}, 'январь-декабрь'),
        unemployment,
    ]
    for block in blocks:
        base = base.join(prepare(block, roster), validate='one_to_one')
    income = indexed(source(INCOME))
    base.insert(8, 'income_per_capita_rub_month', income.income_per_capita_rub_month)
    if not base.population_avg_persons.isna().eq(base.index.get_level_values('year') == 2025).all():
        raise ValueError('Пропуски населения должны относиться только к 2025 г.')
    if base.drop(columns='population_avg_persons').isna().any().any():
        raise ValueError('Не удалось сопоставить все исходные данные по регионам и годам.')
    return base.reset_index()


def main():
    global RAW
    parser = ArgumentParser(description='Сборка региональной панели из локальных исходных таблиц')
    parser.add_argument('--raw-dir', type=Path, default=RAW,
                        help='Каталог десяти исходных таблиц; также ECOMMERCE_RAW_DIR')
    parser.add_argument('--reference', type=Path,
                        help='Необязательный исходный CSV для точной сверки')
    parser.add_argument('--output', type=Path,
                        default=Path(os.environ.get('ECOMMERCE_PANEL_PATH',
                            DATA.parent / '.local' / 'data' / 'region_panel_2018_2025_python.csv')),
                        help='Новый CSV; также ECOMMERCE_PANEL_PATH. Существующие файлы не перезаписываются')
    args = parser.parse_args()
    RAW = args.raw_dir.expanduser().resolve()
    output_path = args.output.expanduser().resolve()
    reference_path = args.reference.expanduser().resolve() if args.reference else None
    if output_path.exists():
        parser.error('Выходной файл уже существует. Укажите отдельный новый путь.')
    if reference_path is not None and not reference_path.is_file():
        parser.error('Не найден указанный эталонный CSV.')
    required = [ONLINE, RETAIL, POPULATION, CPI_SERVICES, CPI_GOODS, REAL_INCOME,
                INCOME, PPI, RETAIL_VOLUME, UNEMPLOYMENT]
    missing = [name for name in required if not (RAW / name).is_file()]
    if missing:
        parser.error('Не найдены исходные таблицы: ' + '; '.join(missing) +
                     '. См. data/README.md; исходные таблицы не входят в публичный комплект.')
    rebuilt = build_panel()
    if reference_path is not None:
        reference = pd.read_csv(reference_path, float_precision='round_trip').sort_values(KEY, ignore_index=True)
        pd.testing.assert_frame_equal(rebuilt, reference, check_dtype=False, check_exact=True)
        print('Сверка пройдена: регионы, годы и все значения совпадают.')
    else:
        print('Эталонный CSV не указан; совпадение значений с исходной панелью не проверялось.')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rebuilt.to_csv(output_path, index=False)
    print(f'Собрана панель: {len(rebuilt)} строк, {rebuilt.region.nunique()} регионов. Файл: {output_path}')


if __name__ == '__main__':
    main()
