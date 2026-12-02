# ============================================================
# 05_ConstructionYear.R
# 竣工年にもとづく設備サンプリング（03_SelectBuildingModels.R から source する）
#
# 1. 竣工年を決める（assign_construction_year）
#    建物リストの 2 列「竣工年_下限」「竣工年_上限」（列名は area_config.R の construction_year_min_col・
#    construction_year_max_col）で、竣工した年の範囲を受け取る。空欄は「制限なし」。
#      下限・上限あり → 下限〜上限（同じ値なら竣工年が確定）  例）1980〜1989（1980年代）
#      下限だけ       → 下限〜基準年                          例）2010〜（2010年以降）
#      上限だけ       → 1951〜上限                            例）〜1981（旧耐震）
#      両方空欄・列なし → 1951〜基準年（情報なし：ストック全体から）
#    範囲の中で、竣工年別ストック（都道府県 = stock_prefecture、推計年 = 基準年、用途は usage_map.csv の
#    stock_usage）の床面積に比例して、建物ごとに独立に抽選する。範囲にストックがなければ範囲内から等確率。
#    基準年 = area_config.R の year（建物リストの時点。竣工年は基準年より後にならない）。
#    （2026-12-02 利用者の指示。MD/2026-12-02_竣工年の範囲入力_jnishimura-uelab.md）
#
# 2. 決めた竣工年に応じて候補行（00_ALL_TotalFloorArea）の重みを変える（cy_row_weights）
#    重み = TFA × Π r。r = その建物の条件での選択確率 ÷ ストック全体の平均の選択確率
#    - 熱源・空調・省エネ手法（HEX・NaturalVentilation(=外気冷房)・CO2control・VWV）
#        … ロジスティック回帰（竣工年ストックモデル統合の係数）。年代は「実効年」の年代
#    - Insulation … 実効年ごとの選択確率（04_MakeConstructionYearTables.py が全国ストック表から逆算）
#    - HSCOP      … 最後に熱源を更新した年（竣工年＋15年×n）の選択確率（同上）
#    - Lighting   … 最後に照明を更新した年（竣工年＋周期×n、周期は usage_map.csv）の選択確率（同上）
#    実効年 = 竣工年。ただしシナリオ年に竣工後25年以上たっていれば 竣工年+25（大規模改修1回）
#    （Yamaguchi et al., Energy & Buildings 2024 の仮定に合わせた）
# ============================================================

CY_DIR <- "10_Setting/ConstructionYear"
CY_PERIOD_NAMES <- c("~1989", "1990s", "2000s", "2010~")
CY_EPS <- 1e-3
CY_STOCK_MIN <- 1951L   # 竣工年別ストック・確率表（fit_*.csv）の最も古い竣工年

cy_period <- function(y) { findInterval(y, c(1990, 2000, 2010)) + 1 }   # 1..4
cy_eff_refurb <- function(cy, t) { ifelse(t - cy >= 25, cy + 25, cy) }
cy_eff_cycle <- function(cy, t, cycle) { cy + cycle * floor((t - cy) / cycle) }

