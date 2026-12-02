# ============================================================
# area_config.R
# 対象エリアの設定ファイル
#
# 03_SelectBuildingModels.R の実行前に、下記の値を対象エリアに
# 合わせて書き換えてください。03_SelectBuildingModels.R は本ファイルを
# source() して設定を読み込みます。
# ============================================================

# 対象地域名
# 00_BuildingList/ に配置した建物リストCSVファイル名（拡張子を除く）と
# 一致させてください。
# 例）00_BuildingList/TokyoChuo.csv を使う場合は "TokyoChuo"
area <- "TokyoChuo"

# 建物リストCSVのパス。NULL なら 00_BuildingList/<area>.csv を使う。
# 中央区：竣工年解析の結果から 竣工年_下限・竣工年_上限 を足したもの（tools/10_cy_range_from_outline.py、2026-12-02）
building_list_file <- "00_BuildingList/261010_中央区_yolo/BPO13102_TokyoChuo_竣工年範囲.csv"

# 出力先フォルダ。NULL なら 02_SelectedBuildingModels。
# （2026-11-14 の結果 261010_中央区_yolo_竣工年 を上書きしないよう、竣工年の範囲入力にした版は別のフォルダに出す）
output_dir <- "02_SelectedBuildingModels/261010_中央区_yolo_竣工年範囲"

# 地方名
# 01_TFA_Proportion/ 内の延床面積データベースの Area 列の値と一致させてください。
region <- "Tokyo"

# 基準年（この年を起点に 2030, 2050 のシナリオが自動生成されます）
year <- 2022

# 建物リストCSVファイルの文字コード
fileEncoding <- "UTF-8"
# fileEncoding <- "shift-jis"

# 建物リストCSVファイルのカラム名設定
# 対象エリアのCSVファイルでカラム名が異なる場合はここを変更してください。
colname_TFA <- "floor_area"                                   # 延床面積
colname_building_segment <- "building_usage"                  # 建物用途
colname_building_subsegment <- "building_usage_detailed_sim"  # 詳細用途分類
colname_is_target <- "is_target"                              # 対象建物フラグ（TRUE/FALSE）

# ------------------------------------------------------------
# 竣工年にもとづく設備サンプリング（05_ConstructionYear.R）
# ------------------------------------------------------------
# TRUE にすると、建物ごとに竣工年を決め、熱源・空調・省エネ手法・Insulation・Lighting・HSCOP を
# 竣工年（と更新年）に応じた確率で選ぶ。FALSE で従来どおり（年のストック割合だけで選ぶ）。
# 事前に python3 04_MakeConstructionYearTables.py で 10_Setting/ConstructionYear/ を作っておくこと。
use_construction_year <- TRUE

# 竣工年の範囲を表す建物リストの列（整数の年。空欄は「制限なし」。基準年 = year）
#   下限・上限あり → 下限〜上限（同じ値なら竣工年が確定）、下限だけ → 下限〜基準年、
#   上限だけ → 1951〜上限、両方空欄・列なし → 情報なし（竣工年別ストック全体から抽選）
# 竣工年解析（建物外周線）の結果からこの 2 列を作るには tools/10_cy_range_from_outline.py を使う。
construction_year_min_col <- "竣工年_下限"
construction_year_max_col <- "竣工年_上限"

# 竣工年を抽選する元（竣工年別ストック）と都道府県（Prefecture 列の表記）
stock_construction_dir <- "/home/un_ishimura/03_SIP_gyomu/竣工年解析/竣工年ストックモデル統合/竣工年別ストック"
stock_prefecture <- "東京"

# 回帰の説明変数に使う市区町村の人口密度（人/km²）。
# 中央区：令和2年国勢調査 人口169,179人 ÷ 面積10.21km² ≒ 16,570（要確認）
population_density <- 16570

# 乱数の種（同じ値なら同じ結果になる）。NULL にすると毎回変わる。
random_seed <- 20261114
