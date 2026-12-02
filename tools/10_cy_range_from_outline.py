#!/usr/bin/env python3
"""竣工年解析（建物外周線）の結果から、建物リストに 竣工年_下限・竣工年_上限 の 2 列を足す。

03_SelectBuildingModels.R（05_ConstructionYear.R）は、建物リストの 2 列だけを竣工年の情報として読む。
竣工年解析（03_SIP_gyomu/竣工年解析/建物外周線データによる竣工年解析/<地域>/）の結果は形式が違うので、
このスクリプトで 2 列に直す。

竣工年解析の結果（<地域>/output/<名前>_Bld.csv）の 竣工年 列は、建て替え候補（r:true）の外周線に入る建物だけが
TARGET_YEAR（中央区は 2010）で、ほかは空欄。空欄には「外周線と照合でき、建て替えなし」と
「どの年の外周線にも入らない（判定できなかった）」が混ざるので、外周線（<地域>/..._redevelopment.js）と照合し直して分ける。

| 竣工年解析の結果                               | 竣工年_下限 | 竣工年_上限 |
|------------------------------------------------|-------------|-------------|
| 竣工年 = TARGET_YEAR（建て替え候補）            | TARGET_YEAR | 空欄        |
| 竣工年がほかの数値（手入力の竣工年など）         | その年      | その年      |
| 空欄・どれかの年の外周線に入る（建て替えなし）   | 空欄        | TARGET_YEAR-1 |
| 空欄・どの年の外周線にも入らない、緯度経度なし   | 空欄        | 空欄（情報なし） |
| 建物リストの建物が竣工年解析の結果にない         | 空欄        | 空欄（情報なし） |

判定できなかった建物を情報なしにするのは利用者の指示（2026-12-02）。外周線に「入る」は、竣工年解析の
gis_common.match_polygon と同じく、含む・境界に接する（intersects）とする。

建物リストの列と値は文字列のまま書き写し、2 列を末尾に足す（既にあれば置き換える）。
建物リストと結果は 経度・緯度 の数値の一致で結合する（2026-11-14 版の 05_ConstructionYear.R と同じキー）。
出力は建物単位なので BPO で始まり .csv で終わる名前にする（利用者の決まり）。集計値だけを表示する。

使い方（03_G_Regional_BuildingList で実行）:
  python3 tools/10_cy_range_from_outline.py \\
    --building-list 00_BuildingList/261010_中央区_yolo/TokyoChuo.csv \\
    --result <竣工年解析>/東京都中央区/output/TokyoChuo_Bld.csv \\
    --outline-js <竣工年解析>/東京都中央区/tokyo_chuo_building_outlines_redevelopment.js \\
    --out 00_BuildingList/261010_中央区_yolo/BPO13102_TokyoChuo_竣工年範囲.csv

記録: MD/2026-12-02_竣工年の範囲入力_jnishimura-uelab.md
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import Polygon
from shapely.strtree import STRtree

KEYS = ("経度", "緯度")
CAT_NEW = "建て替え候補（下限=TARGET_YEAR）"
CAT_EXACT = "竣工年の値あり（確定）"
CAT_OLD = "外周線と照合・建て替えなし（上限=TARGET_YEAR-1）"
CAT_UNMATCHED = "判定できない（外周線なし・緯度経度なし）→ 情報なし"
CAT_NOT_IN_RESULT = "竣工年解析の結果にない → 情報なし"
CATS = [CAT_NEW, CAT_EXACT, CAT_OLD, CAT_UNMATCHED, CAT_NOT_IN_RESULT]


def read_text_csv(path):
    """列も値も文字列のまま読む（空欄は ""）。書き戻したときに元の書き方を変えないため。"""
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8-sig")


def load_outline_polygons(js_path):
    """竣工年解析の外周線 JS（const BUILDING_OUTLINES = {年: {町丁目: [{'p': [[lat, lon], ...], 'r': bool}]}}）から、
    全年・r の真偽によらず、すべての外周線を shapely の Polygon にして返す。"""
    s = Path(js_path).read_text(encoding="utf-8")
    prefix = "const BUILDING_OUTLINES = "
    data = json.loads(s[s.index(prefix) + len(prefix):].strip().rstrip(";"))
    polys = []
    for towns in data.values():
        for buildings in towns.values():
            for b in buildings:
                ring = [(lon, lat) for lat, lon in b["p"]]
                if len(ring) < 3:
                    continue
                p = Polygon(ring)
                if not p.is_valid:
                    p = p.buffer(0)
                if not p.is_empty:
                    polys.append(p)
    return polys


def coords(df):
    lon = pd.to_numeric(df[KEYS[0]], errors="coerce")
    lat = pd.to_numeric(df[KEYS[1]], errors="coerce")
    return lon, lat


def in_any_polygon(lon, lat, polygons):
    """点がどれかの外周線に入る（含む・境界に接する）か。緯度経度がない点は False。"""
    ok = (lon.notna() & lat.notna()).to_numpy()
    hit = np.zeros(len(lon), dtype=bool)
    if ok.any() and polygons:
        pts = shapely.points(lon.to_numpy()[ok], lat.to_numpy()[ok])
        idx_pt, _ = STRtree(polygons).query(pts, predicate="intersects")
        sub = np.zeros(ok.sum(), dtype=bool)
        sub[np.unique(idx_pt)] = True
        hit[ok] = sub
    return pd.Series(hit, index=lon.index)


def add_range_columns(blist, result, polygons, target_year, min_col, max_col):
    """建物リスト blist（文字列）に min_col・max_col を足した表と、建物ごとの分類（CATS のどれか）を返す。"""
    r_lon, r_lat = coords(result)
    r_ok = r_lon.notna() & r_lat.notna()
    key_r = pd.MultiIndex.from_arrays([r_lon[r_ok], r_lat[r_ok]])
    if key_r.duplicated().any():
        sys.exit(f"エラー: 竣工年解析の結果に、経度・緯度が同じ行が {int(key_r.duplicated().sum())} 件あります（結合できません）")
    cy = pd.to_numeric(result["竣工年"], errors="coerce")
    hit = in_any_polygon(r_lon, r_lat, polygons)

    cat_r = pd.Series(CAT_UNMATCHED, index=result.index)
    cat_r[cy.isna() & hit] = CAT_OLD
    cat_r[cy.notna()] = CAT_EXACT
    cat_r[cy == target_year] = CAT_NEW

    b_lon, b_lat = coords(blist)
    b_ok = b_lon.notna() & b_lat.notna()
    pos = pd.Series(-1, index=blist.index)
    pos[b_ok] = key_r.get_indexer(pd.MultiIndex.from_arrays([b_lon[b_ok], b_lat[b_ok]]))
    found = pos >= 0
    rows = result.index[r_ok][pos[found].to_numpy()]

    cat = pd.Series(CAT_NOT_IN_RESULT, index=blist.index)
    cat[~b_ok] = CAT_UNMATCHED
    cat[found] = cat_r.loc[rows].to_numpy()
    cyv = pd.Series(np.nan, index=blist.index)
    cyv[found] = cy.loc[rows].to_numpy()

    fmt = lambda v: "" if pd.isna(v) else str(int(v))
    lo = pd.Series("", index=blist.index)
    hi = pd.Series("", index=blist.index)
    lo[cat == CAT_NEW] = str(target_year)
    hi[cat == CAT_OLD] = str(target_year - 1)
    lo[cat == CAT_EXACT] = cyv[cat == CAT_EXACT].map(fmt)
    hi[cat == CAT_EXACT] = cyv[cat == CAT_EXACT].map(fmt)

    out = blist.drop(columns=[c for c in (min_col, max_col) if c in blist.columns])
    out[min_col] = lo
    out[max_col] = hi
    return out, cat


def summary(cat, floor_area, target):
    """分類ごとの棟数と延床面積の割合（集計値だけ）。3 棟未満のグループは棟数だけ（BPO の決まり）。"""
    fa = pd.to_numeric(floor_area, errors="coerce").fillna(0)
    lines = []
    for name, mask in (("全建物", pd.Series(True, index=cat.index)), ("対象建物", target)):
        tot = fa[mask].sum()
        lines.append(f"--- {name}（{int(mask.sum())} 棟）")
        for c in CATS:
            m = mask & (cat == c)
            n = int(m.sum())
            if n == 0:
                continue
            share = "" if n < 3 or tot <= 0 else f"、延床面積 {100 * fa[m].sum() / tot:.1f}%"
            lines.append(f"  {c}: {n} 棟{share}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--building-list", required=True, help="03_SelectBuildingModels.R に渡す建物リスト")
    ap.add_argument("--result", required=True, help="竣工年解析の結果 CSV（竣工年・経度・緯度の列）")
    ap.add_argument("--outline-js", required=True, help="竣工年解析の外周線 JS（..._redevelopment.js）")
    ap.add_argument("--out", required=True, help="出力（BPO で始まり .csv で終わる名前）")
    ap.add_argument("--target-year", type=int, default=2010, help="竣工年解析の TARGET_YEAR（既定 2010）")
    ap.add_argument("--min-col", default="竣工年_下限")
    ap.add_argument("--max-col", default="竣工年_上限")
    ap.add_argument("--floor-area-col", default="floor_area", help="集計に使う延床面積の列")
    ap.add_argument("--target-col", default="is_target", help="集計に使う対象建物フラグの列")
    ap.add_argument("--no-schema", action="store_true", help="出力後に bpo_schema.py で要約を作らない")
    a = ap.parse_args(argv)

    out = Path(a.out)
    if not re.match(r"^BPO.*\.csv$", out.name):
        sys.exit(f"エラー: 出力は建物単位なので BPO で始まり .csv で終わる名前にしてください（{out.name}）")

    blist = read_text_csv(a.building_list)
    result = read_text_csv(a.result)
    for k in KEYS:
        for name, df in (("建物リスト", blist), ("竣工年解析の結果", result)):
            if k not in df.columns:
                sys.exit(f"エラー: {name} に {k} の列がありません")
    if "竣工年" not in result.columns:
        sys.exit("エラー: 竣工年解析の結果に 竣工年 の列がありません")
    for c in (a.min_col, a.max_col):
        if c in blist.columns:
            print(f"注意: 建物リストに {c} の列が既にあるため、置き換えます")

    polys = load_outline_polygons(a.outline_js)
    print(f"外周線 {len(polys)} 個、竣工年解析の結果 {len(result)} 行、建物リスト {len(blist)} 行")
    new, cat = add_range_columns(blist, result, polys, a.target_year, a.min_col, a.max_col)

    fa = blist[a.floor_area_col] if a.floor_area_col in blist.columns else pd.Series("", index=blist.index)
    tgt = (blist[a.target_col].str.upper() == "TRUE") if a.target_col in blist.columns else pd.Series(True, index=blist.index)
    print(summary(cat.rename(None), fa, tgt).replace("TARGET_YEAR-1", str(a.target_year - 1)).replace("TARGET_YEAR", str(a.target_year)))

    out.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"書き出し: {out}（{len(new)} 行、{new.shape[1]} 列）")

    if not a.no_schema:
        schema = next((p for p in (Path.home() / ".claude/skills/bpo/scripts/bpo_schema.py",
                                   Path.home() / ".agents/skills/bpo/scripts/bpo_schema.py") if p.exists()), None)
        if schema:
            subprocess.run([sys.executable, str(schema), str(out)], check=True)
        else:
            print("注意: bpo_schema.py が見つからないため、構造の要約は作っていません")
    return 0


if __name__ == "__main__":
    sys.exit(main())
