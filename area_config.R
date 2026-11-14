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
building_list_file <- "00_BuildingList/261010_中央区_yolo/TokyoChuo.csv"

# 出力先フォルダ。NULL なら 02_SelectedBuildingModels。
output_dir <- "02_SelectedBuildingModels/261010_中央区_yolo_竣工年"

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

# 2010年以降の竣工を区別するCSV（竣工年解析の結果）。construction_year_col が 2010 以上の建物を2010年以降とする。
# 建物リスト自体に construction_year_col の列があれば、そちらを使う（このファイルは読まない）。
construction_year_file <- "/home/un_ishimura/03_SIP_gyomu/竣工年解析/建物外周線データによる竣工年解析/東京都中央区/output/TokyoChuo_Bld.csv"
construction_year_col  <- "竣工年"
construction_year_keys <- c("経度", "緯度")   # 建物リストと結合する列

# 2010年より前の竣工年を抽出する元（竣工年別ストック）と都道府県（Prefecture 列の表記）
stock_construction_dir <- "/home/un_ishimura/03_SIP_gyomu/竣工年解析/竣工年ストックモデル統合/竣工年別ストック"
stock_prefecture <- "東京"

# 回帰の説明変数に使う市区町村の人口密度（人/km²）。
# 中央区：令和2年国勢調査 人口169,179人 ÷ 面積10.21km² ≒ 16,570（要確認）
population_density <- 16570

# 乱数の種（同じ値なら同じ結果になる）。NULL にすると毎回変わる。
random_seed <- 20261114
