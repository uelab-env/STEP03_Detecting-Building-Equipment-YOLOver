# ============================================================
# 06_ExtractSubArea.R
# 03_SelectBuildingModels.R で全建物について作った出力から、町丁目（大字名＋字丁目名）の建物だけを取り出す
#
# 使い方:
#   Rscript 06_ExtractSubArea.R <入力フォルダ> <出力フォルダ> <大字名> <字丁目名> [area名=TokyoChuo]
#   例) Rscript 06_ExtractSubArea.R 02_SelectedBuildingModels/261010_中央区_yolo_竣工年 \
#         02_SelectedBuildingModels/261010_京橋二丁目_yolo_竣工年 京橋 ２丁目
#
# - 対象の建物は _withAddress.csv の 大字名・字丁目名 で決め、RegionBuilding で3種類のファイルを絞る
# - 建物ファイルの行番号は 1..n に振り直す。DHW ファイルの行番号は建物ファイルの行番号を指しているので、
#   同じ建物（RegionBuilding）の新しい行番号に付け替える（03 を京橋二丁目だけで実行したときと同じ形）
# ============================================================
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 4) stop("引数: <入力フォルダ> <出力フォルダ> <大字名> <字丁目名> [area名]")
in_dir <- args[1]; out_dir <- args[2]; oaza <- args[3]; chome <- args[4]
area <- if (length(args) >= 5) args[5] else "TokyoChuo"
if (!dir.exists(out_dir)) dir.create(out_dir, recursive = TRUE)

rd <- function(f) read.csv(f, row.names = 1, check.names = FALSE, stringsAsFactors = FALSE, fileEncoding = "UTF-8")

files_wa <- list.files(in_dir, pattern = sprintf("^00_%s_Buildings_Year[0-9]+_withAddress\\.csv$", area))
if (length(files_wa) == 0) stop("withAddress のファイルがありません: ", in_dir)

for (fw in files_wa) {
  tar_year <- sub(".*_(Year[0-9]+)_withAddress\\.csv$", "\\1", fw)
  wa <- rd(file.path(in_dir, fw))
  keep <- wa$大字名 %in% oaza & wa$字丁目名 %in% chome
  rb <- wa$RegionBuilding[keep]

  wa2 <- wa[keep, ]; rownames(wa2) <- seq_len(nrow(wa2))
  write.csv(wa2, file.path(out_dir, fw), fileEncoding = "UTF-8")

  fb <- sprintf("00_%s_Buildings_%s.csv", area, tar_year)
  bld <- rd(file.path(in_dir, fb))
  bld2 <- bld[bld$RegionBuilding %in% rb, ]; rownames(bld2) <- seq_len(nrow(bld2))
  write.csv(bld2, file.path(out_dir, fb), fileEncoding = "UTF-8")

  fd <- sprintf("00_%sDHW_Buildings_%s.csv", area, tar_year)
  if (file.exists(file.path(in_dir, fd))) {
    dhw <- rd(file.path(in_dir, fd))
    dhw2 <- dhw[dhw$RegionBuilding %in% rb, ]
    rownames(dhw2) <- match(dhw2$RegionBuilding, bld2$RegionBuilding)
    write.csv(dhw2, file.path(out_dir, fd), fileEncoding = "UTF-8")
    nd <- nrow(dhw2)
  } else nd <- NA
  print(sprintf("%s: 建物 %d 棟（全体 %d 棟）、DHW %s 行 → %s", tar_year, nrow(bld2), nrow(bld), nd, out_dir))
}
