"""tools/10_cy_range_from_outline.py のテスト（架空の外周線と建物リストで確かめる）。

実行（リポジトリの一番上のフォルダで）: python3 -m pytest tests/test_10_cy_range_from_outline.py -q
記録: MD/2026-12-02_竣工年の範囲入力_jnishimura-uelab.md
"""
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cyr", ROOT / "tools" / "10_cy_range_from_outline.py")
cyr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cyr)


def square(lon, lat, d=0.0005):
    """[lat, lon] の順の外周線（竣工年解析の JS と同じ並び）"""
    return [[lat - d, lon - d], [lat - d, lon + d], [lat + d, lon + d], [lat + d, lon - d], [lat - d, lon - d]]


@pytest.fixture
def files(tmp_path):
    # 外周線：A は 2016 年に建て替え候補（r:true）、B は変化なし（r:false）。C の位置には外周線がない
    js = {"2012": {"町1": [{"p": square(139.70, 35.60), "r": False}, {"p": square(139.71, 35.60), "r": False}]},
          "2016": {"町1": [{"p": square(139.70, 35.60), "r": True}, {"p": square(139.71, 35.60), "r": False}]}}
    js_path = tmp_path / "outlines.js"
    js_path.write_text("const BUILDING_OUTLINES = " + json.dumps(js) + ";\n", encoding="utf-8")
    # 竣工年解析の結果：A=2010、B=空欄、C=空欄（外周線なし）、D=1985（手入力の竣工年）、E=緯度経度なし
    res = pd.DataFrame({"経度": ["139.70", "139.71", "139.72", "139.70", ""],
                        "緯度": ["35.60", "35.60", "35.60", "35.6001", ""],
                        "竣工年": ["2010", "", "", "1985", ""]})
    res_path = tmp_path / "result.csv"
    res.to_csv(res_path, index=False, encoding="utf-8-sig")
    # 建物リスト：結果と同じ 5 棟（座標の書き方が違うものを含む）＋ 結果にない 1 棟。列の書き方はそのまま残ること
    bl = pd.DataFrame({"ID": ["1", "2", "3", "4", "5", "6"],
                       "経度": ["139.700", "139.71", "139.72", "139.70", "", "139.73"],
                       "緯度": ["35.6", "35.60", "35.60", "35.6001", "", "35.60"],
                       "is_target": ["TRUE", "TRUE", "FALSE", "TRUE", "TRUE", "TRUE"],
                       "ABCH_units": ["", "1", "", "", "", ""],
                       "floor_area": ["1000", "2000", "300", "400", "500", "600"]})
    bl_path = tmp_path / "list.csv"
    bl.to_csv(bl_path, index=False, encoding="utf-8-sig")
    return js_path, res_path, bl_path, tmp_path


def run(files, out_name="BPO_out.csv", extra=()):
    js_path, res_path, bl_path, tmp = files
    out = tmp / out_name
    rc = cyr.main(["--building-list", str(bl_path), "--result", str(res_path), "--outline-js", str(js_path),
                   "--out", str(out), "--no-schema", *extra])
    return rc, out


def test_範囲の割り当て(files):
    rc, out = run(files)
    assert rc == 0
    d = pd.read_csv(out, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    assert d["竣工年_下限"].tolist() == ["2010", "", "", "1985", "", ""]
    assert d["竣工年_上限"].tolist() == ["", "2009", "", "1985", "", ""]


def test_元の列はそのまま(files):
    _, out = run(files)
    d = pd.read_csv(out, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    bl = pd.read_csv(files[2], dtype=str, keep_default_na=False, encoding="utf-8-sig")
    assert list(d.columns) == list(bl.columns) + ["竣工年_下限", "竣工年_上限"]
    pd.testing.assert_frame_equal(d[bl.columns], bl)


def test_分類の集計(files):
    js_path, res_path, bl_path, _ = files
    bl = cyr.read_text_csv(bl_path)
    res = cyr.read_text_csv(res_path)
    polys = cyr.load_outline_polygons(js_path)
    _, cat = cyr.add_range_columns(bl, res, polys, 2010, "竣工年_下限", "竣工年_上限")
    assert cat.tolist() == [cyr.CAT_NEW, cyr.CAT_OLD, cyr.CAT_UNMATCHED, cyr.CAT_EXACT, cyr.CAT_UNMATCHED, cyr.CAT_NOT_IN_RESULT]


def test_外周線は全年の_rtrue_rfalse_を読む(files):
    polys = cyr.load_outline_polygons(files[0])
    assert len(polys) == 4


def test_出力名はBPOで始める(files):
    with pytest.raises(SystemExit):
        run(files, out_name="list_out.csv")


def test_結果側の座標の重複は止める(files):
    js_path, res_path, bl_path, tmp = files
    res = pd.read_csv(res_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    pd.concat([res, res.iloc[[1]]]).to_csv(res_path, index=False, encoding="utf-8-sig")
    with pytest.raises(SystemExit):
        run(files)