# ---------------- 設定の読み込み ----------------
cy_load_settings <- function() {
  S <- list()
  S$usage_map <- read.csv(file.path(CY_DIR, "usage_map.csv"), stringsAsFactors = FALSE, fileEncoding = "UTF-8")
  rownames(S$usage_map) <- S$usage_map$Building
  S$fit_ins <- read.csv(file.path(CY_DIR, "fit_Insulation.csv"), stringsAsFactors = FALSE)
  S$fit_cop <- read.csv(file.path(CY_DIR, "fit_HSCOP.csv"), stringsAsFactors = FALSE)
  S$fit_led <- read.csv(file.path(CY_DIR, "fit_LED.csv"), stringsAsFactors = FALSE)
  pref <- read.csv(file.path(CY_DIR, "prefecture_data.csv"), stringsAsFactors = FALSE, fileEncoding = "UTF-8")
  S$hdd <- pref$Heating_degree_days[pref$Prefecture == stock_prefecture]
  if (length(S$hdd) != 1) stop(sprintf("prefecture_data.csv に %s がありません", stock_prefecture))
  S$popden <- population_density

  # 竣工年別ストック（対象の都道府県だけ）
  if (!dir.exists(stock_construction_dir)) {
    stop(sprintf(paste0("竣工年別ストックのフォルダが見つかりません: %s\n",
                        "area_config.R の stock_construction_dir をこの PC の場所に直すか、",
                        "use_construction_year <- FALSE にしてください"), stock_construction_dir))
  }
  S$stock <- list()
  for (su in unique(S$usage_map$stock_usage)) {
    d <- fread(file.path(stock_construction_dir, sprintf("stock_by_pref_construction_%s.csv", su)), data.table = FALSE)
    d <- d[d$Prefecture == stock_prefecture & d$ConstructionYear <= d$EstimationYear, c("EstimationYear", "ConstructionYear", "TotalStock")]
    if (nrow(d) == 0) stop(sprintf("竣工年別ストック %s に %s がありません", su, stock_prefecture))
    S$stock[[su]] <- d
  }

  # 回帰係数
  S$coef <- list()
  for (u in unique(na.omit(S$usage_map$coef_usage[S$usage_map$coef_usage != ""]))) {
    hs <- read.csv(file.path(CY_DIR, "coef", sprintf("Coef_HS_01_RegressionCoef_%s.csv", u)), stringsAsFactors = FALSE)
    names(hs)[1] <- "Model"
    hs$Predictor <- sub("^\\(Intercept\\)", "Intercept", hs$Predictor)
    hsl <- split(setNames(hs$Estimate, hs$Predictor), hs$Model)
    ac <- as.matrix(read.csv(file.path(CY_DIR, "coef", sprintf("Coef_AC_01_RegressionCoef_%s.csv", u)), row.names = 1))
    ecm <- as.matrix(read.csv(file.path(CY_DIR, "coef", sprintf("Coef_ECMAC_01_RegressionCoef_%s.csv", u)), row.names = 1))
    vwv <- as.matrix(read.csv(file.path(CY_DIR, "coef", sprintf("Coef_ECMVWV_01_RegressionCoef_%s.csv", u)), row.names = 1))
    S$coef[[u]] <- list(hs = hsl, ac = ac, ecm = ecm, vwv = vwv)
  }
  S$cache <- new.env()
  S
}

# 推計年 t の、対象都道府県・用途の竣工年ごとの床面積（推計年は竣工年別ストックの範囲 1980〜2030 に丸める）
cy_cohort <- function(S, stock_usage, t) {
  d <- S$stock[[stock_usage]]
  te <- min(max(t, min(d$EstimationYear)), max(d$EstimationYear))
  d <- d[d$EstimationYear == te & d$ConstructionYear <= t, ]
  d[d$TotalStock > 0, c("ConstructionYear", "TotalStock")]
}

# ---------------- 1. 竣工年を決める ----------------
# 竣工年の下限・上限（建物リストの値）を、抽選に使う範囲 [lo, hi] に直す。
# 戻り値 data.frame(lo, hi, kind, invalid, unparsed)
#   kind     … "確定"（下限＝上限）、"範囲"（どちらかあり）、"情報なし"（両方空欄・不正）
#   invalid  … 下限 > 上限、または 下限 > 基準年。情報なしとして扱う（エージェントの判断、記録は 2026-12-02）
#   unparsed … 空欄でないのに数値に直せない値（"S55"、"1980年" など）。その値は空欄として扱い、件数を警告で出す
# 上限が基準年より後なら基準年に切り詰める。下限が空欄で上限がストックより古い（< 1951）ときは竣工年＝上限。
cy_parse_range <- function(lo_raw, hi_raw, base_year, stock_min = CY_STOCK_MIN) {
  num <- function(x) as.integer(floor(suppressWarnings(as.numeric(as.character(x)))))
  blank <- function(x) { s <- trimws(as.character(x)); is.na(s) | s == "" | toupper(s) == "NA" }
  lo <- num(lo_raw); hi <- num(hi_raw)
  unparsed <- (!blank(lo_raw) & is.na(lo)) | (!blank(hi_raw) & is.na(hi))
  invalid <- (!is.na(lo) & !is.na(hi) & lo > hi) | (!is.na(lo) & lo > base_year)
  lo[invalid] <- NA; hi[invalid] <- NA
  hi <- ifelse(!is.na(hi) & hi > base_year, as.integer(base_year), hi)
  kind <- ifelse(is.na(lo) & is.na(hi), "情報なし", ifelse(!is.na(lo) & !is.na(hi) & lo == hi, "確定", "範囲"))
  hi_e <- ifelse(is.na(hi), as.integer(base_year), hi)
  lo_e <- ifelse(!is.na(lo), lo, ifelse(!is.na(hi) & hi < stock_min, hi, as.integer(stock_min)))
  data.frame(lo = as.integer(lo_e), hi = as.integer(hi_e), kind = kind, invalid = invalid, unparsed = unparsed,
             stringsAsFactors = FALSE)
}

