from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # scene root: .../VCH_ml_de2um_ecl
DATA = Path(__file__).resolve().parent / 'data'
FIGS = Path(__file__).resolve().parent / 'figures'
REPORT = Path(__file__).resolve().parents[1] / 'closure_validation_report.html'

MAIN_VARS = ['eu0','cto','cot','chy','cra','cdf','cso','cla','chx','cox',
             'ceu','cii','crr','fxm','fxe','fxr']
GROUP_VARS = ([f'r{i:03d}' for i in range(1, 11)]
              + [f'q{i:02d}' for i in range(1, 11)]
              + [f's{i:02d}' for i in range(1, 11)])
EXPECTED_VARS = MAIN_VARS + GROUP_VARS
