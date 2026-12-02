#!/usr/bin/env python3
"""竣工年にもとづく割当（竣工年あり）と従来手法の比較用に、集計値だけを JSON に書き出す。

- 入力（建物単位。行の値は出力しない）
    従来     : 03_Results_Analysis/past_results/中央区/261010_中央区_yolo/00_TokyoChuo_Buildings_Year{年}_withAddress.csv
    竣工年あり: 03_G_Regional_BuildingList/02_SelectedBuildingModels/261010_中央区_yolo_竣工年/（同名）
- 参考（集計値）
    従来手法の再抽選の延床面積比: 02_SelectedBuildingModels/261010_中央区_yolo_竣工年_ストック比較.csv
- 出力: tools/09_compare_summary.json（グループ別の集計値だけ。3棟未満のグループは棟数だけ）

使い方: python3 tools/09_compare_summary.py   （03_G_Regional_BuildingList で実行）
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # 03_G_Regional_BuildingList
GYOMU = ROOT.parent                                  # C_業務モデル
OLD = GYOMU / '03_Results_Analysis/past_results/中央区/261010_中央区_yolo'
NEW = ROOT / '02_SelectedBuildingModels/261010_中央区_yolo_竣工年'
STOCK_CSV = ROOT / '02_SelectedBuildingModels/261010_中央区_yolo_竣工年_ストック比較.csv'
CY_BLD = Path('/home/un_ishimura/03_SIP_gyomu/竣工年解析/建物外周線データによる竣工年解析/東京都中央区/output/TokyoChuo_Bld.csv')
CY_OBO = GYOMU / 'geplus_2026_OBO/TokyoChuo_建物更新状況ver.csv'
BLIST = ROOT / '00_BuildingList/261010_中央区_yolo/TokyoChuo.csv'
OUT = HERE / '09_compare_summary.json'

YEARS = [2022, 2030, 2050]
PERIODS = ['~1989', '1990s', '2000s', '2010~']
PERIOD_JA = {'~1989': '1989年以前', '1990s': '1990年代', '2000s': '2000年代', '2010~': '2010年以降'}
USAGE_JA = {'Office': '事務所', 'Retail': '物販', 'Hotel': 'ホテル', 'Restaurant': '飲食', 'Hospital': '病院',
            'School': '学校', 'Logistics': '物流', 'Datacenter': 'データセンター', 'Amusement': '娯楽'}
MIN_N = 3                                            # これ未満のグループは棟数だけ出す
CENTRAL_EXCL = ['EHP', 'GHP']


def fail(msg):
    sys.exit(f'[検査失敗] {msg}')


def load(d, y):
    df = pd.read_csv(d / f'00_TokyoChuo_Buildings_Year{y}_withAddress.csv', low_memory=False)
    df['TFA'] = pd.to_numeric(df['TFA'])
    if df['RegionBuilding'].duplicated().any():
        fail(f'{d.name} {y}: RegionBuilding が重複')
    return df.set_index('RegionBuilding')


def period_of(y):
    y = np.asarray(y)
    return np.where(y < 1990, '~1989', np.where(y < 2000, '1990s', np.where(y < 2010, '2000s', '2010~')))


# ---- 指標（建物ごとの 0/1）。key: (表示名, 説明, 関数) ----
ITEMS = {
    'led':      ('照明：LED', 'Lighting=2（LED）の割合', lambda d: d['Lighting'] == 2),
    'noins1':   ('断熱：NoIns1', 'Insulation=1（断熱区分1、最も断熱が弱い区分）の割合', lambda d: d['Insulation'] == 1),
    'cop3':     ('熱源効率：Level3以上', 'HSCOP が Level3 または Level4 の割合', lambda d: d['HSCOP'] >= 3),
    'central':  ('熱源：中央熱源', '熱源コードが EHP・GHP 以外（AHP系・ABCH・AB・TB・COM系）の割合', lambda d: ~d['Plant'].isin(CENTRAL_EXCL)),
    'ghp':      ('熱源：GHP', '熱源コードが GHP の割合', lambda d: d['Plant'] == 'GHP'),
    'hvac_c':   ('空調：中央方式', '空調方式が MUL（マルチ）以外の割合', lambda d: d['HVAC'] != 'MUL'),
    'hex':      ('全熱交換器', 'HEX=1 の割合', lambda d: d['HEX'] == 1),
    'vwv':      ('変水量（VWV）', 'VWV=1 の割合', lambda d: d['VWV'] == 1),
    'nv':       ('外気冷房', 'NaturalVentilation=1 の割合（外気冷房とみなす）', lambda d: d['NaturalVentilation'] == 1),
    'co2':      ('CO2制御', 'CO2control=1 の割合', lambda d: d['CO2control'] == 1),
}
# 構成比（区分の内訳）
CATS = {
    'Insulation': ('断熱区分', {1: 'NoIns1', 2: 'Ins1', 3: 'Ins2', 4: 'InsL'}),
    'Lighting': ('照明', {1: '従来照明', 2: 'LED'}),
    'HSCOP': ('熱源効率', {1: 'Level1', 2: 'Level2', 3: 'Level3', 4: 'Level4'}),
    'PlantClass': ('熱源方式', {'EHP': 'EHP', 'GHP': 'GHP', 'CEN': '中央熱源'}),
    'HVACClass': ('空調方式', {'MUL': 'MUL', 'CEN': '中央方式'}),
    'HEX': ('全熱交換器', {0: 'なし', 1: 'あり'}),
}


def add_classes(d):
    d = d.copy()
    d['PlantClass'] = np.where(d['Plant'].isin(CENTRAL_EXCL), d['Plant'], 'CEN')
    d['HVACClass'] = np.where(d['HVAC'] == 'MUL', 'MUL', 'CEN')
    return d


def share(mask, w):
    """mask の割合（棟数比, 延床面積比）"""
    n = len(mask)
    if n < MIN_N:
        return None, None
    return round(float(mask.mean()) * 100, 2), round(float(w[mask].sum() / w.sum()) * 100, 2)


def r1(x):
    return None if x is None else round(float(x), 1)


summary = {'meta': {}, 'check': {}, 'cy': {}, 'period': {}, 'stock': {}, 'combo': {}, 'agree': {}, 'kyobashi': {}}

# ================= 読み込みと照合 =================
D = {}
for y in YEARS:
    o, n = load(OLD, y), load(NEW, y)
    if set(o.index) != set(n.index):
        fail(f'{y}: 建物の集合が一致しない')
    o = o.loc[n.index]
    for c in ['TFA', 'Building', 'Cluster', '大字名', '字丁目名']:
        if not (o[c].fillna('NA').astype(str) == n[c].fillna('NA').astype(str)).all():
            fail(f'{y}: 列 {c} が一致しない')
    if not (o['PlantYOLO'].fillna('NA') == n['PlantYOLO'].fillna('NA')).all():
        fail(f'{y}: PlantYOLO が一致しない')
    D[y] = (add_classes(o), add_classes(n))

n22 = D[2022][1]
for y in YEARS[1:]:
    if not (D[y][1]['ConstructionYear'] == n22['ConstructionYear']).all():
        fail(f'{y}: ConstructionYear が2022年と違う')
if n22['ConstructionYear'].isna().any():
    fail('竣工年なしの建物がある')
if not (period_of(n22['ConstructionYear']) == n22['ConstructionPeriod'].values).all():
    fail('ConstructionPeriod と ConstructionYear が合わない')

# 中央熱源（EHP・GHP 以外）の棟と、空調が MUL 以外の棟が一致するか（棟数だけ）
pc = {}
for y in YEARS:
    for mk, d in zip(['old', 'new'], D[y]):
        pc[f'{y}_{mk}'] = int(((d['PlantClass'] == 'CEN') != (d['HVACClass'] == 'CEN')).sum())

summary['check'] = {
    'central_plant_vs_central_hvac_mismatch': pc,
    'n': int(len(n22)),
    'tfa_total_m2': round(float(n22['TFA'].sum()), 1),
    'same_buildings_tfa_usage_cluster_yolo': True,
    'cy_same_across_years': True,
    'plantyolo_counts': {k: int(v) for k, v in n22['PlantYOLO'].fillna('なし').value_counts().items()},
}

# 2010以降の判定の元データの照合（件数だけ）
try:
    b = pd.read_csv(CY_BLD, low_memory=False)
    ob = pd.read_csv(CY_OBO, encoding='utf-8-sig', low_memory=False)
    bl = pd.read_csv(BLIST, low_memory=False)
    k = ['経度', '緯度']
    fb = b.set_index(k)['竣工年'].ge(2010)
    fo = ob.set_index(k)['竣工年'].ge(2010)
    common = fb.index.intersection(fo.index)
    chk = {
        'bld_rows': int(len(b)), 'bld_2010': int(fb.sum()),
        'obo_rows': int(len(ob)), 'obo_2010': int(fo.sum()),
        'keys_unique': bool(fb.index.is_unique and fo.index.is_unique),
        'common_keys': int(len(common)),
        'flag_agree': int((fb.loc[common] == fo.loc[common]).sum()),
        'obo_target_2010': int((ob['is_target'] & ob['竣工年'].ge(2010)).sum()),
        'blist_rows': int(len(bl)),
    }
    summary['check']['cy_source'] = chk
except Exception as e:                                 # 値は出さず、例外の型だけ残す
    summary['check']['cy_source'] = {'error': type(e).__name__}

# ================= 竣工年の割当 =================
# 2026-12-02 以降の出力は ConstructionYearMin（抽選の範囲の下限）で 2010 以降の判定を見分ける。それより前の出力は出所の表記で
if "ConstructionYearMin" in n22.columns:
    src = np.where(pd.to_numeric(n22["ConstructionYearMin"], errors="coerce").ge(2010), "flag2010", "stock")
else:
    src = np.where(n22["ConstructionYearSource"].str.startswith("2010"), "flag2010", "stock")
cy = {'source_counts': {k: int(v) for k, v in pd.Series(src).value_counts().items()}}
hist = pd.crosstab(n22['ConstructionYear'], src)
cy['hist'] = {'years': [int(v) for v in hist.index],
              'flag2010': [int(v) for v in hist.get('flag2010', pd.Series(0, index=hist.index))],
              'stock': [int(v) for v in hist.get('stock', pd.Series(0, index=hist.index))]}
by = []
for u, g in n22.groupby('Building'):
    row = {'usage': USAGE_JA.get(u, u), 'key': u, 'n': int(len(g)), 'tfa_share_of_all': None, 'periods': {}}
    if len(g) >= MIN_N:
        row['tfa_share_of_all'] = round(float(g['TFA'].sum() / n22['TFA'].sum() * 100), 2)
    for p in PERIODS:
        gp = g[g['ConstructionPeriod'] == p]
        cell = {'n': int(len(gp)), 'tfa_m2': None}
        if len(gp) >= MIN_N:
            cell['tfa_m2'] = round(float(gp['TFA'].sum()), 0)
        row['periods'][p] = cell
    by.append(row)
by.sort(key=lambda r: -r['n'])
cy['by_usage'] = by
tot = {}
for p in PERIODS:
    gp = n22[n22['ConstructionPeriod'] == p]
    tot[p] = {'n': int(len(gp)), 'tfa_m2': round(float(gp['TFA'].sum()), 0)}
cy['total'] = tot
# 2022年の改修実効年・熱源更新年の年代
for col, key in [('RefurbEffectiveYear', 'refurb_period'), ('HSRenewalYear', 'hs_period')]:
    pp = pd.Series(period_of(n22[col])).value_counts()
    cy[key] = {p: int(pp.get(p, 0)) for p in PERIODS}
cy['refurb_25y_done_2022'] = int((n22['RefurbEffectiveYear'] != n22['ConstructionYear']).sum())
summary['cy'] = cy

# ================= 竣工期別の比較 =================
for y in YEARS:
    o, n = D[y]
    groups = {
        'cp': n['ConstructionPeriod'].values,                     # 竣工期
        'ep': period_of(n['RefurbEffectiveYear']),                # 改修実効年の年代
    }
    summary['period'][y] = {}
    for scope, sm in [('all', np.ones(len(n), bool)), ('office', (n['Building'] == 'Office').values),
                      ('noyolo', n['PlantYOLO'].isna().values)]:
        summary['period'][y][scope] = {}
        for gk, gv in groups.items():
            res = {'n': [], 'items': {}}
            for p in PERIODS:
                res['n'].append(int(((gv == p) & sm).sum()))
            for ik, (lab, desc, f) in ITEMS.items():
                vals = {'old_cnt': [], 'old_tfa': [], 'new_cnt': [], 'new_tfa': []}
                for p in PERIODS:
                    m = (gv == p) & sm
                    oc, ot = share(f(o[m]).values, o['TFA'][m].values)
                    nc, nt = share(f(n[m]).values, n['TFA'][m].values)
                    vals['old_cnt'].append(oc); vals['old_tfa'].append(ot)
                    vals['new_cnt'].append(nc); vals['new_tfa'].append(nt)
                # 全期間
                m = sm
                oc, ot = share(f(o[m]).values, o['TFA'][m].values)
                nc, nt = share(f(n[m]).values, n['TFA'][m].values)
                vals['all'] = {'old_cnt': oc, 'old_tfa': ot, 'new_cnt': nc, 'new_tfa': nt}
                res['items'][ik] = vals
            summary['period'][y][scope][gk] = res
summary['items'] = {k: {'label': v[0], 'desc': v[1]} for k, v in ITEMS.items()}

# ================= 中央区全体の構成比（延床面積比・棟数比） =================
stock_ref = pd.read_csv(STOCK_CSV, encoding='utf-8-sig')
REF_ITEM = {'Insulation': 'Insulation', 'Lighting': 'Lighting', 'HSCOP': 'HSCOP', 'HEX': 'HEX'}
REF_LAB = {'Insulation': {'NoIns1': 1, 'Ins1': 2, 'Ins2': 3, 'InsL': 4}, 'Lighting': {'従来': 1, 'LED': 2},
           'HSCOP': {'L1': 1, 'L2': 2, 'L3': 3, 'L4': 4}, 'HEX': {'0': 0, '1': 1}}
max_dev = 0.0
for y in YEARS:
    o, n = D[y]
    summary['stock'][y] = {}
    for scope, sm in [('all', np.ones(len(n), bool)), ('office', (n['Building'] == 'Office').values)]:
        out = {}
        sc_ja = '全用途' if scope == 'all' else '事務所'
        for col, (lab, codes) in CATS.items():
            rows = []
            for code, cname in codes.items():
                r = {'code': str(code), 'label': cname}
                for mk, d in [('old', o[sm]), ('new', n[sm])]:
                    mm = (d[col] == code).values
                    r[mk + '_tfa'] = round(float(d['TFA'][mm].sum() / d['TFA'].sum() * 100), 2)
                    r[mk + '_cnt'] = round(float(mm.mean() * 100), 2)
                    r[mk + '_n'] = int(mm.sum())
                # 再抽選（延床面積比、2026-11-14 の集計表から）
                r['redraw_tfa'] = None
                if col in REF_ITEM:
                    inv = {v: k for k, v in REF_LAB[col].items()}
                    sel = stock_ref[(stock_ref['年'] == y) & (stock_ref['範囲'] == sc_ja) & (stock_ref['項目'] == col)
                                    & (stock_ref['値'].astype(str) == str(inv.get(code)))]
                    if len(sel) == 1:
                        r['redraw_tfa'] = float(sel['従来手法の再実行'].iloc[0])
                        max_dev = max(max_dev, abs(float(sel['以前(past_results)'].iloc[0]) - r['old_tfa']),
                                      abs(float(sel['竣工年あり(今回)'].iloc[0]) - r['new_tfa']))
                    elif len(sel) == 0:
                        r['redraw_tfa'] = 0.0 if (r['old_tfa'] == 0 and r['new_tfa'] == 0) else None
                elif col == 'PlantClass':
                    if code == 'CEN':
                        sel = stock_ref[(stock_ref['年'] == y) & (stock_ref['範囲'] == sc_ja) & (stock_ref['項目'] == 'central') & (stock_ref['値'] == '中央')]
                    else:
                        sel = stock_ref[(stock_ref['年'] == y) & (stock_ref['範囲'] == sc_ja) & (stock_ref['項目'] == 'Plant') & (stock_ref['値'] == code)]
                    if len(sel) == 1:
                        r['redraw_tfa'] = float(sel['従来手法の再実行'].iloc[0])
                        max_dev = max(max_dev, abs(float(sel['以前(past_results)'].iloc[0]) - r['old_tfa']),
                                      abs(float(sel['竣工年あり(今回)'].iloc[0]) - r['new_tfa']))
                elif col == 'HVACClass':
                    if code == 'MUL':
                        sel = stock_ref[(stock_ref['年'] == y) & (stock_ref['範囲'] == sc_ja) & (stock_ref['項目'] == 'HVAC') & (stock_ref['値'] == 'MUL')]
                        if len(sel) == 1:
                            r['redraw_tfa'] = float(sel['従来手法の再実行'].iloc[0])
                    else:
                        sel = stock_ref[(stock_ref['年'] == y) & (stock_ref['範囲'] == sc_ja) & (stock_ref['項目'] == 'HVAC') & (stock_ref['値'] != 'MUL')]
                        if len(sel) > 0:
                            r['redraw_tfa'] = round(float(sel['従来手法の再実行'].sum()), 2)
                rows.append(r)
            out[col] = {'label': lab, 'rows': rows}
        # 熱源コードの内訳（延床面積比）
        rows = []
        for code in sorted(set(o['Plant']) | set(n['Plant'])):
            r = {'code': code}
            for mk, d in [('old', o[sm]), ('new', n[sm])]:
                mm = (d['Plant'] == code).values
                r[mk + '_tfa'] = round(float(d['TFA'][mm].sum() / d['TFA'].sum() * 100), 2)
                r[mk + '_n'] = int(mm.sum())
            sel = stock_ref[(stock_ref['年'] == y) & (stock_ref['範囲'] == sc_ja) & (stock_ref['項目'] == 'Plant') & (stock_ref['値'] == code)]
            r['redraw_tfa'] = float(sel['従来手法の再実行'].iloc[0]) if len(sel) == 1 else None
            rows.append(r)
        out['PlantCode'] = {'label': '熱源コード', 'rows': rows}
        # 再抽選の表に行がない区分は、従来・竣工年ありとも0なら0とみなす
        for v in out.values():
            for r in v['rows']:
                if r['redraw_tfa'] is None and r['old_tfa'] == 0 and r['new_tfa'] == 0:
                    r['redraw_tfa'] = 0.0
        summary['stock'][y][scope] = out
if max_dev > 0.06:
    fail(f'ストック比較.csv と再集計の差が大きい（最大 {max_dev:.2f} pt）')
summary['check']['stock_csv_max_dev_pt'] = round(max_dev, 3)

# ================= 組み合わせ（2022・2030） =================
for y in [2022, 2030]:
    o, n = D[y]
    summary['combo'][y] = {}
    for scope, sm in [('all', np.ones(len(n), bool)), ('office', (n['Building'] == 'Office').values)]:
        res = {}
        for mk, d in [('old', o[sm]), ('new', n[sm])]:
            d = d.copy()
            d['cp'] = n['ConstructionPeriod'][sm].values
            r = {}
            noins = d['Insulation'] == 1
            r['led_given_noins1'] = r1(share((d['Lighting'] == 2)[noins].values, d['TFA'][noins].values)[0])
            r['led_given_ins'] = r1(share((d['Lighting'] == 2)[~noins].values, d['TFA'][~noins].values)[0])
            r['n_noins1'] = int(noins.sum()); r['n_ins'] = int((~noins).sum())
            # 竣工期別の「NoIns1 かつ LED」「断熱あり かつ 従来照明」などの割合（棟数比）
            per = {}
            for p in PERIODS:
                g = d[d['cp'] == p]
                if len(g) < MIN_N:
                    per[p] = None; continue
                per[p] = {
                    'n': int(len(g)),
                    'noins_led': round(float(((g['Insulation'] == 1) & (g['Lighting'] == 2)).mean() * 100), 1),
                    'noins_old': round(float(((g['Insulation'] == 1) & (g['Lighting'] == 1)).mean() * 100), 1),
                    'ins_led': round(float(((g['Insulation'] > 1) & (g['Lighting'] == 2)).mean() * 100), 1),
                    'ins_old': round(float(((g['Insulation'] > 1) & (g['Lighting'] == 1)).mean() * 100), 1),
                }
            r['by_period'] = per
            res[mk] = r
        summary['combo'][y][scope] = res

# ================= 建物ごとの一致（2022） =================
o, n = D[2022]
ag = {}
for col, lab in [('Lighting', '照明'), ('Insulation', '断熱区分'), ('HSCOP', '熱源効率'), ('Plant', '熱源コード'),
                 ('HVAC', '空調方式'), ('HEX', '全熱交換器')]:
    ch = (o[col].astype(str) != n[col].astype(str))
    kb = (n['大字名'] == '京橋') & (n['字丁目名'] == '２丁目')
    ag[col] = {'label': lab, 'changed_all': int(ch.sum()), 'changed_kyobashi': int(ch[kb].sum())}
summary['agree'] = ag

# ================= 京橋二丁目（2022・2030） =================
for y in [2022, 2030]:
    o, n = D[y]
    kb = ((n['大字名'] == '京橋') & (n['字丁目名'] == '２丁目')).values
    ko, kn = o[kb], n[kb]
    res = {'n': int(kb.sum()), 'tfa_m2': round(float(kn['TFA'].sum()), 1), 'items': {}, 'by_period': {}}
    for ik, (lab, desc, f) in ITEMS.items():
        res['items'][ik] = {'old': int(f(ko).sum()), 'new': int(f(kn).sum())}
    for p in PERIODS:
        m = (kn['ConstructionPeriod'] == p).values
        cell = {'n': int(m.sum())}
        for ik in ['led', 'noins1', 'cop3', 'central']:
            f = ITEMS[ik][2]
            cell[ik] = {'old': int(f(ko[m]).sum()), 'new': int(f(kn[m]).sum())}
        res['by_period'][p] = cell
    res['usage'] = {USAGE_JA.get(k, k): int(v) for k, v in kn['Building'].value_counts().items()}
    summary['kyobashi'][y] = res

# ================= 参考値（従来手法の再抽選。建物別の出力は残っていないので記録から引用） =================
summary['ref'] = {
    'redraw_changed': {   # 従来の過去出力と比べて割当が変わった棟数（中央区全体, 京橋二丁目）
        'source': '竣工年解析/竣工年ストックモデル統合/MD/2026-11-20_竣工年を考慮した設備割当の比較.md（地図の作成結果）',
        'Lighting': [4566, 63], 'Insulation': [4191, 52], 'HSCOP': [4726, 56], 'Plant': [2205, 37], 'HVAC': [542, 13], 'HEX': [2672, 42]},
    'kyobashi_redraw_2022': {   # 京橋二丁目 122棟の棟数
        'source': '竣工年解析/竣工年ストックモデル統合/GROWI_竣工年を考慮した設備割当の比較.md',
        'items': {'led': 75, 'noins1': 73, 'cop3': 63, 'central': 15, 'hex': 90},
        'by_period': {'~1989': {'led': 18, 'noins1': 22, 'cop3': 19}, '1990s': {'led': 18, 'noins1': 17, 'cop3': 14},
                      '2000s': {'led': 15, 'noins1': 17, 'cop3': 12}, '2010~': {'led': 24, 'noins1': 17, 'cop3': 18}}},
    'kyobashi_redraw_2030': {
        'source': '03_G_Regional_BuildingList/MD/2026-11-14_竣工年にもとづく設備サンプリング.md（京橋２丁目だけの比較）',
        'items': {'noins1': 50, 'led': 114}},
}

summary['meta'] = {
    'periods': PERIODS, 'period_ja': PERIOD_JA,
    'old_dir': str(OLD.relative_to(GYOMU)), 'new_dir': str(NEW.relative_to(GYOMU)),
    'stock_csv': str(STOCK_CSV.relative_to(GYOMU)), 'min_n': MIN_N,
}

OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')

# ---- 画面に出すのは照合結果と主要な集計値だけ ----
print('照合 OK:', summary['check'])
print('竣工年の出所:', cy['source_counts'], ' 竣工期:', {p: tot[p]['n'] for p in PERIODS})
print('2022年に大規模改修を経た棟:', cy['refurb_25y_done_2022'], ' 改修実効年の年代:', cy['refurb_period'])
for ik in ['led', 'noins1', 'cop3', 'central', 'ghp', 'hvac_c', 'hex']:
    v = summary['period'][2022]['all']['cp']['items'][ik]
    print(f"2022 全用途 {ITEMS[ik][0]:<14} 棟数比 従来 {v['old_cnt']}  竣工年あり {v['new_cnt']}  全体 {v['all']['old_cnt']}→{v['all']['new_cnt']}")
print('変わった棟数:', {k: (v['changed_all'], v['changed_kyobashi']) for k, v in ag.items()})
print('京橋二丁目 2022:', summary['kyobashi'][2022]['n'], {k: v for k, v in summary['kyobashi'][2022]['items'].items()})
print('書き出し:', OUT)
