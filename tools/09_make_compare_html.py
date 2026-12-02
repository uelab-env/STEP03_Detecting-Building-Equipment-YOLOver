#!/usr/bin/env python3
"""09_compare_summary.json（集計値だけ）をテンプレートに埋め込み、比較 HTML を書き出す。

使い方（03_G_Regional_BuildingList で実行）:
    python3 tools/09_compare_summary.py      # 集計（建物単位の CSV → 集計値の JSON）
    python3 tools/09_weight_example.py       # 「3. 候補行の重み」の計算例（事務所・2022年・照明）
    python3 tools/09_make_compare_html.py    # HTML の生成
出力: 02_SelectedBuildingModels/261010_中央区_yolo_竣工年/竣工年にもとづく割当_従来手法との比較.html
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SUMMARY = HERE / '09_compare_summary.json'
WEIGHT_EX = HERE / '09_weight_example.json'
TEMPLATE = HERE / '09_compare_template.html'
OUT = ROOT / '02_SelectedBuildingModels/261010_中央区_yolo_竣工年/竣工年にもとづく割当_従来手法との比較.html'

data = json.loads(SUMMARY.read_text(encoding='utf-8'))
if not WEIGHT_EX.exists():
    raise SystemExit('09_weight_example.json がない。先に python3 tools/09_weight_example.py を実行する')
data['wex'] = json.loads(WEIGHT_EX.read_text(encoding='utf-8'))
payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
html = TEMPLATE.read_text(encoding='utf-8')
if html.count('__DATA__') != 1:
    raise SystemExit('テンプレートの __DATA__ が1つではない')
OUT.write_text(html.replace('__DATA__', payload), encoding='utf-8')
print('書き出し:', OUT, f'({OUT.stat().st_size / 1024:.0f} KB)')
