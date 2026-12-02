# ============================================================
# tests/test_05_ConstructionYear.R
# 05_ConstructionYear.R の竣工年の割り当て（下限・上限の 2 列）のテスト
#
# 実行（リポジトリの一番上のフォルダで）:
#   ~/anaconda3/envs/r_env/bin/Rscript tests/test_05_ConstructionYear.R
# 架空の竣工年別ストックで動きを確かめる。最後の「実効年の下限」だけは、
# area_config.R の竣工年別ストックと 10_Setting/ConstructionYear/ があるときに実行する。
# 記録: MD/2026-12-02_竣工年の範囲入力_jnishimura-uelab.md
# ============================================================
suppressPackageStartupMessages(library(data.table))
source("05_ConstructionYear.R")

cy_quiet <- function(expr) { invisible(capture.output(res <- expr)); res }   # 表示を出さずに実行
n_ok <- 0; n_ng <- 0
check <- function(name, expr) {
  r <- tryCatch(isTRUE(expr), error = function(e) { message("  error: ", conditionMessage(e)); FALSE })
  if (r) { n_ok <<- n_ok + 1; cat("OK  ", name, "\n") } else { n_ng <<- n_ng + 1; cat("NG  ", name, "\n") }
}

# ---------------- 架空の設定 ----------------
# 事務所：2010年以降の床面積が 20%（2010〜2022 の13年に均等）、1951〜2009 に 80%
yrs <- 1951:2030
st_office <- ifelse(yrs >= 2010, 0.2 / 13, 0.8 / 59)
st_office[yrs > 2022] <- 0
S <- list()
S$usage_map <- data.frame(Building = c("Office", "Hotel"), coef_usage = c("01office", "02hotel"),
                          stock_usage = c("Office", "Retail"), table_building = c("Office", "Hotel"),
                          led_cycle = c(20, 15), stringsAsFactors = FALSE)
rownames(S$usage_map) <- S$usage_map$Building
S$stock <- list(
  Office = data.frame(EstimationYear = 2022, ConstructionYear = yrs, TotalStock = st_office),
  Retail = data.frame(EstimationYear = 2022, ConstructionYear = yrs, TotalStock = ifelse(yrs <= 2022, 1, 0))
)
BASE <- 2022

mk_case <- function(lo, hi, building = "01_Office", tfa = 1000) {
  n <- length(lo)
  list(tar_b = data.frame(Building = rep(building, length.out = n), TFA = rep(tfa, length.out = n), stringsAsFactors = FALSE),
       Buildings = data.frame(竣工年_下限 = lo, 竣工年_上限 = hi, check.names = FALSE, stringsAsFactors = FALSE))
}

# ---------------- 1. 範囲の解釈 ----------------
lo_raw <- c(NA,   1995, 1980, 2010, NA,   NA,   1990, "abc", 2025, NA,   1930, "")
hi_raw <- c(NA,   1995, 1989, NA,   1981, 2030, 1980, "",    NA,   1940, 1940, "")
r <- cy_parse_range(lo_raw, hi_raw, BASE)
check("範囲：下限", identical(r$lo, as.integer(c(1951, 1995, 1980, 2010, 1951, 1951, 1951, 1951, 1951, 1940, 1930, 1951))))
check("範囲：上限", identical(r$hi, as.integer(c(2022, 1995, 1989, 2022, 1981, 2022, 2022, 2022, 2022, 1940, 1940, 2022))))
check("範囲：種類", identical(r$kind, c("情報なし", "確定", "範囲", "範囲", "範囲", "範囲", "情報なし", "情報なし",
                                    "情報なし", "範囲", "範囲", "情報なし")))
check("範囲：逆転・基準年より後の下限は不正", identical(r$invalid, c(FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, FALSE,
                                                     TRUE, FALSE, FALSE, FALSE)))
check("範囲：空欄でないのに数値に直せない値を数える", identical(r$unparsed, c(FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE,
                                                          FALSE, FALSE, FALSE, FALSE)))
check("範囲：S55・1980年 も数えて情報なし",
      identical(cy_parse_range(c("S55", "1980年", " ", "NA"), c(NA, NA, NA, NA), BASE)$unparsed, c(TRUE, TRUE, FALSE, FALSE)))

# ---------------- 2. 範囲の中での抽選 ----------------
coh <- cy_cohort(S, "Office", BASE)
set.seed(1)
d1 <- cy_draw_years(coh, 1980L, 1989L, 500)
check("抽選：範囲内に入る", all(d1 >= 1980 & d1 <= 1989) && length(d1) == 500)
d2 <- cy_draw_years(coh, 1930L, 1940L, 500)
check("抽選：ストックがない範囲は範囲内から等確率", all(d2 >= 1930 & d2 <= 1940) && length(unique(d2)) == 11)
check("抽選：1年だけの範囲", all(cy_draw_years(coh, 1995L, 1995L, 3) == 1995) && all(cy_draw_years(coh, 1940L, 1940L, 2) == 1940))
check("抽選：0棟", length(cy_draw_years(coh, 1980L, 1989L, 0)) == 0)

# ---------------- 3. 割り当て ----------------
# 3a. 全建物が空欄 → ストック全体から（2010年以降が約 20%）
set.seed(2)
cs <- mk_case(rep(NA, 20000), rep(NA, 20000))
out <- cy_quiet(assign_construction_year(S, cs$tar_b, cs$Buildings, BASE))
check("全部空欄：1951〜基準年", all(out$ConstructionYear >= 1951 & out$ConstructionYear <= BASE))
check("全部空欄：2010年以降が約20%", abs(mean(out$ConstructionYear >= 2010) - 0.2) < 0.02)
check("全部空欄：出所は情報なし", all(out$ConstructionYearSource == "情報なし（ストック全体から抽出）"))
check("全部空欄：使った範囲", all(out$ConstructionYearMin == 1951 & out$ConstructionYearMax == BASE))

