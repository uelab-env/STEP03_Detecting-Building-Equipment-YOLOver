#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
竣工年にもとづく設備サンプリング用の設定表を作る（03_SelectBuildingModels.R の前に1回だけ実行）

出力先: 10_Setting/ConstructionYear/
  fit_Insulation.csv  … 断熱レベルの選択確率（用途×Segment×実効年）。実効年＝竣工年、竣工25年後に大規模改修1回
  fit_HSCOP.csv       … 熱源COPレベルの選択確率（用途×設置年）。熱源は15年ごとに更新
  fit_LED.csv         … 照明の選択確率（用途×設置年）。照明は usage_map.csv の周期で更新
  fit_check.csv       … 全国ストック表と、逆算した確率から再現したストック割合の比較
  coef/*.csv          … ロジスティック回帰の係数（竣工年ストックモデル統合からコピー）
  prefecture_data.csv … 都道府県の暖房度日（同上からコピー、UTF-8 に変換）

考え方:
  年 t のストックに占めるレベル ℓ の割合 S_ℓ(t) は、竣工年 cy の残存床面積 N(cy,t) と、
  最後に設置・更新した年 e(cy,t) での選択確率 P_ℓ(e) で
      S_ℓ(t) = Σ_cy N(cy,t) P_ℓ(e(cy,t)) / Σ_cy N(cy,t)
  と書ける（Yamaguchi et al., EAB 2024 の式(1)(2)と同じ形）。
  01_TFA_Proportion の全国ストック表（S_ℓ(t)）と 竣工年別ストック（N(cy,t)）から、P_ℓ(e) を最小二乗で逆算する。
  P_ℓ(e) は softmax で 0〜1・合計1を保ち、隣の年どうしの差に罰則をつけて滑らかにする。
"""
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent
TFA_DIR = ROOT / "01_TFA_Proportion"
OUT_DIR = ROOT / "10_Setting" / "ConstructionYear"
INTEG_DIR = Path("/home/un_ishimura/03_SIP_gyomu/竣工年解析/竣工年ストックモデル統合")
STOCK_DIR = INTEG_DIR / "竣工年別ストック"
COEF_DIR = INTEG_DIR / "03_LogisticRegression" / "output"

OUT_DIR.mkdir(parents=True, exist_ok=True)
usage_map = pd.read_csv(OUT_DIR / "usage_map.csv")
TABLE_BUILDINGS = ["Office", "Hotel", "Hospital", "Retail", "School"]  # 全国ストック表がある用途

YEARS_OBS = [1980, 1990, 2000, 2005] + list(range(2010, 2026)) + [2030]
CY_MIN, CY_MAX = 1951, 2030
E_YEARS = np.arange(CY_MIN, CY_MAX + 1)
REFURB_AGE = 25   # 大規模改修（断熱・熱源方式・空調・省エネ手法）：竣工25年後に1回
HS_CYCLE = 15     # 熱源機器の更新周期（COP）
PERIOD_BREAKS = [1990, 2000, 2010]  # 〜1989 / 1990年代 / 2000年代 / 2010〜
LAM_YEARLY = 0.005  # HSCOP・LED の年ごとの確率の滑らかさ（小さいほど全国ストック表に合わせる）


def period_of(y):
    return int(np.searchsorted(PERIOD_BREAKS, y, side="right"))


def eff_refurb(cy, t):
    return cy + REFURB_AGE if t - cy >= REFURB_AGE else cy


def eff_cycle(cy, t, cycle):
    return cy + cycle * ((t - cy) // cycle)


# ---------- 竣工年別ストック（全国合計） N(cy, t) ----------
def national_cohort(stock_usage):
    d = pd.read_csv(STOCK_DIR / f"stock_by_pref_construction_{stock_usage}.csv")
    d = d[(d.ConstructionYear <= d.EstimationYear) & d.EstimationYear.isin(YEARS_OBS)]
    return d.groupby(["EstimationYear", "ConstructionYear"]).TotalStock.sum()


def mass_matrix(cohort, eff_fn, n_cols, col_of):
    """M[t, j]: 年 t のストックのうち、実効年が列 j に入る床面積の割合"""
    M = np.zeros((len(YEARS_OBS), n_cols))
    for i, t in enumerate(YEARS_OBS):
        c = cohort.loc[t]
        for cy, v in c.items():
            M[i, col_of(eff_fn(cy, t))] += v
        M[i] /= M[i].sum()
    return M


def fit_softmax(M, S, lam):
    """min Σ_t ||M_t P - S_t||² + lam Σ_j ||θ_{j+1} - θ_j||²,  P_j = softmax(θ_j)"""
    J, L = M.shape[1], S.shape[1]

    def unpack(x):
        th = x.reshape(J, L)
        th = th - th.max(1, keepdims=True)
        P = np.exp(th)
        return P / P.sum(1, keepdims=True), x.reshape(J, L)

    def f(x):
        P, th = unpack(x)
        R = M @ P - S
        dth = np.diff(th, axis=0)
        loss = (R ** 2).sum() + lam * (dth ** 2).sum()
        gP = 2 * M.T @ R
        gth = P * (gP - (gP * P).sum(1, keepdims=True))
        gs = np.zeros_like(th)
        gs[:-1] -= 2 * lam * dth
        gs[1:] += 2 * lam * dth
        return loss, (gth + gs).ravel()

    x0 = np.log(np.clip(np.tile(S.mean(0), (J, 1)), 1e-6, None)).ravel()
    res = minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 5000})
    P, _ = unpack(res.x)
    return P, res


def stock_shares(fname, building, levels):
    s = pd.read_csv(TFA_DIR / fname)
    s = s[s.Var2 == building].set_index("Var1").loc[levels, [f"Year{t}" for t in YEARS_OBS]].T.values
    return s / s.sum(1, keepdims=True)


checks = []

# ---------- HSCOP（熱源の設置年ごと、15年更新） ----------
rows = []
levels = ["Level1", "Level2", "Level3", "Level4"]
for b in TABLE_BUILDINGS:
    su = usage_map.set_index("Building").loc[b, "stock_usage"]
    M = mass_matrix(national_cohort(su), lambda cy, t: eff_cycle(cy, t, HS_CYCLE), len(E_YEARS), lambda y: y - CY_MIN)
    S = stock_shares("Stock_Proportion_HSCOP.csv", b, levels)
    P, res = fit_softmax(M, S, lam=LAM_YEARLY)
    for j, y in enumerate(E_YEARS):
        rows.append([b, y] + list(P[j]))
    checks.append(pd.DataFrame({"Item": "HSCOP", "Building": b, "Segment": "", "Year": YEARS_OBS,
                                **{f"obs_{l}": S[:, k] for k, l in enumerate(levels)},
                                **{f"fit_{l}": (M @ P)[:, k] for k, l in enumerate(levels)}}))
pd.DataFrame(rows, columns=["Building", "Year"] + levels).round(5).to_csv(OUT_DIR / "fit_HSCOP.csv", index=False)

# ---------- LED（照明の更新年ごと、用途ごとの周期） ----------
rows = []
levels = ["Conventional", "LED"]
for b in TABLE_BUILDINGS:
    um = usage_map.set_index("Building").loc[b]
    cyc = int(um.led_cycle)
    M = mass_matrix(national_cohort(um.stock_usage), lambda cy, t: eff_cycle(cy, t, cyc), len(E_YEARS), lambda y: y - CY_MIN)
    S = stock_shares("Stock_Proportion_LED.csv", b, levels)
    P, res = fit_softmax(M, S, lam=LAM_YEARLY)
    for j, y in enumerate(E_YEARS):
        rows.append([b, y] + list(P[j]))
    checks.append(pd.DataFrame({"Item": "LED", "Building": b, "Segment": "", "Year": YEARS_OBS,
                                **{f"obs_{l}": S[:, k] for k, l in enumerate(levels)},
                                **{f"fit_{l}": (M @ P)[:, k] for k, l in enumerate(levels)}}))
pd.DataFrame(rows, columns=["Building", "Year"] + levels).round(5).to_csv(OUT_DIR / "fit_LED.csv", index=False)

# ---------- Insulation（実効年ごと：竣工年、竣工25年後に大規模改修1回。用途×Segment） ----------
# 4つの竣工期で一定とするより、年ごとに滑らかに変わるとした方が全国ストック表をよく再現した（事務所CL2で RMSE 0.015→0.002）
rows = []
levels = ["NoIns1", "Ins1", "Ins2", "InsL"]
ins = {t: pd.read_csv(TFA_DIR / f"04_HVAC_Insulation_Year{t}.csv") for t in YEARS_OBS}
for b in TABLE_BUILDINGS:
    su = usage_map.set_index("Building").loc[b, "stock_usage"]
    M = mass_matrix(national_cohort(su), eff_refurb, len(E_YEARS), lambda y: y - CY_MIN)
    segs = ins[2022].loc[ins[2022].Building == b, "Segment"].tolist()
    for seg in segs:
        S = np.array([ins[t].loc[(ins[t].Building == b) & (ins[t].Segment == seg), levels].values[0] for t in YEARS_OBS], float)
        tot = S.sum(1, keepdims=True)
        ok = tot[:, 0] > 0
        if ok.sum() < 3:
            continue
        S = S[ok] / tot[ok]
        P, res = fit_softmax(M[ok], S, lam=LAM_YEARLY)
        for j, y in enumerate(E_YEARS):
            rows.append([b, seg, y] + list(P[j]))
        checks.append(pd.DataFrame({"Item": "Insulation", "Building": b, "Segment": seg,
                                    "Year": np.array(YEARS_OBS)[ok],
                                    **{f"obs_{l}": S[:, k] for k, l in enumerate(levels)},
                                    **{f"fit_{l}": (M[ok] @ P)[:, k] for k, l in enumerate(levels)}}))
pd.DataFrame(rows, columns=["Building", "Segment", "Year"] + levels).round(5).to_csv(OUT_DIR / "fit_Insulation.csv", index=False)

chk = pd.concat(checks, ignore_index=True)
chk.round(4).to_csv(OUT_DIR / "fit_check.csv", index=False)

# ---------- 回帰係数と都道府県データのコピー ----------
(OUT_DIR / "coef").mkdir(exist_ok=True)
for sub in ["Coef_HS", "Coef_AC", "Coef_ECMAC", "Coef_ECMVWV"]:
    for f in (COEF_DIR / sub).glob("01_RegressionCoef_*.csv"):
        if "Detailed" in f.name:
            continue
        txt = f.read_bytes()
        try:
            txt = txt.decode("utf-8")
        except UnicodeDecodeError:
            txt = txt.decode("cp932")
        (OUT_DIR / "coef" / f"{sub}_{f.name}").write_text(txt, encoding="utf-8")
pref = pd.read_csv(INTEG_DIR / "prefecture_data.csv", encoding="cp932")
pref.loc[pref.Prefecture == "北海", "Prefecture"] = "北海道"
pref.to_csv(OUT_DIR / "prefecture_data.csv", index=False, encoding="utf-8")

# ---------- 当てはまりの要約 ----------
for item, g in chk.groupby("Item"):
    obs = g.filter(like="obs_").values
    fit = g.filter(like="fit_").values
    print(f"{item}: 年×区分 {obs.size} 点, RMSE {np.sqrt(np.nanmean((obs - fit) ** 2)):.4f}, 最大誤差 {np.nanmax(np.abs(obs - fit)):.4f}")
print("出力:", OUT_DIR)