# 範囲 [lo, hi] の中から n 個の竣工年を、竣工年別ストック coh（ConstructionYear, TotalStock）の床面積に比例して
# 抽選する。範囲にストックがなければ範囲内の年から等確率で選ぶ。
cy_draw_years <- function(coh, lo, hi, n) {
  if (n == 0) return(integer(0))
  cand <- coh[coh$ConstructionYear >= lo & coh$ConstructionYear <= hi, ]
  if (nrow(cand) == 1) return(rep(as.integer(cand$ConstructionYear), n))
  if (nrow(cand) > 1) return(as.integer(sample(cand$ConstructionYear, n, replace = TRUE, prob = cand$TotalStock)))
  if (lo == hi) return(rep(as.integer(lo), n))
  as.integer(sample(lo:hi, n, replace = TRUE))
}

assign_construction_year <- function(S, tar_b, Buildings, base_year) {
  n <- nrow(tar_b)
  col_lo <- if (exists("construction_year_min_col")) construction_year_min_col else "竣工年_下限"
  col_hi <- if (exists("construction_year_max_col")) construction_year_max_col else "竣工年_上限"
  has_lo <- col_lo %in% names(Buildings); has_hi <- col_hi %in% names(Buildings)
  if (!has_lo && !has_hi) {
    print(sprintf("[竣工年] 警告：建物リストに %s・%s の列がないため、全建物を「情報なし」としてストック全体から抽選します",
                  col_lo, col_hi))
  }
  rg <- cy_parse_range(if (has_lo) Buildings[[col_lo]] else rep(NA, n),
                       if (has_hi) Buildings[[col_hi]] else rep(NA, n), base_year)
  if (any(rg$invalid)) {
    print(sprintf("[竣工年] 警告：下限 > 上限、または 下限 > 基準年(%d) の %d 棟を「情報なし」として扱います",
                  base_year, sum(rg$invalid)))
  }
  if (any(rg$unparsed)) {
    print(sprintf("[竣工年] 警告：%s・%s に数値に直せない値（和暦や「年」付きなど）がある %d 棟は、その値を空欄として扱います",
                  col_lo, col_hi, sum(rg$unparsed)))
  }

  # 用途ごとに、同じ範囲の建物をまとめて抽選する。順番は「下限の新しい順 → 上限の新しい順」
  # （2010以降／2009以前の 2 区分なら 2026-11-14 版と同じ順番になり、同じ乱数の種で同じ結果になる）
  bname <- sub("^[0-9]+_", "", tar_b$Building)
  cy <- rep(NA_integer_, n)
  for (b in unique(na.omit(bname))) {
    if (!b %in% rownames(S$usage_map)) next
    coh <- cy_cohort(S, S$usage_map[b, "stock_usage"], base_year)
    ib <- which(bname == b)
    grp <- unique(rg[ib, c("lo", "hi")])
    grp <- grp[order(-grp$lo, -grp$hi), , drop = FALSE]
    for (g in seq_len(nrow(grp))) {
      ii <- ib[rg$lo[ib] == grp$lo[g] & rg$hi[ib] == grp$hi[g]]
      cy[ii] <- cy_draw_years(coh, grp$lo[g], grp$hi[g], length(ii))
    }
  }
  src_names <- c("確定" = "確定", "範囲" = "範囲から抽出", "情報なし" = "情報なし（ストック全体から抽出）")
  tar_b$ConstructionYear <- cy
  tar_b$ConstructionPeriod <- ifelse(is.na(cy), NA, CY_PERIOD_NAMES[cy_period(cy)])
  tar_b$ConstructionYearSource <- ifelse(is.na(cy), NA, unname(src_names[rg$kind]))
  tar_b$ConstructionYearMin <- ifelse(is.na(cy), NA, rg$lo)
  tar_b$ConstructionYearMax <- ifelse(is.na(cy), NA, rg$hi)

  print(sprintf("[竣工年] 確定 %d 棟、範囲から抽出 %d 棟、情報なし %d 棟、竣工年なし（用途が対象外）%d 棟",
                sum(rg$kind == "確定" & !is.na(cy)), sum(rg$kind == "範囲" & !is.na(cy)),
                sum(rg$kind == "情報なし" & !is.na(cy)), sum(is.na(cy))))
  print(table(用途 = bname, 竣工期 = factor(tar_b$ConstructionPeriod, levels = CY_PERIOD_NAMES), useNA = "ifany"))
  print("[竣工年] 竣工期の構成（延床面積の割合 %）：割り当て結果と、同じ用途構成での都道府県ストック")
  mx <- cy_period_mix(S, tar_b, base_year)
  mx$assigned <- round(mx$assigned, 1); mx$stock <- round(mx$stock, 1)
  print(mx, row.names = FALSE)
  tar_b
}