# 3b. 列がない → 全部空欄と同じ扱い（エラーにしない）
set.seed(3)
cs <- mk_case(rep(NA, 5000), rep(NA, 5000))
out <- cy_quiet(assign_construction_year(S, cs$tar_b, data.frame(x = seq_len(5000)), BASE))
check("列なし：止まらず、2010年以降も出る", all(!is.na(out$ConstructionYear)) && mean(out$ConstructionYear >= 2010) > 0.15)

# 3c. いろいろな情報が混ざっていても、それぞれの範囲に入る
set.seed(4)
cs <- mk_case(rep(lo_raw, 50), rep(hi_raw, 50))
out <- cy_quiet(assign_construction_year(S, cs$tar_b, cs$Buildings, BASE))
rr <- cy_parse_range(rep(lo_raw, 50), rep(hi_raw, 50), BASE)
check("混在：すべて範囲内", all(out$ConstructionYear >= rr$lo & out$ConstructionYear <= rr$hi))
check("混在：確定はその年", all(out$ConstructionYear[rr$kind == "確定"] == 1995))
check("混在：出所の種類", setequal(unique(out$ConstructionYearSource), c("情報なし（ストック全体から抽出）", "確定", "範囲から抽出")))

# 3d. 用途が usage_map にない建物は竣工年なし
cs <- mk_case(c(1990, NA), c(1999, NA), building = "99_Unknown")
out <- cy_quiet(assign_construction_year(S, cs$tar_b, cs$Buildings, BASE))
check("用途なし：NA", all(is.na(out$ConstructionYear)) && all(is.na(out$ConstructionYearSource)))

# 3e. 旧来の分類（2010以降 / 2009以前）を 2 列で入れると、旧来の方法と同じ乱数で同じ結果になる
legacy_assign <- function(S, bname, flag2010, base_year) {   # 2026-11-14 版の抽選部分の写し
  cy <- rep(NA_integer_, length(bname))
  for (b in unique(na.omit(bname))) {
    if (!b %in% rownames(S$usage_map)) next
    coh <- cy_cohort(S, S$usage_map[b, "stock_usage"], base_year)
    for (f in c(TRUE, FALSE)) {
      ii <- which(bname == b & flag2010 == f)
      if (length(ii) == 0) next
      cand <- if (f) coh[coh$ConstructionYear >= 2010, ] else coh[coh$ConstructionYear <= 2009, ]
      if (nrow(cand) == 0) next
      cy[ii] <- if (nrow(cand) == 1) rep(cand$ConstructionYear, length(ii)) else
        sample(cand$ConstructionYear, length(ii), replace = TRUE, prob = cand$TotalStock)
    }
  }
  cy
}
set.seed(5)
bcode <- sample(c("01_Office", "02_Hotel", "99_Unknown"), 3000, replace = TRUE)
flag <- runif(3000) < 0.2
cs <- list(tar_b = data.frame(Building = bcode, TFA = 1000, stringsAsFactors = FALSE),
           Buildings = data.frame(竣工年_下限 = ifelse(flag, 2010, NA), 竣工年_上限 = ifelse(flag, NA, 2009), check.names = FALSE))
set.seed(6); old <- legacy_assign(S, sub("^[0-9]+_", "", bcode), flag, BASE)
set.seed(6); new <- cy_quiet(assign_construction_year(S, cs$tar_b, cs$Buildings, BASE))$ConstructionYear
check("旧来の分類：旧来の方法と一致", identical(as.integer(old), as.integer(new)))

# 3f. 竣工期の構成の確認表（割り当て結果とストック）
set.seed(7)
cs <- mk_case(rep(NA, 10000), rep(NA, 10000))
out <- cy_quiet(assign_construction_year(S, cs$tar_b, cs$Buildings, BASE))
mx <- cy_period_mix(S, out, BASE)
check("構成表：4期で合計100%", nrow(mx) == 4 && abs(sum(mx$assigned) - 100) < 1e-6 && abs(sum(mx$stock) - 100) < 1e-6)
check("構成表：2010〜のストックは20%", abs(mx$stock[mx$period == "2010~"] - 20) < 1e-6)

# ---------------- 4. 実効年の下限（1951 より前の竣工年でも重みが 0 にならない） ----------------
if (file.exists("area_config.R")) {
  source("area_config.R")
  if (dir.exists(stock_construction_dir) && dir.exists(CY_DIR)) {
    SR <- cy_load_settings()
    yy <- data.frame(Plant = c("EHP", "EHP", "GHP"), HVAC = "MUL", HEX = c(0, 1, 1), NaturalVentilation = 0,
                     CO2control = 0, VWV = 0, Insulation = c(1, 2, 3), HSCOP = c(1, 2, 3), Lighting = c(1, 2, 2),
                     TFA = 100, stringsAsFactors = FALSE)
    w <- cy_row_weights(SR, yy, "01_Office", "CL3", 5000, 1900L, 2022L)
    check("1900年竣工：重みが有限で正", all(is.finite(w)) && sum(w) > 0)
    keep <- stock_construction_dir
    stock_construction_dir <- file.path(tempdir(), "no_such_dir")
    msg <- tryCatch({ cy_load_settings(); "" }, error = function(e) conditionMessage(e))
    stock_construction_dir <- keep
    check("ストックのフォルダがない：分かるメッセージで止まる", grepl("stock_construction_dir", msg))
  } else {
    cat("SKIP 実効年の下限（竣工年別ストックが見つからない）\n")
  }
}

cat(sprintf("\n%d OK, %d NG\n", n_ok, n_ng))
if (n_ng > 0) quit(status = 1)
