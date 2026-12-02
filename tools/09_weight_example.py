#!/usr/bin/env python3
"""比較 HTML の「3. 候補行の重みを変えて1行選ぶ」の計算例（事務所・2022年・照明）を作る。

05_ConstructionYear.R の cy_row_weights のうち照明の部分を同じ式で計算し、
実際の割当結果（2022年の事務所）で、照明を最後に更新した年ごとの LED の割合と照合する。

- 入力（設定・候補表。建物単位ではない）
    10_Setting/ConstructionYear/fit_LED.csv, usage_map.csv
    竣工年別ストック stock_by_pref_construction_Office.csv（東京、推計年2022）
    01_TFA_Proportion/00_ALL_TotalFloorArea_Year2022.csv（Area=Tokyo, Building=Office）
- 入力（建物単位。集計値だけを出す。3棟未満のグループは棟数だけ）
    従来・竣工年ありの 00_TokyoChuo_Buildings_Year2022_withAddress.csv
- あわせて、P（照明の年）を全国ストック表から逆算する仕組み（04_MakeConstructionYearTables.py）の説明用に、
  全国ストック表の LED の割合と再現値（fit_check.csv）、2022年の全国ストックの照明の年の構成、
  年ごとの「LED の割合の増え方 ÷ その年に照明を入れた床面積の割合」を出す。
- 出力: tools/09_weight_example.json（09_make_compare_html.py が data.wex として埋め込む）

使い方: python3 tools/09_weight_example.py   （03_G_Regional_BuildingList で実行）
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GYOMU = ROOT.parent
CYDIR = ROOT / '10_Setting/ConstructionYear'
STOCK = Path('/home/un_ishimura/03_SIP_gyomu/竣工年解析/竣工年ストックモデル統合/竣工年別ストック/stock_by_pref_construction_Office.csv')
CAND = ROOT / '01_TFA_Proportion/00_ALL_TotalFloorArea_Year2022.csv'
OLD = GYOMU / '03_Results_Analysis/past_results/中央区/261010_中央区_yolo/00_TokyoChuo_Buildings_Year2022_withAddress.csv'
NEW = ROOT / '02_SelectedBuildingModels/261010_中央区_yolo_竣工年/00_TokyoChuo_Buildings_Year2022_withAddress.csv'
OUT = HERE / '09_weight_example.json'

T = 2022
EPS = 1e-3            # 05_ConstructionYear.R の CY_EPS
EXAMPLES = [1992, 2000, 2005, 2015]   # 説明に使う竣工年（架空の建物）
BINS = [(1951, 2009, '2009年以前'), (2010, 2012, '2010〜2012年'), (2013, 2016, '2013〜2016年'), (2017, 2022, '2017〜2022年')]
MIN_N = 3


def fail(msg):
    sys.exit(f'[検査失敗] {msg}')


um = pd.read_csv(CYDIR / 'usage_map.csv').set_index('Building')
cyc = int(um.loc['Office', 'led_cycle'])
fl = pd.read_csv(CYDIR / 'fit_LED.csv')
fl = fl[fl['Building'] == um.loc['Office', 'table_building']].set_index('Year')
ymax = int(fl.index.max())


def eff_light(cy):
    """最後に照明を更新した年（竣工年＋周期×n）。確率表の範囲（最初〜最後の年）に収める（05_ConstructionYear.R と同じ）。"""
    cy = np.asarray(cy)
    return np.clip(cy + cyc * np.floor((T - cy) / cyc).astype(int), int(fl.index.min()), ymax)


# ---- 分母：東京の事務所ストック（推計年2022）の竣工年構成で平均した確率 ----
st = pd.read_csv(STOCK, encoding='utf-8-sig')
st = st[(st['Prefecture'] == '東京') & (st['ConstructionYear'] <= st['EstimationYear'])]
te = min(max(T, st['EstimationYear'].min()), st['EstimationYear'].max())
coh = st[(st['EstimationYear'] == te) & (st['ConstructionYear'] <= T) & (st['TotalStock'] > 0)]
wt = coh['TotalStock'].to_numpy() / coh['TotalStock'].sum()
e_coh = eff_light(coh['ConstructionYear'].to_numpy())
pbar = {k: float((wt * fl.loc[e_coh, k].to_numpy()).sum()) for k in ['Conventional', 'LED']}

# ---- 候補表：東京・事務所の候補行の LED の延床面積比 ----
cand = pd.read_csv(CAND, index_col=0)
cand = cand[(cand['Area'] == 'Tokyo') & (cand['Building'] == 'Office')]
q_all = float(cand.loc[cand['Lighting'] == 2, 'TFA'].sum() / cand['TFA'].sum())
q_cl = (cand.assign(led=(cand['Lighting'] == 2) * cand['TFA']).groupby('Cluster')[['led', 'TFA']].sum())
q_cl = (q_cl['led'] / q_cl['TFA']).to_dict()


def led_after(q, p_led):
    """候補行の LED の比が q のとき、照明の r を掛けたあとの LED の比（照明だけを見た場合）。"""
    rl = (p_led + EPS) / (pbar['LED'] + EPS)
    rc = (1 - p_led + EPS) / (pbar['Conventional'] + EPS)
    return q * rl / (q * rl + (1 - q) * rc), rl, rc


ex = []
for cy in EXAMPLES:
    e = int(eff_light(cy))
    p = float(fl.loc[e, 'LED'])
    after, rl, rc = led_after(q_all, p)
    ex.append({'cy': cy, 'e': e, 'renewed': e != cy, 'p_led': p, 'r_led': rl, 'r_conv': rc,
               'w_led': q_all * rl, 'w_conv': (1 - q_all) * rc, 'after': after})

# ---- 実際の割当結果との照合（2022年、事務所） ----
new = pd.read_csv(NEW, low_memory=False).set_index('RegionBuilding')
old = pd.read_csv(OLD, low_memory=False).set_index('RegionBuilding')
if set(new.index) != set(old.index):
    fail('2つの出力の建物が一致しない')
old = old.loc[new.index]
off = new['Building'] == 'Office'
if not (old['Building'] == new['Building']).all():
    fail('用途が一致しない')
o_new, o_old = new[off], old[off]
e_b = eff_light(o_new['ConstructionYear'].astype(int).to_numpy())
exp_b = np.array([led_after(q_cl.get(c, q_all), float(fl.loc[e, 'LED']))[0]
                  for c, e in zip(o_new['Cluster'], e_b)])
check = []
for lo, hi, lab in BINS:
    m = (e_b >= lo) & (e_b <= hi)
    n = int(m.sum())
    row = {'label': lab, 'n': n}
    if n >= MIN_N:
        row.update(p_mean=float(fl.loc[e_b[m], 'LED'].mean()), expect=float(exp_b[m].mean()),
                   new=float((o_new['Lighting'].to_numpy()[m] == 2).mean()),
                   old=float((o_old['Lighting'].to_numpy()[m] == 2).mean()))
    check.append(row)
tot = {'n': int(off.sum()), 'new': float((o_new['Lighting'] == 2).mean()), 'old': float((o_old['Lighting'] == 2).mean()),
       'p_mean': float(fl.loc[e_b, 'LED'].mean()),
       'max_diff': max(abs(r['new'] - r['expect']) for r in check if 'new' in r)}

# ---- P（照明の年）の求め方の説明用（04_MakeConstructionYearTables.py の逆算の中身を見せる） ----
# 全国ストック表 S(t) と、04 が逆算した P から再現した値（fit_check.csv）
chk = pd.read_csv(CYDIR / 'fit_check.csv')
chk = chk[(chk['Item'] == 'LED') & (chk['Building'] == 'Office')].set_index('Year')
# 全国（47都道府県の合計）の事務所の竣工年別ストック N(cy, t)
nat = pd.read_csv(STOCK, encoding='utf-8-sig')
nat = nat[nat['ConstructionYear'] <= nat['EstimationYear']].groupby(['EstimationYear', 'ConstructionYear'])['TotalStock'].sum()


def light_mix(t):
    """年 t の全国ストックのうち、照明の年が e の床面積の割合（Series、index=e）"""
    c = nat.loc[t]
    e = c.index.to_numpy() + cyc * ((t - c.index.to_numpy()) // cyc)
    return pd.Series(c.to_numpy(), index=e).groupby(level=0).sum() / c.sum()


mix22 = light_mix(T)
mix_bins = []
for a in range(int(mix22.index.min()), int(mix22.index.max()) + 1, 5):
    m = mix22[(mix22.index >= a) & (mix22.index <= a + 4)]
    pm = float((m * fl.loc[m.index, 'LED']).sum() / m.sum())
    mix_bins.append({'label': f'{a}〜{a + 4}年', 'share': 100 * float(m.sum()), 'p_mean': 100 * pm, 'contrib': 100 * float(m.sum()) * pm})
yearly = []
for y in range(2011, 2026):
    mt = float(light_mix(y).get(y, 0.0))
    ds = float(chk.loc[y, 'obs_LED'] - chk.loc[y - 1, 'obs_LED'])
    yearly.append({'year': y, 'S': 100 * float(chk.loc[y, 'obs_LED']), 'dS': 100 * ds, 'm': 100 * mt,
                   'ratio': 100 * ds / mt, 'P': 100 * float(fl.loc[y, 'LED'])})
diff = (chk['fit_LED'] - chk['obs_LED']) * 100
pfit = {'n_obs': int(len(chk)), 'obs_years': [int(y) for y in chk.index], 'n_unknown': int(len(fl)), 'y_first': int(fl.index.min()),
        'obs': [round(100 * float(v), 3) for v in chk['obs_LED']], 'fit': [round(100 * float(v), 3) for v in chk['fit_LED']],
        'mix_bins': mix_bins, 'mix_sum': 100 * float((mix22 * fl.loc[mix22.index, 'LED']).sum()),
        'obs_2022': 100 * float(chk.loc[T, 'obs_LED']), 'yearly': yearly,
        'maxdiff_upto2022': float(diff[diff.index <= 2022].abs().max()), 'diff_after': [float(diff.loc[y]) for y in (2023, 2024, 2025, 2030)],
        'p_pre2005_max': 100 * float(fl.loc[:2005, 'LED'].max())}
print('P の求め方:', {k: v for k, v in pfit.items() if k not in ('obs', 'fit', 'obs_years', 'yearly')})
for r in yearly:
    print({k: round(v, 2) for k, v in r.items()})

# ---- HTML 用（割合は %、r はそのまま） ----
P100 = lambda v: round(100 * v, 4)
cyears = list(range(1990, ymax + 1))
curve = {'years': cyears, 'p_led': [P100(fl.loc[y, 'LED']) for y in cyears],
         'r_led': [round((fl.loc[y, 'LED'] + EPS) / (pbar['LED'] + EPS), 4) for y in cyears],
         'r_conv': [round((fl.loc[y, 'Conventional'] + EPS) / (pbar['Conventional'] + EPS), 4) for y in cyears]}
res = {'t': T, 'cycle': cyc, 'eps': EPS, 'ymax': ymax, 'n_cand': int(len(cand)),
       'pbar_led': P100(pbar['LED']), 'pbar_conv': P100(pbar['Conventional']),
       'q': P100(q_all), 'q_frac': round(q_all, 4), 'q_cl_range': [P100(min(q_cl.values())), P100(max(q_cl.values()))],
       'examples': [{'cy': r['cy'], 'e': r['e'], 'renewed': r['renewed'], 'p_led': P100(r['p_led']),
                     'r_led': round(r['r_led'], 4), 'r_conv': round(r['r_conv'], 4),
                     'w_led': round(r['w_led'], 4), 'w_conv': round(r['w_conv'], 4), 'after': P100(r['after'])} for r in ex],
       'check': [{k: (P100(v) if k in ('p_mean', 'expect', 'new', 'old') else v) for k, v in r.items()} for r in check],
       'check_total': {k: (P100(v) if k != 'n' else v) for k, v in tot.items()},
       'curve': curve, 'pfit': pfit}
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')

print(f'照明の更新周期 {cyc}年、確率表の最後の年 {ymax}')
print(f'分母 p̄（東京の事務所ストックで平均）: LED {pbar["LED"]:.4f}  従来 {pbar["Conventional"]:.4f}')
print(f'候補表（東京・事務所、{len(cand)}行）の LED の延床面積比 q = {q_all:.4f}  Cluster別 {min(q_cl.values()):.4f}〜{max(q_cl.values()):.4f}')
for r in ex:
    print(f'竣工{r["cy"]} → 照明の年 {r["e"]}  P_LED {r["p_led"]:.4f}  r_LED {r["r_led"]:.3f}  r_従来 {r["r_conv"]:.3f}  '
          f'重み LED {r["w_led"]:.4f} 従来 {r["w_conv"]:.4f} → LED の確率 {r["after"]:.4f}')
print('実際の割当（2022年、事務所、棟数比）')
for r in check:
    print(r)
print(tot)
print('書き出し:', OUT)