# 割り当てた竣工期の構成（延床面積の割合 %）と、同じ用途・延床面積の構成で見た都道府県ストックの構成を並べる。
# 情報なしの建物をストック全体から抽選する（2026-12-02 の案 A）ので、判明している建物が新しい側に偏る地域では
# assigned が stock より新しい側に寄る。その程度を見るための表。
cy_period_mix <- function(S, tar_b, base_year) {
  bname <- sub("^[0-9]+_", "", tar_b$Building)
  tfa <- suppressWarnings(as.numeric(tar_b$TFA)); tfa[is.na(tfa)] <- 0
  ok <- !is.na(tar_b$ConstructionYear)
  assigned <- tapply(tfa[ok], factor(cy_period(tar_b$ConstructionYear[ok]), levels = 1:4), sum)
  assigned[is.na(assigned)] <- 0
  stock <- setNames(rep(0, 4), 1:4)
  for (b in unique(bname[ok])) {
    coh <- cy_cohort(S, S$usage_map[b, "stock_usage"], base_year)
    sh <- tapply(coh$TotalStock, factor(cy_period(coh$ConstructionYear), levels = 1:4), sum)
    sh[is.na(sh)] <- 0
    stock <- stock + sum(tfa[ok & bname == b]) * sh / sum(sh)
  }
  data.frame(period = CY_PERIOD_NAMES, assigned = 100 * as.numeric(assigned) / sum(assigned),
             stock = 100 * as.numeric(stock) / sum(stock), stringsAsFactors = FALSE)
}

# ---------------- 回帰で選択確率を出す ----------------
cy_logit <- function(b, x) { e <- sum(b[names(x)] * x, na.rm = TRUE); 1 / (1 + exp(-e)) }
cy_mnl <- function(b, x, k) {
  ex <- sapply(seq_len(k), function(j) exp(min(700, sum(b[paste0(names(x), ":", j)] * x, na.rm = TRUE))))
  den <- 1 + sum(ex); c(ex / den, 1 / den)
}
cy_mat_mnl <- function(M, x) {   # 行＝区分（基準以外）、列＝説明変数
  ex <- exp(pmin(700, as.vector(M[, names(x), drop = FALSE] %*% x)))
  den <- 1 + sum(ex); c(setNames(ex / den, rownames(M)), REF = 1 / den)
}

# 熱源（候補表の Plant コードに対応づけ）
cy_plant_prob <- function(C, x) {
  pc <- cy_logit(C$hs$SystemType, x)
  d <- cy_mnl(C$hs$Decentralized, x, 2)   # Gas-VRF, Mix-VRF, Ele-VRF(基準)
  cc <- cy_mnl(C$hs$Centralized, x, 4)    # AirS-HP, E-C&G-B, Gas-AbCB, WaterS-CS, Gas-AbCH(基準)
  sA <- cy_logit(C$hs$StorageAHP, x); sC <- cy_logit(C$hs$StorageCent, x)
  c(EHP = (1 - pc) * (d[3] + 0.5 * d[2]), GHP = (1 - pc) * (d[1] + 0.5 * d[2]),
    AHP = pc * cc[1] * (1 - sA), "AHP+TESICE" = pc * cc[1] * sA,
    TB = pc * cc[2], AB = pc * cc[3], ABCH = pc * cc[5],
    COM = pc * cc[4] * (1 - sC), "COM+TESICE" = pc * cc[4] * sC)
}

