from pathlib import Path
from io import BytesIO
import os

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import HTML, Image, display


ROOT = Path(__file__).resolve().parent
PANEL_PATH = Path(os.environ.get(
    'ECOMMERCE_PANEL_PATH', ROOT / 'data' / 'processed' / 'region_panel_2018_2025.csv'
)).expanduser().resolve()
RESULTS = Path(os.environ.get(
    'ECOMMERCE_RESULTS_DIR', ROOT / '.local' / 'results'
)).expanduser().resolve()
FIGURES = RESULTS / 'figures'
TABLES = RESULTS / 'tables'
YEARS = tuple(range(2018, 2026))
COLORS = {1: '#4A7886', 2: '#C08750'}
paper, ink, muted, rule = 'white', '#182E36', '#4C6269', '#DDE3E6'


def configure_plots():
    plt.rcParams.update({
        'font.family': 'DejaVu Sans', 'font.size': 10,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.labelcolor': ink, 'text.color': ink, 'figure.facecolor': paper,
        'axes.facecolor': 'white', 'savefig.facecolor': 'white',
        'savefig.transparent': False, 'axes.titlesize': 12, 'axes.titleweight': 'normal',
        'axes.labelsize': 10, 'legend.fontsize': 9, 'legend.frameon': False,
        'lines.linewidth': 1.8, 'lines.markersize': 4.5,
        'grid.color': rule, 'grid.linewidth': .6,
    })


def load_panel():
    if not PANEL_PATH.is_file():
        raise FileNotFoundError(
            'Панель не найдена в data/processed/. Восстановите файл из комплекта или задайте '
            'ECOMMERCE_PANEL_PATH. Порядок подготовки описан в data/README.md.'
        )
    panel = pd.read_csv(PANEL_PATH,
                        float_precision='round_trip').set_index(['region', 'year']).sort_index()
    expected = pd.MultiIndex.from_product([panel.index.unique('region'), YEARS],
                                          names=panel.index.names)
    assert panel.index.equals(expected) and len(panel) == 680
    assert panel.retail_turnover_mln_rub.gt(0).all() and panel.ecommerce_turnover.ge(0).all()
    assert panel.income_per_capita_rub_month.gt(0).all()
    assert panel.population_avg_persons.isna().eq(panel.index.get_level_values('year') == 2025).all()
    assert panel.population_avg_persons.dropna().gt(0).all()
    assert not panel.drop(columns='population_avg_persons').isna().any().any()
    return panel.assign(S=100 * panel.ecommerce_turnover / panel.retail_turnover_mln_rub)


def number(value, decimals=2):
    return f'{value:.{decimals}f}'.replace('.', ',')


def show(frame, name, digits=3, details=None):
    TABLES.mkdir(parents=True, exist_ok=True)
    has_index = not isinstance(frame.index, pd.RangeIndex)
    frame.to_csv(TABLES / (name + '.csv'), encoding='utf-8-sig', index=has_index)
    text = frame.to_html(index=has_index, na_rep='—', float_format=lambda value: number(value, digits))
    if details:
        text = f'<details><summary>{details}</summary>{text}</details>'
    display(HTML(text))


def save_figure(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.set_facecolor('white')
    for axis in fig.axes:
        axis.set_facecolor('white')
    fig.savefig(FIGURES / (name + '.png'), dpi=300, facecolor='white')
    with plt.rc_context({'svg.fonttype': 'path', 'svg.hashsalt': 'ufa-final-three'}):
        fig.savefig(FIGURES / (name + '.svg'), facecolor='white', metadata={'Date': None})
    with BytesIO() as buffer:
        fig.savefig(buffer, format='png', dpi=145, facecolor='white')
        display(Image(data=buffer.getvalue()))
    plt.close(fig)
