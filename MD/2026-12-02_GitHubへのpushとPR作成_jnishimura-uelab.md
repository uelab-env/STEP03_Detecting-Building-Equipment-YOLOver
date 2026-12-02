# GitHub への push と PR 作成（2026-12-02）

## 2026-12-02 Claude（jnishimura-uelab）

### 目的と依頼内容
利用者の指示（原文）：
> "\\wsl.localhost\Ubuntu-24.04\home\…\03_SIP_gyomu\C_業務モデル\03_G_Regional_BuildingList"の内容をgithubにpushしてほしい
> https://github.com/uelab-env/STEP03_Detecting-Building-Equipment-YOLOverにpushしてPRも作成してほしい

（ホームのフォルダ名は伏せた）

### 作業前の状態
- ブランチ `dev_v2`。`origin/dev_v2`（5f6b930）より 2 コミット進んでいた（974784e、579cc0c）。いずれも未 push。
- `origin` の URL は旧名 `SEP03_Detecting-Building-Equipment-YOLOver`。GitHub 上でリポジトリ名が `STEP03_…` に変わっていて、旧名は新名へ転送される。
- リポジトリは公開（PUBLIC）。既定ブランチは `main`。`main`（bb383c4）には PR #4（dev_v2、5f6b930 まで）がマージ済み。
- 未追跡：`02_SelectedBuildingModels/`（建物単位の出力 CSV と比較 HTML）、`tools/09_*`（7 ファイル）、`MD/2026-11-20_従来手法との比較HTML.md`。変更あり：`MD/2026-11-14_竣工年にもとづく設備サンプリング.md`（追記 8 行）。

### 見つけた問題：建物ポイントデータ由来の値が公開リポジトリに載る
- 974784e で `00_BuildingList/TokyoChuo.csv` を更新していた。この CSV は建物ポイントデータの標準 65 列（建物名・住所・緯度経度など）に列を足したもので、15,448 行ある。ヘッダーと行数だけをスクリプトで確かめた。
- `02_SelectedBuildingModels/*/00_TokyoChuo_Buildings_Year*_withAddress.csv` に建物名・大字名・字丁目名・住所コードが入っている（`schema_*.md` で確認、値は読んでいない）。
- `.gitignore` には `02_SelectBuildingModels/*` とあるが、実際のフォルダ名は `02_SelectedBuildingModels`。綴りが違うため除外されていなかった。
- 利用者に確かめた結果（2026-12-02、選択肢から選んでもらった）：「コードとMDだけ (推奨)」。R・Python のコード、10_Setting、tools、MD、README は push する。TokyoChuo.csv の更新と 02_SelectedBuildingModels は push しない。

### 決めたこと
1. 未 push の 2 コミットは、`00_BuildingList/TokyoChuo.csv` の変更だけを外して作り直す（それ以外の中身、作者、日時はそのまま）。元のコミットは手元のブランチ `backup/dev_v2_before_push_20261202` に残す。手元の TokyoChuo.csv（更新後）は消さず、「変更あり（未コミット）」の状態で残す。
   - 理由：まだ push していないコミットなので、書き換えても他の人に影響しない。
   - 974784e のメッセージにあった「中央区の建物リストを更新」は、外した内容なので消して、外した理由を本文に書く。
2. `.gitignore` の `02_SelectBuildingModels/*` を `02_SelectedBuildingModels/*` に直す。
3. push 前に、push するファイルに建物名や秘密情報が入っていないかをスクリプトで調べる（`_withAddress.csv` の建物名 8,538 種と照合し、件数だけを出す）。
   - `tools/09_compare_summary.json`：0 件。集計値（件数・面積・割合）だけ。
   - `tools/09_weight_example.json`：1 件一致したが、4 桁の数字（年など）が偶然同じ数字の建物名と一致しただけ。建物の情報は入っていない。
   - MD・README・tools のコード：0 件。メールアドレスもなし。
4. push は HTTPS で行う（`gh auth git-credential` を使う）。この環境の sandbox では `~/.ssh` を読めないため。`origin` の URL は利用者が示した新名 `STEP03_…` に直す。
5. PR は `dev_v2` → `main`（既定ブランチ。PR #4 と同じ向き）。