cy_reg_probs <- function(S, coef_usage, b, tfa, per) {
  C <- S$coef[[coef_usage]]
  yd <- c(Year1 = as.numeric(per == 1), Year3 = as.numeric(per == 3), Year4 = as.numeric(per == 4))
  hdd_log <- if (S$hdd > 0) log10(S$hdd) else 0
  x_hs <- c(Intercept = 1, FloorArea = log10(tfa), PopDen = log10(S$popden), HDDs = S$hdd / 100, yd)
  plant <- cy_plant_prob(C, x_hs)
  x_ac <- c(Intercept = 1, TFA = log10(tfa), PD = log10(S$popden), HDD = max(1, hdd_log), yd)
  ac <- cy_mat_mnl(C$ac, x_ac); names(ac)[names(ac) == "REF"] <- "CAV"
  ecm <- lapply(c("CAV", "VAV", "FCU", "OHUFCU", "OTHER"), function(h) {
    x <- c(Intercept = 1, TFA = log10(tfa), HDD = hdd_log, yd,
           CAV = as.numeric(h == "CAV"), VAV = as.numeric(h == "VAV"), FCU = as.numeric(h == "FCU"), OHUFCU = as.numeric(h == "OHUFCU"))
    p <- cy_mat_mnl(C$ecm, x)
    list(ecm = c(p["REF"], p[paste0("ECM", 2:8)]), vwv = 1 / (1 + exp(-sum(C$vwv[1, names(x)] * x))))
  })
  names(ecm) <- c("CAV", "VAV", "FCU", "OHUFCU", "OTHER")
  list(plant = plant, ac = ac, ecm = ecm, use_ac = (b != "School"))
}

# 候補行ごとの回帰の確率
cy_row_reg <- function(R, yy) {
  p_plant <- R$plant[yy$Plant]
  p_ac <- ifelse(yy$HVAC == "MUL" | !R$use_ac, 1, R$ac[yy$HVAC])
  h <- ifelse(yy$HVAC %in% c("CAV", "VAV", "FCU", "OHUFCU"), yy$HVAC, "OTHER")
  combo <- 1 + as.numeric(yy$HEX) * 1 + as.numeric(yy$NaturalVentilation) * 2 + as.numeric(yy$CO2control) * 4
  # combo: 1 なし, 2 HEX, 3 外気冷房, 4 HEX×外気冷房, 5 CO2, 6 HEX×CO2, 7 外気冷房×CO2, 8 全部
  to_ecm <- c(1, 2, 3, 5, 4, 6, 7, 8)   # → 係数の順（なし, 全熱, 外冷, CO2, 全熱×外冷, 全熱×CO2, 外冷×CO2, 全部）
  E <- t(sapply(R$ecm, function(e) e$ecm))          # 行＝空調方式グループ、列＝係数の順の8通り
  V <- sapply(R$ecm, function(e) e$vwv)
  hi <- match(h, names(R$ecm))
  vw <- as.numeric(yy$VWV)
  p_ecm <- E[cbind(hi, to_ecm[combo])] * ifelse(vw == 1, V[hi], 1 - V[hi])
  list(plant = as.numeric(p_plant), ac = as.numeric(p_ac), ecm = as.numeric(p_ecm))
}

