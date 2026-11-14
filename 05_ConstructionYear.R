# ============================================================
# 05_ConstructionYear.R
# 竣工年にもとづく設備サンプリング（03_SelectBuildingModels.R から source する）
#
# 1. 竣工年を決める（assign_construction_year）
#    - 竣工年解析の結果CSV（area_config.R の construction_year_file）で 2010 以上が入っている建物 → 2010年以降
#      その中の竣工年は、竣工年別ストックの 2010〜基準年 の床面積に比例してランダムに選ぶ
#    - それ以外の建物 → 竣工年別ストックの 1951〜2009 年竣工の床面積に比例してランダムに選ぶ
#      （都道府県 = stock_prefecture、推計年 = 基準年、用途は usage_map.csv の stock_usage）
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
assign_construction_year <- function(S, tar_b, Buildings, base_year) {
  n <- nrow(tar_b)
  flag2010 <- rep(FALSE, n)

  if (construction_year_col %in% names(Buildings)) {
    v <- suppressWarnings(as.numeric(Buildings[[construction_year_col]]))
    flag2010 <- !is.na(v) & v >= 2010
    src <- "建物リストの列"
  } else {
    cyf <- fread(construction_year_file, encoding = "UTF-8", data.table = FALSE)
    key_b <- do.call(paste, c(lapply(construction_year_keys, function(k) as.character(Buildings[[k]])), sep = "|"))
    key_c <- do.call(paste, c(lapply(construction_year_keys, function(k) as.character(cyf[[k]])), sep = "|"))
    v <- suppressWarnings(as.numeric(cyf[[construction_year_col]]))[match(key_b, key_c)]
    print(sprintf("[竣工年] %s と結合：一致 %d / %d 棟", basename(construction_year_file), sum(key_b %in% key_c), n))
    flag2010 <- !is.na(v) & v >= 2010
    src <- basename(construction_year_file)
  }

  bname <- sub("^[0-9]+_", "", tar_b$Building)
  cy <- rep(NA_integer_, n)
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
  tar_b$ConstructionYear <- cy
  tar_b$ConstructionPeriod <- ifelse(is.na(cy), NA, CY_PERIOD_NAMES[cy_period(cy)])
  tar_b$ConstructionYearSource <- ifelse(is.na(cy), NA, ifelse(flag2010, sprintf("2010以降(%s)", src), "竣工年別ストックから抽出"))

  print(sprintf("[竣工年] 2010年以降と判定 %d 棟、ストックから抽出 %d 棟、竣工年なし %d 棟",
                sum(flag2010 & !is.na(cy)), sum(!flag2010 & !is.na(cy)), sum(is.na(cy))))
  print(table(用途 = bname, 竣工期 = factor(tar_b$ConstructionPeriod, levels = CY_PERIOD_NAMES), useNA = "ifany"))
  tar_b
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
  ikey <- paste("ins", tb, cluster, t, sep = "_")
  if (is.null(S$cache[[ikey]])) {
    fi <- S$fit_ins[S$fit_ins$Building == tb & S$fit_ins$Segment == cluster, ]
    if (nrow(fi) > 0) {
      P <- as.matrix(fi[, c("NoIns1", "Ins1", "Ins2", "InsL")]); rownames(P) <- fi$Year
      e <- pmin(K$e_ref, max(fi$Year))
      pbar <- colSums(K$wt * P[as.character(e), , drop = FALSE])
      S$cache[[ikey]] <- list(P = P, pbar = pbar, ymax = max(fi$Year))
    } else {
      S$cache[[ikey]] <- list(P = NULL)
    }
  }
  I <- S$cache[[ikey]]
  if (!is.null(I$P)) {
    e <- as.character(min(cy_eff_refurb(cy, t), I$ymax))
    code <- as.integer(yy$Insulation)
    w <- w * (I$P[e, code] + CY_EPS) / (I$pbar[code] + CY_EPS)
  }
  # HSCOP
  fc <- S$fit_cop[S$fit_cop$Building == tb, ]
  e_hs <- min(cy_eff_cycle(cy, t, 15), max(fc$Year))
  pc <- as.numeric(fc[fc$Year == e_hs, c("Level1", "Level2", "Level3", "Level4")])
  code <- as.integer(yy$HSCOP)
  w <- w * (pc[code] + CY_EPS) / (K$pbar_cop[code] + CY_EPS)
  # Lighting
  fl <- S$fit_led[S$fit_led$Building == tb, ]
  e_l <- min(cy_eff_cycle(cy, t, cyc), max(fl$Year))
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