# ---------------- 2. 候補行の重み ----------------
cy_row_weights <- function(S, yy, building_code, cluster, tfa, cy, t) {
  w <- rep(1, nrow(yy))
  if (is.na(cy) || is.na(building_code) || nrow(yy) == 0) return(w)
  b <- sub("^[0-9]+_", "", building_code)
  if (!b %in% rownames(S$usage_map)) return(w)
  um <- S$usage_map[b, ]
  tb <- um$table_building; cyc <- um$led_cycle

  # 対象都道府県・用途の推計年 t の竣工年構成（分母＝ストック全体の平均に使う）
  key <- paste(b, t, sep = "_")
  if (is.null(S$cache[[key]])) {
    coh <- cy_cohort(S, um$stock_usage, t)
    wt <- coh$TotalStock / sum(coh$TotalStock)
    e_ref <- cy_eff_refurb(coh$ConstructionYear, t)
    pi_ref <- tapply(wt, factor(cy_period(e_ref), levels = 1:4), sum); pi_ref[is.na(pi_ref)] <- 0
    fc <- S$fit_cop[S$fit_cop$Building == tb, ]
    fl <- S$fit_led[S$fit_led$Building == tb, ]
    e_hs <- pmin(cy_eff_cycle(coh$ConstructionYear, t, 15), max(fc$Year))
    e_l <- pmin(cy_eff_cycle(coh$ConstructionYear, t, cyc), max(fl$Year))
    pbar_cop <- colSums(wt * as.matrix(fc[match(e_hs, fc$Year), c("Level1", "Level2", "Level3", "Level4")]))
    pbar_led <- colSums(wt * as.matrix(fl[match(e_l, fl$Year), c("Conventional", "LED")]))
    S$cache[[key]] <- list(pi_ref = as.numeric(pi_ref), pbar_cop = pbar_cop, pbar_led = pbar_led,
                           wt = wt, e_ref = e_ref)
  }
  K <- S$cache[[key]]

  per <- cy_period(cy_eff_refurb(cy, t))

  # Insulation（実効年＝竣工年、竣工25年後なら竣工年+25）
  ikey <- paste("ins", b, tb, cluster, t, sep = "_")   # 分母は用途 b のストック構成で決まるので b も入れる
  if (is.null(S$cache[[ikey]])) {
    fi <- S$fit_ins[S$fit_ins$Building == tb & S$fit_ins$Segment == cluster, ]
    if (nrow(fi) > 0) {
      P <- as.matrix(fi[, c("NoIns1", "Ins1", "Ins2", "InsL")]); rownames(P) <- fi$Year
      e <- pmin(K$e_ref, max(fi$Year))
      pbar <- colSums(K$wt * P[as.character(e), , drop = FALSE])
      S$cache[[ikey]] <- list(P = P, pbar = pbar, ymin = min(fi$Year), ymax = max(fi$Year))
    } else {
      S$cache[[ikey]] <- list(P = NULL)
    }
  }
  I <- S$cache[[ikey]]
  if (!is.null(I$P)) {
    # 1951 年より前の竣工でも確率表の範囲に収める（2026-12-02、竣工年の範囲入力で古い年も入るため）
    e <- as.character(max(I$ymin, min(cy_eff_refurb(cy, t), I$ymax)))
    code <- as.integer(yy$Insulation)
    w <- w * (I$P[e, code] + CY_EPS) / (I$pbar[code] + CY_EPS)
  }
  # HSCOP
  fc <- S$fit_cop[S$fit_cop$Building == tb, ]
  e_hs <- max(min(fc$Year), min(cy_eff_cycle(cy, t, 15), max(fc$Year)))
  pc <- as.numeric(fc[fc$Year == e_hs, c("Level1", "Level2", "Level3", "Level4")])
  code <- as.integer(yy$HSCOP)
  w <- w * (pc[code] + CY_EPS) / (K$pbar_cop[code] + CY_EPS)
  # Lighting
  fl <- S$fit_led[S$fit_led$Building == tb, ]
  e_l <- max(min(fl$Year), min(cy_eff_cycle(cy, t, cyc), max(fl$Year)))
  pl <- as.numeric(fl[fl$Year == e_l, c("Conventional", "LED")])
  code <- as.integer(yy$Lighting)
  w <- w * (pl[code] + CY_EPS) / (K$pbar_led[code] + CY_EPS)

  # 熱源・空調・省エネ手法（回帰係数がある用途のみ）
  if (!is.na(um$coef_usage) && um$coef_usage != "" && !is.na(tfa) && tfa > 0) {
    RR <- lapply(1:4, function(p) cy_row_reg(cy_reg_probs(S, um$coef_usage, b, tfa, p), yy))
    for (it in c("plant", "ac", "ecm")) {
      num <- RR[[per]][[it]]
      den <- Reduce(`+`, lapply(1:4, function(p) K$pi_ref[p] * RR[[p]][[it]]))
      r <- (num + CY_EPS) / (den + CY_EPS)
      r[is.na(r)] <- 1
      w <- w * r
    }
  }
  w[!is.finite(w) | w < 0] <- 0
  w
}
