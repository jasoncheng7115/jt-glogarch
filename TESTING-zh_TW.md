# jt-glogarch 測試清單

**語言**： [English](TESTING.md) | **繁體中文**

每次發版前必須全數通過。在專案根目錄執行：

```bash
./scripts/run-tests.sh
```

---

## 規則 0——測試清單必須跟著產品長大（強制）

**每個新功能或行為異動，必須在同一版更新本清單**：加入能抓到它壞掉的檢查項、
擴充對應的指令碼（UI 流程→`ui-sim-test.py`、資料路徑→`e2e-archive-test.sh`、
新失效類別→`test_static_sweeps.py`），並註明**為什麼**（防的是哪一類 bug）。
沒有清單項目的功能等同未測——bulk 匯入的 OOM 正是這樣潛伏了許多版。
審查者：任何未動到本檔的功能變更一律退回。

## 一條指令的發版總檢

```bash
UI_URL=https://<staging>:8990 UI_USER=localadmin UI_PASS=... \
GL_HOST=<graylog-ip> GL_USER=admin GL_PASS=... \
GL_SSH=root@<graylog-ip> REPO=<git-clone> \
bash scripts/release-check.sh        # ALL PASS 即可出貨
```

執行的層次，以及每層對應的實際出貨過的 bug 類別：

| # | 層次 | 指令 | 防範 |
|---|------|------|------|
| 1 | 靜態＋單元閘門 | `./scripts/run-tests.sh` | JS 語法（壞掉的 i18n.js 出貨了兩版）；未定義識別字（死掉的取消鍵）；pytest 含靜態掃描（未匯入名稱、import 遮蔽、i18n 缺漏、錯誤字串未跳脫、無聲 except 棘輪）與效能回歸（每輪 45 秒的重複資料刪除、永久 7% 核心的輪詢） |
| 2 | 瀏覽器模擬 | `scripts/ui-sim-test.py` | 每頁＋中英切換零 JS 錯誤；匯入對話框自動帶入；自訂下拉**有畫出來**（`<option>` 存在但使用者看到空白）；危險區摺疊；設定頁建議值契約 |
| 3 | 實際點擊操作 | `scripts/ui-cancel-test.py` | 低一層的檢查騙過我們三次：類別 vs 路由、`<option>` vs 皮膚、語法 vs 執行期。斷言確認視窗開啟、作業停止、狀態＝`cancelled` |
| 4 | 線上報表機制 | `scripts/report-bigrange-test.py` | 單元測試看不見的線上 schema 不符（粗化與切片無聲失效而所有單元測試全綠） |
| 5 | 歸檔往返 | 在 Graylog 主機上跑 `scripts/e2e-archive-test.sh` | 七個資料路徑步驟，含 bulk（整檔 OOM 潛伏多版未測）、重複資料刪除／補缺、自癒、清除後匯入 |
| 6 | 升級相容 | `REPO=... scripts/upgrade-compat-test.sh` | 三大升級原則；任何 schema／設定預設值／排程器變更**必跑** |

無法指令碼化的手動項目在下方各節（較大版本的 ZAP 掃描、UI 變更目視、閱讀實際
通知內容、對客戶文件）。六層全部 `ALL PASS` 加上下方手動節次完成＝可出貨。

## 自動化測試（約 485 筆）

### 單元測試

| # | 測試檔 | 筆數 | 覆蓋範圍 |
|---|---|---|---|
| 1 | `test_audit.py` | 28 | 稽核解析器（帳號解碼、分類、敏感判定、噪音過濾、syslog/JSON 解析、process_raw_entry）、設定預設/自訂/YAML/缺欄位/無區段、DB 寫入/列表/統計、token 解析、獨立稽核保留期限清理、清理 fallback、通知事件 |
| 2 | `test_sanitize.py` | 10 | 密碼/Token/URL/JSON/Basic Auth/Bearer 脫敏、截斷、無誤殺 |
| 3 | `test_local_admin.py` | 9 | 舊版雜湊（SHA256）仍可使用、帳號必須 `localadmin`、Graylog 拒絕不 fallback、Graylog 離線有/無 hash、向下相容 |
| 4 | `test_upgrade_script.py` | 9 | upgrade.sh 存在 + 5 步驟、root 檢查、版本顯示、README 引用、systemd 預設=Yes、git clone sudo、retention_days 遷移、op_audit retention_days 預設值 |
| 5 | `test_repo_structure.py` | 8 | pyproject.toml 在根目錄、無 src/ 目錄、deploy 檔案、README/CHANGELOG/CONFIG 存在、版號同步、github/glogarch 與 source 一致 |
| 6 | `test_bulk_import.py` | 7 | 保留欄位剝除、deflector alias、stream 改寫、marker 欄位、dedup id/none |
| 7 | `test_notify_format.py` | 23 | 狀態 emoji（✅/⚠️/❌）、每行一項、URL 縮短、en/zh-TW key 一致、依顯示寬度對齊、全形冒號、Telegram HTML 跳脫、溢出時間本地化 |
| 8 | `test_notify_test_endpoint.py` | 8 | Discord/Slack/Teams/Telegram/Nextcloud Talk/Zulip/Email 送出函式參數、共用的管道清單正確呼叫每個管道 |
| 9 | `test_field_schema.py` | 6 | 純 JSON 通過、zlib 壓縮 round-trip、None/損毀處理、DB 儲存+讀取 |
| 10 | `test_multi_server.py` | 6 | 多伺服器設定、依名稱取得伺服器、排程器讀取伺服器、UI 伺服器選擇器、JS 儲存/載入伺服器 |
| 11 | `test_database_datetime.py` | 5 | naive/UTC/+08:00 round-trip、None 通過、offset 字串解析 |
| 12 | `test_import_lock.py` | 5 | 取得/衝突/釋放/錯誤 owner/重複取得 |
| 13 | `test_db_rebuild.py` | 19 | dry-run、實際重建、跳過已存在、備份、清理舊備份；串流寫入的歸檔筆數與大小、中途截斷的檔案、複製回來的檔案、無紀錄的檔案 |
| 14 | `test_preflight_conflicts.py` | 4 | intra-archive conflict、cross-conflict 實際 mapping、string-only 不 pin、混合場景 |
| 15 | `test_config.py` | 4 | 預設值、搜尋路徑 `/etc/jt-glogarch/`、檔案載入、WebConfig localadmin |
| 16 | `test_upgrade.py` | 4 | 舊 DB 自動升級、舊 config 向下相容、歸檔升級後保留、DB 備份有效性 |
| 17 | `test_api_error_handling.py` | 4 | Graylog API 401/502/連線失敗的錯誤處理（/api/index-sets 與 /api/streams） |
| 18 | `test_cli_commands.py` | 4 | 16 個指令全註冊、hash-password help、root 警告邏輯 |
| 19 | `test_cleanup_race.py` | 3 | 寬限常數 = 600 秒、新檔跳過、舊檔不跳過 |
| 20 | `test_storage_ownership.py` | 3 | root chown 修復、非 root 報錯、限定 base_path 以下 |
| 21 | `test_health_endpoint.py` | 2 | 回應結構（status/version/checks/issues）、公開路徑（免認證） |
| 22 | `test_recent_fixes.py` | 11 | 通知時間戳本地時區、測試端點時區、保留預設 3 年、Data Node 偵測/警告 i18n/匯入 modal/匯出模式、排程 OpenSearch 顯示、設定範例保留天數、Discord/測試端點正確參數 |
| 23 | `test_opensearch_client.py` | 1 | `_doc` 排序 tiebreaker（非 `_id` — circuit breaker 修正） |

### 整合測試

| # | 測試檔 | 筆數 | 覆蓋範圍 |
|---|---|---|---|
| 24 | `test_integration.py` | 6 | 匯入前檢查會讀取目標 OpenSearch 的實際欄位對應（使用預設回應，不連線到實際叢集）、zlib schema 完整 preflight 流程、timezone dedup/retention/coverage-ratio 正確性、歸檔寫入→SHA256→讀回完整性 |

---

## 發版前手動檢查清單

自動化測試全數通過後執行：

### 版本一致性

- [ ] `glogarch/__init__.py` 已更新版號
- [ ] `scripts/check-version.sh` 通過
- [ ] README 標題：`# jt-glogarch vX.Y.Z`（EN + zh_TW 兩份）
- [ ] README badge：`version-X.Y.Z-green`（兩份）
- [ ] CHANGELOG 有新版本 entry（EN + zh_TW 兩份）
- [ ] `CLAUDE.md` 版號已更新

### GitHub Repo 結構

- [ ] `github/pyproject.toml` 在根目錄（不在 `src/` 裡）
- [ ] `github/glogarch/` 在根目錄（不在 `src/` 裡）
- [ ] `github/glogarch/__init__.py` 版號與 source 一致
- [ ] 沒有 `github/src/` 目錄

### 文件

- [ ] 新功能已寫入 README（EN + zh_TW 兩份）
- [ ] CONFIG.md / CONFIG-zh_TW.md 已更新（若有新增設定欄位）
- [ ] AUDIT-OPERATIONS.md / AUDIT-OPERATIONS-zh_TW.md 已更新（若有新增操作類型）
- [ ] zh_TW 無半形逗號（CJK 語境內）
- [ ] zh_TW 無半形冒號/分號（CJK 語境內）
- [ ] zh_TW 使用台灣繁體中文用語
- [ ] README 升級說明是最新的
- [ ] **授權標示一致** —— `LICENSE` 為 GNU AGPL v3 官方逐字原文（標題＋第 13 條
      「Remote Network Interaction」＋版權宣告），且所有引用一致：`pyproject.toml`
      （`license = "AGPL-3.0-or-later"`）、兩份 README 的徽章／標頭／頁尾、以及兩個
      文件頁面（en／zh-TW）。`THIRD-PARTY-LICENSES.md` 中相依套件的授權維持原條款（v1.13.84）

### 部署驗證

- [ ] `pip install --force-reinstall --no-deps /opt/jt-glogarch` 成功
- [ ] `systemctl restart jt-glogarch` — 服務啟動
- [ ] `curl -sk https://localhost:8990/api/health` 回傳新版號 + healthy
- [ ] 登入頁面顯示正確版號
- [ ] `/openapi.json` 顯示正確版號
- [ ] 部署到 .36 staging — health 回傳新版號

### 歸檔往返 — 每次發布必跑

對真實的 Graylog + OpenSearch 跑完整的端對端歸檔流程（需要 `GELF_PORT` 上有 GELF TCP
input；使用 `/tmp` 下的暫時設定／資料庫，不影響正式服務）：

```bash
GL_PASS='<graylog-admin-密碼>' bash scripts/e2e-archive-test.sh
```

- [ ] **[1] Graylog log 歸檔（API 模式）** — 匯出產生歸檔檔案
- [ ] **[2] OpenSearch 歸檔（OpenSearch 直連模式）** — 匯出產生歸檔檔案（指令碼會先
      cycle deflector 讓寫入中的索引封存；OpenSearch 直連匯出一律略過使用中的寫入索引）
- [ ] **[3] 從歸檔以 GELF 匯回 Graylog TCP input** — 匯入回報 `Messages sent: N`
      （N>0）且 **0 indexer failures**（合規通過）
- [ ] **[4] OpenSearch Bulk 匯入** — 文件確實寫入 OpenSearch。Bulk 完全繞過 Graylog，
      因此 [3] 並未涵蓋。指令碼**不可**預先建立索引：建立索引是產品本身的職責，
      而錯誤正是藏在那裡
- [ ] **[5] 重新匯出的重複資料刪除** — 對已歸檔時間重新匯出會新增 **0** 筆，但被刻意
      挖掉的缺口會**剛好補回一次**
- [ ] **[6] 歸檔檔案被刪除** — `verify` 會回報檔案遺失，下一次匯出會剛好重新歸檔該區間
- [ ] **[7] 清除目標索引集合後再匯入** — 清除後只剩**一個空的**索引，內建的 `gl-*` 索引集合
      永遠不會被列出，且之後的匯入仍能成功（會讓目標無法寫入的清除，比不清除更糟）
- [ ] 指令碼印出 `RESULT: ALL PASS`

> **必須在 Graylog 主機上執行。** `GL_URL`／`OS_URL` 預設為 `localhost`，GELF 種子資料
> 也是連到 `127.0.0.1`；從其他機器執行會立刻失敗並出現 `ConnectionRefusedError` ／
> `FAIL: seed not indexed`。只有在同時具備通往 GELF 連接埠的路由時，才可覆寫
> `GL_URL`／`OS_URL`。

> 註：在 Asia/Taipei 系統上，重新匯入的訊息會比執行當下早約 8 小時（naive-Taipei 對 UTC
> 的時間戳位移——見 CLAUDE.md「Restore / Re-import」）；指令碼以 24 小時範圍計數，並以
> 匯入器自身的 0 indexer failures 對帳為準，而非最近 1 小時的計數。

### 行為稽核

- [ ] `op_audit.enabled: true` — listener 在 port 8991 啟動，稽核頁面顯示「監聽中」
- [ ] `op_audit.enabled: false` — listener 不啟動，稽核頁面顯示停用
- [ ] config 沒有 `op_audit` 區段 — 使用所有預設值（啟用、port 8991、保留 180 天）
- [ ] config 有 `op_audit` 但缺 `retention_days` — fallback 到預設 180 天
- [ ] `op_audit.retention_days` 獨立控制稽核記錄清理，與歸檔保留期限分開
- [ ] 即使無歸檔可清理，cleanup 仍執行稽核記錄清理
- [ ] `upgrade.sh` 在 config.yaml 缺少 `op_audit` 時自動加入完整區塊
- [ ] `upgrade.sh` 在已有 `op_audit` 但缺 `retention_days` 時自動補上
- [ ] nginx syslog 收到 → 稽核記錄出現在 Web UI
- [ ] 來自非允許 IP 的 syslog → 拒絕並產生 warning log
- [ ] 帳號正確解析（Basic Auth、Token、Session、Cookie）
- [ ] 項目名稱顯示人類可讀的資源名稱（非原始 ID）
- [ ] 敏感操作觸發通知警報
- [ ] **巢狀 URI 要以巢狀資源命名，而非其上層**
      （`tests/test_audit_operation_labels.py`）——建立 API token 是
      `user.token_create` 而非 `user.modify`；刪除串流規則是 `stream_rule.delete`
      而非 `stream.delete`。白名單由細到粗排序，操作名稱由它決定，而不是由寬鬆的
      敏感樣式清單決定
- [ ] **每一條敏感樣式都要有一個能寫進資料庫的範例請求**——白名單沒有保留的樣式，
      只會示警而不留任何紀錄
- [ ] token 的項目名稱要指出是哪一把（`local:admin / token 'backup-tool'`），以 token
      值刪除時不得顯示祕密的任何片段
- [ ] Graylog 正常運作但超過 10 分鐘未收到 syslog → 心跳警報
- [ ] 篩選下拉選單顯示正確語言標籤（Method/Status 對 方法/狀態碼）

### 客戶安裝 / 升級模擬

- [ ] 複製 `github/` 到暫存目錄 → `pip install` 成功
- [ ] `deploy/install.sh` 路徑正確、systemd 預設 = Yes
- [ ] `deploy/upgrade.sh` 可正常執行（db-backup → git pull → install → restart → verify）
- [ ] **上游歷史被改寫時不能擋住升級** —— 已發布的歷史一旦被強制推送，既有的 clone
      都會與遠端分岔，`git pull --ff-only` 必定失敗。`upgrade.sh` 要能判斷「同時領先又
      落後」並說明原因，把安裝重設到 `origin`；若失敗原因不是歷史分岔，仍必須明確中止
      升級（`tests/test_upgrade_divergence.py` 會把出貨指令碼裡的復原區塊，對一組真正
      分岔的儲存庫實際執行）
- [ ] **DB 備份確實產出檔案** —— 升級後 `/var/backups/jt-glogarch/` 會多一個新的
      `jt-glogarch-*.db` 快照。偵測指令曾在 root 的工作目錄下執行、對 `./config.yaml`
      拋 `PermissionError`，於是**無聲略過備份**卻印出看似正常的「not available」
      （v1.13.82）。`test_upgrade_script.py` 已釘住偵測必須在 `$INSTALL_DIR` 下執行。

**離線（air-gapped）安裝／升級（v1.14.5）** —— 靜態檢查在
`test_static_sweeps.py::test_offline_bundle_can_do_a_first_install` 與
`::test_report_engine_install_is_verified_not_assumed`；人工驗證必須在真的把網路
封掉的 VM 上做（不是「我們沒有用到網路」而已）。

- [ ] **離線套件能安裝到從未連過網的主機** —— `bash scripts/build-offline-bundle.sh`
      建置後把 tarball 搬到一台沒有 jt-glogarch、也連不到 PyPI 的主機，執行
      `sudo bash install-offline.sh`，接著 `systemctl enable --now jt-glogarch`
      並開啟 `/setup`。*v1.14.5 之前這件事做不到：離線套件只能升級曾經連過網的
      主機。*
- [ ] **兩支離線指令碼不會互相越權** —— 在全新主機上執行 `upgrade-offline.sh` 會
      指向 `install-offline.sh` 而不是就此中止；在已安裝的主機上執行
      `install-offline.sh` 會拒絕並導向升級指令碼（只有升級指令碼會先備份資料庫）。
- [ ] **pip 真的完全不碰網路** —— 移除預設路由後再安裝一次。`--no-index` 是明確
      指定的；一旦退回 PyPI，會卡上好幾分鐘才失敗。
- [ ] **Python 次版本不符會在動任何檔案之前就擋下** —— 把 `cp310` 套件放到
      Python 3.12 主機上，必須明確指出版本不符而中止，而不是安裝到一半才丟出
      編譯 wheel 的 ImportError。
- [ ] **算繪引擎是驗證過的，不是假設的** —— 每支安裝指令碼都會執行
      `verify_report_engine`，以 `jt-glogarch` 身分實際啟動 Chromium 並產出 PDF。
      在缺少作業系統函式庫的主機上，必須印出（由 `ldd` 取得的）缺少的 `lib*.so`
      名稱，結尾摘要必須說明 PDF 報表無法運作，同時說明歸檔與還原不受影響。
      *tarball 帶不動那些函式庫，離線模式又跳過 `playwright install-deps`，
      「裝好了」與「能用」是兩回事；過去升級會回報成功，幾小時後的排程報表才失敗。*
- [ ] **吞掉什麼就記錄什麼** —— 任何新增 `except` 的變更之後，執行
      `test_silent_except_count_only_goes_down`（預算 15，只能往下降）與
      `test_remaining_silent_excepts_are_narrow`（任何位置都不得再出現什麼都不做的
      廣泛 `except`）。*記錄裡看不到的降級，就是沒有人能診斷的降級。*

### 安全性——Bandit 原始碼掃描（每次發版，自動執行）

由 `run-tests.sh` 執行；ZAP 是動態掃描，本質上看不到下列任何一項。

- [ ] `bash scripts/bandit-scan.sh` 印出 `Bandit: OK` —— **HIGH 與 MEDIUM 必須為零**。
      修掉，或在該行標注 `# nosec <IDs> - <為何安全>`；絕不整條規則關掉，否則
      下一個真的問題就看不見了
- [ ] LOW 棘輪（預算 8）沒有變大。它**刻意排除** B110/B112：`try/except/pass`
      由 `tests/test_static_sweeps.py` 及其自身預算負責——同一個決定有兩套規則，
      正是關卡之間開始互相矛盾的起點
- [ ] **沒有任何呼叫寫死 `verify=False`**（`tests/test_tls_verify.py`，以 AST 檢查）。
      *曾有 7 處這樣寫，導致開啟 `verify_ssl` 的操作者在大部分路徑有驗證、在這幾處
      卻無聲地沒有——其中好幾條會傳送憑證（v1.13.91）。*
- [ ] **httpx 信任的憑證包是最新的**（`tests/test_tls_trust.py`）：兩份 `pyproject.toml` 都保留
      `certifi >= 2026.10.19`，且已安裝的憑證包不含「emSign ECC Root CA - G3」（GHSA-6q48-6c7w-9gw2）。
      httpx 讀的是 certifi，不是作業系統的憑證庫——只更新系統的 `ca-certificates`，通知管道仍然暴露。
      升級路徑：在裝有舊版 certifi 的主機上，`upgrade.sh` 跑完後必須是 2026.10.19 以上
      （由它的 `[report]` 相依套件步驟套用下限）
- [ ] 若調高預算或新增 `# nosec`，必須在 commit 訊息中說明理由

### 破壞性操作——清除目標索引集合（v1.13.66）

任何會**刪除客戶資料**的功能，每次發版都必須重新驗證；這裡的回歸是客戶無法自行復原的。

- [ ] 匯入對話框 →「匯入前清除目標索引」預設為**摺疊**狀態
- [ ] 「載入索引集合」會列出目標的索引集合，且索引數與容量**不為 0**（若為 0 代表回應
      結構已變更；此時清除操作看起來會像是無害的空動作）
- [ ] 預設已選取目標的**預設索引集合**
- [ ] Graylog 內建索引集合（`gl-events`、`gl-system-events`）**不會列出**，即使直接
      以其 ID 呼叫 API 也會被拒絕
- [ ] 輸入錯誤的前置碼時，前端與後端（`confirm`）都會拒絕
- [ ] 清除後：該索引集合只剩**一個**索引，且是**全新的空白寫入索引**——目標仍可寫入
- [ ] 之後對已清除的索引集合進行匯入會成功（這正是此功能的目的：舊資料留下的錯誤
      欄位型別對應已經消失）
- [ ] 操作稽核中出現 `graylog_index_set_cleared`，並記錄前置碼、索引數與釋出容量
- [ ] jt-glogarch 自身的歸檔未受影響（歸檔列表不變）

- [ ] **標題絕不低報查詢範圍** —— 當 widget 的資料範圍小於查詢範圍時，兩者都要
      顯示（例如「最近 6 天（…）⚠ 查詢範圍為最近 90 天，此區間內僅有以上時段有
      資料」）。90 天的報表若只標「最近 6 天」，等於讓查詢範圍本身從頁面上消失
      （v1.13.86）
- [ ] **每個表格都標示總筆數** —— 未截斷顯示「共 12 筆」，截斷顯示「顯示前 40 筆，
      共 128 筆」。讀者不該自己一筆一筆數，且截斷的表格必須說明它是什麼的子集
- [ ] **長區間報表執行中要看得到進度** —— 產生最近 90 天的報表，觀察作業歷程與
      側邊欄：每完成一段切片，進度條就要往前（`3 / 13`），不可以在 PDF 產出前
      一直停在 0%。也不可以在檔案還沒產生前就顯示 100%（算繪發生在最後一段之後）。
      十幾段查詢要跑好幾分鐘，凍結的 0% 會被當成當機，客戶就把正常執行中的作業
      取消掉了（v1.13.88）。單元測試：`tests/test_report_progress.py`

### 大範圍報表——影響報表的變更必測

對線上 Graylog 執行 `GL_PASS=<pw> python3 scripts/report-bigrange-test.py [GL_URL]`
——必須印出 `RESULT: ALL PASS`。指令碼會建立（並刪除）一個拋棄式儀表板，內含
此機制必須處理的兩種 widget 形態。

為什麼單元測試不夠：這支指令碼能攔到的兩個 bug 都是**線上 schema 不符**——搜尋
定義的間隔寫成 `{"timeunit":"5m"}`、序列寫成 `{"type":"count"}`（而非 widget 設定
的 `{"value":5,"unit":"minutes"}`／`{"function":"count()"}`），因此粗化與切片各自
無聲地從未觸發，所有單元測試卻都是綠的；而天真的「切片＝未切片」比對也會通過，
因為兩次其實都沒切片。

- [ ] 粗化有觸發——固定 5 分鐘的時間圖說明標註「時間間隔已由 5 分鐘調整為 6 小時」
- [ ] avg widget 帶有「無法分段合併」說明（平均值／不重複計數／百分位數**絕不**拼接）
- [ ] 切片 90 天的筆數總計與未切片對照組完全相等
- [ ] 章節能渲染成真實 PDF（需渲染引擎）
- [ ] 記錄中同時出現 `coarsened wide-range intervals` 與 `wide-window slicing done`
      ——若兩個機制都沒啟動，數字相等本身不能證明任何事

### UI 操作——實際點擊驗證（本版有變更的 UI 操作必測）

同一個功能連續三個 bug，都通過了比使用者體驗低一層的檢查：端點回 500 但單元測試
直接呼叫類別；下拉畫面空白但 `<option>` 元素存在；取消按鈕死掉（`customConfirm`
未定義——語法合法、無處定義）但 API、旗標與所有單元測試都正常。規則：
**在使用者看到的那一層，驗證使用者實際的操作。**

- [ ] 本版**有變更**的每個 UI 操作，都在真實瀏覽器對線上實例實際點擊過——
      不能只斷言標記／`<option>`／路由
- [ ] `UI_URL=... UI_USER=... UI_PASS=... GL_HOST=... GL_PASS=...
      python3 scripts/ui-cancel-test.py` 必須印出 `RESULT: ALL PASS`
      （確認視窗開啟、作業停止、狀態記為 `cancelled` 而非 `completed`）。
      凡動到匯入／取消／作業狀態路徑皆必跑
- [ ] 動到任何通知路徑：閱讀**實際產生的訊息**——使用者主動取消必須以「已取消」
      通知，絕不能是「完成（有錯誤）」

- [ ] **排程匯出可被取消，且取消會釋放鎖** —— `tests/test_export_cancel_registry.py`
      通過。取消原本只靠 `progress_callback` 拋例外實作，而排程從不提供該回呼：
      該次執行會繼續跑並持續持有 per-server 鎖，之後每晚的執行都以「Previous
      export still holds lock」被跳過——歸檔停擺約 4 週，卻只有 info 等級的記錄
      （v1.13.87）
- [ ] **對忙碌中的伺服器手動匯出，必須被明確拒絕** —— `POST /api/export` 回 409
      並帶 `export_already_running`，而不是 200「已開始」。*作業列是在 exporter
      內部、鎖之後才寫的，因此被拒絕的執行完全沒留下任何一列，失敗只存在於作業
      歷程從不讀取的記憶體清單裡——有客戶按下立即執行、被告知已開始，然後到處都
      找不到它（v1.13.92）。*
- [ ] **任何在 exporter 寫下自己那一列之前發生的失敗，仍要出現在作業歷程** ——
      失敗列、已清洗的原因、正確的 `source`。涵蓋鎖被佔用、磁碟滿、伺服器連不上。
      單元測試：`tests/test_export_busy_visibility.py`
### 稽核覆蓋率（每次發版）

- [ ] **每一條會改變狀態的路由都要留下稽核記錄** —— `tests/test_audit_coverage.py`
      會走過所有路由；真正不改變任何東西的 POST／DELETE 必須列入 READ_ONLY_POSTS
      **並寫明理由**。*盤點發現 43 條中有 18 條沒有稽核，包含會**刪除歸檔檔案**的
      `POST /cleanup` —— 單筆刪除有稽核，依保留期整批刪除反而沒有（v1.14.0）。*
- [ ] **特別確認破壞性的那幾條**：清理、刪除歸檔、清除索引集合、刪除伺服器／排程／報表
- [ ] **本系統自身的記錄要能在介面上看到** —— 行為稽核 →「jt-glogarch 操作」，
      可篩選、可分頁。*這些記錄從第一版就在寫，卻沒有任何介面；唯一的讀取方式是
      直接開 SQLite 檔案。*
- [ ] 該分頁要隱藏 Graylog 的統計卡片 —— 那是 Graylog 的操作次數，留著會被讀成
      本系統的操作次數

### 搜尋的資安

- [ ] **XSS：歸檔內容本身就是攻擊者可控的。** 任何人只要能送一筆 log 進客戶的
      Graylog，那段文字就會進入我們的歸檔並被算繪到這個頁面。測試載荷須包含
      `<script>`、`<img onerror>`、`<svg onload>`、`</td></tr>` 跳脫表格，
      以及把載荷放在**欄位名稱**與**歸檔檔名**上：全部必須以純文字呈現，不得執行。
- [ ] 欄位／伺服器／串流的值皆為綁定 SQL 參數；沒有任何使用者提供的路徑會到達
      檔案系統（歸檔路徑一律來自資料庫列）
- [ ] 所有 `/api/search*` 端點在未登入時皆回 401
- [ ] 每頁筆數有上下限、保留命中數有上限、同時存活的搜尋會被清理

### 預設提供的 mcp_graylog 工具

- [ ] **`MCPG_DEFAULT` 裡每個 mcp_graylog 工具回答 24 小時的問題時，都不會一頁一頁讀取記錄**
      （在約 40 萬筆記錄的拋棄式 Graylog 上量：時間、請求次數、總數與 `/api/search/aggregate` 比對）。
      會翻頁讀記錄的工具留在 `MCPG_OPTIONAL`
      （`tests/test_ai.py::test_the_aggregating_mcp_graylog_statistics_tools_are_on_by_default`）。
- [ ] **單次 mcp_graylog 呼叫到 `MCPG_CALL_SEC` 會停止**，並釋放共用的鎖
      （`tests/test_ai.py::test_one_mcp_graylog_call_is_stopped_at_its_time_limit`）。
- [ ] 換新版 mcp_graylog 時，先重量選用工具，再決定要不要移動。

### 圖表要用實際會遇到的資料量畫

- [ ] **頁面上每一個圖表都要吃過真實資料的極端值**（`tests/test_chart_extremes.py`，在 node 執行
      `app.js`、`overview.js`、`ai_export.js` 真正的繪圖程式）：只有 1 筆、全部是 0、數值大到 10^15、
      每列時間都相同、一個站台可能有的最長期間（歸檔時間軸測到 20,500 天，也就是有一筆 1970 年的歸檔）、
      圖表能接受的最多點數。每張圖都要：屬性裡沒有 NaN、Infinity、undefined；寬、高、半徑沒有負值；
      每筆資料都有一個記號；每個記號都在圖內；不會丟出例外。目前涵蓋：儀表板小走勢圖（線與長條）、
      歸檔時間軸、系統記錄的每日操作、資安總覽、智慧問答的時間軸（區間、事件、數列）。
      *一個有 3,091 天歸檔的站台，歸檔時間軸整條空白（1.41.4 修正）：每根長條扣掉固定的 0.3，
      超過 2,667 天後寬度全是負值。小長條圖也是同一類問題：每根至少 1 單位寬，超過約 100 根時，
      最新的長條被擠出圖外。*
- [ ] **智慧問答的關係圖（網路行為、處理程序樹）也要測極端情況**（`tests/test_graph_extremes.py`，
      用模擬的 SVG DOM 執行 `ai_graph.js` 真正的繪圖程式）：只有 1 個節點、一個節點有 149 個子節點或
      149 個來源、比頁面欄數上限更長的鏈、循環、自己連到自己、連線指向清單裡沒有的節點、
      次數為 0 和 10^15。每張圖都要：不會丟出例外；沒有 NaN、Infinity、undefined；沒有負的尺寸；
      每個節點剛好一張卡片，卡片不互相重疊；起始畫面有大小。
- [ ] **新增圖表時，同一版就要在這支測試加上它和它的極端情況。**
- [ ] 改過圖表後，要用測試裡最大的資料量在瀏覽器實際看一次（用模擬資料的頁面即可），
      不能只看寫程式時用的資料量。

### 記錄搜尋（歸檔清單頁）

- [ ] **沒有時間範圍就不能搜尋，而且要在兩層都擋** —— 按鈕是真的 `disabled`
      （不是只有寫著），且 `POST /api/search` 對缺範圍、只有半邊、或無法解析的
      範圍一律回 400。*範圍是唯一的索引；沒有它就是掃描整個語料庫——在真實機器上
      是 173 GB、10.6 億筆。* 提示文字要指名該用哪個控制項（「在上方的歸檔時間軸
      拖曳」）。
- [ ] **搜尋前就要說出代價** —— `/api/search/plan` 顯示歸檔數、記錄數與預估時間，
      而且為此不開啟任何歸檔檔案
- [ ] **預篩絕不可少選** —— 含 JSON 跳脫字元（`"` `\`）的關鍵字要跳過位元組掃描，
      讀不到的歸檔要當成候選。*被跳過的歸檔就是無聲遺漏的結果，與「本來就沒有」
      無法分辨。*
- [ ] **「載入更多」是接續，不是重跑** —— 跨頁時每一筆命中恰好出現一次、不遺漏，
      且已掃過的歸檔不會重開。`has_more: false` 代表這個範圍真的掃完了。
- [ ] **每頁 50／100／200／500／1000 要真的生效** —— 選 50 就回 50 筆
- [ ] **過長的記錄要明確截斷，不能被裁切** —— 4,000 字的 syslog 顯示約 320 字
      加上「…」，絕不能出現中間無聲少掉一段的行
- [ ] **OpenSearch 直連掃描若讀到的筆數少於索引宣稱的，該索引必須失敗** —— 不可
      回報成功。`iter_index_docs` 會以掃描前的 `_count` 對帳，短少即拋出
      `IncompleteIndexScan`。*游標是 `(timestamp, _doc)`，而 `_doc` 只在 shard
      內唯一，所以多 shard 索引的分頁邊界可能排除一筆從未被回傳的記錄——而已寫出
      的區塊又被記錄為涵蓋該時段，缺口會被重複資料刪除邏輯在之後每次執行都藏起來。
      正式環境的索引是 4 個 shard，e2e 叢集只有 1 個，這就是為什麼任何資料路徑
      測試都不可能抓到它。*
- [ ] **取消匯出絕不可記錄不完整的小時** —— `test_export_cancel_paths.py`（執行期
      測試，兩個真實匯出器搭配假後端）：只靠旗標在索引中途取消，只會記錄**完整**的小時
      （`..._never_records_a_partial_hour`），而下一次執行會把被丟棄的小時完整補回
      （`..._resumes_from_the_discarded_hour`）。*`break` 跳出後落到「關閉最後一個
      writer」，把掃到一半的小時蓋成完整；重複資料刪除從此把它的尾段藏起來。排程執行
      必走這條路。*
- [ ] **每一條取消路徑都以 CANCELLED 結束，絕不是 COMPLETED 或 FAILED** —— 同一個
      檔案：旗標路徑（排程）、回呼路徑（Web UI）、Phase A 重複資料刪除迴圈、API chunk 中途、
      反壓暫停（`test_backpressure_pause_honours_cancel`）。任何一條都不送錯誤通知。
      人工：在作業顯示「已暫停——來源負載過高」時按取消，確認一個暫停 tick 內就停，而
      不是 30 分鐘。
- [ ] **取消的作業列要誠實** —— `messages_done` = 磁碟上的實際數、`messages_total`
      保留計畫分母、`progress_pct` 停在中斷處（不是 100）、沒有「Covered all N index
      set(s)」也沒有綠色涵蓋徽章、備註說明進行中的小時已丟棄。匯出頁面顯示「已由使用者
      取消（N 筆）」而不是「已完成！」。發版指令碼：`scripts/ui-cancel-test.py` 現在會
      真的取消一個 OpenSearch 直連**匯出**（不只匯入）並斷言以上全部。
- [ ] **取消與反壓絕不可被回報成資料遺失** —— 中途跳出掃描會關閉產生器，對帳
      因此不可執行。使用者按下取消，不該被告知歸檔掉了資料。
- [ ] **在繁忙叢集上要限制時窗** —— `E2E_WINDOW_HOURS=2 bash
      scripts/e2e-archive-test.sh` 會把 `--days 1/3` 的匯出換成固定時窗。
      *每小時吞吐約 950 萬筆的正式 Graylog，`--days 3` 等於數千萬筆與數小時的負載。*
- [ ] **不要對正式 Graylog 執行步驟 [3]（GELF 回匯）** —— 它會把歸檔匯回**線上**
      索引集合，在繁忙叢集上等於數十萬筆重複的正式訊息。完整往返屬於測試叢集；
      正式機只跑唯讀與使用獨立索引的步驟。
- [ ] **4 分片索引必須被完整掃描** —— e2e 步驟 [8] 會刻意建立一個 4 分片索引，
      每個時間戳放 30 筆文件讓排序鍵在分片之間相撞，並要求全部文件依時間順序
      回傳。*`tests/test_os_shard_scan.py` 會穩定重現該筆數遺失；e2e 這一步存在
      的理由是正式環境有 4 個分片、這座測試叢集只有 1 個，而那正是一個真實的
      掉資料錯誤能藏一輩子的原因。任何新的掃描／游標改動，兩者都必須保留。*
- [ ] **讀取途中被合併的索引，必須完整讀回且每筆只有一次** —— e2e 步驟 [12] 會
      建立 15 個 segment、共用三個毫秒，在第一頁之後強制合併，再比對不重複的記錄數
      （1 個與 4 個分片）。輸出中的 `live` 是舊的讀法：在這裡 30,000 筆少了 666 筆，
      總筆數卻只差 1。結束後不可留下未關閉的 point in time。
      `tests/test_scan_during_merge.py` 涵蓋：point in time 遺失或不支援、短少的小時
      重讀、第二次讀取被取消時保留舊檔案，以及 Graylog API 分頁的同一種情況。
      *筆數相符不代表完整，要比對不重複的記錄。*
- [ ] **發生錯誤時不得移除已完成的歸檔** —— `tests/test_scan_during_merge.py`：索引中有
      兩個小時，寫到第二個小時時磁碟已滿，第一個小時的歸檔必須保留；雜湊值檔案無法
      寫入時歸檔仍保留（新資料旁也不得留下舊的雜湊值檔案）；最後一步寫入失敗的小時，
      要寫進作業結果，並由下一次執行重新讀取。
      *錯誤後的清理只能處理未完成的檔案：檢查兩個檔案之間的那一行失敗時，變數還指向
      哪一個檔案。*
- [ ] **重建後的資料庫必須與遺失前一致** —— e2e 步驟 [13] 在空的資料庫重建，比對檔案、
      記錄筆數與雜湊值；再移走一個歸檔、執行驗證、放回原處並重建一次，該歸檔必須恢復
      可用。`tests/test_db_rebuild.py`。*測試資料必須由真正的寫入器產生：手工製作的歸檔
      在檔頭帶有筆數，實際的歸檔檔頭則是 0。*
- [ ] **Bulk 匯入不得把歸檔讀兩次** —— 總筆數取自資料庫
      （`tests/test_bulk_streaming.py`）。
- [ ] **每個分片請求都要釘住主副本**（`_shards:N|_primary`）—— 只寫 `_shards:N`
      可能在主副本之間輪替，而兩者的 `_doc` 順序不同，等於把要修的錯誤再引回來。
- [ ] **合流後仍維持時間戳遞增** —— 匯出端一旦跨過小時邊界就會關閉並寫入該分塊的
      歸檔記錄，若掃描對每個分片都從頭走一次時間軸，就會去敲已經寫過的分塊。
- [ ] **峰值記憶體不得增加** —— 每個分片同時持有一頁、預抓一頁，因此位元組預算要
      除以 2N。請用寬文件（約 9 KB）驗證：
      `test_bytes_in_flight_stay_within_the_single_page_budget`。
      *那個 500 筆的頁面下限是為「單一游標」設計的，套到每個分片上就無聲地變成
      36 MB 的記憶體下限——而那台機器正是會被 OOM killer 砍掉的那台。*
- [ ] **單分片索引的掃描方式必須與過去完全相同** —— 不發出任何分片請求、沒有新
      行為，小型部署與這座測試叢集都不必為這個修正付出代價。
- [ ] **結果表格的版面不能跑掉**（`ui-sim-test.py`）—— 展開某一筆時，表格寬度與
      記錄欄寬度都不變；展開列的 `colspan` 等於**可見**欄位數；表頭與資料列對
      「有哪些欄位」的認定一致，且可見欄位填滿整個表格寬度。*隱藏欄位是表格的
      屬性，不是每個儲存格的屬性：寫死的 colspan 會讓瀏覽器補出幽靈欄位，逐格
      隱藏則會漏掉之後才新增的每一列。兩者都會把記錄內容擠成 96 px，而且後端
      測試完全看不到。*
- [ ] **展開就顯示全部欄位** —— 不需要再點一次「… 另外 N 個欄位」；欄位極多的
      記錄（1,100 個以上）在自己的區塊內捲動，不會把下方的結果整個推走
- [ ] **下載涵蓋所有分頁，不是只有畫面上那頁** —— CSV 與 JSON Lines 都要回傳該
      時間範圍內全部符合的記錄，且兩者筆數一致。*`limit` 只限制畫面；若匯出也照著
      它走，交出去的只有四分之一的證據，看起來卻像是完整的。*
- [ ] **下載是串流，且每份歸檔只讀一次** —— 最後一筆還沒找到之前，第一筆就已經
      可以取得（不會先把整個檔案做出來）；完整匯出對每份歸檔恰好開啟一次。
      *畫面上的「載入更多」是靠重新解析停住的那份歸檔來接續——點幾次沒問題，
      整份下載就會變成平方級：三次 1,000 筆的分頁分別檢視了 22 萬、53.1 萬、
      46.4 萬筆訊息。改為串流後，一次真實的 4,041 筆匯出從 62 秒降到 35 秒，
      輸出位元組完全相同。*
- [ ] **達到筆數上限要寫在檔案裡** —— CSV 寫入 TRUNCATED 那一列、JSONL 寫入
      `_jt_note` 物件，絕不無聲停止
- [ ] **CSV 在 Excel 開啟要正常** —— 有 UTF-8 BOM，中文不會變亂碼；記錄中的換行
      要留在加引號的欄位內
- [ ] **匯出要有稽核**（`search_exported`）—— 記錄離開歸檔屬於資料輸出，
      資料輸出就要留下記錄
- [ ] **`/search/export` 必須宣告在 `/search/{search_id}` 之前** —— FastAPI 依
      宣告順序比對，帶參數的路由會無聲吃掉字面路由，讓下載收到 404 的 JSON
- [ ] **命中的關鍵字要標示，而且標示要安全** —— 關鍵字要在「記錄」欄與展開的
      完整記錄中標示（「來源」欄不標），欄位條件要連欄位名稱一起標示；內容含有
      `<img src=x onerror=...>` 的記錄必須以**純文字**呈現，且關鍵字仍有標示。
      *醒目提示是用記錄內容組 HTML：先各自跳脫、再插入標記，順序反過來就是 XSS。*
- [ ] **搜尋要讓路給歸檔** —— 匯出或匯入持有鎖時，每份歸檔之間會暫停，並在畫面
      上說明
- [ ] **介面要說明適用範圍** —— 這是掃描而非查詢引擎，需要完整分析請匯回 Graylog
      單元測試：`tests/test_search_engine.py`、`tests/test_search_api.py`

- [ ] **儀表板的統計數值絕不能被裁切** —— UI smoke 會以真實瀏覽器，將算繪後的
      文字寬度與卡片寬度比對，涵蓋數千到 10^18 的量級。*`.stat-card` 為折線圖設了
      overflow:hidden，因此 1,060,702,960 筆被顯示成 `1,060,702,96`（v1.13.93）。
      算繪後的字體寬度，沒有任何 Python 測試量得到——這一項必須用瀏覽器。*
- [ ] **「歸檔涵蓋天數」算的是有歸檔的日數，不是起訖跨度** —— 一筆很舊的零星歸檔
      不能把它拉長，已刪除的歸檔不計入，結束在本地午夜的那一小時算在開始那天，
      中間沒有歸檔的日期要列出。單元測試：`tests/test_archive_day_coverage.py`。
      在 .36 目視：卡片的數值、日期範圍、「其中 N 天沒有歸檔」與滑鼠移上去的日期，
      淺色與深色主題都看。*.36 在 01-01 有一筆歸檔，之後到 02-11 才再有：
      跨度是 307 天，實際有歸檔的是 266 天。*
- [ ] **只有具備允許角色的 Graylog 帳號能登入** —— Reader 帳號（密碼或權杖）被拒並回
      `role_not_allowed`，也拿不到 API 權限；Admin、`*` 權限，以及加進
      `web.allowed_graylog_roles` 的角色可以登入；讀不到角色時拒絕登入；1.18.2 以前的
      session 視為已登出。單元測試：`tests/test_login_roles.py`。實機：拋棄式 Graylog
      6.3 與 7.x，建立 Reader 帳號與權杖（1.18.2 兩個版本都跑過）。
- [ ] **在排程頁儲存的清理保存天數，重新啟動後仍保留** —— 存一個比
      `retention.retention_days` 短的值，重新啟動後頁面仍顯示它。單元測試：
      `tests/test_cleanup_schedule_retention.py`
      （`test_retention_saved_through_the_api_survives_the_startup_reconciliation`）。
      *1.13.57 的升級保護每次啟動都跑，2026-11-03 部署時把 .36 的 150 天改回 1095。*
- [ ] **樣板中不得出現行內 `style="…"`** —— 本應用自己的 `style-src 'self'` CSP
      會拒絕它們（`style-src-attr`），所以它們看起來有套用、實際上毫無作用。曾有
      兩個應該預設隱藏的區塊因此是可見的。靜態掃描：`tests/test_static_sweeps.py`
- [ ] **UI smoke 要帶帳密執行** —— 不帶帳密時，登入後的檢查（設定頁算繪、數值裁切、
      主頁面主控台錯誤）根本不會跑。現在它會印出「登入後檢查未執行」；一個明明略過
      了某一層卻顯示 OK 的關卡，正是上面那個 CSP 錯誤能一直存活的原因。
- [ ] **稽核心跳警告要說出成因** —— 內文帶有每台伺服器的失敗原因，且需連續兩次
      探測失敗才發出。*它原本記在 DEBUG（被 INFO 丟掉），且單次瞬斷就發警告：
      11 分鐘內發出、恢復、再發出，而當下兩台都在 50 毫秒內回應（v1.13.92）。*
      單元測試：`tests/test_audit_heartbeat.py`
- [ ] **讀取設定欄位的輔助函式，必須對「真實模型」測試** —— 絕不用手寫假物件。
      *`verify_for_url` 讀的是 `graylog_servers`（真正的欄位是 `servers`），而假
      物件也用了同一個發明的名字，於是測試跟著錯誤一起通過，功能空轉出貨
      （v1.13.92）。*
- [ ] **只有在工作真的停了才升級告警** —— 連續次數本身不是判斷依據。要看這個鎖
      保護著什麼：完全沒有執行中的匯出 → 鎖殘留，發告警並說明重啟即可清除；
      正在執行且**持續前進** → 正常，記錄進度、絕不告警；正在執行但連續數次都沒有
      前進 → 用專屬訊息說出這件事，並提醒被限流的匯出是刻意暫停、會自行恢復。
      *第一次完整歸檔可能有數十億筆、跑上數週，每天排擠掉排程卻歸檔得好好的。
      只看連續次數就告警，等於告訴這種站台「沒有在歸檔任何資料」，並誘導他們
      取消一個已經跑了 58 小時的作業——說法不實，照做則具破壞性（v1.13.90）。*
      單元測試：`tests/test_schedule_lock_skip.py`
- [ ] **執行中的作業要顯示還要多久** —— 作業歷程與側邊欄依該作業自身平均速率
      顯示剩餘時間推估（`剩餘約 53 天`），訊號不足時不顯示，已完成的作業不顯示。
      *115.8 億筆下的「4% · 58h26m」與當機無從分辨，實際上還要 53 天。*
      單元測試：`tests/test_job_eta.py`

### 大規模下的效能與活性（匯出／匯入／資料庫／輪詢變更適用）

隨**資料總量**（而非工作量）成長的成本，只在客戶規模才會現形：20 萬份歸檔時
`covered_ranges` 每輪 45 秒；5 萬筆作業列時作業歷程輪詢永久占用一顆核心的 7%。
兩者在測試規模下都看不見。

- [ ] `tests/test_perf_covered_ranges.py` 通過（規模模式回歸界限；植入 3 萬份
      合成歸檔）
- [ ] 新增熱路徑查詢：出貨前對 20 萬份合成歸檔的資料庫實測，並把量測數字寫進
      CHANGELOG
- [ ] 任何當作迴圈步長／除數的設定值都必須鉗制
      （`chunk_duration_minutes <= 0` 曾讓匯出永久卡死）
- [ ] 靜態掃描通過（`tests/test_static_sweeps.py`）：未定義名稱、import 遮蔽、
      i18n 雙語＋zh 標點／術語、data-act 處理函式、innerHTML 錯誤字串跳脫、
      無聲 except 棘輪

> 測試機注意：.36 設有**真實**通知管道——在其上跑匯入／匯出測試會寄出真的郵件。
> 請先告知會有測試噪音，或先停用通知管道。

### API 匯出——單一毫秒溢出（v1.13.83／85）

整秒的 syslog 尖峰（`12:23:03.000`，無次秒精度）可讓單一時間戳超過 10000 筆，
超出 Graylog REST 的 offset 上限。此情況必須精確降級：絕不丟失整個 chunk、
也絕不被貼成失敗。

- [ ] `tests/test_export_pagination.py` 通過，含
      `test_overflow_ms_does_not_lose_messages_after_it`（過滿毫秒**之後**的資料仍
      完整匯出——舊程式會刪掉整個 chunk）
- [ ] 單一毫秒溢出被記錄進 `search.truncated_windows`，並落在 `result.truncations`
      而非 `result.errors`
- [ ] `tests/test_notify_format.py` 通過：僅有溢出的執行標題為 `export_overflow`
      （非 `export_err`）、以 `EXPORT_COMPLETE`（非 `ERROR`）送出、內文寫「已歸檔、
      不會重試」——真正的 chunk 失敗仍優先且以錯誤回報
- [ ] **通知要寫出數字**（`test_overflow_notice_states_how_many_were_not_read`、
      `tests/test_overflow_holes.py::test_truncation_record_carries_the_count`）：
      每個時間點那行寫「該毫秒共 N 筆：已保留 10,000，未讀取 M」。Graylog 的 `to` 不含端點——
      計數必須查 `[ms, ms + 1)`；`from == to` 會計得 0，數字就無聲地消失。測試中的假 Graylog
      也必須不含端點（包含端點的版本讓這個問題一直通過）。實機：收到溢出通知時，未讀取的數字
      等於 OpenSearch 對該毫秒的計數減 10,000。標題不得寫「少數」。
- [ ] 測試任何 `notify_*` 路徑：繞過 conftest 的自動靜音——在 import 時抓真函式
      （`_REAL = S.notify_export_complete`）再 patch `send_notification`；對空殼斷言
      會空過
- [ ] **溢出通知要能自己解釋清楚** —— 必須寫出成因（同一毫秒超過 10000 筆，而
      10000 是 API 單次查詢上限）、影響範圍（其餘記錄都已歸檔、本次未失敗、不會
      重試）與該做的事（只針對這些時段改用 OpenSearch Direct 重跑）。客戶看了舊的
      術語開頭寫法，還得回頭問「這什麼意思」。
- [ ] **溢出時間點要同時顯示本地時間與 UTC** —— Graylog 回傳 UTC，操作者卻在自己
      時區的介面重跑；在 Asia/Taipei 只給 `...Z` 會讓他重跑錯誤的八小時，這則通知
      唯一的目的就落空了
- [ ] **通知統計要對齊為一欄** —— 標籤補齊到相同的**顯示寬度**（中日韓字元算兩欄），
      匯出／匯入／清理／驗證四種、中英文皆需；且 zh 內文使用全形冒號
- [ ] **Telegram 內文必須做 HTML 跳脫** —— `parse_mode=HTML` 會把錯誤訊息裡由網址
      縮短產生的字面 `<url>` 當成不支援的標籤，Telegram 回 400，通知就無聲地送不出去
- [ ] 線上（選用）：對單一秒種入 >10000 筆＋之後幾筆，跑 API 匯出，確認「之後」的
      訊息已歸檔、溢出被回報（而非 chunk 失敗）。事後清除種子。

### 溢出的洞（v1.14.8）

- [ ] **對溢出的那個小時執行 OpenSearch Direct，只會抓回缺少的那一毫秒** —— e2e 步驟
      [9]：在同一毫秒灌入 10,500 筆、API 匯出記下溢出、OS Direct 重跑恰好補回 500 筆。
      `tests/test_overflow_holes.py` 釘住 `covered_ranges()` 的洞，以及**兩條**重複資料刪除規則
      都看得到它。*通知給的補救方法過去會被該小時自己的 API 歸檔重複資料刪除掉。*
- [ ] **e2e 等的是寫入索引真的切換，不是等固定秒數。** Graylog 接受輪替要求時就回 204；別名切換之前，
      資料仍在寫入中的索引，OpenSearch Direct 會照設計略過它，步驟 [9] 看到的就是「+0」。這一步也會等
      10,500 筆全部索引完成，失敗時會印出匯出本身的輸出。
- [ ] **執行關卡的指令碼要回傳關卡的結束碼。** `cmd; echo "exit=$?"` 不論 `cmd` 結果如何都回傳 0，
      結尾要寫成 `rc=$?; echo "exit=$rc"; exit $rc`。
- [ ] **溢出通知寫出未讀取的筆數** —— 「（該毫秒共 N 筆：已保留 10,000，未讀取 K）」。
      `test_truncation_record_carries_the_count`。
- [ ] **升級會新增 `archives.overflow_ms`** —— `upgrade-compat-test.sh`（自動遷移；
      可為空、只增不改）。

### 統計報表——ISO 27001 稽核佐證（v1.70.0）

- [ ] `tests/test_report_evidence.py`：三種語言的 key 與參數一致、沒有重複的 key；文字不得宣稱符合標準；計數的
      稽核動作都是產品真的會寫入的；全新站台、使用中的站台、某一部分讀取失敗都能產生報表（讀取失敗要標示，不可
      省略）；對照表的章節編號與內容一致；數字、期間範圍（7 到 366 天、一次性起迄）、截短的清單附上未列出的筆數、
      使用者輸入的文字要跳脫，以及每日圖表在 7、90、366 天的樣子（同一個日期標籤不重複）。
- [ ] `ui-sim-test.py`：新報表預設不勾選；點選後出現天數欄位；輸入 500 會存成 366。
- [ ] 手動（更動這些章節時）：在裝有 PDF 引擎的主機上以三種語言產生報表並逐頁閱讀（沒有被截掉的內容、沒有比頁面
      寬的表格、對照表的章節編號對得上）。

### 統計報表——啟用開關（v1.36.0）

- [ ] `tests/test_reports_enabled.py`（4 項）：開關可停用報表（排程從 scheduler 移除）與重新啟用（重新註冊）、不存在的報表
      回 404、非布林值拒絕、沒有送 `enabled` 的儲存保留原狀態。手動：清單中的開關、標籤跟著變、停用的報表仍可「立即產生」；
      不再顯示 BETA。

### 統計報表——一次性起迄時間（v1.14.9）

- [ ] **「產製」會先開啟一次性範圍對話框**（`ui-sim-test.py`）：兩個 datetime-local
      輸入框、說明文字寫明只用於這一次、取消可關閉。兩欄留空就用報表設定的範圍。
- [ ] **範圍只用於這一次、絕不寫回**（`tests/test_report_adhoc_range.py`）：
      `effective_window()` 覆蓋小工具各自的範圍與對齊午夜，並把**相同**的起迄餵給兩種
      儀表板模式；API 對只填一欄／顛倒／無法解析／超過 400 天的範圍在執行前就回 400；
      事後儲存的 `config_json` 逐位元組相同；作業備註記下該範圍。
- [ ] 人工：以過去某一週為範圍產製一份報表，確認封面期間顯示那一週，再確認報表設定頁
      仍是原本的範圍。

### 日文介面與通知（v1.15.0）

- [ ] **日文翻譯完整且未破壞格式**（`tests/test_i18n_ja.py`）：key 與英文相同、
      保留每個 `{placeholder}` 與 HTML 標籤、沒有繁體中文專用字形、日文旁沒有半形
      `,;!?`；每個頁面的 `#lang-select` 都提供 `i18n.js` 定義的所有語言；排程說明直接
      執行 `cronHuman()` 驗證。
- [ ] **繁中規則只套用在繁中區塊**（`test_static_sweeps.py` 的 `_i18n_spans`）：在
      zh-TW 後面新增語言時，不能被台灣用語／全形標點檢查掃到。
- [ ] **切換後確實顯示日文**（`ui-smoke.py`、`ui-sim-test.py`）：登入頁與側邊欄出現
      假名；每一頁依序切換 zh-TW／ja／en 且沒有 console 錯誤。
- [ ] **日文通知**（`tests/test_notify_ja.py`）：範本 key 與 placeholder 與英文一致；
      實際產生的匯入完成通知為日文。人工：把通知語言設為日本語並送出測試通知。
- [ ] 人工：在 staging 以日文開啟初始設定精靈、登入頁與設定頁——介面框架沒有殘留英文，
      側邊欄沒有文字溢出。
- [ ] **日文 PDF 報表**（`tests/test_report_ja.py`）：每個報表字串表的每個英文 key 都有日文；
      各輔助函式（時間範圍、筆數、資料不完整警告、時間間隔調整說明）實際回傳日文；
      **`glogarch/report/` 裡任何以 `== "zh-TW"` 分支的函式都必須處理 `"ja"`**（防止新字串
      無聲地退回英文）；日文報表使用日文字形；頁首頁尾蓋印在每種語言都只嵌入精簡過的字型（日文 PDF 不可再帶整套 13.7 MB 的 Noto Sans CJK：兩頁要小於 1 MB）；報表表單提供日本語，新報表跟隨介面語言。
- [ ] 人工：在 log4 產生一份日文報表（歸檔摘要＋一個重建的儀表板），將頁面轉成 PNG，
      逐一檢查封面、目錄、表格註記、頁首頁尾與浮水印——沒有退回中文、沒有缺字方塊。

### 作業列表保持最新、取消以即時狀態確認（v1.15.1）

- [ ] **已結束的作業不能取消**（`tests/test_job_cancel_stale_view.py`）：完成／失敗／已取消
      → 409 並附上實際狀態，狀態不變、不留取消旗標；執行中的作業仍可取消；不存在的 ID → 404，
      不留旗標。
- [ ] **列表會自己更新**（`ui-sim-test.py` 第 7 步，導向模擬的 `/api/jobs`）：作業狀態改變時，
      作業歷程會自行更新。
- [ ] **過時的取消會被說明、不會送出**（同一步）：在仍顯示執行中、但伺服器已結束的列上按取消，
      會顯示「已經結束」，而且不會送出取消請求。
- [ ] 人工：用兩個不同帳號、兩個瀏覽器開啟作業歷程，在其中一邊取消一個測試用匯出——另一邊
      不必重新整理，約 5 秒內就顯示已取消。
- [ ] **多管理員防護**（`tests/test_multi_admin_guards.py`）：編輯排程保留 `enabled` 與 `server`；
      該伺服器匯出中時立即執行（匯出）回 409、不留紀錄、不更新上次執行；立即執行（清理／驗證）在
      長期存在的事件迴圈上立即回應、使用「排程」的保存天數、第二次執行回 409；過時的稽核切換回 409
      且不變；被排程／報表使用的伺服器不能刪除；正在匯入的歸檔不能刪除；正有匯入寫入的索引集不能
      清除；排程匯出會發布即時進度。
- [ ] **透過真正的對話框編輯排程**（`ui-sim-test.py` 第 8 步）：停用的測試用排程維持停用並保留
      伺服器。

### Graylog 7 的匯出 heap 保護：GC 指標、控速、暫存的搜尋結果（v1.16.0）

- [ ] **GC 判斷**（`tests/test_health_guard_gc.py`）：健康的 80%～94% 使用率鋸齒、沒有 Full GC
      時，用 GC 指標不會暫停（設為 `health_heap_signal: used` 時會暫停）；發生 Full GC、GC 剛結束
      heap 仍 `>=` 硬上限，或連續兩次 GC 時間 `>=` `health_gc_overhead_pct` 時會暫停；Graylog
      重啟（計數歸零）不會誤觸；沒有 GC 指標時退回使用率判斷；journal 與 buffer 照樣監看。
- [ ] **控速**（同一個檔案）：GC 後 heap 在 `health_pace_start_pct` 以下時每頁不等待，之後線性增加，
      到 `jvm_memory_hard_pct` 時為 `health_pace_max_delay_sec`；OpenSearch 直連或沒有 GC 指標時
      一律不控速；API 匯出每一頁都會呼叫 `guard.pace()`。
- [ ] **因 heap 暫停時會讓 Graylog 釋放過期的搜尋結果**：超過 `health_search_cache_flush_sec` 才送，
      每分鐘最多一次，heap 降下來就恢復；因 journal／buffer 暫停時不送。
- [ ] **對真的 Graylog 測試（.83，絕不用正式環境）**：調低門檻做一次 API 匯出，記錄出現
      `export pacing adjusted`，延遲隨 Graylog 的 GC 後 heap 上升而增加；強制一次因 heap 暫停，
      記錄出現 `asked Graylog to release expired search results searches=8`。
- [ ] **在 staging 實跑一晚**，同時對來源 Graylog 做唯讀 GC 取樣：總耗時和前幾晚比較、各原因的
      暫停次數、沒有因「did not drain」停止、執行期間的 Full GC 次數。

### 熱點加速、GELF 重新連線、反壓停止（v1.16.1）

- [ ] **快速路徑結果完全相同**（`tests/test_fast_paths_equivalence.py`）：固定格式的時間解析和它前面
      的 strptime 迴圈從不產生不同結果（邊界案例加 4,000 筆模糊字串，兩組格式都測）；GELF 與
      OpenSearch 直連的解析結果和舊函式一樣（結尾的 `Z` 照舊當成本機時間、丟出一樣的例外）；欄位型別
      追蹤和 isinstance 判斷鏈相同（含子類別與 2^63）；重複使用的 encoder 輸出和 `json.dumps` 位元組
      完全相同。歸檔 JSON 的空白格式刻意不改，因為記錄搜尋的預先篩選是比對原始位元組。
- [ ] **GELF 送出每一筆都有交代**：沒有異常時全部送達；接收端（獨立 thread）中途重置時，會被偵測到並
      計入 `reconnects`，只會遺失當下還在傳送中的資料；連線已關閉時會丟出錯誤，不會無聲地丟掉寫入。
      對真的 Graylog（.83）：新舊版都送出 30,000 筆、收到 30,000 筆。
- [ ] **重新連線過的 GELF 匯入不會標示為「已驗證」**：0 個索引失敗但有重新連線時，結果與作業紀錄
      都出現「NOT verified」警告；沒有重新連線時仍顯示「Verified at target」。
- [ ] **反壓停止只結束一次**（`tests/test_backpressure_stop.py`）：保護機制丟出 `BackpressureStop`、
      自己不發通知；API 匯出在區段中途停止，不出現「Chunk N failed」，只保留完整的小時；OpenSearch 直連
      停止時不出現「Index X failed」，也不會碰下一個 index；手動執行只通知一次，排程執行交給排程處理；
      排程在 `health_stop_retry_min` 後只重試一次（不是 3 次快速重試）、只通知一次、不多出空的失敗紀錄，
      其他錯誤仍維持快速重試。對真的 Graylog（.83）：強制停止時只暫停一次就結束，並附上「stay archived」
      摘要。

### 伺服器訊息以介面語言顯示（v1.16.2）

- [ ] **經過翻譯，不是原樣顯示**（`tests/test_srv_messages.py`）：每個 `srv_*` 英文句型都存在於後端
      程式碼；繁中／日文保留所有佔位；每個句型都能透過真正的 `i18n.js` 翻成兩種語言；真實的組合備註
      都能翻譯；認不得的文字與英文介面維持不變；`fetchJSON()`、作業備註與初始設定精靈都經過翻譯。
- [ ] **在瀏覽器中**（`ui-sim-test.py` 第 7b 步）：英文的作業備註依介面語言顯示為中文／日文／英文。
- [ ] 新增會顯示給使用者的後端訊息時，在同一次修改中把它的 `srv_*` key 加進三個語言區塊（否則會顯示英文）。
- [ ] **升級會安裝已安裝 Playwright 所需的 Chromium 版本**（`tests/test_report_deps_browser_build.py`）；
      在 Playwright 版本有變的升級之後，staging 上的 `verify_report_engine` 會通過。

### jt-glogarch 底下的作業系統大版本升級（v1.16.3）：修改升級流程時必跑

- [ ] `bash scripts/os-upgrade-sim.sh` 印出 `RESULT: ALL PASS`（docker、ubuntu:24.04，模擬 22.04 → 24.04
      之後執行真正的 `upgrade.sh`：出現 Python 變更說明、資料庫已備份、已為 3.12 重新安裝、服務健康、
      每個排程都已註冊）。
- [ ] `tests/test_os_upgrade_paths.py` 通過；完整測試在目前支援的最新 Ubuntu 的 Python 上也通過（在該容器中執行）。
- [ ] `upgrade.sh` 中任何在重新安裝「之前」執行的新步驟，在已安裝的套件無法載入時（不同的 Python）也要能運作。

### 從作業歷程重試失敗的匯入（v1.16.4）

- [ ] **實際點擊，不是直接呼叫函式**（`ui-sim-test.py` 第 7c 步）：作業歷程 → 重試 → 按下真正的「確定」，
      會在「歸檔清單」頁開啟匯入對話框，並帶入該作業的歸檔、目標與模式。這個對話框只在「歸檔清單」頁的區塊中，
      所以從 v1.13.35 到 v1.16.3，在作業歷程按「確定」都會出錯而沒有反應。
- [ ] **模式依實際送到目標的情況決定**：完全沒匯入 → 用相同模式，並說明不會重複；Bulk 作業 → Bulk（依訊息 id 進行
      重複資料刪除）；已送出訊息的 GELF 作業 → GELF，並警告會重複（GELF 不會帶 `gl2_message_id`，所以任何模式都無法略過已建立索引的訊息）。
- [ ] 任何會開啟「另一頁」範本區塊中對話框的按鈕，都改成先切換到那一頁（`tests/test_retry_import_ui.py`）。

### OS 直連匯出的涵蓋說明與 Graylog 內建 index set（v1.16.5）

- [ ] 排程只選取放記錄的 index set：作業備註沒有 ⚠，並寫明「未包含 Graylog 內建事件索引集合：……」；作業歷程的標籤為綠色（`tests/test_index_set_coverage.py`）。
- [ ] 漏選放記錄的 index set 時，仍顯示「⚠ ……未涵蓋」與黃色標籤。

### 密碼自動完成（v1.16.5）

- [ ] `login.html`／`index.html` 中每個 `type="password"` 欄位與登入表單都有 `autocomplete="off"`（`tests/test_password_autocomplete.py`）。
      可用 `curl -sk https://<host>:8990/login | grep -E '<form|type="password"'` 確認。

### 外觀與樣式（v1.18.0）

全站共用的尺度在 `glogarch/web/static/css/refine.css`，顏色在 `style.css` 開頭的變數。`test_no_select_uses_the_browsers_own_dropdown` 防止原生下拉再次出現。

- [ ] `tests/test_notify_links.py`（16，v1.34.0）：jt-glogarch 網址只能是 http(s) 的主機位址（不含路徑、查詢字串、
      帳密、空白；不超過 200 字元）；設定後每則資安事件與 AI 判斷通知都附上 `/security?incident=<id>` 連結，未設定則不附；
      電子郵件只讓我們自己的連結可點，記錄中的網址絕不變成連結；設定 API 會儲存通知語言（1.34 之前有送出卻沒存）與網址，
      不合格的網址回 400；分析流程會傳入事件 id；`/security?incident=` 會開啟該事件。
- [ ] `tests/test_reports_poll.py`（1，v1.34.0）：「統計報表」頁面透過 `startJobsPoll` 定期更新兩個清單，
      開著報表編輯視窗時不重繪。
- [ ] `tests/test_form_fields.py`（7，v1.34.0）：設定精靈的歸檔路徑可儲存（`path`／`base_path`）；`auth_type: password`
      會清除伺服器原本的 token（沒帶這個欄位的 API 呼叫維持部分更新的行為）；排程只有帶 `server_default` 才會改回預設伺服器，
      只送空的伺服器則維持原值；匯入時輸入的帳號密碼優先於已儲存的 token，所有連線匯入目標的端點都用同一個
      `target_credentials`；資安通知開關在表單上；手動 OS 匯出只有調低時才送出「最近 N 個」。`tests/test_ai.py`：
      網址改變時遮罩的 LLM 金鑰會被清除。
- [ ] `tests/test_sigma_library.py`（v1.34.0 新增）：`version.txt` 有讀取上限（zip 中 20 MB 的 0）；YAML 別名在任何展開前就從
      事件串流拒絕（九層別名炸彈 2 秒內結束）；tags 不是清單、3,000 層的條件不會讓整個規則包停止；不成對的 `|re` 會被拒絕，
      `[(]`／`[]x]`／`[^]x]` 可以接受；重新導向只到 443 埠；下載的整體時限。
- [ ] 檢視後的修正（v1.34.0）：`tests/test_datanode.py`（同時連接兩次不會停住、名稱衝突會被拒絕、CA 更換會重新核發但主機名稱不符不會、
      已連接時拒絕刪除、區塊消失時改用 API）；`tests/test_threat_intel.py`（略過不合理／過大／私有網段、名單驟減時保留舊名單、
      串流下載與時限、索引比對（1,500 個網段 2,000 次比對在 1 秒內）、依上次更新排程）；`tests/test_security_suppress.py`
      （標準形式與 IPv4 對應位址、拒絕對應網段、含「/」的一般對象、只結案涵蓋的事件）；`tests/test_security_digest.py`
      （固定時間且會執行的排程、不合格的排程不影響資安分析、正常需要分析開啟且一天內有成功執行）。
- [ ] MCP 與告警管理的檢視修正（v1.34.0）：`tests/test_ai.py`（輪換假 token 在打到 Graylog 前就被擋下、批次與內容大小上限、
      逐則錯誤、未知伺服器回 400、數字參數依結構描述限制）；`tests/test_alerting.py`（被翻轉的狀態放回一次、未知狀態在寫入前略過、
      失敗的列可以復原、重複 id 移除）。`scripts/e2e-alerting-test.py` 改對 `datanode-stack/up.sh` 的測試用 Graylog 7.2.2 執行
      （.83 無法連線）：2026-11-21 ALL PASS。
- [ ] **手機寬度（1.34）**：`UI_URL=https://<host>:8990 UI_USER=... UI_PASS=... python3 scripts/ui-phone-width-check.py`
      以 390 px 開啟每一頁，必須顯示 ALL PASS（頁面不能比螢幕寬；寬表格在自己的框內捲動）。
- [ ] **每一頁、每個頁籤與對話框（1.46.3）**：`UI_URL=... UI_USER=... UI_PASS=... UI_OUT=<目錄> python3 scripts/ui-sweep.py
      語言 佈景 寬度 1`，en / zh-TW / ja、淺色與深色、1440 與 390 px 各跑一次。它用原始碼的 css/js 畫出線上站台的頁面，
      擋下所有寫入要求，列出被截斷的文字、超出卡片的文字、貼在一起的區塊與對比不足，並儲存每個畫面的截圖。
      截圖必須打開來看：只看清單會漏掉沒對齊的列與不恰當的用字。對正式站台一次只跑一個。
      新增頁面、頁籤或對話框時，要在指令碼的 `V` 清單加一筆。
      `tests/test_phone_layout.py` 確保手機規則位於 `refine.css` 最後。1.18.0 到 1.33 手機版面是壞的
      （選單文字變成直排、頁面寬 600–990 px）。

**人工，每次改樣式後**
- [ ] 每一頁的亮色與暗色，在約 1440 與 1180 像素寬：內容不超過頁面右側內距，數字不被裁切。
- [ ] 分別打開表單、對話框和側邊欄的下拉：清單沒有被切掉。
- [ ] 由程式設定值的下拉（系統設定的匯出模式）顯示正確的值。

### 內容套件頁面（v1.18.0）

**自動**：`tests/test_packs.py`（4 個真實套件、安裝檢查、套件庫、以仿照實測行為的假 Graylog 測試路由，以及發布邊界）。

**下載內容**：`tests/test_pack_guide.py` 涵蓋三種語言的 SOP 文字、從套件讀出的內容、每份 SOP 都有新安裝／舊版升級／解除安裝三段、升級與解除安裝的檢查清單列出這個套件會留下的項目、跳脫處理與 ZIP。`tests/live_packs_check.py` 以真瀏覽器下載，確認 ZIP 內有套件與 SOP。

- [ ] 每種語言各下載一個套件庫的套件：ZIP 內有 `.json` 與一個 `.md`；`.md` 用純文字編輯器開也好讀，有三個段落，升級的檢查清單寫出這個套件的管線、規則前置碼與看板。

**實機，真瀏覽器**：`tests/live_packs_check.py` 在真實 Graylog 上傳、修改、安裝、啟動、解除安裝並刪除一個暫時的 `ZZTEST` 套件，最後確認沒有殘留。它的串流只比對不存在的主機名，規則是 `when false`。要對正式環境執行前先詢問。

**敏感資料與版本**：`tests/test_packs.py` 涵蓋掃描、清除，以及每條離開路徑的拒絕。`tests/live_packs_check.py` 上傳通知裡含 email 的套件，確認到達 Graylog 的內容沒有 email，也確認 6.3 版下載確實經過轉換。

**人工**
- [ ] 沒有地端套件的站台，Jason Tools 頁只列出已公開的套件（Windows Active Directory、Linux 登入與 SSH、Apache HTTP Server、QNAP NAS），每一包都標示為公開，下載內容附有翻譯好的使用說明。`glogarch/jt_library/` 只要出現作者沒同意公開的套件，`tests/test_packs.py` 就會失敗。
- [ ] 開啟含多個看板的套件，逐一對照 Graylog 上每個分頁的版面。
- [ ] 看板預覽：滑鼠停在 widget 上不會出現瀏覽器提示；點一下會開啟本程式的提示框，列出 widget 查詢條件、分頁查詢條件和欄位；查詢文字可以選取，按「複製」會放進剪貼簿；按 Esc、點其他地方、捲動、切換分頁或關閉預覽都會收起。兩種主題、約 1436 px 寬都要看。
- [ ] 把有串流的公開套件分別裝到全新的 Graylog 7（預設 Message Processors 順序）和 Stream Rule Processor 在前的 Graylog：兩種都會解析，其他來源的記錄不會被加上它的欄位。
- [ ] 看板預覽：分頁選擇在滑鼠停住和選取時，兩種主題都看得清楚；圓餅圖和環圈圖的圖例在圖的下方。
- [ ] **隱私關卡（每次發版只要有帶 `glogarch/jt_library/` 就必做）**：`tests/test_pack_privacy_gate.py` 對套件庫每一包執行 `contrib/graylog-parsing/src/pack_privacy_gate.py`，找不到關卡或不公開的拒絕清單就失敗；另餵一個探測套件，確認每一類都還抓得到。所有字串都算（標題、widget 標題、查詢、規則原始碼、串流規則、告警、說明、owner 欄位）：不能有文件用網段以外的位址、MAC、e-mail、站台網域或 URL、憑證，以及站台、主機、帳號、客戶名稱。（1.41.2：在兩個已公開看板的 owner 欄位抓到個人帳號名稱。）
- [ ] **帳號欄位用規則檢查，不靠名單（必做）**：owner、creator_user_id、created_by、last_updated_by、updated_by
      只能是 `admin` 或空白。套件關卡、所有公開的 JSON（`tests/test_published_privacy.py`）、推送閘門（有同意也拒絕）
      三處都檢查。名單只認得已經寫下的名字；
      `tests/test_pack_privacy_gate.py::test_an_account_name_nobody_listed_is_caught_too` 證明名單上沒有的名字也抓得到。
- [ ] **所有公開檔案都要查，不只套件（必做）**：`tests/test_published_privacy.py` 讀 `github/` 底下所有檔案：
      不能有拒絕清單「客戶與案場」段的名稱；e-mail 只能是文件用網域和我們自己的地址；owner 欄位同上。
      `contentpack-guard.py preflight` 每次推送前再查一次客戶名稱。推送閘門本身也會拒絕客戶名稱，
      有同意也一樣：每個檔案的每個新版本、檔名、提交與標籤的訊息都查，後面的提交又刪掉的也算
      （`tests/test_contentpack_guard.py`）。（1.41.7：告警管理頁的搜尋範例和 CHANGELOG
      出現客戶名稱，程式註解的範例和 TEST-RESULTS.md 的測試名稱出現員工 e-mail。）
- [ ] **已公開套件的每個查詢都要指定欄位（必做）**：`tests/test_pack_queries_field_scoped.py`。沒有指定欄位的詞或片語
      會在所有欄位中搜尋；欄位超過 2,048 個時 OpenSearch 會拒絕，元件或告警無聲無息地失效（Graylog 不會顯示通知）。
      要修的是查詢（`message:"..."`、解析出的欄位），不是 OpenSearch 設定。（1.41.7：Proxmox VE 與 Windows AD
      共 84 個查詢；log3/log4 叢集上一條告警連續八天每次執行都失敗。）
- [ ] **重新啟用或修好一條很久沒成功執行的 Graylog 告警時**：Graylog 會一次補跑所有漏掉的時段，每段都發通知。
      要改建一條新的定義（從現在開始），或先關掉通知；不能只改壞掉的告警的查詢就放著。（2026-12-16：幾分鐘內補出 785 個事件。）
- [ ] 截圖和影片這些檢查讀不到：每張新圖加入前都要親自看過，確認沒有人名、位址和客戶資料。
- [ ] **套件庫更新（每次發版）**：contrib 有較新修訂版的已公開套件，在同一次發版一起更新；新套件要 owner 對那個套件同意才放。重新建置的套件：`contrib/graylog-parsing/src/cases_<slug>.py` 的案例在拋棄式 Graylog 7.1 與 7.2（從 JSON 安裝、所有套件一起裝）用 `test_new_packs.py` 全數通過，每條告警超過門檻都會觸發，`check_dashboard.py` 0 錯誤，全套件隔離測試四種組合都通過。
- [ ] 以權限較少的帳號登入：安裝預覽會把無權讀取的項目列為未檢查。
- [ ] 規則標題已存在於目標的套件無法安裝，且原因會列出這些標題。

### 叢集維運：寫入失敗與送來的來源（v1.42.0）

除了「固定成字串」以外都只讀取（那一項只在測試用 Graylog 試，不在正式環境試）。

- [ ] `tests/test_cluster_ops.py`：解析失敗訊息（欄位、型別、值的預覽；欄位數超過上限、節點無法使用、其他）、
      值的樣子與是否符合型別、來源推斷（同一個值＝確定，同樣子或唯一來源＝高度可能，其餘＝無法判斷；
      `(Empty Value)` 不算）、依最長前置碼找索引集、`compound(a,b)` 欄位、欄位數等級、拒絕 Graylog 自己的欄位；
      用假的 Graylog 測收集（第一次只往回讀一天、沒有新失敗時只送「一個」計數查詢、跨次執行不重複計數、
      同一台伺服器不會同時檢查兩次、新來源與「無法判斷」都只通知一次）；路由（7 天統計、設定的範圍限制與
      config.yaml 與稽核、固定成字串要先登入 Graylog、拒絕 Graylog 自己的索引集與欄位、只送一次
      `rotate: false` 的 `PUT /system/indices/mappings`）；只有開啟時才註冊排程，預設開啟、每 60 分鐘一次
      （已儲存的設定維持原樣）；三種語言的通知。
- [ ] 實機唯讀：對真的 Graylog 強制檢查一次，頁面要有資料（失敗與來源、型別衝突、欄位數），幾秒內完成。
- [ ] 看頁面：寫入失敗列的「最後一次」分成日期與時間兩行；每個來源是信心標籤、來源與 Input 一行，範例值在下一行；
      「固定成字串」按鈕靠右；欄位數顯示成「1,971 / <上限>」，長條旁有百分比，卡片註明上限的來源
      （OpenSearch、拒絕訊息或預設值）。
- [ ] 欄位上限是叢集自己的值（`tests/test_clause_limit.py`，v1.42.1）：從 `_cluster/settings?include_defaults=true`
      讀取（transient > persistent > 節點），讀不到時用拒絕訊息中的「limit: N」，兩者都沒有時用 1,024
      （Data Node 為 32,768）並註明是預設值；沒有存上限的舊檢查結果，在頁面上重新判斷；智慧問答用同一個上限
      決定是否限定字詞範圍，並從拒絕訊息學到上限。實機：log3/log4 讀到 2,048（它們的 opensearch.yml），
      一般 OpenSearch 讀到 1,024。
- [ ] 頁面在約 1436 px 與 390 px、兩種主題、三種語言：沒有版面溢出、沒有頁面錯誤。

### 叢集維運：送出的記錄在搜尋裡找不到（v1.43.0）

觀察輸入只讀取計數與搜尋。測試連接埠開在 jt-glogarch 主機上。

- [ ] `tests/test_arrival.py`：記錄停在哪一步，就有對應的答案（輸入啟動失敗/停止/啟動中、無法解讀、被 OpenSearch
      拒收、TCP 沒有行尾、空內容、等待處理、暫停、被規則丟棄、積壓、其他送出端、找不到）；時間不對時會說明是時區
      還是時鐘；繁忙的輸入上，已存入的記錄不會蓋掉另一筆遺失的記錄；搜尋範圍包含未來時間，並指定欄位；格式判斷
      （syslog 3164/5424、GELF、CEF、JSON、NetFlow、IPFIX、Beats、TLS、HTTP、Big5 文字）；測試連接埠能收 UDP 與
      TCP，拒絕 1024 以下的連接埠與同時開第二個，最多保留 50 個封包、每個 4,096 位元組，關閉後會清除；每種結果在
      en / zh-TW / ja 都有文字。
- [ ] 實機，只能用測試用的 Graylog（會建立並刪除三個輸入）：
      `GL_URL=… GL_PASS=… python3 scripts/e2e-arrival-test.py` 印出 `RESULT: ALL PASS`。計數或這個功能有變更時，
      每個支援的 Graylog 版本都要執行。
- [ ] `ui-sim-test.py`：頁面列出輸入、觀察全部輸入、開啟並關閉測試連接埠。
- [ ] 以深淺兩種佈景、三種語言與 390 px 寬度看頁面：五個步驟、結論、最近的記錄、封包。

### 叢集維運：被拒收訊息的原文與送出者（v1.44.0）

代理程式在 Graylog 主機上只讀取封包，不做任何變更。設定 `jt_failures` 會寫入 Graylog，所以實機測試只能用測試用的
Graylog。

- [ ] `tests/test_ops_capture.py`：核心篩選器（以小型直譯器執行）只讓輸入連接埠通過，SSH、Graylog API、
      OpenSearch 與 MongoDB 一律不通過；UDP、TCP 串流、IPv4 分割封包、IPv6、壓縮與分段的 GELF 都能組回；比對結果
      區分「欄位與值」或「只有值」；記憶體不超過上限；安裝碼只能用一次，時間到就失效；token 以雜湊儲存；憑證指紋與
      openssl 算出的相同；安裝指令碼通過 `bash -n`；每 24 小時最多 1,000 筆或 10 MB；複本只帶 `jt_failure_*` 欄位、
      以自己的編號確認、不會送第二次；只能用智慧問答的帳號會被拒絕；每段文字在 en / zh-TW / ja 都有。
- [ ] 同一個檔案的 `test_the_agent_stays_within_its_memory`（v1.48.1）：以實際的擷取迴圈讀取 20 萬個封包、
      16,500 個永遠不會完整的分割封包，以及一條流量大的 TCP 連線並接著查詢；記憶體都不超過設定值。
      代理程式讀取、保留或搜尋封包的方式有任何變更，都要通過這一項。
- [ ] 在流量大的主機安裝代理程式後，隔一天確認 `systemctl show jt-ops-agent -p NRestarts` 為 0，記憶體用量也不再增加。
- [ ] 實機，在測試用的 Graylog 主機上以 root 執行：
      `sudo JT_URL=… JT_USER=… JT_PASS=… JT_SERVER=… GL_URL=… GL_PASS=… python3 scripts/e2e-capture-test.py`
      印出 `RESULT: ALL PASS`（UDP、TCP、分割封包、gzip 與分段 GELF 各一筆被拒收的訊息：找到、重新送入、可搜尋）。
- [ ] 在有 systemd 的測試主機執行頁面產生的安裝指令：服務使用專屬帳號，只有 `CAP_NET_RAW`；同一行指令第二次會被
      拒絕；`uninstall.sh` 執行後不留下檔案、服務或帳號。
- [ ] 啟用 TLS 的輸入或 Beats 輸入會列為無法讀取；由管線規則產生的值會列在「代理程式沒有找到的值」。
- [ ] `ui-sim-test.py`：會顯示安裝指令，並能收合。
- [ ] 沒有安裝代理程式的站台：只顯示安裝按鈕，不會多送請求到 Graylog。

### 告警管理：批次管理 Graylog 事件定義與通知方式（v1.17.0）

寫入會直接改到真實的 Graylog，所以兩個實機層級都只能對「測試用」Graylog（.83）執行，絕不能對正式環境。
UI 測試用的 jt-glogarch 也必須指向那台測試 Graylog（在任何主機上用一份暫時的設定檔即可；`.36` 指向的是正式的 log4）。

**自動化**

- [ ] `tests/test_alerting.py`（32 項）：
      - 規劃：加入／移除／替換時，其他通知項目與它們的 `notification_parameters` 保持不變；
      - `schedule` 參數等於定義目前的狀態；
      - 預覽後被修改的定義會略過，期間被改的其他欄位會保留；
      - 單筆失敗不影響其他筆；登入過期會停止整個批次；可以取消；
      - Graylog 存成不同狀態時視為失敗；
      - 復原，包括「已送出但未確認」的變更也能復原；
      - 真正的 HTTP 用戶端：查詢參數、整份內容、`X-Requested-By`、401／403 對應、超過 200 筆的分頁；
      - 身分存放：機密不進 cookie、會過期、登出會清除；登入時保留的是 Graylog 工作階段而不是密碼；
      - API：一律回 403＋`need_signin`，從不回 401；一份預覽只能套用一次，且只限產生它的瀏覽器工作階段；拒絕不存在的通知方式；復原；
      - 以 node 執行真正的 `alerting.js` 篩選邏輯：同時符合、`-` 排除、詞組、`notif:`／`notif:none`／`tag:`／`prio:`／`state:`、快速篩選、Shift 範圍選取，且快速篩選的數字與健檢的數字一致。
- [ ] `GL_URL=http://<測試-graylog>:9000 GL_PASS=... python3 scripts/e2e-alerting-test.py` 顯示 `RESULT: ALL PASS`，內容是 30 個真實定義（其中 12 個停用）：
      - 全部加入通知：狀態不變，其他欄位逐位元組相同；
      - 預覽與套用之間被修改的定義會略過；
      - 替換通知；
      - 復原後完全回到原狀；
      - Graylog 系統內建定義從不被寫入；
      - Reader 角色的使用者改不了任何東西；
      - 結束後清理。
- [ ] `UI_URL=https://<指向測試-graylog 的-jt-glogarch>:8990 GL_URL=... GL_PASS=... RESTART_CMD='...' python3 scripts/ui-alerting-test.py` 顯示 `RESULT: ALL PASS`，全程真實點擊：
      - 用 Graylog 帳號登入；
      - 標籤、搜尋、Shift 點選、全選符合的結果；
      - 加入 → 預覽 → 套用，並「在 Graylog 中」確認結果：15 個都有新通知、另一個標籤的定義沒被動到、沒有狀態被改變；
      - 作業歷程有這筆作業；
      - 載入中狀態：攔住資料請求，確認工具列與表格有 spinner、每個 spinner 真的在轉、轉動的弧線與底圈對比足夠（≥ 2）、動作按鈕不能按；
      - 版面：工具列項目在同一條中線上、篩選標題在同一欄、每個分頁都以卡片承接頁籤、標題與描述的樣式不同；
      - 點選標題會開啟即時讀取的定義內容，並有連到 Graylog 的連結；
      - 從「變更紀錄」復原；
      - 健檢卡片、繁體中文；
      - 服務重新啟動後，頁面會要求重新登入 Graylog，且對話框可正常登入；
      - 沒有 JS 錯誤。

**人工（每次改到告警管理的版本）**

- [ ] 淺色＋深色主題、en／zh-TW／ja、400 px 寬的視窗：外觀與其他頁面一致（工具列卡片、分頁、表格、分頁按鈕）。
- [ ] 以 `localadmin` 登入：頁面要求登入 Graylog；之後的變更以那個 Graylog 使用者執行，稽核記錄兩者都列出。
- [ ] 沒有編輯權限的 Graylog 使用者：預覽可以載入，套用會在第一個定義停下並顯示「Graylog 拒絕你的帳號執行此操作」。
- [ ] 登出會關閉 Graylog 工作階段（`DELETE /api/system/sessions/{id}`）。

### Zulip 通知管道（v1.17.1）

**自動**

- [ ] `tests/test_notify_zulip.py`（8 項）：以真實 httpx client 搭配 MockTransport 檢查實際送出的內容——
      `POST {server}/api/v1/messages`、以 bot 電子郵件＋API 金鑰做 Basic 驗證、表單 `type=stream`、`to`、
      `topic`（預設 `jt-glogarch`）、內文放在程式碼區塊中；4xx 時顯示 Zulip 自己的錯誤文字
      （「HTTP 401: Invalid API key」）；設定不完整時不送出且回報失敗；訊息含 ``` 也不會提早結束程式碼區塊；
      實際通知與「傳送測試通知」走同一份管道清單（`deliver_to_channels`）；設定 API 會遮罩金鑰、表單送回遮罩值時保留原金鑰，
      並拒絕 link-local 的伺服器 URL。
- [ ] `tests/test_notify_test_endpoint.py`：`_send_zulip` 的參數，以及共用的管道清單以正確參數呼叫每個管道。
- [ ] `ui-sim-test.py` 步驟 1b：通知設定頁有 Zulip 卡片，勾選「啟用」後顯示欄位、取消勾選後隱藏（原本停用的管道——這正是先前每個管道都會壞掉的情況），只有 API 金鑰是遮罩欄位
      （只讀取，不會儲存）。

**人工（每次改到通知的版本）**

- [ ] 填入真實的 Zulip bot（伺服器 URL、bot 電子郵件、API 金鑰、串流），儲存後按**傳送測試通知**：
      訊息出現在該串流／主題，標題為粗體、內文對齊；重新整理頁面後金鑰以遮罩顯示，且仍可正常發送。
- [ ] API 金鑰錯誤時，測試結果顯示「HTTP 401: Invalid API key」。

### Graylog Data Node 連線，beta（v1.19.0）

**自動化**

- [ ] `tests/test_datanode.py`（22）：主機位址取自 `transport_address`（略過未運作的節點，6.3 的 `data_node_status` 也讀）；6.3 憑證申請改用單一 `role` 重試；連線測試按鈕與容量估算保留憑證；列表端點是 `/api/system/cluster/datanodes`（儀表板偵測會先試它）；憑證名稱依伺服器而不同；一般 OpenSearch 區塊維持 `verify=bool` 加 Basic 認證，憑證區塊不送 Basic 認證並固定 CA（只有 `verify_ssl` 才檢查主機名稱）；檔案不見時錯誤訊息清楚；以標準函式庫讀取到期日；PEM 檔 0600、目錄 0700、不留暫存檔；更新時機（剩三分之一有效期，至少 7 天，最多一半）；更新失敗時保留可用的憑證；只有 401／403／憑證被拒才重新簽發；匯入目標只採用憑證區塊；Bulk 與 preflight 都經過這個設定；排程 OpenSearch 作業在憑證無法使用時改用 API 歸檔並通知一次；編輯伺服器會保留區塊且永不回傳金鑰路徑；連接時拒絕 `http://`；有 OpenSearch 排程時中斷連線會先詢問。
- [ ] **對真實 Data Node 執行 `scripts/e2e-datanode-test.py`**（凡改動 Data Node／憑證／OpenSearch 用戶端路徑都必須執行）：`bash scripts/datanode-stack/up.sh`（以 docker 啟動 Graylog + Data Node + MongoDB，只聽 loopback、限制記憶體，會印出所需環境變數），再執行它，必須印出 `RESULT: ALL PASS`：連接、送入測試訊息並輪替、以 OpenSearch 直連匯出全部測試訊息、Bulk 匯入全部、強制更新憑證、角色對應被背後移除後復原、排程改用 API 備援、中斷連線。`bash scripts/datanode-stack/down.sh` 會移除測試環境。請在不只一個 Graylog 版本線上執行（`GL_VERSION=6.3.15／7.0.15／7.1.11／7.2.2`）：6.3 的憑證申請只接受單一 `role`，狀態欄位名稱也不同。
      步驟 [6b]（2026-11-27）：停掉 Data Node 容器 → 試 4 次後回報，不申請新憑證；等待期間重新啟動 → 直接使用。
      `tests/test_datanode.py`：連不上的節點在 1、2、5 分鐘後重試，第一次成功就不再等，憑證被拒不等待，手動執行不等待，
      改走 API 的通知寫明試了幾次、等了幾分鐘。
- [ ] 儀表板「硬體規格建議」卡片（2026-11-27）：每種資源一列（本機／建議／足夠或不足），歸檔磁碟附「可存月數 vs 保留
      設定」長條，下方只列需要處理的事項；純歸檔主機與同機部署都要看，兩種主題與 390 px。

**人工（每次改到這部分的版本）**

- [ ] 系統設定 → Graylog 伺服器 → 編輯有 Data Node 的伺服器：方框列出節點，以預設位址（或 IP）連接後顯示「已連線：… green」；個別 OpenSearch 欄位隱藏；測試／更新／中斷連線都能用；英文／繁中／日文、淺色與深色主題在約 1436 px 寬下都正確。
- [ ] 匯出頁：連接後，這台 Data Node 伺服器不再被鎖定為 Graylog API，提示寫著 beta；匯入對話框可選 Bulk。

### 資安事件清單、停止傳送的連結、儲存按鈕（v1.42.0）

- [ ] `tests/test_incident_event_span.py`：「記錄來源停止傳送」事件的 Graylog 連結涵蓋它停止前送出的記錄，並一直到最後
      一次分析（2026-12-17 的實際案例：70 筆都在第一次發現之前，舊連結只查之後）；其他偵測項目的範圍不變；停止傳送的
      AI 證據是基準時段，事件開著好幾天也一樣；`silent_baseline` 就是偵測本身讀的時段。
- [ ] 資安事件頁：點偵測項目名稱，會在「偵測項目」篩選中選它；點來源/對象，會填進搜尋框；清單重新載入，篩選列看得到
      條件，也能在那裡清掉。兩者都能用鍵盤選到，滑鼠移上去有底線。
- [ ] 處理函式為非同步的「儲存」按鈕（叢集維運設定、資安設定、智慧問答設定等）：按下後立即反灰、不能再按，顯示轉圈與
      頁面語言的「儲存中…」至少 0.4 秒，之後還原。兩種主題下檢查主要（強調色）按鈕：轉圈在強調色底上要看得到。

### 資安事件（v1.20.0）

**自動化**

- [ ] `tests/test_security_incidents.py`（30 項）：各項偵測的門檻與等級（外部來源等級較高；Suricata
      嚴重度 1 為高、2 只在量大時收錄、3 不收錄）；「(Empty Value)」那一列算涵蓋狀況，絕不開成事件；
      每個來源欄位都會嘗試（WAF 用 `client_ip`）；共用同一查詢的偵測只查一次；某次查詢失敗會記錄下來，
      其他查詢照常執行；站台自訂門檻與排除條件、電腦帳號的正規表示式；來源字串在 Graylog 查詢裡有加引號；
      事件生命週期（新增、持續、升級、等級不會降低、超過 `reopen_hours` 再出現為新事件、結案後為新事件、
      「首次出現」標記與學習期）；通知判斷（持續中的事件不重複通知，超過 `renotify_hours` 再提醒）；
      通知文字已中和（控制字元、markdown、反引號），Email／Slack 本文已跳脫；預設關閉，儲存設定會註冊／
      移除排程；API 參數驗證、狀態變更記入稽核、Graylog 連結；Graylog 連不上算失敗，連續三次只通知一次；
      實際跑兩次執行器只通知一次（資料庫時間字串結尾有 `Z`）。
- [ ] **對真實 Graylog 執行 `scripts/e2e-security-test.py`**（凡改動 `glogarch/security/` 都必須執行）：
      先 `bash scripts/datanode-stack/up.sh`，再用它印出的 `GL_URL`／`GL_PASS`／`GELF_PORT` 執行；
      會以 GELF 送入登入記錄，必須印出 `RESULT: ALL PASS`（四項登入偵測、Graylog 算出的帳號數／主機數、
      第二次查詢、沒有來源欄位的記錄算進涵蓋狀況）。不可對正式環境執行：它會寫入記錄。
      2026-11-19：6.3.15 與 7.2.2 皆 ALL PASS。2026-11-21（1.34.0）：7.2.2 ALL PASS（29 項）。

**手動（每個動到此功能的版本）**

- [ ] 在指向真實資料的測試實例上開「資安事件」頁面：「立即執行」完成並顯示查詢次數；事件清單顯示等級、
      「首次出現」，Graylog 連結會開啟對應的搜尋；確認／結案／重新開啟；「涵蓋狀況」把所有記錄都是空的欄位
      標紅、沒用到的替代欄位顯示灰色；儲存設定後出現下次執行時間。英文／繁中／日文、兩種主題、約 1436 px。
      通知管道會送到真人的站台，除非對方預期，否則不要開啟。

### 智慧問答與 MCP 端點（v1.21.0）

**自動化**

- [ ] `tests/test_ai.py`（33 項）：收進來的 mcp_graylog 和清單檔一致，並能在目前的 Python 載入（1.10.2 起 3.10 也可以）；
      無法載入時，狀態會說明原因，內建工具照常可用；匯入時不會動到根記錄器，也不會產生 `~/.mcp_graylog.log`；
      `find_silent_sources` 的回溯時間有上限；`*`／`*:*` 查詢會變成空白查詢，其他以萬用字元開頭的查詢會被拒絕；
      三個會拉取記錄的工具需要勾選才開放；只有在沒有真正的 SDK 時
      才用替代模組；時間範圍的解析與拒絕、拉取記錄的上限與 31 天上限；未知工具／參數會被拒絕；`top_values`
      透過彙總 API 精確計算；結果最多 12,000 字元；LLM 回覆解析（原生工具呼叫、`<tool_call>` 文字、去除
      `<think>`）；內網優先的網址檢查，雲端中繼資料位址一律拒絕；token 額度；對話迴圈（工具輪次、最後一輪後
      強制作答、空白答案再問一次、工具結果裡的 `</data>` 無法提前結束資料區塊、每次工具呼叫都以使用者和 IP
      記入稽核）；MCP 方法、協定版本協商、通知、批次、Bearer／Basic token、流量限制；`/mcp` 預設關閉、沒有 token
      回 401、被拒的 token 回 403、只有通知時回 202；設定保留遮罩的金鑰、換網址時清除金鑰、外部網址除非允許否則
      拒絕（記入稽核）；智慧問答需要先登入 Graylog；別人的對話一律找不到；頁面的 Markdown 轉換器（在 node 執行）
      先跳脫再加格式，只允許 https 連結。
- [ ] `tests/test_ai.py`（v1.33.1 新增）：停在長度上限的回覆會請模型接著回答並接起來，不重複被截斷的那一行；每次請求都用
      `ANSWER_TOKENS`；接續後仍被截斷的回答標示 `truncated`。**用真的 uvicorn 測**（TestClient 會把回應讀到結束，無法模擬
      離開頁面）：關閉串流後回答仍繼續，清單和對話會標示進行中與進度，同一段對話再提問回 409，回答連同時間存下；
      「停止」可中止離開時仍在進行的回答（「Stopped」，記入稽核）；頁面接線（複製、編輯、重新回答、接續進度、按鍵）。
- [ ] `tests/test_ai.py`（v1.34.0 新增）：每次工具呼叫都以查詢、實際查詢的絕對時間範圍和筆數／列數記錄在回答裡，
      不保存查回的資料列或記錄內容（結果在上限處被截斷時仍記錄參數）；讀回的查詢附上在 Graylog 開啟同一搜尋的連結，
      依每次呼叫的伺服器產生，已移除的伺服器不產生連結；對話可依名稱或訊息內容搜尋（`%`／`_` 視為一般字元，
      看不到其他使用者的對話），可重新命名（空白或太長回 400，其他使用者的回 404，記入稽核）；沒有回答的問題可用
      `retry` 回答一次（不重複保存問題，最後一則已是回答時回 409，稽核記錄 `retry=1`）；舊的 `ai_messages` 表會加上
      `calls`；串流：用在實際 llama.cpp 伺服器測到的區塊格式組合文字、工具呼叫片段和用量，`<think>` 不會出現在頁面，
      收到 HTTP 400 後改用一般請求並記住，連線中斷轉成 LLM 錯誤，伺服器沒送用量時估算 token；對話迴圈在某一輪變成
      工具呼叫時清掉已顯示的文字，續寫接在已顯示的內容後；**用真的 uvicorn**：離開後回來的頁面讀得到目前已寫好的內容；
      數字欄靠右（node）；Markdown 下載（node）會跳脫 `|`、降低回答標題層級、列出查詢；結果不回報時間範圍的工具
      （mcp_graylog）由參數和預設值推算，失敗的呼叫仍保留查詢；頁面接線（資安事件範例讀取 `incidents`）。
- [ ] `tests/test_login_identity.py`（5 項，v1.33.1）：用 Graylog 帳號登入後，服務重新啟動會登出（代表使用者的
      Graylog 身分已經不在），重新登入即恢復，`localadmin` 不受影響；登入時也會在其他接受此帳號的伺服器登入，
      拒絕的伺服器略過；模型清單（`POST /api/ai/models`）讀取表單裡的網址，已儲存的金鑰只送往已儲存的網址，
      LLM 錯誤回 502；模型是清單，不是文字欄位。
- [ ] `tests/test_ai.py` 思考過程（4 項，v1.35.0）：`chat_stream` 把 `reasoning_content`／`reasoning`／內容裡的 `<think>` 區塊隨增長傳給 `on_reasoning`（有節流），而且在第一段答案文字之前全部送完；`run_chat` 送出 `reasoning` 增量，每次請求重設一次；離開再回來的頁面拿得到 `run.reasoning`；思考內容不儲存。手動：對會推理的模型問一題需要查詢的問題，思考區塊前幾秒就有文字、答案開始時收合、點過後維持你的選擇。
- [ ] `tests/test_ai_query_syntax.py`（51 項，v1.35.0）：在 Graylog Open 7.2.2 實測會算錯筆數或出錯的查詢寫法（正規表示式旗標、小寫運算子、以萬用字元開頭、未加引號的 CIDR、群組內沒寫運算子、`OR NOT`、Enterprise 的 `$name$` 參數），`call_tool` 會在詢問 Graylog 前拒絕並說明寫法；實測正確的寫法都能通過；系統提示含這些規則與 Open／Enterprise 的差異。
- [ ] `tests/test_api_heap_hint.py`（12 項，v1.35.0）：API 匯出的估算為每 GB Graylog heap 約每秒 200 筆，小於 4 GB 視為受 heap 限制；`GET /api/servers/api-heap` 讀取所選（或預設）伺服器的 `/api/system/jvm` 並快取，未知伺服器或讀不到 Graylog 時回 `available: false`，`api_in_use` 依預設匯出模式與該伺服器已啟用的 API 匯出排程判斷；匯出／排程對話框只在 API 模式且 heap 小時顯示提示（以最後一次選擇為準），硬體規格卡片只在使用 API 模式時顯示；三種語言的文字都有完整的佔位符。
- [ ] `tests/test_ai.py` 延伸問題（v1.35.0）：`split_followups` 取出 `[[follow-up]]` 那一行之後的問題（去掉項目符號、編號、引號；最多 3 個、每個 ≤ 200 字、不重複）；回答串流時標記和標記的開頭都不會顯示，串流出來的內容等於保存的內容；被截斷的回答不提供；建議問題會保存（`ai_messages.followups`，舊資料庫會自動加欄位），並出現在完成事件和對話內容裡；頁面只在最後一則回答底下顯示、經過跳脫，點一下就送出問題。
- [ ] `tests/test_ai.py` 模型伺服器等候提示（v1.35.0）：`llm.SILENT_SEC` 內沒有任何串流內容（沒有回應標頭，或有標頭但沒有內容）時呼叫 `on_silent(True)`，收到第一段內容時、在任何文字之前呼叫 `on_silent(False)`；伺服器立刻回應時不提示；提示本身失敗不會讓請求失敗；`run_chat` 先送出 `waiting_model`，再送回原本那一步的進度；頁面三種語言都有翻譯。
- [ ] `tests/test_export_gap_refill.py`（14 項，v1.35.0）：之前排程 API 匯出失敗的區段會被重新匯出。
      `Exporter.find_gaps` 只回傳歸檔之間的空缺（任何串流、只看這台伺服器；第一份歸檔之前不算；不到 60 秒不算；依範圍截斷）；
      `export(refill_windows=)` 在同一個作業裡先匯出空缺，預先計數只算空缺與新範圍，絕不重抓已歸檔的時段，沒有新範圍時也照樣執行；
      `_run_export_once` 會傳入續傳點之前、`gap_refill_hours` 與排程天數範圍內的空缺，沒有空缺（正常站台行為不變）或設 0 時不傳；排程頁的「立即執行」用同一個規劃（`Exporter.plan_scheduled_run`）；
      逾時記為「Chunk N failed: ReadTimeout」，不再是空白原因。
      實測：1.35.0 之後 .36 的 03:00 排程要補回 2026-11-21 03:00–04:00Z（附註出現「Refilled 1 gap(s)」）。
- [ ] `tests/test_archive_status.py`（7 項，v1.35.0）：`archive_status` 工具（智慧問答與 `/mcp`，取代 `archive_coverage`）
      依伺服器列出歸檔數、最早／最晚時間、距最新歸檔幾小時與缺口（重疊或相連的歸檔合併、不到一小時的空檔不列、新的在前、有上限）；
      損毀／遺失／遭竄改／失敗的歸檔；執行中的作業與預估剩餘時間；最近的匯出／驗證／清理作業（不含報表清理），附註截到 300 字並有
      7 天統計；排程的下次執行時間和排程頁用同一個規則（`scheduler.next_fire_time`）；磁碟剩餘空間與還能用幾個月。
      手動：在智慧問答問「歸檔狀況如何、昨晚的匯出有沒有成功」，答案要和作業歷程、儀表板一致。
- [ ] `scripts/check-mcp-graylog.py`（由 `run-tests.sh` 執行）：收進來的檔案和清單檔一致，也是上游最新的發佈版本；
      上游有新版時發版檢查失敗（`--update` 會整份換成新版）。
- [ ] **對真實 Graylog 執行 `scripts/e2e-ai-test.py`**（凡改動 `glogarch/ai/` 或 `web/routes/ai.py` 都必須執行）：
      先 `bash scripts/datanode-stack/up.sh`，再用它印出的環境變數執行（真實 LLM 那一步另需 `AI_URL`／`AI_MODEL`／
      `AI_KEY`）。它會送入 60 筆登入失敗，接著檢查精確計數、用 Graylog 簽發的 token 呼叫 `/mcp`（假 token 會被拒、
      呼叫有記入稽核）、透過 MCP 呼叫 mcp_graylog（`get_log_sample`、`analyze_source_distribution`、`find_silent_sources`
      及其回溯上限、`*:*` 很快回應、預設不開放會拉取記錄的工具）、真實 LLM 的答案與它自己的查詢結果一致（模型的查詢條件是否正確會以 WARN 列出），以及（第 5 步）
      真實的偵測會開出密碼噴灑事件、AI 分析的證據與 Graylog 一致、真實模型回傳有效的判斷，且沒有提到證據以外的位址。
      2026-11-19：Graylog 7.2.2 上以 Python 3.10 與（docker 中的）3.12 皆 ALL PASS；
      2026-11-20（1.33.1）：7.2.2、Python 3.10 ALL PASS。2026-11-21（1.34.0）：7.2.2 ALL PASS（28 項，包含串流文字
      與儲存的回答一致、每個查詢都記錄了時間範圍）。

**手動（每個動到此功能的版本）**

- [ ] 對測試用 Graylog 開「智慧問答」頁面：在頁面上登入 Graylog、提問、看進度列（輪次、工具），答案附上查詢、
      模型、耗時、token 與工具；「停止」有效；對話清單、重新開啟、刪除；設定：測試連線、儲存、MCP 設定範例、
      mcp_graylog 狀態。提問後切到其他頁面再回來：清單顯示「回答中…」，點開會接續顯示進度，回答完整出現；
      滑過提問、回答、表格（複製、編輯、重新回答、複製表格）；訊息時間；模型從清單選擇。（1.34）回答邊寫邊出現並有游標，
      已執行時間持續增加；回答到一半離開再回來，已寫好的內容還在且繼續增加；「N 次查詢」展開每個查詢的時間範圍和筆數，
      「在 Graylog 開啟」顯示同樣的搜尋和筆數；搜尋清單（名稱與訊息內容）、今天／昨天分組；在標題列重新命名（Enter／Esc）；
      下載為 Markdown；按停止後「回答這個問題」只回答一次（重新整理後也一樣）；數字欄靠右。
      英文／繁中／日文、兩種主題、約 1436 px。
- [ ] **`scripts/ui-ai-chat-test.py`（1.34）**：對已開啟智慧問答的 jt-glogarch 執行 `UI_URL=... UI_USER=<Graylog 帳號或 token>
      UI_PASS=... python3 scripts/ui-ai-chat-test.py`，必須顯示 ALL PASS（串流與游標、計時、回答到一半離開再回來、查詢面板的
      Graylog 連結與複製、重新命名／搜尋／下載 Markdown、立刻停止後「回答這個問題」只回答一次、刪除正在追蹤的對話後頁面不會卡住；
      結束時刪除自己建立的對話）。2026-11-21 在 .36 用實際的 LLM：ALL PASS（17 項）。

### mcp_graylog 1.12.0 事件工具與 Zulip 格式（v1.35.0）

**自動**

- [ ] `tests/test_ai.py::test_event_tools_are_offered_and_search_events_gets_the_long_range`：5 個事件工具預設提供，
      除錯工具一律不提供；`search_events` 可查 31 天，拉取記錄的工具 24 小時。
- [ ] `scripts/e2e-ai-test.py` 的 `events_step`（真實 Graylog）：URL 含 token、說明含 email、URL 與 IP 的 HTTP 通知，
      綁在一個 event definition 上；經由 /mcp，`list_event_definitions` 兩者都列出，`list_event_notifications` 與
      `get_event_definition` 不回傳 URL、token、密碼或位址，`search_events` 查 2 天找得到觸發的事件，
      `get_event_source_messages` 取得其記錄。2026-11-22：7.2.2（含真實 LLM）與 6.3.15 皆 ALL PASS。
- [ ] `tests/test_notify_zulip.py`：每個數字一行、標籤加粗，沒有程式碼區塊，錯誤為清單項目，保留資安通知的程式碼標記，
      記錄文字以 HTML 實體送出（不會變成格式、提及、串流連結、表情符號、KaTeX 或連結）；`rich` 從通道清單傳到 Zulip。

**手動**

- [ ] 在手機與電腦上看 Zulip 通知：不需橫向捲動，數字一行一個。

### 資安通知版面、事件細節與 WAF 擋下（v1.35.0）

**自動**

- [ ] `tests/test_security_incidents.py`：WAF 擋下的掃描（放行筆數低於 min_count）記成「低」；部分放行保留原本的
      嚴重程度並帶 blocked／passed；達到 1,000 筆（或該偵測項目的 `blocked_min_count`）保留原本的嚴重程度；擋下筆數
      查詢失敗時事件照舊；擋下條件來自欄位對應；執行流程會保存 `metrics.context` 並用在通知裡。
- [ ] `tests/test_security_context.py`：事件細節＝對事件自己的搜尋條件取每個欄位前 3 名、使用本站欄位名稱、略過
      事件本身的欄位、停止送記錄的主機不查、單一欄位失敗就略過、每次最多 12 件（嚴重的優先）。
- [ ] `tests/test_notify_rich.py`：一行標題加上每個項目一行標籤（標籤不重複），含偵測來源／網站／路徑／回應碼／
      WAF；只有我們的標題與標籤是粗體（Telegram、Zulip、Slack 用 `*`），連結那一行與含冒號的值不會被當成標籤。
- [ ] `scripts/e2e-security-test.py` `waf_step`（真實 Graylog）：30 筆全擋 -> 低；擋 10 筆、放行 20 筆 -> 中，帶
      blocked／passed；事件細節列出回報主機、網站、回應碼（對應到 `http_status`）與 3 個路徑。

**手動**

- [ ] 在 Zulip／Telegram 的手機與電腦上看資安通知：標題與標籤為粗體、不需要橫向捲動；「資安事件」頁面每件事件的
      數字下方有事件細節與 WAF 結果。

### 內建偵測的欄位對應（v1.35.0）

**自動**

- [ ] `tests/test_security_fieldmap.py`：沒有對應時查詢與舊版完全相同（升級後送出同樣的搜尋）；
      驗證（不認得的項目、單一欄位、最多 4 個、`gl2_*` 與不合法名稱、條件長度、預設值與空欄不儲存）；
      儲存的對應損毀時逐項退回預設；引擎查詢對應後的欄位，指標仍以 GIM 名稱儲存（`card:user_name`），
      事件查詢使用對應的欄位，排除機器帳號的條件跟著帳號欄位；IDS／WAF／停止送記錄／訊息量／失敗後成功／
      新來源的條件都用對應；偵測列表與 AI 證據使用對應；`candidates()` 依值的樣子與名稱挑選（排除
      `useragent`、`request_id`、GeoIP 衍生欄位；像目的端的排最後）；`detect()` 在 log4 形狀的模擬資料上：
      精確比例、沒有任何欄位的事件依輸入列出、條件無符合事件時不抽樣；API：儲存（錯誤回 400、只存非預設值、
      記入稽核）、一般設定的儲存不會寫入對應、找欄位以表單送出的內容查詢。
- [ ] `tests/test_security_fieldmap.py`（v1.48.0）：IDS 嚴重度存成文字時（Graylog 不接受對文字欄位取最小值），改以每個等級
      一個查詢讀取；其他拒絕原因仍顯示為錯誤；Graylog 回傳的 `-`（沒有值的統計、寫成 `-` 的位址）視為沒有值，不是文字；
      每一種現成格式都通過驗證、屬於自己的分組，而且查詢中沒有未指定欄位的字詞。
- [ ] `scripts/e2e-security-test.py` 的 `text_severity_step`（真實 Graylog）：嚴重度為 `high` 與 `info` 的兩個特徵，只回報前者；
      沒有嚴重度欄位時，分析仍會完成。
- [ ] 資安事件 → 設定 → 欄位對應：「依記錄格式填入…」點一下會展開，只填入自己分組的欄位，選完回到原本的文字；按下
      「儲存欄位對應」前不會儲存任何內容。新增或修改格式前，先在拋棄式 Graylog 以該產品的範例記錄核對。
- [ ] `scripts/e2e-security-test.py` 的 `fieldmap_step`（真實 Graylog）：非 GIM 的登入事件在預設下看不到，
      設定對應後找得到（經 `IpAddress` 的暴力破解、密碼噴灑、失敗後成功，指標以 GIM 名稱儲存，覆蓋率 65／5），
      `detect()` 以 Graylog 精確的 `count(field)` 找出 `IpAddress`／`TargetUserName`（有值＋都沒有＝全部）。
      2026-11-22：7.2.2 與 6.3.15 皆 ALL PASS。

**手動**

- [ ] 資安事件 → 設定 → 欄位對應：每個群組按「找欄位」顯示筆數與範例；「使用」填入欄位（多欄位的放第一個）；
      儲存、匯出、匯入、恢復預設；淺色與深色主題，約 1436 px 寬。

### 資安通知格式化（v1.32.1）

**自動化**

- [ ] `tests/test_notify_rich.py`（4 項）：Telegram 的格式化 HTML 會跳脫標題與內文、把程式碼片段轉成 `<code>`、只用 b／i／code 標籤，
      沒有 `<pre>` 也沒有反引號；工作類通知維持 `<pre>`；事件與 AI 通知以格式化模式送出，沒有縮排的行，每件事件一段且對象獨立一行；
      Email 的 HTML 是一般段落，程式碼有跳脫。

**手動**

- [ ] 真實的事件通知在 Telegram（手機）與 Email 中顯示為格式化文字，而不是程式碼區塊。

### 每週資安摘要（v1.32.0）

**自動化**

- [ ] `tests/test_security_digest.py`（6 項）：7 天內的內容（依嚴重程度的新增事件與較舊的事件、最常見的偵測、未處理、案件、執行次數、
      有符合的抑制規則、風險）；健康判斷（沒有任何執行就是警告，不論事件多少；失敗多於成功也是警告）；文字（沒有執行的一週用警告標題、
      寫明分析已關閉、數字、我們自己的偵測名稱不加程式碼格式、記錄內容無法自成一行）；API（cron 檢查、空白保留原排程、預覽給出實際文字、
      寄送、寄送失敗回 502 並附原因、稽核）；排程預設關閉、POSIX 星期換算、儲存的 cron 錯誤時改用預設；三種語言的字串與參數。

**手動**

- [ ] 資安 → 設定：「預覽」以通知語言顯示文字；「立即寄送」會先確認，真實通知管道收得到；開啟並儲存後，`internal-security-digest` 排程存在。

### 抑制規則（v1.31.0）

**v1.61.0 新增（MISP 情資、網站掃描的計算方式）**

- [ ] `tests/test_misp.py`：預設關閉時不連線；能修改資料的金鑰會被拒絕，且檢查時不變更任何資料；憑證指紋不符時不送出金鑰（真實 TLS 連線）；分頁讀取、上限、名稱符合的事件略過；下載失敗、內容不完整或數量大幅減少時保留先前的清單；同步期間變更設定時不保留該次下載；事件名稱不送到外部 LLM；歷史比對會檢查 MISP 指標；金鑰在設定 API 中以遮罩顯示。
- [ ] `tests/test_security_incidents.py`：靜態檔案不計入，帶參數或被擋下的除外；一般請求很多時記錄為「低」，違規請求達到門檻時等級不變；查詢失敗時結果與先前相同並記錄錯誤；沒有判定欄位的站台只略過靜態檔案。
- [ ] `scripts/e2e-security-test.py` 的 `waf_step`（真實 Graylog）：靜態檔案的篩選條件確實有符合。Lucene 規則運算式寫錯時查不到資料，也不會回報錯誤，因此必須在真實的 Graylog 上確認。
- [ ] `scripts/ui-sim-test.py`：MISP 設定的測試、儲存與同步進度；憑證不受信任時顯示指紋；按鈕文字不折行。
- [ ] 手動：連接一台真實的 MISP，核對指標數量，並查詢其中一個位址。

**v1.60.0 新增（規則維護、查詢耗時、威脅獵捕的三項查詢）**

- [ ] `tests/test_security_upkeep.py`：每次分析的查詢都有計時，失敗的也有；舊版本的執行紀錄沒有耗時，不影響平均；1.59 的資料庫會加上新欄位並保留規則；各項建議在該出現時出現，已停用、新加入的規則與內建偵測（沒有符合）不會列出；每個事件只計一次回覆，並以人員更正的判定為準；只計最近 30 天；多項偵測共用的查詢只加總一次。
- [ ] `tests/test_security_hunt.py`：DNS 名稱由查詢最多的開始讀取，略過反向查詢與沒有網域的主機名稱；變更設定與寄信的帳號；每項查詢都有三種語言的文字。
- [ ] `scripts/e2e-security-test.py` 的 `hunt_and_time_step`（真實 Graylog）：耗時，以及獵捕的每個查詢都有回應。
- [ ] `scripts/ui-sim-test.py`：規則維護面板與篩選，點選數字開啟事件，點選名稱開啟規則。
- [ ] 手動：執行一次分析後，涵蓋狀況會顯示耗時；深淺兩種主題、三種語言與 390 px 寬度。

**v1.59.0 新增（jt-ipam 資產、Wazuh 告警、已知弱點）**

- [ ] `tests/test_security_wazuh.py`：兩個開關與偵測項目預設關閉，關閉時不查詢；裝置與 agent 清單分頁讀取，回傳數量大幅減少或出錯時沿用先前的清單；兩台裝置共用的名稱或位址不會認定為其中任何一台；建議清單不含資產清單已有的項目，只加入送出的項目；弱點記錄跨次執行仍依時間順序套用（發現、修補、再次發現），未讀完時下次從中斷處繼續；外部位址不會標示沒有 agent。
- [ ] `tests/test_security_blindspots.py`：12 個查詢、沒有記錄的裝置、沒有正常 agent 的重要資產。
- [ ] `scripts/e2e-security-test.py` 的 `wazuh_step`（真實 Graylog）：依 agent 與規則計算告警，弱點記錄分批讀取。
- [ ] `scripts/ui-sim-test.py`：弱點開關會送出；建議清單一次顯示 200 列，以真實點擊開啟類型選單，勾選的項目會送出；名稱有跳脫。
- [ ] 手動（真實 jt-ipam）：勾選「資產」、儲存、立即同步，數量與 jt-ipam 一致，資產清單顯示裝置類型。

**v1.58.0 新增（服務帳號、管理權限、檔案、DNS、對外傳輸）**

- [ ] `tests/test_security_usage.py`：五項偵測預設關閉；含 `*`、`DOMAIN\\name`、`name@domain` 的名稱比對正確，會符合所有帳號的名稱會被拒絕；首次使用管理權限先學習 14 天、每個帳號只列一次、記憶 90 天、中斷 7 天後重新學習；不論時間範圍長短，都以每小時的量比較；從沒開過檔案的帳號在序列滿 7 天後以平常 0 計算，新的 DNS 用戶端則否；內部位址之間的流量不計算；位元組數是文字或不存在時會說明原因。
- [ ] `scripts/e2e-security-test.py` 的 `usage_step`（真實 Graylog）：不同檔案數、DNS 查詢數、每組來源與目的的位元組加總；遠端桌面登入會列出、網路登入不會；每個事件的查詢都找得到該事件的記錄。
- [ ] `scripts/ui-sim-test.py`：服務帳號每行或以逗號分隔各一筆，名稱中的空格保留；設定中的五項偵測都有名稱與說明。

**v1.57.1 新增（自家公網位址最多 10,000 筆）**

- [ ] `tests/test_known_benign.py`：10,000 筆無法合併的位址可以儲存、寫入設定檔，重新讀取後內容不變，並在時限內完成比對；第 10,001 筆會被拒絕；相鄰的位址合併後不會多納入任何位址，也不會超過單筆允許的寬度；網段索引的答案與逐一比對相同（隨機資料）。
- [ ] 智慧問答的說明列出 50 筆與總筆數，後面的抑制規則仍完整保留；查詢結果在資料之後標明自家位址（`tests/test_ai_136.py`），僅能使用智慧問答的帳號則不提供。
- [ ] `tests/test_security_block.py`：2,000 個位址與 10,000 筆自家位址比對，在時限內完成。
- [ ] `scripts/ui-sim-test.py` 的 "own addresses"：貼上含定位字元、逗號與重複項目的清單時，每筆只計一次；10,000 行會完整送出。

**v1.57.0 新增（事件出現前先建立規則）**

- [ ] `test_an_entry_before_any_incident`：API 列出本站的 Sigma 規則與關聯規則，沒有事件也能替其中任何一項建立規則；
      不計算筆數的偵測會拒絕條件。
- [ ] `scripts/ui-sim-test.py`「suppressions」：新增按鈕開啟空白對話框（真實點擊）；沒選偵測、沒填對象或原因時，對話框內
      會說明缺哪一項；被拒絕的原因也顯示在對話框內；送出的內容不帶事件；從事件開啟的對話框維持原本標題。

**自動化**

- [ ] `tests/test_security_suppress.py`（7 項）：對象正規化（網段轉成標準格式、太寬的網段與錯誤的值會被拒絕）；比對（完全相同、所有偵測、
      所有伺服器與單一伺服器、IPv4／IPv6 網段、名稱不會落在網段內、到期的不算、記錄值不做修剪）；符合次數；API（驗證訊息、網段標準化、
      關閉事件、同一條會更新原因與到期日、Sigma 偵測、刪除、稽核）；runner 在開出事件前略過被抑制的結果並記下次數；清理保留生效中與剛到期的規則；
      介面連結、確認框有跳脫、三種語言字串。

**手動**

- [ ] 事件：抑制按鈕開啟對話框（這項偵測或所有偵測、可修改對象、必填原因、到期、關閉事件）；儲存後事件已關閉，表格下方的「抑制規則」出現這一條；
      對象仍在發生時按「立即執行」，符合次數會增加；移除前會先確認。英文／繁中／日文、兩種主題、約 1436 px。

### 記錄量異常（v1.30.0）

**自動化**

- [ ] `tests/test_security_anomaly.py`（10 項）：預設關閉（沒開啟就不會彙總所有記錄）；兩個欄位都會收集，其中一個失敗不影響另一個；
      平常的量把沒有記錄的時段算 0、排除分析沒有執行的日子、至少要 5 天；對已學習的紀錄找出暴增（數值、含排除條件的查詢、20 倍以上為中）；
      門檻（5 倍、每小時下限、30 分鐘的範圍換算成每小時、波動大的紀錄在範圍內不算暴增）；學習期（紀錄不滿 7 天、從沒看過的主機）；
      每小時一筆、同一小時以最後一次為準、清理；runner 先判斷再記錄這次的量；不對應 ATT&CK；三種語言字串；AI 證據會說明數值。
- [ ] `scripts/e2e-security-test.py`（真實 Graylog）：600 筆的暴增由兩次真實彙總依主機與類別算出，對 10 天每小時 20 筆的紀錄判斷出兩者（30 倍、中），
      事件的查詢也找得到這批記錄。2026-11-20：7.2.2 上 ALL PASS。

**手動**

- [ ] 資安 → 設定：這項偵測那一列說明最少筆數是每小時，而且要先累積 7 天的紀錄。

### 帳號從新的來源登入（v1.29.0）

**自動化**

- [ ] `tests/test_security_new_source.py`（4 項）：預設關閉；從兩個分組收集配對（空值算涵蓋率，排除電腦帳號）；學習期（帳號紀錄不滿 7 天）、
      記憶期間（30 天沒用過的來源會再次算新）、每個帳號一件事件並列出新來源、依外部來源決定等級、這次看到的配對下次就算已知；清理會忘記舊配對；
      T1078 與三種語言字串。
- [ ] `scripts/e2e-security-test.py`（真實 Graylog）：兩個分組的彙總查詢回傳送入的（帳號、來源、3），歷史判斷也會標示該帳號。
      2026-11-20：7.2.2 上 ALL PASS。

### 資安總覽（v1.29.0）

**自動化**

- [ ] `tests/test_security_overview.py`（5 項；另含 CSV 匯出：篩選、公式內容中和、技術欄位、稽核）：總覽資料（14 個本地日、各嚴重程度的筆數、依嚴重程度的未處理事件、案件、最常見的偵測與技術、
      風險排名前幾名、天數上限 90）；圖表是沒有行內樣式的 SVG（CSP），每個非零的嚴重程度各一段、每天都有標題、有圖例；ATT&CK「監看中」
      合併最近 24 小時的分析（安靜的一次分析不會讓偵測變成沒有資料）；三種語言字串。

**手動（每個動到此功能的版本）**

- [ ] 「資安事件」頁先開啟總覽：資訊磚（事件與調查會開啟對應分頁）、圖表的滑鼠提示數字與表格檢視、三個清單。英文／繁中／日文、兩種主題、約 1436 px。

### 威脅情資（v1.28.0）

**自動化**

- [ ] `tests/test_threat_intel.py`（10 項）：清單解析（註解、無效內容、網段正規化）；比對（位址與網段、多份清單、非位址）；更新會取代
      清單內容，下載失敗則保留先前內容並記錄錯誤；空的或過大的清單會被拒絕，且只會下載固定的 https 網址；預設關閉，只使用勾選的清單；
      風險分數乘 2；API（設定會限制數值並過濾清單、關閉時拒絕下載、事件與排名會標示、稽核）；AI 分析的證據會說明清單；排程工作跟著
      開關與間隔變動；三種語言字串。
- [ ] `scripts/upgrade-compat-test.sh`：會建立 `sec_ti_entries` 與 `sec_ti_feeds`。

**手動（每個動到此功能的版本）**

- [ ] 「資產與風險」分頁：開啟清單、立即下載（三份清單的筆數與時間）、來源在清單上的事件會顯示清單標記與乘 2 的加權。
      英文／繁中／日文、兩種主題、約 1436 px。

### 審查修正（v1.29.0）

**自動化**

- [ ] `tests/test_security_review_fixes.py`（9 項）：空白的設定欄位保留原值，數值會限制範圍（保留期限不會是 0）；排程與手動分析共用一把鎖；
      「立即執行」在 AI 完成前就回應；無法解析的網段資產不會讓風險計算失敗；未查證位址以完整位址比對並處理 `:埠號`；送給 mcp_graylog 的查詢
      中間出現開頭萬用字元也會拒絕；預期外的 LLM 錯誤仍會留下紀錄；確認對話框會跳脫使用者文字；案件報告無法夾帶連結或 HTML（node）。

### 行為基準與偵測盲點（v1.52.0）

**自動**

- [ ] `tests/test_security_baseline.py`：學習期、五項偵測各自有無發現、習慣改變只報一次、跨越午夜、移動速度與相近地點、
      內部目的地、代理伺服器、分析時間範圍太長、沒有關鍵資產、1.51 的資料庫
- [ ] `tests/test_security_blindspots.py`：來源的四種狀態、整個環境都沒有類別、查詢失敗、依名稱、位址與網段比對資產、
      執行失敗或沒有命中的規則、時鐘超前（含年份錯誤）、一次只執行一個檢查、保留上次結果
- [ ] `scripts/e2e-security-test.py`（基準與盲點的步驟），在真正的 Graylog 上執行
- [ ] `scripts/ui-sim-test.py`：盲點面板、依狀態篩選、前往 ATT&CK 涵蓋範圍

**手動**

- [ ] 開始檢查並觀察進度，再從清單挑兩個來源與 Graylog 搜尋結果比對
- [ ] 兩種佈景、三種語言與 390 px：面板，以及設定中新增的五列

### 重新啟動後的資安分析、提示文字（v1.56.1）

- [ ] `pytest tests/test_security_incidents.py -k "restart or registered"`：下次分析從上次執行時間接續；已逾時的在服務啟動一分鐘後執行；
      讀不到上次執行時間時仍會登錄排程
- [ ] `scripts/ui-sim-test.py`：頁籤的提示文字隨語言切換更新
- [ ] 間隔設為 120 分鐘後重新啟動服務：「資安事件」頁的「下次執行」時間不變

### 給防火牆讀取的封鎖名單（v1.56.0）
**自動**

- [ ] `pytest tests/test_security_block.py`：預設關閉、必須填寫原因與到期時間、拒絕封鎖的位址（私有、自有、資產、伺服器、公用 DNS、讀取者、操作者、受保護、過大的網段）、到期後自動離開名單、之後才受保護的位址不再提供、關閉時只提供佔位位址、資料庫錯誤時回應 503 而不是較短的名單、網址或讀取者不符時回應 404、AI 只能提案事件本身的位址、保密網址不會寫入存取記錄
- [ ] `scripts/ui-sim-test.py`：提案與頁籤上的數字、對話框列出的已知資訊、以實際點選操作對話框中的下拉選單、核准、移出名單

**手動**

- [ ] 產生網址，分別從允許與不允許的位址以 `curl -k` 讀取；核准一個位址後再讀取一次
- [ ] 使用實際的防火牆：收到該筆項目、流量被封鎖，「移出名單」後消失
- [ ] 把名單中的位址加入「不可封鎖的位址」：頁面有標示，且不再提供
- [ ] 深淺兩種主題、三種語言與 390 px 寬度；唯讀帳號看得到頁面，但沒有會變更內容的按鈕

### AI 威脅獵捕（v1.55.0）
**自動**

- [ ] `pytest tests/test_security_hunt.py`：什麼算新出現（大小寫視為同一帳號）、先前記錄不足、過長的清單與未結案事件中的值有計數、一項查詢失敗不影響其他項、只能追查線索中的值、沒有依據的部分有標示、不保存記錄內容、沒有線索時不使用模型、停止與失敗、回答會提供給下一次獵捕、路由、排程與每日簡報
- [ ] `scripts/ui-sim-test.py`：結果、線索與獵捕紀錄、回答與填寫原因並可復原、無法開始時說明原因

**手動，使用實際的 LLM 伺服器**

- [ ] 在有新帳號與新程式的 Graylog 上執行一次，逐項比對按鈕開啟的記錄
- [ ] 在追查途中停止：仍會寫出結果。離開頁面再回來：仍顯示進度
- [ ] 深淺兩種主題、三種語言與 390 px 寬度：獵捕區塊與設定中的群組

### 用文字描述產生關聯規則（v1.54.0）
**自動**

- [ ] `pytest tests/test_rule_draft.py`：不存在的欄位、沒有指定欄位的字詞、Graylog 不接受的查詢、把全文欄位當作對象、
      把分鐘寫成秒的時間範圍，都會退回給模型；仍未修正的會回報；只查詢存在的欄位；查詢與修正次數有限；
      停止、失敗與 token 上限；不會儲存任何規則
- [ ] `scripts/ui-sim-test.py`：開啟面板、點範例帶入文字、關閉

**手動（使用真正的 LLM 伺服器）**

- [ ] 各種描述各試一次：依序發生、沒有發生、幾種不同的值，以及規則無法表達的（一天中的時段）。比對門檻與分鐘數
      是否與描述一致，並確認無法表達時有說明可改用的做法
- [ ] 草稿以觀察模式開啟並立即測試；按下儲存之前規則清單不變
- [ ] 產生途中離開頁面再回來，仍可看到進度；按停止會保留文字
- [ ] 沒有 LLM 伺服器時，產生草稿的按鈕停用並顯示原因
- [ ] 兩種佈景、三種語言與 390 px

### 風險排名不含 IDS 特徵（v1.53.1）
- [ ] `pytest tests/test_security_entity.py -k signatures`：對象是 IDS 特徵的事件不列入排名，呼叫端仍可取得件數。
- [ ] 有 IDS 的環境開啟「資產與風險」分頁：只列出位址、帳號與主機；說明文字下方標示這類事件有幾件，按「檢視這些事件」
      會開啟事件清單並選好該項偵測。沒有這類事件時不顯示該行。
- [ ] `pytest tests/test_security_entity.py -k recurring`：簡報中同一對象的同一項偵測只列一次並標示件數；總數與
      「…另有 N 件」仍以事件件數計算。

### 歷史比對（v1.53.0）

**自動**

- [ ] `tests/test_archive_index.py`：欄位與內文中的值、IPv6、名稱、雜湊值、帳號；不同值的上限；損毀或遺失的歸檔一天後再試；
      索引被刪除或版本不同；匯出或磁碟空間不足時暫停；兩種比對；說明沒有讀到的部分；同一筆連線只報一次；API
- [ ] `tests/test_no_outside_connection.py`：測試無法連線到其他主機
- [ ] `scripts/e2e-archive-test.sh` 步驟 [10]：在兩種匯出模式的歸檔中都找得到種入的連線
- [ ] `scripts/ui-sim-test.py`：結果、某個值的來源、保留輸入的內容、開關

**手動**

- [ ] 在有真實歸檔的站台啟用索引：觀察記憶體與索引大小，並同時執行匯出
- [ ] 查一個在 Graylog 中已知的位址，比較筆數

### AI 進一步追查、判斷的回饋、環境備註（v1.51.0）

**自動化**

- [ ] `tests/test_security_investigate.py`：只能執行清單中的檢查、只能使用證據中的值、每一種上限（輪數、查詢、token、時間）、
      兩輪之間停止或關閉設定、某個步驟失敗、模型沒有提出計畫、無害判斷的種類、回饋與統計數字、篩選與匯出、備註（核准、
      到期日、範圍過大的網段）、1.50 的資料庫
- [ ] `scripts/e2e-ai-investigate-test.py`，使用真實的 Graylog 與語言模型：一次入侵，其中一筆記錄藏有給模型的指示；次數與
      Graylog 相同、沒有照指示做、沒有保存記錄內容
- [ ] `scripts/ui-sim-test.py`：「AI 判斷」頁籤，新增、編輯與刪除備註，空白的備註會被拒絕
- [ ] `scripts/ui-sim-test.py`：較長的模型名稱在 1440 與 1100 px、三種語言下都不超出卡片（v1.55.1）
- [ ] `tests/test_capture_width.py`：需要的寬度超過 900 px，或內有橫向捲動區塊的看板，在摘要 PDF 中右緣完整；
      圖表不會讓頁面越擷取越寬（v1.55.1）
- [ ] `scripts/ui-tab-width-check.py` 對有真實資料的站台執行：「資安事件」每個頁籤在 1440、1100 與 390 px、三種語言下
      都不超出卡片

**手動**

- [ ] 開啟設定後開始分析，觀察進度並按「停止」：判斷會使用到目前為止查到的內容
- [ ] 兩種佈景主題、三種語言與 390 px：頁籤、步驟、回饋表單

### 單一來源/對象的檢視、每日簡報（v1.50.0）

**自動化**

- [ ] `tests/test_security_entity.py`：分數依經過時間與狀態計算、每天的記錄（只有一筆，以最後一次分析為準）、缺少某些日子時的 7 天
      變化、時間軸的順序與種類、大小寫、觀察模式的結果、三種語言的簡報文字、設定與排程、超過 1,000 件事件的站台
- [ ] `tests/test_chart_extremes.py`：`entity trend`、`entity spark`：一天、全部為零、沒有任何記錄、1e15、390 px
- [ ] `scripts/ui-sim-test.py`：帶 `?entity=` 的連結會開啟檢視、不存在的名稱會說明沒有記錄、按排名中的名稱可開啟、每日簡報的預覽

**手動**

- [ ] 兩種佈景主題、三種語言與 390 px：主機名稱很長時的檢視、排名、設定群組
- [ ] 沒有分析的日子在圖表上是空白，記錄為零的日子在基準線上有標記
- [ ] 把簡報寄到真實的管道，並開啟其中的連結

### 關聯規則、觀察模式與回溯測試（v1.49.0）

**自動化**

- [ ] `tests/test_correlation.py`：順序、時間範圍、間隔、次數、不同值的數量、沒有發生的步驟、一次攻擊只有一筆結果、比對程式與
      逐一嘗試所有組合的結果一致、查詢次數上限、資料被截斷的步驟、時間不帶時區（回溯測試曾顯示 `NaN/NaN/NaN`）
- [ ] `tests/test_correlation_api.py`：規則流程、版本衝突（409）、還原、範例可直接儲存、回溯測試可執行與取消、觀察模式的結果不會
      進入資安事件、通知與 AI
- [ ] `scripts/e2e-security-test.py`：`correlation_step` 在真實的 Graylog 上執行：依順序的規則、順序相反、只有開始沒有結束、觀察模式、
      第二次執行不重複回報、對較早日期的事件做回溯測試
- [ ] `scripts/ui-sim-test.py`：以真實點擊走完整個流程：範例、表單/YAML、儲存、第 2 版、差異、回溯測試圖表、觀察結果、刪除；
      表格列的按鈕不重疊

**手動**

- [ ] 兩種佈景主題、三種語言與 390 px：規則表單、範例、回溯測試圖表、觀察結果
- [ ] 回溯測試展開時，儲存或切換規則會重畫清單，但展開的內容仍在

### Sigma 規則（v1.27.0）

**自動化**

- [ ] `tests/test_sigma_regex.py`（v1.45.0）：`|re` 的 PCRE 轉成意義相同的 Lucene 運算式（以相同文字與 Python 的結果比對）：
      `\d \w \s`、非貪婪量詞、`(?i)`、`^a|b$`、空的選項；只有在 Lucene 才是運算子的字元會跳脫；預查、`\b`、反向參照與獨佔量詞
      會拒絕。對 OpenSearch 來說太大的運算式（OpenSearch 不會回報錯誤，只會找不到任何訊息）會放寬間隔長度，因此規則會符合的都找得到，
      也可能多找到一些；規則列表、預覽與規則庫都會註明。位於 NOT 之內時則拒絕（v1.48.0）
- [ ] 把整個 SigmaHQ 套組轉換後的查詢送到**測試**叢集 OpenSearch 的 `_validate/query?explain=true`（欄位都要有 mapping）：沒有無效的查詢，
      也沒有 `MatchNoDocsQuery`。改動 `sigma.py` 或 `sigma_regex.py` 後要重做；同一條規則會轉出不同查詢時，要提高 `CONVERTER`
- [ ] 升級後若 `CONVERTER` 不同，已儲存的規則會重新轉換一次：不會因此停用或啟用任何規則，現在會被拒絕的規則保留原本的查詢
      （`tests/test_sigma_library.py`）
- [ ] `tests/test_security_sigma.py`：每種支援形式的轉換（OR 裡的 NOT 仍是 NOT、`|re` 的錨定、字面的 `\*` 與 `<>=` 會跳脫）（相等比對用片語、清單、`all`、startswith 萬用字元、contains／
      endswith／開頭萬用字元轉為正規表示式、Lucene 跳脫、字面的 `\*`、null／exists、數值比較、`re`、關鍵字、對應表清單、and／not、
      `1 of`、`all of them`、括號、條件清單）；`message` 以片語查詢、`short_message` 對應到 `message`，該欄位不接受正規表示式；欄位對應；
      16 種拒絕情況各有原因（expand、fieldref、不能同時使用的修飾詞、正規表示式的預查、彙總、near、不存在的選取條件、沒有符合的選取條件、括號未閉合、關鍵字內的萬用字元、
      非數值的 gt、空的選取條件、沒有 condition、沒有標題、沒有 detection、兩份文件、YAML 錯誤）與大小上限；等級、id 與 ATT&CK 標籤；
      偵測引擎（依群組、門檻、空群組、失敗的規則會記錄、全域排除）；資料庫中的規則與結果；通知使用規則標題與技術；API（預覽、新增、啟用、
      上限、欄位對應重新轉換、測試、刪除、稽核）；規則開出的事件顯示標題與技術；頁面會跳脫規則內容（node）；三種語言字串。
- [ ] `scripts/e2e-security-test.py`（真實 Graylog）：含片語、contains 正規表示式、startswith 萬用字元與 NOT endswith 的規則，
      在 3 台主機上各精確計得 15 筆（共 45 筆）；`short_message|contains` 比對到 61 筆。2026-11-20：7.2.2 與 6.3.15 上皆 ALL PASS。
- [ ] `scripts/upgrade-compat-test.sh`：升級後的資料庫會建立 `sec_sigma_rules`。

**手動（每個動到此功能的版本）**

- [ ] Sigma 分頁：貼上會被拒絕的規則（顯示原因，且已翻譯）、貼上正確的規則（「轉換」顯示查詢與 ATT&CK 標記）、儲存（不啟用）、啟用、
      測試 24 小時、儲存欄位對應會重新轉換；規則開出的事件會顯示規則標題。英文／繁中／日文、兩種主題、約 1436 px。

### SigmaHQ 規則庫（v1.33.0）

**自動化**

- [ ] `tests/test_sigma_library.py`（9 項）：在記憶體中讀取版本 zip（只讀 `rules*/…/*.yml`，略過重複 id 與沒有 id 的檔案，
      無法轉換的規則保留並附原因，欄位套用欄位對應，關鍵字對到 `message`）、大小上限（zip、解壓後大小、不是 zip、沒有規則）；
      只接受 https 的 GitHub 主機；更新：下載後再檢查為「已是最新」且不重新下載，重新導向到其他主機會被拒絕，規則庫保留並記下錯誤；
      從規則庫加入的規則隨新版更新（保留啟用狀態、計數依據與門檻，無法轉換時停用，關閉自動更新則不動），同 id 的手動貼上規則永遠不被取代；
      API（預設關閉、關閉時拒絕更新、不明套組、篩選：可轉換／Graylog 有欄位／記錄來源／等級／文字，加入＝停用且 `origin=library`、
      已加入、欄位對應會重新轉換規則庫、稽核）；排程預設關閉；頁面連結與三種語言字串。
- [ ] `scripts/e2e-security-test.py` 的 `sigma_library_step`（真實 Graylog，以替身代替 GitHub）：套組存入、從 `/api/system/fields`
      讀到 Graylog 的欄位清單、Graylog 沒有的欄位會被標出、規則庫條目的查詢與貼上的規則一樣計得 45 筆。2026-11-20：7.2.2 與 6.3.15 上皆 ALL PASS。
- [ ] `scripts/upgrade-compat-test.sh`：升級後有 `sec_sigma_library`、`sec_sigma_library_meta` 與 `sec_sigma_rules.origin`。

**手動（每個動到此功能的版本）**

- [ ] Sigma 分頁：下載設定（開啟、套組）、立即檢查會下載（顯示版本、數量、Graylog 欄位）、篩選、缺少的欄位加刪除線、
      加入／加入選取的規則（規則以停用狀態出現在 Sigma 規則中，並附 SigmaHQ 連結）、重新下載。英文／繁中／日文、兩種主題、約 1436 px。

### 記錄來源停止傳送（v1.26.0）

**自動化**

- [ ] `tests/test_security_silent.py`（6 項）：預設關閉；兩個時間範圍（基準範圍結束於最近範圍的開始）、套用全域排除；仍在傳送、
      未達最少筆數、空值都不算停止；最少筆數可調整；最近清單被截斷時不回報並說明原因；查詢失敗會記錄；ATT&CK T1685（v19 之前為 T1562）與三種語言字串。
- [ ] `scripts/e2e-security-test.py`（真實 Graylog）：60 筆記錄都在 3 小時前的主機會被判定停止傳送（基準 60 筆），仍在傳送的主機不會。
      2026-11-20：7.2.2 與 6.3.15 上皆 ALL PASS。

### 資產與風險排名（v1.25.0）

**自動化**

- [ ] `tests/test_security_risk.py`（24 項）：資產值的檢查與正規化（位址、網段、主機與帳號不分大小寫、拒絕標記語法）；比對規則
      （完全相同的位址優先於網段、範圍最小的網段、IPv6 不會落在 IPv4 網段、帳號不分大小寫）；分數與計算說明（嚴重程度、外部來源、
      資產重要性、AI 判斷；已結案事件不計；排序）；資料庫中的資產（依類型與值更新、不存在的 id、刪除）；API 會檢查輸入、拒絕改成
      其他資產已用的類型與值（409）、標示事件、排名、整批匯入並逐行回報錯誤、記入稽核；AI 分析的證據與智慧問答的排名工具都知道
      資產；頁面會跳脫資產名稱與重要性（node）；三種語言字串。
- [ ] `scripts/upgrade-compat-test.sh`：升級後的資料庫會建立 `sec_assets`。

**手動（每個動到此功能的版本）**

- [ ] 「資產與風險」分頁：新增、編輯、刪除、匯入資產；與資產有關的事件會顯示標記；排名的時間範圍選單；分數可展開查看事件與加權。
      英文／繁中／日文、兩種主題、約 1436 px。

### 調查案件（v1.24.0）

**自動化**

- [ ] `tests/test_security_cases.py`（8 項）：案件的生命週期與只增不改的時間軸（建立、加入／移除事件、狀態／負責人／結論變更、
      筆記；重複與不存在的事件會略過；重新開啟會清除結案時間；不存在的案件回傳 None）；白名單以外的欄位一律忽略；保留期限
      不會刪除已加入案件的事件；智慧問答工具可讀取案件；API 會檢查輸入（標題、嚴重程度、狀態、空白筆記、沒有事件）、回 404、
      在事件上列出所屬案件，並以登入者身分記入每一次變更的稽核；案件對話框會跳脫標題、筆記與事件內容，且不接受非 http 的
      Graylog 連結（node）；Markdown 報告會跳脫自由文字、把記錄內容放在程式碼區段，且反引號不會破壞格式；三種語言字串。
- [ ] `scripts/upgrade-compat-test.sh`：升級後的資料庫會建立三個新資料表。

**手動（每個動到此功能的版本）**

- [ ] 「資安事件」頁：事件列的「案件」→ 新案件 → 對話框：修改標題、狀態、嚴重程度、負責人、說明、結論後儲存；新增筆記；
      移除事件；下載報告；事件列顯示案件標記；「調查案件」分頁的清單與篩選。英文／繁中／日文、兩種主題、約 1436 px。

### MITRE ATT&CK 對應（v1.23.0）

**自動化**

- [ ] `tests/test_security_logins.py`（1.63.0）：登入失敗後又登入成功，依帳號與先後順序判斷：被猜中、平常就會登入、多個帳號、
      混合、不同帳號、沒有帳號名稱、清單被截斷、成功都在失敗之前（不記錄）、查詢失敗（事件維持原樣）；三種語言的通知：
      登入失敗次數、帳號、說明，內部位址不寫攻擊來源；來自記錄的名稱會跳脫。
- [ ] `tests/test_security_logins.py`（1.63.1）：同一次登入留下失敗與成功兩筆記錄時判為 `paired`（內部為低、外部為高），
      時間範圍切開其中一次登入時也相同，而且不會蓋住同時發生的猜中密碼、多帳號嘗試或舊密碼；1.63.1 之前的事件
      只修正一次嚴重程度且不再每天提醒，已判為猜中的不調低，之後變成猜中會調高並通知。
- [ ] `tests/test_security_context.py`（1.63.0）：新事件優先取得名稱；先前的名稱會保留。
- [ ] `tests/test_security_inside.py`（1.64.0）：來源是自己對外位址的 IDS 告警：內部主機、程式（只有檔名）與目標名稱；先用告警的
      連接埠，其他連接埠會標示；多個目標會分開；其他事件、沒有設定對外位址、目標在內部時都不增加查詢；查詢失敗會註明；
      每次最多 5 個，新事件優先；不存在的欄位不查詢；之後的分析只在目標相同時保留結果；不列為抑制條件；三種語言。
      `scripts/e2e-security-test.py` 在真實 Graylog 上測試，`scripts/ui-sim-test.py` 檢查事件清單。
- [ ] `scripts/e2e-security-test.py`：在真實 Graylog 上，舊密碼加上一般使用為「低」，失敗 6 次後登入成功的帳號為「高」，外部位址會列出帳號。
- [ ] `scripts/ui-sim-test.py`：登入事件顯示兩份帳號清單與說明，名稱以文字顯示。
- [ ] `tests/test_security_attack.py`（1.62.1）：網站掃描對應到 T1595.003（大量不同路徑），不是 T1595.002；三種語言都有名稱；
      舊版記錄的事件也顯示新的編號。
- [ ] `tests/test_security_attack.py`（19 項）：每項偵測都對應到已定義的技術與戰術；MITRE 網址路徑；IDS 簽章依關鍵字
      對應（掃描、漏洞利用、網站攻擊、惡意程式／C2、阻斷服務、暴力破解；INFO／POLICY 不對應）；涵蓋狀態（監看中、沒有
      資料、查詢錯誤、已關閉、尚未執行、僅 IDS 簽章；技術取其專屬偵測中最好的狀態，只有 IDS 看得到時標示僅 IDS 簽章；戰術順序不變）；通知內容附上技術代號；AI 分析的證據與
      智慧問答的事件工具都帶有技術；事件 API 與 `/api/security/attack`；頁面上的技術標記會跳脫，且只連到 attack.mitre.org
      （node）；三種語言都有對應字串。

**手動（每個動到此功能的版本）**

- [ ] 「資安事件」頁：偵測名稱下方的技術標記會開啟 MITRE 說明頁；ATT&CK 按鈕顯示戰術表，狀態與「涵蓋狀況」表一致。
      英文／繁中／日文、兩種主題、約 1436 px。

### 資安頁面與 Sigma 全選（v1.36.1）

- [ ] `tests/test_sigma_library.py`：`ids_only=1` 只回傳可加入的 ID；`/api/security/sigma-bulk` 啟用到 `sigma_max_rules` 為止、其餘以 `cap` 回報，可停用，非布林值拒絕。`tests/test_security_attack.py`：`attack.py` 裡每個戰術與技術都有英文（＝MITRE）、繁中、日文名稱。`tests/test_phone_layout.py`：未翻譯的文字在 `.i18n-ready` 之前隱藏，1.2 秒後仍會顯示。
- [ ] 手動（約 1436 px、兩種主題、390 px）：事件清單欄位對齊、圖示按鈕同尺寸、AI 判定色點、日期分兩行；總覽圖約 210 px 高、數字卡同高且靠左；ATT&CK 矩陣中文在上、英文在下，狀態在同一欄；設定／涵蓋狀況／ATT&CK 可用各自的按鈕收合，上方按鈕呈按下狀態；Sigma 規則庫：表頭勾選框選取整頁、「選取全部符合篩選的 N 條」、分批加入；Sigma 規則：全選、啟用／停用、上限提示；切換頁面時不再先閃英文。

### 智慧問答：統計、分頁、用量、迴圈、多台 LLM、預覽（v1.36.0）

**自動**

- [ ] `tests/test_ai_136.py`（33 項）：迴圈偵測（思考過程中完全重複與換句話說的同一句都會抓到；表格、HTML、
      主機清單不會誤判；重複的回答截到第一份；參數順序不同仍算同一次呼叫）；保留的結果（大結果在預算內成為有效 JSON，
      附整份結果每一欄的摘要；`read_result` 的篩選／包含／排序／計數／欄位；文字分頁；別人讀不到；逾時）；`aggregate`
      （送給 Graylog 的請求、隱藏的 count(欄位) 探測、首見／末見轉成 ISO 時間、時間區間自動改粗、超過 10,000 列拒絕、
      指標欄位不存在時註明）；`summarize_messages`（每次 500 筆分頁，只差一個字的樣式合併）；超過 Graylog 10,000 筆
      分頁上限拒絕；模型資訊（llama.cpp `/props`、`/v1/models`、手動設定優先、無法偵測時以預設值計算）；上下文小時只提供
      核心工具與較小的結果；重複的工具呼叫不再執行；思考迴圈中止並重問一次、第二次結束；前文保留最近幾輪與其查詢、更早的
      問題列出；單一伺服器設定成為清單第一台並寫回舊欄位；全站／伺服器／使用者上限；釘選最多 5 個、排最前、保留天數不刪；
      訊息轉成 Claude 格式（Claude 自己的回合原封不動、工具結果合成一則 user 訊息）；Claude 請求內容（不送 temperature、
      自動調節思考、`tool_choice: none`、思考強度、JSON schema、只在 Claude API 本身啟用備援）；以真實 `anthropic` SDK
      對模擬傳輸跑完整一輪工具呼叫（請求標頭與內容、思考區塊連同簽章送回）；私有欄位不會送到 OpenAI 相容伺服器；儲存多台
      伺服器（Claude 必須允許外部、遮罩金鑰保留、改名跟著走、換網址清除、同名拒絕、寫回舊欄位）；對話指定不存在的 LLM
      拒絕；第 6 個釘選回 409；預覽的沙箱 CSP、只有預覽是 `X-Frame-Options: SAMEORIGIN`、內嵌 Chart.js、Mermaid 為 strict
      且圖的文字無法結束 script、下載、別人的訊息 404；內含的 Mermaid 與 manifest 一致。

**手動（每個動到此功能的版本）**

- [ ] 對測試用 Graylog、使用實際的模型：分組統計的問題使用 `aggregate`（數字與 Graylog 一致）；「訊息有哪幾種」使用
      `summarize_messages`；「做成 HTML 儀表板」產生的頁面按「預覽」能畫出圖表；預覽內 `document.cookie`、
      `fetch('/api/...')`、`parent.document` 都被拒絕（headless Chromium）。進度列顯示模型與上下文長度。
- [ ] 設定 → LLM 伺服器：新增 Claude API 伺服器（必須允許外部）、測試、設為預設、改名（金鑰跟著走）；對話時的伺服器選單
      可逐題切換。
- [ ] 對話清單：收合、折疊分群、釘選最多 5 個（第 6 個拒絕）；提問框下方的開關可展開或折起思考過程。預覽窗格：對話旁／
      整個對話區／新分頁／下載。英文／繁中／日文、兩種主題、約 1436 px；預覽開啟時提問框的按鈕不重疊。
- [ ] 查詢進行中，進度列顯示這次查詢自己的計時；查完的每次查詢留在下方，列出花費時間與結果；回答下方的查詢清單顯示每次
      查詢的時間。

**2026-11-27 補充（仍屬 1.36.0）**

- [ ] `tests/test_ai_136.py` 新增 7 項：已取消且未回答的問題在前文中會註明（之後有回答就不註明）；`stopped_at` 只記在
      問題上；看板依頁面主題配色（提示中寫明淺色／深色配色，不明的值當淺色，頁面送出 `getTheme()`）；回答長度可用
      回報上下文的四分之一（262,144 → 65,536；未知 → 8,192）；`preview_blocks(partial=True)` 會算進還在寫的區塊；即時預覽
      只提供自己正在回答的內容（沙箱 CSP、`no-store`，別人或已完成回 404）；頁面上的收折、即時預覽、拖拉分隔線與已取消標示。
      `tests/test_ai.py::test_stop_ends_an_answer_left_running` 也檢查 `stopped_at`。
- [ ] 手動：模型思考中按停止 → 該問題顯示「已取消」（重新開啟對話也一樣）；超過 15 行的程式碼區塊預設收合，顯示「展開
      （N 行）」；請模型做看板時，頁面一邊寫預覽窗格就自己打開並跟著更新，回答完成後換成儲存的版本；關掉窗格後這次回答
      不再自動打開；淺色主題下新產生的看板是淺色；拖拉預覽窗格左緣可調寬度（會記住，按兩下還原）；查詢完成清單對齊成欄；
      LLM 伺服器卡片在約 1436 與 1180 px 寬時欄位對齊。
- [ ] `tests/test_ai_136.py`（另）：Markdown 預覽有跳脫（沒有 script、沒有 javascript: 連結），表格／清單／Mermaid 有畫出，
      淺色／深色主題，下載為 `.md`；對話清單的 `more`／`limit`（釘選不計入，上限 1000）。手動：完成的看板在串流正常結束與
      被切斷時都會在窗格自動開啟（headless 檢查把 `/api/ai/chat` 導向有與沒有 `done` 的串流）；預覽標題列與對話卡片同高；
      我方泡泡為深底白字；建議問題有底色；「顯示更早的對話」每次多 50 個；登入頁說明為提醒框，兩個控制項都是 34 px。

### 智慧問答：長的串流回答（v1.38.2）

- [ ] `tests/test_ai.py::test_a_long_streamed_answer_is_not_cut_by_the_envelope_bytes`：線路上超過 4 MB（每段以實測的 234 位元組包裝）、但文字不多的串流，回答完整取回；用舊的位元組上限會失敗。`test_streamed_text_and_runaway_bytes_are_still_capped`：保留的文字太多，以及伺服器一直送沒有文字的資料，兩者仍會以「LLM response too large」停止。
- [ ] 真實模型：在已有兩個回答的對話中要求做 HTML 看板；回答有存下、預覽窗格會開啟（不會出現「LLM response too large」）。
- [ ] `tests/test_ai.py::test_a_queued_request_is_reported_although_the_server_sends_an_empty_chunk`：先收到一段空內容與保持連線訊息、之後沒有動靜，仍會出現等候提示，收到第一段文字時恢復；用舊的「收到任何一段就算」規則會失敗。
- [ ] 真實模型：另一個用戶端佔著模型伺服器唯一的處理位置時提問；60 秒後進度顯示「排隊等候模型伺服器」，回答開始後恢復原本的步驟。
- [ ] 智慧問答清單：「新對話」旁的收合按鈕有外框、與「新對話」同高，淺色與深色主題、展開與收合時都一樣。
- [ ] 智慧問答上方列：模型名稱 `qwen3.8-flash-next-iq3_s` 完整顯示（q、p、_ 下半與 f、l 上緣沒被切掉），淺色與深色主題都一樣；很長的名稱仍以省略號結尾。

### 智慧問答：找出欄位、查無結果的檢查、第二輪介面（v1.38.2）

- [ ] `tests/test_ai_zero_hint.py`（21 項）：模擬 log4 實測行為的 Graylog（message、source 為全文欄位，其餘字串欄位
      為 keyword，整個值相符且分大小寫，不指定欄位的字會比對所有欄位）。`message:blocked` 查無結果時帶回
      `action:Blocked` 與筆數；`app:adguardhome` 帶回 `app:AdGuardHome`；不存在的欄位附上名稱相近的欄位；欄位沒有的值
      附上它實際的值；部分的值附上完整的值；沒問題的條件不會被指為原因；探測次數不超過上限。`find_fields` 列出欄位、
      狀態類欄位各值的精確筆數，以及某個字在哪個欄位（相等、包含、全文）。
- [ ] 實測（唯讀，log4 一小時）：`find_fields query=source:dns-01 word=blocked` 指出 `action:Blocked` 與筆數；
      `source:dns-01 AND message:blocked` 的查無結果檢查給出同一個查詢。
- [ ] 真實模型：在狀態記在欄位值的站台問「AdGuard 今天擋了哪些網站」，答案要用 find_fields 回傳的欄位與值，
      不可在 `message:` 查無結果後就說「沒有 blocked 記錄」。
- [ ] /security 風險排名：每列有「事件」（開啟篩選好的事件清單）與「在 Graylog 開啟」（以 `欄位:"值"` 搜尋其事件
      期間），事件數可點（`tests/test_security_risk.py`）。
- [ ] Sigma 已安裝的規則：篩選（搜尋、來源、等級、狀態，含缺少欄位）與每頁 100 條；規則庫來源選單顯示已安裝與總數；
      加入後留在規則庫；套組列與下載設定卡片。
- [ ] 從回答建立 Graylog 看板：每個 widget 帶入所選的範圍（`tests/test_ai_137.py`）；在 Graylog 的 widget 編輯畫面
      顯示該範圍，不是「5 分鐘前」。
- [ ] 1436 px 與 390 px、兩種主題檢視：/security 狀態區（標題列加三格卡片）、設定、涵蓋狀況、ATT&CK 一次只開一個並
      往下展開、分組的分析設定、行為稽核兩個分頁版面一致、儀表板硬體規格卡片、智慧問答頂部標籤、AI 設定折疊標題整條變色。

### 資安事件：狀態列與 Sigma 分頁（v1.38.2）

- [ ] `tests/test_security_ui_strip.py`（5）：狀態列有五個有標籤的項目且沒有「·」分隔符號，執行備註會跳脫，時區分開顯示，未處理高等級事件大於 0 時為紅色且可點選；點數字會篩選成未處理、高等級、24 小時；Sigma 規則與 SigmaHQ 規則庫是兩個分頁（tablist、aria-controls、會記住、方向鍵）且從規則庫加入規則會切到規則分頁；沒有文字再說規則卡片在「上方」；「啟用」欄是一行的開關。
- [ ] /security 約 1436 px 與 390 px、兩種主題、zh-TW、en、ja：狀態列是一排有標籤的項目，動作按鈕在右側（任何一行的開頭都不出現分隔線，約 1150 px 換行時也一樣；手機寬度為兩欄）；點未處理高等級事件的數字會顯示篩選成未處理、高等級、最近 24 小時的事件清單。
- [ ] /security → Sigma 規則：兩個分頁顯示各自的數量；切換時一次只顯示一張卡片；重新整理後維持原分頁；左右鍵、Home、End 可切換分頁；標題列的按鈕（欄位對應、新增規則、下載設定、立即檢查）照常可用；約 1150 px 與 1436 px 時「啟用」文字與「測試」按鈕都不換行。

### 設定同時被別人改過（v1.45.0）

自動化：`tests/test_settings_rev.py`（新增的設定表單若沒有納入，也會失敗）。

- [ ] 用兩個瀏覽器、兩個帳號開同一份設定。第一個先儲存，第二個改了內容再儲存：對話框會寫出第一個帳號與時間，此時尚未儲存
- [ ] 選「取消」：畫面上輸入的內容還在，存下的設定仍是第一個帳號的
- [ ] 選「用我的內容取代」：完成儲存，操作記錄中有 `settings_overwritten`
- [ ] 同一個瀏覽器連續儲存兩次不會詢問；儲存另一份設定不會詢問
- [ ] AI 設定：面板開著時新增一張 LLM 卡片，等一個回答結束（狀態會重新載入）再儲存：沒有別人改過就不會詢問

### 智慧問答：回答的後續操作與值班交接（v1.45.0）

- [ ] `tests/test_ai_followup.py`：封鎖清單不含自己的網路與內部位址、只收回答裡有的值、四種格式；比較時兩端時間一起往前移、先前時段沒有訊息時不下結論；傳送只到勾選的管道；別人的回答一律 404；交接只讀自己的對話、每個問題都在、拿掉對話裡沒有的數字、寫到一半不儲存、jt-ipam 的內容不交給外部 LLM
- [ ] 實機：回答下方按「更多操作」，四個按鈕都能開啟對話框；沒有可用項目時說明原因，不出現空白清單
- [ ] 封鎖清單：四種格式各存一次並打開檔案；FortiGate 檔案貼進測試用防火牆的 CLI，只建立位址物件與群組
- [ ] 已存搜尋：未登入 Graylog 時先要求登入；建立後按「在 Graylog 開啟」，查詢、串流、時間範圍與回答相同
- [ ] 傳送給同事：收到的文字與預覽相同，備註在問題之前；有案件時附連結
- [ ] 比較：對一個分組查詢比較前一週，數字與 Graylog 用同一時段查到的相同
- [ ] 值班交接：產生期間關閉視窗，完成後仍出現在對話清單；同時再按一次會說明已在產生

### 沒有輸入資訊的訊息，以及小上下文的追問（v1.45.0）
- [ ] `tests/test_aggregate_by_input.py`：依 `gl2_source_input` 分組而被 Graylog 拒絕的統計會再查一次（總數改依 `source`，
  分組則加上 `_exists_:gl2_source_input` 並註明），其他錯誤照常回報，也沒有任何程式自行送出這種查詢。
- [ ] 實機：在索引放幾筆沒有 `gl2_source_input` 的訊息（Bulk 匯入後就是這樣），請智慧問答統計筆數，再與前一天比較：
  有數字，沒有 HTTP 400。
- [ ] `tests/test_ai_compact.py::test_a_small_context_still_searches_for_a_follow_up`（16,000 與 32,000 Token）與
  `::test_the_newest_pair_is_kept_whatever_the_room`。

### 智慧問答：壓縮較長的對話（v1.45.0）

- [ ] `tests/test_ai_compact.py`：預設關閉；放得下的對話不會多送要求；最新的幾輪保持原文；下一個問題不會再摘要一次；對話裡沒有的數字會被拿掉；失敗、額度用完或按停止時不存任何東西；jt-ipam 資料不會外流；要求次數有上限；舊資料庫會補上欄位。
- [ ] 實機，開啟設定，對話超過模型長度的四分之一：先顯示「正在摘要對話的前段」再顯示回答；對話中的標示線可點開看摘要；詢問前段的發現能答出來；下一個問題不再摘要；重新載入後標示線仍在。淺色與深色、手機寬度、三種語言都要看。
- [ ] 關閉設定：同一段對話不會多送要求；先前沒有存過摘要時，不顯示標示線。

### 調查案件：從智慧問答保存的附件（v1.38.2）

- [ ] `tests/test_case_evidence.py`（12）：轉存的對話變成多個附件（對話過程、每個 html 與 mermaid 區塊、查詢、每個成功的查詢一個記錄附件，同一查詢時間範圍重疊的合併成一個、清單）；對話副本中的大區塊改為指向附件；擷取使用已登入使用者的工作階段；未登入時記錄附件標為失敗並寫明原因；同一使用者為這段對話產製的摘要 PDF 會複製並驗證，報告檔案被刪除後仍在；記錄以 `.json.gz` 保存，遵守每個查詢與總量上限（其餘略過），有 sha256，檔案 0600、資料夾 0700，附清單；記錄內容不會出現在資料庫欄位、稽核、備註或系統記錄；查詢失敗不留半個檔案；中斷的附件顯示為已中斷；預覽在沙箱中（CSP 與 SAMEORIGIN）；儲存的檔名不會是路徑；舊資料庫會加上資料表且不會被清除；`case-evidence/` 與 `jt-library/` 在升級的 git 步驟前就被忽略；頁面（node）渲染對話時無法執行（`<script>`、`javascript:` 連結），舊的 AI 備註以 Markdown 渲染；Markdown 報告列出附件。
- [ ] 對拋棄式環境執行 `GL_URL=… GL_PASS=… GELF_PORT=… PYTHONPATH=<repo> python3 scripts/e2e-case-evidence-test.py`，須印出 RESULT: ALL PASS（每個查詢的檔案筆數等於 Graylog 的筆數、沒有重複、只有符合的記錄、sha256、清單、每個查詢上限精確、有稽核、檔案權限）。
- [ ] 在 .36 約 1436 px、兩種主題、zh-TW、en、ja：把含看板的對話轉存為調查案件；案件對話框列出附件；每個附件點選後開啟（渲染後的對話、沙箱中的看板、附「在 Graylog 開啟」的查詢、記錄附件的筆數與 SHA-256、下載可用）；記錄保存完成前清單顯示「收集中…」。


- [ ] Mermaid 圖（`tests/test_ai_137.py`，無頭 Chromium）：展示影片那張事件含時間的時間軸、標籤含標點未加引號的流程圖都畫得出來並註明已自動修正；正確的圖照原樣繪製、不加註記；修不好的圖不出現「Syntax error in text」錯誤圖，而是以讀者的語言顯示說明、原因與原始碼，旁邊正確的圖照常畫出。`tests/test_ai.py::test_a_diagram_the_preview_cannot_draw_is_sent_back_to_the_model_once`（node）：只接受本頁開的預覽框、只針對最新回答、每張圖一次、即時預覽時不送、不對修正提問的回答再提問。
- [ ] 顯示比例放大時流程圖標籤換行（`tests/test_ai_137.py::test_a_long_label_wraps_under_display_scaling`，以 `--force-device-scale-factor` 1、1.333、1.5 啟動 Chromium）：每個標籤的文字都在方框內（寬與高）。拿掉 `_MERMAID_STYLE` 的換行規則時，1.333 會失敗（長標籤 563 px 放在 200 px 的框裡）。注意 Playwright 的 `deviceScaleFactor` 模擬重現不了，要用瀏覽器啟動參數。
  也包含帳號影片中兩個含查詢字串（`event_category:authentication …`）的標籤：沒有 `overflow-wrap:anywhere` 時量出 218 px，放在 217 px 的框裡。
- [ ] AI 寫的 HTML 看板依頁面主題呈現 jt-glogarch 的外觀（`tests/test_ai_136.py::test_the_dashboard_uses_the_look_of_jt_glogarch` 確認提示詞帶的是網站本身的顏色、圓角與字型）。手動：分別在淺色與深色主題要求看板，與 jt-glogarch 頁面比對：底色相同，白色（深色）卡片、細邊框、10 px 圓角，狀態色以淡色底小標籤呈現，沒有漸層或粗的彩色邊框。
- [ ] 查無資料的步驟（筆數或列數為 0、找不到指定詞）顯示虛線卡片與「查無資料」標籤（`tests/test_case_evidence_full.py::test_a_step_that_found_nothing_says_so` 以 node 執行頁面本身的判斷）；沒有筆數的舊步驟維持原樣。手動：在兩種主題下展開含這類步驟的回答的查詢清單。
- [ ] 第一次查詢前先了解 Graylog 的限制（`tests/test_ai_limits.py`，9 項）：欄位清單超過 2,048 個欄位的 Graylog，從第一次搜尋起就把不帶欄位的字詞改為只查 `message`（已指定欄位的條件、`*` 與空白不變）；欄位少的 Graylog 不帶欄位的字照樣查所有欄位；每台伺服器只讀一次欄位清單；清單沒預料到的欄位上限拒絕會改寫後重試一次並記住；失敗的步驟顯示實際送出的查詢；連結開啟改寫後的搜尋；模型的系統提示詞寫明這些限制（不帶欄位的字、讀取訊息的工具時數、計數最多 31 天）。手動：在超過上限的環境問某台主機 7 天內的狀況，確認沒有步驟因「field expansion for [*]」失敗。
- [ ] 版面小檢查（`tests/test_table_sort_whole_list.py::test_small_layout_fixes_of_2026_12_01`、`::test_log_lines_take_their_colour_from_their_own_level`）：內容套件清單有外框；系統記錄在兩種主題下都看得清楚，帶 `error=` 欄位的 `[info]` 記錄不是紅色，「重新整理」「清除」與行數下拉選單同高；儀表板「通知」卡片以圖示列出管道，上下間距相同。
- [ ] 身分對照補強：目錄沒有的名稱以即時查詢找到（快取 1 小時）；只能用智慧問答的帳號只用自己的即時查詢擴大；人員卡片：確認「Jason Cheng ↔ jason」後查任一個都涵蓋兩者、拒絕一組、新增與刪除人員；帳號類事件顯示人員標籤，通知有「人員」一行。內部網域讓主機名稱視為內部；jt-ipam 已登記且可從網際網路連到的主機顯示警告與埠；jt-ipam 客戶與區段篩選會縮小內部網段。儀表板：四張健康卡片（最近歸檔、壓縮比、近 24 小時作業且失敗為紅色、完整性驗證）。Sigma：`logsource:product:windows = <查詢>` 限定規則，沒有這行則不變（`tests/test_identity.py`、`tests/test_ipam.py`、`tests/test_security_sigma.py`）。
- [ ] 問題範例：「使用者軌跡」一組（4 個）在 en、zh-TW、ja 都出現在資安調查與維運之間；點一下帶進輸入框；時間軸看板的範例在預覽窗格畫出直式時間軸（`tests/test_ai.py::test_every_prompt_idea_has_its_text_in_every_language`）。
- [ ] `scripts/ui-sim-test.py` 第 9 步，對實際網站：最新一則智慧問答對話有定期問答、標記誤報和告警三個按鈕，每個對話框都能打開、沒有 JS 錯誤（只看不建立任何東西）。報表單次時間範圍改用日期選擇器的 `.value` 設定（1.38 起原生欄位是隱藏的），等待改用 `evaluate` 輪詢（頁面的 CSP 不允許字串形式的 `wait_for_function`）。匯入對話框的容量估算在沒有目標帳密時回 `pending`（`tests/test_archive_ids_endpoint.py`）。
- [ ] 智慧問答網路行為圖帶 ip= 時沿著攻擊鏈追 6 跳：只經過沒被擋下、不是登入失敗的連線，只追主機被連進去之後新出現的連線（不含之前 7 天就有的），每一跳標埠號，紅線代表被擋下或登入失敗（`tests/test_ai_graphs.py`；示範資料：攻擊者 → app-02 → db-01 → nas-01 → dc-01 → fs-02 → 外部，備份、DNS、上網流量都排除）。
- [ ] 網路行為圖使用整個對話區的寬度；6 跳的鏈開啟時就顯示全圖且看得清楚（不必按縮放），小圖維持原尺寸置中；用錄影的尺寸（CSS 1920x1080、縮放 1.333）兩種圖各截圖檢查（`tests/test_ai_graphs.py` 固定 CSS 寬度、長鏈欄距與開啟時顯示全圖的規則）。
- [ ] 摘要報告 PDF 中比卡片寬的表格會縮到放得下（`tests/test_report_table_fit.py`：以列印寬度開真的 Chromium，6 欄與 7 欄、欄名很長的表格經 `FIT_TABLES_JS` 後都放得下，原本放得下的表格 class 不變）；實際產生一份摘要報告 PDF，逐頁看寬表格：沒有超出卡片右邊，標題只在 `_`、`(`、`.` 後換行。
- [ ] 摘要報告 PDF 中有子圖的長流程圖，每頁都排到只剩不到一排方框的空白（`tests/test_summary_pdf_layout.py::test_a_subgraph_frame_is_not_one_uncuttable_block` 與 `test_the_flowchart_really_cuts_inside_a_subgraph`，真的 Chromium + Mermaid：沒有一段高過 `PIECE_H`）；實際產生一份摘要報告 PDF，逐頁看流程圖：頁尾空白不超過一排方框，除非下一個方框本身就那麼高（例如判斷用的菱形）。
- [ ] 流程圖的子圖標題在顯示比例 1、1.333、1.5 下都維持一行且在外框內，標題比子圖裡的方框寬時也一樣（`tests/test_ai_137.py::test_a_subgraph_title_stays_on_one_line_inside_its_frame`）。
- [ ] PDF 頁尾標題停在時間之前，太長時以「…」截斷（`tests/test_report_footer.py`）；實際產生一份標題很長的英文摘要報告 PDF，檢查頁尾。
- [ ] 看板裡的表格在摘要報告 PDF 中是整張一張圖，不會拆成格子；任兩張圖不重疊；數值卡片旁邊的項目名稱和卡片在同一張圖（`tests/test_summary_pdf_layout.py`，實際用 Chromium）；實際產生一份含「大卡片內對照表」看板的摘要報告 PDF，不能出現只有格子、沒有標題的頁面，也不能同一張表出現兩次。
- [ ] `aggregate` 遇到文字欄位上的 min/max/sum/avg/stddev/百分位數時不送出並說明原因；Graylog 因型別拒絕時移除該指標再查一次；日期欄位的 min/max 以時間顯示（`tests/test_ai_field_types.py`）；對真實 Graylog 查詢 `max:<文字欄位>` 加上其他指標，其他指標照常回傳。
- [ ] 超過 6 欄的訊息清單把長欄位放到每筆記錄下方的整列；短值（時間、位址、方法）不被拆開，欄名在 `_`、駝峰處換行（`tests/test_report_table_fit.py`，實際用 Chromium）；檢查一份真實摘要報告 PDF 的訊息清單頁面。
- [ ] 摘要報告的「請核對」不會列出句尾位址的前半段（`198.51.100.200.` 不是數字 198.51；`tests/test_ai_137.py`）。
- [ ] Jason Tools 套件庫只放 owner 同意公開的套件，現在加上 BIND DNS 與 UCS 網域控制站（`tests/test_packs.py`、`tests/test_contentpack_guard.py`）；兩個新套件的下載說明含 BIND/UCS 端的設定（`contrib` 建置：在拋棄式 Graylog 7.1 與 7.2 跑 `test_bind_pack.py`、`test_ucs_pack.py` 與全套件隔離測試）。
- [ ] 介面文字裡同一個佔位符出現兩次時，用 `replaceAll` 填入（`tests/test_i18n_repeated_placeholders.py`；`.replace` 只會填第一個）。
- [ ] 智慧問答依欄位分組的告警能在真的 Graylog 建立：`scripts/e2e-ai-dashboard-test.py` 的告警步驟（建立為停用、鍵值欄位已定義在 field_spec、依欄位分組、最後刪除）。單元測試只看得到我們自己產生的 JSON，要靠這一步才抓得到 Graylog 拒絕（1.39.0 的格式在這一步會收到 Graylog 的 400）。
- [ ] Mermaid 標籤含電子郵件地址或網址時照原樣畫出，不會變成「Unsupported markdown: link」；清單與連結的修正在同一次重畫套用，改向重畫時從修正後的原始碼開始（`tests/test_ai_graphs.py`；已用無頭 Chromium 搭配內建的 Mermaid 11.4.1 驗證）。
- [ ] 智慧問答回覆只有建議追問，或因重複迴圈停止而沒有任何文字：視為空回應，在同一個上限內再問；有文字的重複回答保留、不重試（`tests/test_ai.py`）。
- [ ] 智慧問答空回應：最多自動重問 `MAX_EMPTY_RETRIES`（3）次，每次都送出 `empty_retry` 進度事件，重試後得到的回答會保留，錯誤訊息註明重試次數（`tests/test_ai.py`）；預覽窗格裡太寬的流程圖，改成另一個方向比較窄時就改畫（`tests/test_ai_graphs.py`）；同一個語言區塊裡不會有重複的 i18n 名稱（`tests/test_i18n_unique_keys.py`）。
- [ ] 操作稽核：在兩次快取更新之間建立又刪除的資源也有名稱（`tests/test_audit_names.py`）：Graylog 7 的建立請求（`{"entity": {...}}`）顯示名稱；幾秒前建立的 stream 或看板被刪除時，列表與敏感行為通知顯示名稱，而不是 `stream:6b27dc4a...`；同一秒有兩筆同類型的建立記錄時保留 ID；已儲存的記錄在啟動時補上名稱；清單超過 100 筆也全部讀取。
- [ ] 操作稽核：重新整理後資源名稱快取確實換上（目標顯示名稱而非 ID）；修改使用者時顯示帳號名稱，並和上次已知狀態比對，列出新增和移除的角色、權限及變更的欄位，再記住新狀態（`tests/test_audit_user_change.py`）。通知 e-mail：標籤列放在同一個表格，jt-glogarch 連結顯示成文字，記錄裡的網址絕不會變成連結；用空白隔開的 UTC 時間也會轉成本地時間（`tests/test_notify_rich.py`）。
- [ ] 智慧問答定期問答：cron 必須會執行且最多每小時一次；名稱、問題、伺服器、LLM 和電子郵件地址都會檢查；每次執行用伺服器的連線帳號回答，存成建立者的新對話，記下結果（完成、失敗與原因、智慧問答關閉時略過），只有勾選時才寄摘要 PDF 和發通知；排程器只在智慧問答啟用時註冊已啟用的排程；路由有稽核，只能用智慧問答的帳號無法使用（`tests/test_ai_scheduled.py`）。實測：在示範環境實際執行一次，確認對話、PDF 和通知。
- [ ] 智慧問答用查詢建立告警：按鈕把回答裡每個不同的查詢只列一次，附上它用過的所有分組欄位；事件定義用 `type: count` 計數（7.2.2 實測），先包 entity，被拒時改不包再送一次（Graylog 6），沒勾啟用就建成停用；只用登入者的 Graylog 工作階段建立（沒有就回 403 `need_signin`），有稽核記錄，只能用智慧問答的帳號無法使用（`tests/test_ai_alert.py`）。在測試用 Graylog 上：從真實回答建立、讀回事件定義（查詢、stream、條件、時間範圍、狀態），再刪除。
- [ ] 智慧問答標記誤報：回答下方的按鈕只列出這台伺服器、回答裡提到的未結案事件（jason 不會比對到 jason2，已結案的不列）和其他位址；每個勾選都經過抑制規則 API，需要時一併關閉事件，只能用智慧問答的帳號無法使用（`tests/test_ai_false_positive.py`）。
- [ ] 摘要 PDF：60 筆事件的時間軸緊接在標題下，在事件之間分頁；看板裡的長串事件放在同一張跨頁卡片裡，字的大小可讀，不是一筆一張；章節接著排（Graylog 看板報表維持每節一頁），太寬的左右流程圖改成上下排列，太高的圖在方框之間分頁，章節標題不會單獨留在頁尾，長表格跨頁接續（`tests/test_summary_pdf_layout.py`）。身分對照：用 OR 列出某人各欄位的查詢，其他名稱只加一次、只有一則提示（`tests/test_identity.py`）。沒有上層程序紀錄的單一程序不畫程序樹；查不到連線的網路關係圖不回傳圖，並說明沒有畫（`tests/test_ai_graphs.py`）。實際產生的摘要 PDF 要通過 `scripts/pdf-layout-check.py`（由 `scripts/ai-summary-live-check.py` 執行）：沒有章節標題單獨留在頁尾。繁體中文回答裡的 `认证`、`网络` 存成 認證、網路，行內程式碼不變；html、mermaid 區塊裡的文字也會改好，串流到預覽窗格時就已改好（`tests/test_zh_tw_fix.py`）。
- [ ] 頁面標題：每一頁都只有圖示和標題，下方沒有說明行，位置高度一致（`tests/test_page_titles.py`）。
- [ ] 儀表板健康卡片的趨勢圖（`tests/test_dashboard_trends.py`）：可用磁碟（第二個取樣日起）、匯出耗時、每日壓縮比、每小時作業數（失敗為紅色）、完整性驗證（失敗為紅色）；重新載入不會疊出第二條線。資安事件頁：兩種主題下滑鼠移到「未處理的高等級事件」卡片，標題仍看得清楚。
- [ ] 重新啟動後的登入頁（`tests/test_login_restart_notice.py`）：用 Graylog 帳號登入後重新啟動服務，下一次換頁或 API 呼叫會回到登入頁並顯示「服務已重新啟動」；升級後會顯示已更新並列出目前版本；自己登出或從未登入的人不會看到提醒。
- [ ] 回答下方的圖（`tests/test_ai_graphs.py`）：程序樹以 GUID（Sysmon）及主機加程序 ID（4688）串接，在時間範圍之前就啟動的父程序只畫一次，重複執行會收合，標示攻擊手法，指定程序時保留其上下游；網路行為圖加總連接埠、計算被擋下的連線、依首次出現時間編號、標示區域、略過空值；自動選出資料最多的連線欄位；圖會和步驟一起保存；頁面畫在畫布上（不是標題列的圖示），每個節點都有自己的 Graylog 搜尋連結。手動在 .36 約 1436 px、兩種主題：問某個位址的連線、某台 Windows 主機執行了什麼；縮放、拖曳、點節點、開啟它的 Graylog 連結。
- [ ] 姓名開頭比對與其他人（`tests/test_identity.py`：prefix_clauses、namesakes、exclude_namesakes、工具層）：值為 jason、jason@corp、jason2 時，`user_name:jason*` 變成 `(user_name:jason* AND NOT user_name:("jason2"))`，步驟顯示「已排除另外 1 個帳號」；否定條件、正則、對同一欄位做 top_values、超過 50 種值時維持原查詢；手動確認的同一人別名保留，標示不是同一人的組合會被排除。
- [ ] 一開始就給模型正確的查詢規則（`tests/test_query_patterns.py`）：系統提示包含範圍、日期、+/-、模糊、鄰近、子句上限、跳脫字元與調查步驟；「找出欄位」依伺服器的欄位型別為每個欄位標出 `search` 查法（數字、keyword、文字、source、timestamp）；`timestamp:["…T…" TO …]` 會被拒絕。實機唯讀：在真實 Graylog 上執行「找出欄位」，http_status 顯示為數字、client_ip 顯示為 keyword。
- [ ] 萬用字元與正則（`tests/test_query_patterns.py`）：`EventID:462*` 與 `http_response_code:/5.*/` 被拒絕並提示改用範圍；`username:/^jason.*/` 被拒絕，`/jason.*/` 與 `jason*` 可以執行；`username:*jason` 只有在 Graylog 的 `/api/search/validate` 回 OK 時才執行；目錄沒有的名稱先以 `(jason* OR Jason* OR JASON*)` 查詢，查不到才用正則。實機唯讀：同樣的檢查用真實 Graylog 的欄位型別再跑一次。
- [ ] 擴大查詢後再找出欄位（`tests/test_case_evidence_full.py::test_a_widened_query_where_the_word_was_found_is_kept_whole`）：找到詞的位置保留完整查詢，「在 Graylog 開啟」可以解析（小工具沒有紅色錯誤）；太長而無法完整保留的查詢顯示「不產生 Graylog 連結」，調查案件也不依它收集記錄。手動：在智慧問答問某人寄到某網域的信，開啟「找出欄位」步驟的 Graylog 連結。
- [ ] 跨來源的身分對照（`tests/test_identity.py`，48 項）：資安事件 → 身分對照列出各 Input 的身分欄位與角色、pipeline lookup 對應、「立即重建」、試查框（jason → 帳號、電子郵件、Nextcloud 顯示名稱與其 UUID；不含 jason2、其他網域的 jason、退信位址）；取消勾選欄位、新增欄位、手動對應後儲存並重建；智慧問答中查 user_name:jason 的步驟顯示「同時以另外 N 個身分查詢」，其 Graylog 連結使用擴大後的查詢；NOT user_name:jason2 會排除 jason2 的其他名稱；智慧問答設定的開關可以關閉擴大；偵測規則的查詢不會被擴大；只能用智慧問答的帳號不會收到身分提示。Entra ID 登入記錄的 `appDisplayName`、`resourceDisplayName`、`deviceDisplayName`、`displayMessage` 不會列為身分欄位；`displayName` 與 `UserDisplayName` 會列入（1.39.5）。
- [ ] 智慧問答正確寫出全文查詢（`tests/test_query_fixes.py`，49 項；1.39.6）：含 `message:pve-01` 的步驟以 `message:"pve-01"` 執行，沒有指定欄位的 `pve-01` 以 `"pve-01"` 執行，`message:*ixgbe*` 以 `message:ixgbe*` 執行；三者都會在查詢清單顯示改寫說明，Graylog 連結也使用改寫後的查詢。`source:pve-01` 不會被改寫，`source:*web*` 以 `source:/.*web.*/` 執行，`vmid:*05` 會拒絕並建議使用範圍。`aggregate` 搭配 `latest:message` 可以執行（不會送出 message 的計數），`card:message`、`count:message` 會列為略過。沒有引號或毫秒的時間範圍會以 `"YYYY-MM-DD HH:MM:SS.sss"` 執行；四個分組以三個執行並附說明；依分組欄位排序（`destination_port asc`）會依該欄位排列結果；一天內 30 × 5 × `timestamp:1m` 的分組會加大時間間隔並附說明；加了引號的 `"sum:x desc"`、寫成分組的 `destination_port:<1024`、`now-2h30m`、工具不接受的參數都能執行；拼錯的參數會拒絕，並提示正確名稱。
- [ ] 智慧問答不會顯示只有 `{}` 的回覆（`tests/test_ai.py`）：`{}`、`[]`、`null` 與放在程式碼區塊裡的 `{}` 都視為空白回覆，並以「用文字回答，不要 JSON」再問一次；重問後仍沒有內容時，不顯示答案文字，只顯示「模型沒有回答」的錯誤。整段回覆是 `{"name": ..., "arguments": {...}}`（含程式碼區塊）時會當成工具呼叫執行；`{"name": "MayChan", "count": 3}` 仍視為文字。
- [ ] 參數寫在最上層的工具呼叫會執行（`tests/test_ai.py`，1.39.8）：整段回覆是 `{"name": "find_fields", "query": ..., "range_from": ..., "range_to": ...}`（含程式碼區塊）時會當成該工具呼叫執行，頁面顯示答案而不是 JSON；名稱不是該次請求提供的工具，或有鍵不是該工具的參數時，仍視為文字；不允許呼叫工具的步驟收到這種回覆時，會請模型改用文字再回答一次。
- [ ] 智慧問答的 Graylog 帳號可以切換（1.39.8，瀏覽器）：登入後狀態列顯示帳號與「切換帳號」按鈕；按下會開啟登入表單，按「取消」會收起並清掉已輸入的密碼；改用另一個帳號登入後顯示新帳號，下一題以新帳號查詢。Alerting 頁在「變更將以 Graylog 使用者 … 的身分執行」旁也有同樣的按鈕。
- [ ] 以非管理員 Graylog 帳號使用智慧問答（1.39.8；`tests/test_ai_136.py` 的非管理員帳號測試、`tests/test_ai_only_access.py`；另在測試用 Graylog 以 Reader 帳號手動驗證）：沒有分享任何 Stream 時，狀態列顯示角色，紅色提示說明讀不到任何記錄，計數、取樣、摘要步驟會說明帳號缺少權限、請分享 Stream（Viewer）；分享一個 Stream 時，黃色提示列出它，計數與管理員查該 Stream 的結果相同，取樣與摘要讀得到記錄（摘要附 `streams_searched`）；管理員帳號顯示 `Admin`，不顯示提示。登入被拒時列出帳號的角色、可以登入的角色，智慧問答開啟時也列出「只用智慧問答」的做法。
- [ ] 「只能用智慧問答的帳號」設定的檢查帳號（1.39.9；`tests/test_ai_only_access.py`；另在測試用 Graylog 以 Reader 帳號手動驗證）：不存在的名稱會說明伺服器上沒有這個帳號；Reader 未列入清單、沒有分享 Stream 時，說明無法登入、也沒有分享任何 Stream；在角色欄輸入 `Reader`（未儲存）後變成「只能使用智慧問答」；智慧問答未開啟時會說明；分享一個 Stream 時列出它的名稱；管理員顯示完整登入、讀得到全部 Stream；本頁沒有登入 Graylog、伺服器連線帳號又不能讀取帳號時，請管理員用管理員帳號登入 Graylog。「如何設定」展開後列出步驟。淺色與深色、en / zh-TW / ja、390 px 寬沒有水平捲動。
- [ ] 非管理員帳號使用 mcp_graylog 工具（1.39.9，mcp_graylog 1.14.1；以 Reader 帳號手動驗證）：沒有分享 Stream 時，`get_log_sample`、`search_logs_paginated`、`analyze_source_distribution`、`analyze_field_distribution` 都說明帳號讀不到任何 Stream；分享兩個 Stream 時都能回答，分布結果與管理員相同；`search_logs_paginated` 以 `query` `*` 指定一個 Stream 時，兩種帳號都能回答（不會出現 `() AND streams:`）。
- [ ] LLM 上下文長度檢查（`tests/test_context_check.py`，15 項）：本頁數字大於伺服器長度 → 「本頁設定」嚴重；伺服器長度低於計算出的需求 → 「LLM 伺服器」嚴重，並附上該伺服器的設定（數字不加千分位，`OLLAMA_CONTEXT_LENGTH=65536`），llama.cpp 的 slot 數會算進 `-c`；介於需求與建議之間 → 警告；模型本身上限低於需求 → 「模型」；Ollama 未載入或讀不到數字 → 待確認；某次回答最大的請求超過實際長度 → 回答旁提示，卡片也列出。以中文與日文、兩種主題檢視卡片。
- [ ] jt-ipam 連線（`tests/test_ipam.py`，9 項）：預設關閉；「測試」顯示伺服器、版本與工具數，可以異動資料的金鑰會被拒絕（impact_prepare_scenario 不算）；以遮罩金鑰儲存時同一網址沿用、換網址要重新輸入；「立即同步」後顯示網段數；落在 jt-ipam 公有網段內的位址不算外部；已登記位址的新事件顯示主機標籤（提示列出各欄位），未登記的內部位址顯示「jt-ipam 未登記」；通知有「主機」一行；使用外部 LLM 且開關關閉時，AI 分析證據沒有 ipam 資料，智慧問答也不提供 ipam_ 工具；只能用智慧問答的帳號與 MCP 用戶端看不到 ipam_ 工具。對 jt-ipam 的實測只做唯讀查詢。
- [ ] 透過 mcp_searxng 上網搜尋（`tests/test_websearch.py`，21 項；手動對真實的 mcp_searxng 測試）：預設關閉，沒有 `web_search` 工具；「測試」顯示伺服器且不會搜尋，沒有提供 `web_search` 的伺服器在儲存時被拒絕，不是 http 的網址被拒絕，關閉時不需要伺服器；開啟後詢問某個 CVE：回答附上網址，查詢清單顯示搜尋文字與網頁（新分頁開啟）；含內部位址、內部網域名稱或封鎖字詞的搜尋在送出前就被拒絕（伺服器記錄沒有請求）；預設 4 次時，一個問題的第 5 次搜尋被拒絕；同一網站佔滿結果時只留兩筆；MCP 用戶端與事件分析不會有這個工具，只能用智慧問答的帳號要開啟開關才有；轉存的案件保存這些網頁。en / zh-TW / ja、淺色與深色主題、390 px。
- [ ] 弱點查詢（`tests/test_cve_lookup.py`，13 項；手動對真實來源測試）：預設關閉，沒有 `cve_lookup` 工具；「測試」顯示每個來源與花費時間；所有來源都關閉時拒絕儲存；NVD 金鑰會遮蔽、儲存時保留，勾選「移除已儲存的金鑰」會清除；詢問新的 CVE 編號：查詢清單顯示編號、分數，列在 KEV 時有紅字「已遭實際利用」，並附 NVD / MSRC / CISA 連結（新分頁開啟），回答只描述官方紀錄的內容；不存在的編號會說查不到；逾時的來源標示為未查到；只送出 CVE 編號（沒有其他請求參數）；MCP 用戶端與事件分析不會有這個工具，只能用智慧問答的帳號要開啟開關才有；轉存的案件保存查詢結果。en / zh-TW / ja、淺色與深色主題、390 px。
- [ ] 摘要 PDF 時間軸（`tests/test_summary_pdf_layout.py::test_a_short_timeline_is_never_split_and_a_long_one_leaves_no_event_alone`，實際以 Chromium 列印）：12 個事件以內的時間軸不拆頁；較長的時間軸頭尾各至少 3 個事件在同一頁。
- [ ] 公開的指令碼通過 Bandit 掃描（`tests/test_scan_exclusions.py::test_published_scripts_are_clean_for_a_third_party_bandit_run`）。
- [ ] AI 資料流向、核對與定期結果（`tests/test_ai_review_140.py`、`tests/test_external_review_139.py` 40 個離線案例）：用過 jt-ipam 的回答不會送到私有網路外的 LLM（對話紀錄，包括從資料庫重新讀出的對話，以及摘要 PDF），除非 jt-ipam 允許；定期問答的 LLM 或 Graylog 伺服器不在了，會在查詢前停止並通知；無法核對的定期回答（截斷、錯誤、沒有查詢、查詢全部失敗）不送 PDF 與結果，只發通知；信心低或證據不完整的良性判定不降低風險分數（風險頁顯示未採用）；查詢結果裡找不到的數值列在回答下方；沒有資料列的計數是錯誤；逐一讀取 Stream 時標示部分結果，且同一筆訊息只算一次。手動：把用過 jt-ipam 的對話切到外部 LLM，從 LLM 伺服器的記錄確認送出的內容。
- [ ] 網路行為圖版面（`tests/test_ai_graph_layout.py`，實際用 Chromium 繪製）：跳過一欄的連線與密集的圖（中間一欄 9 個位址、4 條跨欄連線），都沒有線從非端點的卡片後面穿過，每個步驟編號都看得到（彼此相距至少 12 px）。
- [ ] 原碼掃描範圍（`tests/test_scan_exclusions.py`，8 項）：`sonar-project.properties`、`.semgrepignore`、`.snyk`、`pyproject.toml` 的 `[tool.bandit]` 與 SECURITY.md 的兩張表列出相同路徑；`.gitattributes` 標示第三方與產生的檔案；每個排除路徑都存在；產品原碼（`glogarch/`、`deploy/`、客戶主機執行的指令碼）一律不排除；從任一檔刪掉一行，測試會失敗。`bandit -c pyproject.toml -r .` 不會回報排除路徑裡的問題。
- [ ] 只能用智慧問答的帳號（`tests/test_ai_only_access.py`，7 項）：在智慧問答設定的「只能用智慧問答的帳號」列出角色或名稱的 Graylog 帳號，登入後進到 /ai-chat；選單只剩智慧問答；其他頁面導回智慧問答；其他 API 回應 403「這個帳號只能使用智慧問答」；設定按鈕、資安事件範例、匯出與轉存案件按鈕在開關關閉時隱藏；只能下載自己產生的摘要 PDF；不提供資安事件、案件、歸檔狀態工具；移除角色後立即登出；沒列入的非管理員照舊被拒。用測試用 Graylog 的真實 Reader 帳號測，不要用正式環境。
- [ ] 系統記錄的動作稽核清單上方顯示最近 30 天每日動作數（登入失敗為紅色，每天有提示）；預設匯出模式的提示位於卡片內並有圖示。
- [ ] 分頁表格排序整份清單（`tests/test_table_sort_whole_list.py`，4 項）：告警管理、資安事件、行為稽核點標題時，第 1 頁依整份清單重排（例如告警標題遞減時，第 1 頁出現所有定義中最後的標題；資安事件依嚴重程度排序時，舊的高等級事件也排在最前面）；標題顯示目前順序的箭頭，預設順序也顯示；沒有排序鍵的標題（操作欄）點了沒有反應；不認得的排序鍵回到預設順序。
- [ ] 資安事件設定：開關只鎖住自己的欄位，「儲存」的結果顯示在按鈕旁（`tests/test_security_settings_ui.py`，5 項；`scripts/ui-security-settings-check.py` 對測試站台執行，淺色與深色）。關閉排程只鎖住「每隔（分鐘）」；Graylog 與往回看仍可編輯（立即執行會用到）；關閉自動 AI 分析時鎖住其等級、數量與判定通知；關閉每週摘要時鎖住其時間；關閉排程時開關下方出現說明，指出只有「立即執行」會分析、其他設定仍套用到「立即執行」（打開排程就消失）；鎖住的下拉選單點了不會展開；按儲存先顯示「儲存中…」再於按鈕旁顯示結果；之後再編輯就清除。
- [ ] 摘要 PDF 中比一頁還高的圖，與標題留在同一頁（`tests/test_reports.py`：文字卡片後接一張 400x2600 的圖，圖與標題在同一頁、沒有延伸到後面的頁；多段切片保留分頁）。手動：有很長 Mermaid 流程圖的對話 → 摘要 PDF → 流程圖那頁同時看得到標題與整張圖。
- [ ] 畫圖提示詞與問題範例（`tests/test_ai.py`）：畫圖提示詞不論前後順序都能和追問分開，各自在另一個標記處停止；回答串流時兩種標記都不會顯示；提示詞會儲存（舊資料庫會加上欄位）、隨對話讀回，且只顯示在最後一則回答下方；系統提示詞要求不同圖種；每個問題範例與訣竅在 en、zh-TW、ja 都有文字，點擊處理只接受對話框實際產生的代碼。手動：問一題後點一個畫圖提示詞，回答會在預覽窗格畫出圖表；在約 1436 px 與 390 px、兩種主題開啟問題範例（送出鈕左邊只有圖示的燈泡按鈕），點一下會帶進輸入框且不會直接送出。
- [ ] 儲存格內含 `|` 的表格（`tests/test_ai.py`）：程式碼標記內的 `|` 或寫成 `\|` 的 `|`，在對話頁面（node 執行真正的 `aiMarkdown`）、Markdown 預覽與摘要 PDF 的表格讀取中都留在原儲存格；每一列都與標題列同寬；程式碼標記內的文字不會變成粗體或連結。
- [ ] 調查案件附件的進度（`tests/test_case_evidence.py`）：存入符合的記錄時，等待中的查詢顯示「排隊中」，正在讀取的查詢顯示「收集中 n/m 筆」；完整儲存仍保有自己的進度列。
- [ ] 很長的問題產生的標題不切在單字中間（`tests/test_conversation_title.py`，3 項）：短問題完整保留（多個空白合併）；很長的英文問題在 80 字內最後一個空格處截斷並以 `…` 結尾；沒有空格的文字在 80 字處截斷並加 `…`；`tests/test_ai.py` 檢查對話開始事件帶著這個標題、儲存的對話也是這個標題，且頁面採用它。手動：建立 Graylog 看板的對話框以這個標題作為預設名稱。
- [ ] 智慧問答回答中的表格可複製為 Markdown（`tests/test_ai_table_markdown.py`，4 項，在 Chromium 執行）：表格保留原本複製到試算表的按鈕，旁邊多一個 Markdown 按鈕；複製結果有標題列、`---` 分隔列（數字欄為 `---:`），`|` 與 `\\` 加上跳脫字元，儲存格內的換行改為空格；程式碼區塊仍只有一個複製按鈕。手動：貼到 GitHub issue 的預覽，會顯示成表格。
- [ ] 儀表板的歸檔警示（`tests/test_archive_alerts.py`，11 項）。歸檔磁碟低於 `export.min_disk_space_mb` 時顯示「歸檔已停止」（與匯出開始時的判斷相同）；歸檔落後超過 36 小時時，顯示 Graylog 約幾天後會開始刪除還沒歸檔的記錄（以保留時間最短的索引集合為準；Graylog 自己的事件索引集合、jt-glogarch 為還原歸檔建立的索引集合與不刪除的索引集合不列入；寫入中索引的 1970 範圍不採計），或已被刪除的時段；以上任一項出現、又沒有啟用任何通知管道或已關閉錯誤通知時，加上「目前沒有人會收到這個警告」與通知設定的連結；一切正常時不顯示。Graylog 的索引範圍每 10 分鐘讀一次。手動（測試站台）：把 `min_disk_space_mb` 設得比剩餘空間大 → 紅色橫幅，檢查英文、繁中、日文，淺色與深色，以及手機寬度。
- [ ] 從智慧問答建立的 Graylog 看板版面整齊（`tests/test_gl_dashboard_layout.py`，6 項）：單一數字並排在第一列，高度較矮；半寬的圖兩兩成對（中間隔著全寬的也會配對），同一列等高；4 欄以上的表格與趨勢圖使用全寬；每一列都排滿 12 欄，列與列之間沒有空隙；標題最多列出兩個指標（「筆數等 5 項（依 source_ip）」）；當時查無資料的步驟（筆數為 0 或沒有任何列）預設不勾選，並標示「當時查無資料」。手動：在測試用 Graylog 建立含數字、長條圖、窄表格、寬表格與趨勢圖的看板，以約 1436 px 寬檢查。
- [ ] 全文欄位不拿來分組（`tests/test_ai_limits.py`，6 項）：`aggregate` 只用 `message` 分組時回傳訊息樣式（筆數、最早與最晚時間、`exact: false`），且不送出以它分組的請求；與其他欄位一起時拿掉它並附註；以該站 `/api/views/fields` 為準（沒有 enumerable 的欄位同樣處理；`source` 有 enumerable 也有全文，照常分組），每台伺服器只讀一次；讀不到型別時仍不拿 `message`/`full_message` 分組；`top_values field=message` 回傳樣式；系統提示詞列出不能分組的欄位。手動：問「訂單服務記錄了哪些錯誤」，確認沒有步驟因「script_exception」失敗。
- [ ] 超過工具可讀時數的範圍會縮小，不會被拒絕（`tests/test_ai_limits.py`，3 項；`tests/test_ai.py`）：`summarize_messages` 查 7 天時讀最後 24 小時（送到 Graylog 的範圍為 24 小時），結果帶有 `range_narrowed` 並指出 `count_messages` / `aggregate`；結束於固定時間的範圍保留其結束點；計數查 60 天時改為 31 天；記錄的步驟與連結顯示縮小後的範圍。手動：問一週的狀況，確認沒有步驟因「over the ... h limit」失敗。
- [ ] 「在 Graylog 開啟」搜尋的就是該步驟實際的搜尋（`tests/test_case_evidence_full.py`）：`find_fields`、`discover_fields` 連到找到該詞的欄位（沒找到則用該詞本身），串流放在連結的 `streams` 參數（Graylog 會在串流選單選好）並加進案件擷取的查詢，串流名稱在執行前解析成 ID 並顯示在步驟上，只記錄名稱的舊步驟不產生連結並說明原因，套用 mcp_graylog 的 `query_rewritten`，事件類工具與 `read_result` 不產生連結，含 OR 的查詢加條件前先加括號；搜尋全部記錄（`*`、`*:*`）的步驟與這類資安事件以空白查詢開啟 Graylog（Graylog 會把 `*` 標成語法錯誤）；步驟上顯示、複製、匯出的都是這個搜尋，調查案件也擷取同一個搜尋的記錄。手動：在智慧問答打開一個帶詞的 `find_fields` 步驟，確認 Graylog 搜尋含有該詞；再打開一個查詢為 `*` 的步驟，確認 Graylog 搜尋列沒有紅色錯誤標記。
- [ ] 調查附件超過每個查詢的上限時，依時間順序保存最早與最新各一半、沒有重複，並註明缺少哪一段；**完整保存** 會寫入全部記錄，達到案件大小上限時停止並保留已存部分且註明，取消後不留檔案，重新啟動會刪掉寫到一半的檔案，各種拒絕（超過 1,000,000 筆、案件 2 GB、磁碟空間、已保存過、沒有可補的）都在開始前發生，每台伺服器同時只跑一個，需要先登入（`tests/test_case_evidence_full.py`）。記錄附件會列出這段時間的歸檔，以及是否完整涵蓋。手動在測試用 Graylog：轉存一個符合筆數超過 10,000 的對話，按完整保存，看進度，打開完整版本，與 Graylog 的筆數比對。

### 專案頁面：智慧問答詳解（v1.38.2）

- [ ] `python3 scripts/pages/build.py` 結束碼為 0（智慧問答頁的工具表若有工具在介面 i18n.js 裡沒有 `ai_tn_*` 名稱、或中日文標點與用語檢查不過，就會失敗），接著 `python3 scripts/pages/check_diagrams.py` 沒有任何輸出。
- [ ] `ai.html`、`index.html`、`how.html` 在約 1436 px 與 390 px、en、zh-TW、ja：沒有橫向捲動、沒有頁面錯誤，每張 `screenshots/ai_*_<en|zhtw|ja>.png` 都載入；選單項目與智慧問答段落的按鈕以該頁的語言開啟 `ai.html`。
### 資安事件 AI 分析（v1.22.0）

**自動化**

- [ ] `tests/test_security_ai.py`（20 項；回覆在 token 上限被截斷時會提高上限再問一次；AI 判斷通知需要開啟，只列出勾選的判斷，三種語言都附上摘要）：驗證模型回傳的 JSON（程式碼區塊、`<think>`、前後多餘文字；未知的判斷或
      把握程度一律拒絕；清單有上限）；回覆提到但證據沒有的位址會被標示（IPv4 與縮寫的 IPv6，版本號不算）；時間範圍
      上限 24 小時；自動分析只挑新增或升級的事件，由高到低、有上限；證據查詢都與該事件有關，空欄位會略過，會查成功
      登入；HTTP 400 時回覆格式由 json_schema 退回 json_object；範例記錄裡的 `</data>` 無法提前結束資料區塊；範例記錄
      不會保存；無法使用的回覆會再問一次，仍不行就記為失敗，且不會蓋掉上一次的判斷；LLM 連不上或 token 額度用完時
      記下錯誤，額度用完時不再查 Graylog；事件刪除時分析一併刪除；自動分析需要兩個開關都開啟，遇到第一個失敗就停止
      （記入稽核）；預設關閉；API 在關閉時拒絕、未知事件回 404、執行中回 202 後再呼叫回 409、清單帶出判斷、記入
      稽核；設定會檢查嚴重程度並限制件數；頁面會跳脫模型寫的內容（node）；頁面用到的字串三種語言都有。
- [ ] `scripts/e2e-ai-test.py` 第 5 步（見上）。

**手動（每個動到此功能的版本）**

- [ ] 開啟 AI 後，對測試用 Graylog 開「資安事件」頁面：列上的 AI 按鈕、分析、執行中提示、完成後列上的判斷標記、
      證據區塊、「先前的分析」、「到智慧問答詢問」開啟智慧問答並帶入問題；設定：自動分析開關、嚴重程度、件數。
      英文／繁中／日文、兩種主題、約 1436 px。

### 測試結果

- [ ] `./scripts/run-tests.sh` 通過 — `TEST-RESULTS.md` 已產生
- [ ] `TEST-RESULTS.md` 已 commit 到這個版本

---

### 智慧問答：Graylog 看板、摘要 PDF、時間軸（v1.37.0）

**自動測試**

- [ ] `tests/test_ai_137.py`（51 項）：記錄的工具呼叫把 `group_by`／`metrics` 存成清單，舊的文字格式仍可產生圖表，被截斷的則不產生；圖表類型依分組決定（時間在前＝時間趨勢，一個欄位一個指標＝排行，其他＝表格）；只有成功且有時間範圍的 aggregate／top_values／count 會變成圖表，同樣的查詢問兩次只算一個；重新查詢時沿用記錄的查詢與絕對時間範圍，走聊天工具本身的程式，Graylog 拒絕時會說明而不是丟出例外；報表元件（依值分線並限制數量與附註、長條、表格限制列數與附註、數字、ISO 時間以當地時間顯示）；Graylog JSON（指標對應 series，含百分位數；元件對應 search type；標題；位置；「*」轉成空查詢；看板時間範圍選項；沒選圖表會被拒絕）；摘要 JSON 驗證並丟掉不存在的圖表 id；對話、重新查詢的資料與查詢參數中都找不到的數字與位址會被列出；發現與其圖表放在同一節，建議與限制放在一起，查詢附錄每個查詢獨立一行；模型文字在頁面上經過跳脫；報表範本的文字段落經過跳脫；時間軸能解析各種時間格式、標籤經過跳脫、畫出橫條與點且不使用 style 屬性；對話框的標題依語言顯示。
- [ ] **`scripts/e2e-ai-dashboard-test.py`** 對拋棄式 Graylog（`scripts/datanode-stack/up.sh`）執行：送入 GELF、重新查詢每個圖表（計數 100／300）、用產品程式建立看板、讀回確認（五個元件各自對應 search type、圖表類型與標題保留）、執行看板的搜尋（沒有錯誤、每個元件都有資料、數字元件與重新查詢相同）、只刪除自己建立的看板，並確認格式錯誤的看板會被拒絕並附上 Graylog 的原因。7.2.2 與 6.3.15 都必須印出 `RESULT: ALL PASS`。

**手動檢查（每個相關版本）**

- [ ] 在有查詢的回答上：看板按鈕開啟對話框（名稱、範圍、圖表的標題與類型）；按「在 Graylog 建立」後出現「在 Graylog 開啟」，在 Graylog 打開時每個元件都有畫出來；自訂範圍的結束早於開始會被拒絕；沒有登入 Graylog 時出現登入框。沒有可轉成圖表的查詢時不會出現按鈕。
- [ ] 摘要報告：標題列按鈕列出對話中的圖表；按「產製 PDF」會顯示進度，完成後可下載；PDF 有封面、目錄、摘要（有資料中找不到的值時顯示「使用前請確認」）、發現與圖表、建議與限制、查詢附錄；報表的產製紀錄中看得到。LLM 失敗時仍會產出含圖表的 PDF，對話框會說明缺少文字。從作業歷程取消可以中止。
- [ ] 有開始／結束時間的表格會出現「時間軸」；時間軸畫在表格下方、寬度與聊天區一致，刻度取整。英文／繁中／日文、兩種主題、約 1436 px 與 390 px（不會出現水平捲動）。

- [ ] 摘要 PDF 的檢視項目：Mermaid／HTML 看板／SVG／時間軸放入 PDF（`tests/test_ai_137.py::test_pictures_are_drawn_offline` 用真的無頭 Chromium 確認頁面的 fetch 與圖片完全沒有連到本機的監聽埠）；模型命名圖表；重點以醒目底色提示（`marked` 是唯一允許的標記）；ISO／UTC 換成簡短當地時間（`localize_times`）；正式章節名稱；「外觀沿用」（logo、浮水印）；封面產製模型（智慧問答設定）；進度階段與串流請求；補齊沒有資料的時間區間。手動：用含時序圖與 HTML 看板的真實對話產製 PDF，分別套用與不套用報表外觀。
- [ ] 智慧問答設定的卡片可收合、每個「儲存」都有效；目前開啟的對話有淡色底；報表編輯視窗捲動時，標題列的關閉按鈕仍在原位。

- [ ] 轉存為調查案件：可由連結開啟案件，時間軸以純文字記錄對話（沒有 `###`／`**`），大型 HTML 區塊以一行說明代替；有稽核紀錄。智慧問答設定的摘要外觀卡片：logo 上傳／清除、品牌色、浮水印；PDF 封面顯示這些設定以及模型與模型伺服器兩行；產製紀錄列出標題。所有對話框（歸檔、排程、稽核、報表、資安 ×4、智慧問答、內容套件 ×5、告警 ×3、系統設定）的標題列都有 ×，捲動後仍在，且可以關閉。狀態標籤文字與圖示置中（在無頭 Chromium 以思源黑體做像素量測）。

- [ ] `tests/test_security_export.py`：關鍵字／偵測項目／時間篩選（% 為字面、會搜尋 Sigma 標題）、偵測項目清單、每種匯出格式（CSV 對像公式的儲存格加前置碼；XLSX 與 ODS 格式正確、沒有公式，ODS 以未壓縮的 mimetype 開頭；JSON 與 Markdown 套用篩選）、未知格式會被拒絕、舊的 `.csv` 連結仍可用、稽核紀錄含格式。手動：.xlsx 用 Excel、.ods 用 LibreOffice 開啟；資安事件清單在約 1436 px、兩種主題下檢查（邊條、標籤、按鈕區不超出欄位）。
- [ ] 套件庫：13 個公開套件（`tests/test_packs.py::PUBLISHED`、`test_contentpack_guard.py::PUBLISHED_PACKS`）；每個都能從內容套件頁安裝，下載時附說明。

### 1.38.0

- [ ] **真實摘要 PDF（每次涉及智慧問答、摘要 PDF 或報表的發版）：** 在 .36 以服務使用者執行 `scripts/ai-summary-live-check.py --conversation <id>`（正式資料庫只讀取），取回 PDF，逐頁轉成圖片並檢查：封面、重點發現、看板區塊（完整、淺色、大小正確、沒有被切頁）、時間軸、圖表、處置建議與查詢依據。


- [ ] `tests/test_notify_webhook.py`：JSON 內容、接收端可重算的 HMAC 簽章、沒有金鑰時不附簽章、關閉 TLS 驗證、接收端的錯誤訊息、沒有網址時不送出、同一份管道清單、遮蔽的網址與金鑰儲存時保留、SSRF 被拒、表單欄位存在。手動：指向請求接收工具並核對簽章。
- [ ] `tests/test_ui_138.py`：jt-glogarch 操作的四格統計（24 小時計數與趨勢）、表格載入中列、日期選擇器接上且值格式不變、報告圖片轉為淺色、一般樣式的重點發現卡片、低調的目前頁面列、Sigma 全選說明排除的項目。`tests/test_halfwidth_slash.py`：沒有全形斜線。
- [ ] 手動，約 1436 px、淺色與深色：左側選單、儀表板、歸檔清單（開啟並設定日期選擇器）、資安事件（標籤）、行為稽核兩個分頁（統計卡片）、統計報表（載入中、驗證按鈕）；從含 HTML 看板的對話產生 AI 摘要 PDF（拆成區塊、沒有被切頁），以及事件、計數、起訖三種時間軸。
- [ ] Pages：`python3 scripts/pages/build.py` 沒有 LINT；三種語言的標籤壓線檢查都乾淨。

### 已知正常清單、保留期限提示、威脅情資清單（v1.41.0）

- [ ] `tests/test_known_benign.py`：條件儲存前會檢查（符合全部、括號或引號不成對、開頭萬用字元、控制字元、長度）；有條件的規則等待計數，無條件的直接排除；條件排除後剩下多少決定結果（沒有剩下就排除，有剩下就保留並改為剩下的筆數、查詢縮小並記在 `metrics.known_benign`，計數失敗則保持原樣）；每次執行最多 `MAX_CONDITION_CHECKS` 次計數；舊資料庫會加上 `sec_suppressions.condition` 並保留原有資料；自家位址轉成標準格式、太寬的網段被拒，且在事件中不算外部；智慧問答的說明列出自家位址與有效的規則（不含其他伺服器、已到期的，智慧問答專用帳號不提供）；AI 事件分析取得 `incident.known_benign`；定期問答的回答只提到已知位址時會標示並照常送出；API 拒絕沒有條件的 `*` 與不計算筆數的偵測項目加條件，也不會因有條件的規則結案；執行流程套用條件並計入命中次數。
- [ ] `tests/test_incident_retention_hint.py`：從 index 時間範圍讀出 Graylog 最舊的記錄（排除事件 index set 與尚未計算的範圍、有快取、不明時不標示）；最後發現時間更早的事件標上 `graylog_gone`，並說明歸檔中有沒有那段時間；Graylog 連不上時清單照常顯示。
- [ ] `tests/test_threat_intel.py`：Spamhaus DROP 以 JSON 格式一次取得 IPv4 與 IPv6（兩個檔案都要成功）、新清單有提供但預設不勾選、每份清單都有三種語言的說明。
- [ ] 在 .36 手動：從事件自己的建議條件（`source_ip` 加埠）抑制一筆 IDS 事件，按「立即執行」，確認事件消失或改為剩下的筆數；超過 Graylog 保留期限的事件，Graylog 連結旁出現提示；勾選一份新的威脅情資清單、按「立即下載」，確認筆數。
- [ ] 在 .36 用真實模型：設定自家位址後，用智慧問答詢問最近一天的 IDS 告警，回答要把自家流量說成已知正常，而不是感染。

### 資安頁切換語言、隱藏元素（v1.41.1）

- [ ] `tests/test_static_sweeps.py::test_a_class_with_its_own_display_still_honours_is_hidden`：凡是會和 `is-hidden` 一起使用、且之後自己的規則又設定 `display` 的樣式，都要有 `.x.is-hidden { display: none }`（排程已停用說明、搜尋下載按鈕和空白的規格建議框曾因此顯示）。
- [ ] `tests/test_static_sweeps.py::test_the_security_page_redraws_on_a_language_switch`：資安頁會監聽 `langchange`，重新繪製狀態列、事件、抑制規則和目前的分頁，但不重繪設定表單。
- [ ] 在 .36 手動：在 /security 切換語言（開著事件分頁、展開抑制規則清單），全部不必重新整理就會換語言；排程開啟時不顯示「排程已停用」說明。

### 異地副本、還原演練、身分證字號遮罩（1.65.0）

- [ ] `tests/test_id_masking.py`：檢查碼規則（身分證字號與新舊兩種居留證號碼）、哪些要遮罩與哪些保持原樣、兩個開關預設關閉、
      所有通知管道、模型用戶端的兩種請求、MCP 端點；問題裡輸入的號碼照原樣送出；沒有程式繞過遮罩送到模型或通知管道。
- [ ] `tests/test_offsite.py`：每個歸檔都送達，而且整個資料夾可以複製回來；第二次執行不再複製；沒有掛載的磁碟、找不到或無法讀取的
      標記檔、另一套 jt-glogarch 的儲存空間、磁碟已滿，都會停止並說明原因；損毀的歸檔不複製，其他照常；同名的既有檔案保留；
      讀回後不符的副本不算完成；單次斷線可以繼續；持續失敗只通知一次。S3 以本機模擬伺服器測試：AWS 的簽章範例、密鑰錯誤、
      上傳不完整、路徑式與虛擬主機式位址。
- [ ] `tests/test_restore_drill.py`：正常的歸檔會通過，訊息含有連在一起的字（`user_name=root`、網址）時也一樣；缺少、改變或損毀的記錄會失敗；叢集為紅色或空間不足時算「未執行」，
      不算歸檔失敗；只會動到 `jt-restore-drill-*`，成功、失敗、取消與程序中斷後都會移除；歸檔輪流演練。
- [ ] `scripts/e2e-archive-test.sh` 步驟 [11]，在真實 OpenSearch 上：API 與 OpenSearch 歸檔複製後比對相同，從原檔與副本演練都通過，
      損毀的副本會失敗，不留下演練索引。
- [ ] `scripts/ui-sim-test.py`：異地副本頁面（儲存方式下拉選單顯示對應的欄位、測試、儲存、另一套儲存空間的確認）、
      還原演練分頁的失敗記錄與原因、遮罩開關。
- [ ] 較大的變更時手動測試一次：真實的 NAS 掛載加上 CONFIG 的 `ReadWritePaths` 設定；卸載後下一次執行會停止並說明可能沒有掛載，
      掛載點底下不會寫入任何檔案；重新掛載後繼續。
- [ ] **測試時不要讓演練指向正式叢集**。目標空白時會使用歸檔來源伺服器的 OpenSearch。

### 攻擊結果、攻擊來源分頁、針對 AI 攻擊的偵測（1.66.0）

- [ ] `tests/test_security_outcome.py`：每種結果與依據（拒絕、轉址、有回應、500、登入成功、防火牆、內部主機反向連線）；
      缺少欄位時是「無法判斷」，不是「未見成功跡象」；事件保留歷次執行中最嚴重的結果；轉為「需要查看」時只通知一次；
      CDN 與公用 DNS 位址不算同一個攻擊者；`multi_attack` 計算的是手法種類，不是警示數量；批次關閉會略過頁面讀取後有變化的事件，
      以及 AI 認為攻擊成功的事件；Graylog 沒有回應時不會拖住分析與 AI 研判。
- [ ] 同一個檔案，對 AI 下指令的文字：先還原百分號編碼、HTML 實體、不可見字元與全形字母；一般記錄不會誤判；
      記錄含有這類文字時，「無害」會改為「無法判斷」。
- [ ] `scripts/e2e-security-test.py` 的 `attack_step`（真實 Graylog）：找得到 AI 服務路徑的請求與網址裡的文字，有回應的路徑與狀態碼正確，
      只有拒絕且沒有登入時為「未見成功跡象」，列出連向攻擊者的內部主機，同一位址的四種手法合併成一件，而且它的查詢能找回這些記錄。
- [ ] `scripts/ui-sim-test.py`：以模擬資料操作攻擊來源分頁（跳脫、展開、篩選、搜尋、查詢結果、確認後關閉），不會關閉真實伺服器上的事件。
      目視檢查兩種主題與手機寬度。
- [ ] `tests/test_database_close.py`：其他執行緒讀取時關閉資料庫，程序不會當掉，之後檔案也會釋放。
- [ ] 在有 WAF 的站台手動檢查：幾件事件的結果與背後的記錄相符。

### 關閉已結束的事件、已知網段、單列分頁（1.68.0）

- [ ] `tests/test_security_settle.py`：每一種原因單獨成立時；所有應該保留的情況（需要查看、AI 研判成功、已標記、重新開啟過、在進行中的調查案件、一天內沒有分析）；讀取頁面之後又出現的事件不會關閉；復原只重新開啟該次關閉的事件；預設與升級後都是關閉；查不到結果的事件不會卡住其他事件；篩選、匯出欄位、三種語言的簡報。
- [ ] `tests/test_security_new_source.py`：位址屬於帳號已使用一週的網段時是「低」並列出網段；新的或只用了幾天的網段仍是「中」；持續中的事件保留所有來源。
- [ ] `scripts/ui-sim-test.py`：以模擬回應測試視窗（三種語言、跳脫字元、展開原因、取消勾選、確認視窗顯示在上層、只送出勾選的編號）；五種寬度與三種語言下分頁都是一列，且看得到目前的分頁；選單只列出放不下的分頁，按 Escape 會關閉。
- [ ] 在有實際資料的環境：開啟視窗，每種原因各看幾件事件，與記錄比對後再關閉。
- [ ] 目視檢查兩種佈景主題：390 px 寬度下內容很長的視窗、「更多」選單。

### 誘餌（1.71.0）

- [ ] `tests/test_security_decoys.py`：每一種可以輸入什麼；名稱在查詢中都有跳脫（含 `$`、`.`、`+`、引號的
      名稱）；帳號的三種寫法與大小寫、路徑與其下的所有路徑、兩種分隔字元的檔案；依來源決定等級；沒有名稱時
      不查詢；一種查詢失敗不會蓋掉其他種；檢查、儲存、清空清單；未登入回應 401。
- [ ] `tests/test_decoy_draft.py`：使用中的名稱、自己說出用途的名稱、無法計算次數的名稱都不會出現在頁面；只有
      數量不足的種類會再問一次；不會儲存。
- [ ] `scripts/e2e-security-test.py`（在測試用的 Graylog 上）：每一種各送一筆記錄並找到，相似的名稱不會被找到。
- [ ] `ui-sim-test.py`：檢查時送出輸入的內容、名稱裡的標記只當文字、清空的清單儲存後就消失；建議的名稱點一下
      就加入並出現在清單中。
- [ ] `tests/test_security_beacon.py`（定時連線）：固定與略有變動的間隔、開始與結束分開記錄、400 組一般流量都
      不會誤報；前 7 天與中斷之後不回報；已知的網段不回報，持續中的會繼續回報；一次分析最多讀取 20 個目的
      位址，其餘輪流。`e2e-security-test.py`：每五分鐘一次的 29 次連線會找到，時間不規律的 29 次與校時服務不會。
- [ ] 變更 `decoy_draft.py` 之後：對 LLM 伺服器實際執行一次並看過名稱，要符合站台的命名習慣，且不含人名。

### 兩次分析之間的快速檢查、不經人核准的自動封鎖（1.67.0）

- [ ] `tests/test_security_fast.py`：預設與升級後都是關閉；第一次完整分析之前不執行；遇到完整分析時讓出；Graylog 負載過高或沒有回應；門檻與完整分析相同；不論由哪一個先發現都是同一件事件；變更設定後不必重新啟動；AI 一次只處理一件事件；大範圍攻擊（30 個來源）時只對三筆發現做進一步查詢，已確定放行的攻擊不再重查。
- [ ] `tests/test_security_auto_block.py`：每一項條件單獨不成立時都不會封鎖；「只觀察」不會把位址放進防火牆讀取的名單；每小時上限；由人移出名單的位址 30 天內不再自動封鎖；再次攻擊；7 天 5 次後改由人決定；通知。
- [ ] `scripts/e2e-security-test.py` 的 `quick_step`（真實 Graylog）：第一次完整分析之前略過，之後找到攻擊；下一次不會重複新增、查詢也較少，每次不超過 50 次；只有確定的研判才會封鎖。
- [ ] `scripts/ui-sim-test.py`：以真實點選選擇「只觀察」；原本會封鎖的位址另外列出；資安設定中的快速檢查會送出。
- [ ] 手動：選「只觀察」後用 `curl -k` 讀取防火牆的名單，確認沒有觀察中的位址。啟用快速檢查，在 Graylog 主機上查看查詢花費的時間；「下次執行」會標示快速檢查。
- [ ] 兩種佈景、三種語言與 390 px：封鎖名單設定與觀察清單。

## 升級相容性測試（必要）

    REPO=/path/to/git-clone bash scripts/upgrade-compat-test.sh [版本 ...]

以**舊版本自己的程式碼**（取自 git 歷史）建立真實狀態——12 份含實體檔案的歸檔、三個排程，以及舊格式的 config.yaml——再把該狀態交給**目前版本**接手，並驗證三條不可妥協的升級原則：

1. **絕不遺失資料** —— 經過 `_migrate()` 後，歸檔紀錄、筆數與檔案完全一致；升級路徑中沒有任何刪除。
2. **絕不讓系統無法正確使用** —— 舊 `config.yaml` 能載入、舊的 `api_audit:` 會轉換為 `op_audit`、之後新增的欄位會取得預設值。
3. **絕不讓排程歸檔停止** —— 既有排程全數保留**並且**確實註冊到 APScheduler；清理排程若儲存了比實際生效值更短的保留期，會被向上對齊，並實際驗證清理執行時採用的是安全值（否則升級後第一次 04:00 就會刪掉 200～1095 天之間的歸檔）。

已驗證來源版本：**1.7.9、1.7.15、1.9.2、1.10.13、1.11.0、1.12.0、1.12.10、1.13.0、1.13.20、1.13.40**——全部 ALL PASS。只要動到 schema 遷移、config 預設值、排程器，或任何會重新解讀既有狀態的程式碼，都必須執行。

## 設計檢視：常見陷阱檢查清單

以下每一項在本專案都**真實發生過**，並附上對應事故版本，讓檢查具體而非流於原則。
凡是改動匯出、匯入、重複判斷、儲存、進度回報或圖表，請逐項走過一次——成本遠低於事故本身。

### 1. 規模——成本是隨「資料量」還是隨「工作量」成長？

- [ ] 工作量是隨**新增的工作**成長，還是隨**資料總量**成長？
  *重複判斷原本在每筆文件被取回並解析**之後**才執行，因此重跑匯出會把整個 3 億 4 千萬筆的索引全部拉過網路，只為了發現早已歸檔。多個彼此無關的站台進度停在「0%」達 14 小時（v1.13.53）。*
- [ ] 是否有對整張資料表的 `fetchall()` 或串列生成式？
  *為了顯示一頁，把 7 萬筆歸檔紀錄全部載入記憶體（v1.13.47）。*
- [ ] 是否有整檔 `json.load()` 或整份讀進記憶體？
  *Bulk 匯入會把 1.2 GB 的歸檔整份展開為 Python 物件（v1.13.47）。*
- [ ] 是否在數百萬筆的迴圈內，逐筆發出資料庫查詢或 HTTP 請求？
- [ ] 這個「檢查」會不會隨歷史累積而愈來愈慢？請合併／彙總，讓成本隨**區間數**而非**紀錄數**成長。

### 2. 首次執行、空狀態與升級

- [ ] **這個修正本身，會不會在升級後刪掉資料？** 行為修正會被套用到「舊行為」寫下的既有狀態上，而升級後的第一次排程執行，是在無人看管的情況下動作的。
  *v1.13.56 讓清理排程改為採用它自己的 `retention_days`——單獨看是正確的，但某站台排程頁顯示「200 Days」而 config.yaml 為 1095、實際保留 3 年，下一次 04:00 執行就會刪光 200 至 1095 天之間的所有歸檔。v1.13.57 改為在啟動時對帳：絕不縮短前一版本原本保留的範圍，同時記錄兩個數值，並讓操作者自行選擇是否套用。*
- [ ] 哪一個方向具破壞性？只自動套用**安全方向**，破壞性方向必須由操作者明確執行。
- [ ] 變更某個**預設值**，會不會改變所有「從未設定過它」的站台行為？
  *`retention_days` 之所以維持 1095，正是為此——調低它會讓所有未明確設定的站台無聲縮短保留期，而下一次清理就會刪掉這些站台仍預期存在的資料（v1.13.57）。*

- [ ] 全新安裝、尚未設定、零筆歸檔：不可當機，也不可出現誤報。
  *硬體規格建議在讀不到 `/proc/meminfo` 時回報「ok」——這是無法支持的宣稱（v1.13.50）。*
- [ ] 對新目標／新資源的**第一次**使用，而不只是穩定狀態。
  *對新索引名稱的首次 Bulk 匯入**必定失敗**：建立 Graylog 索引集合只會寫入 MongoDB 中繼資料，索引與 deflector 別名要等 deflector 被循環才會建立（v1.13.53）。*
- [ ] 新建立的遠端資源是否需要時間才能使用？請**輪詢就緒狀態**，不要假設，也不要只固定睡一段時間。
  *在循環後不到 1 秒就寫入，文件會落在隨後被 Graylog 取代的索引中，回報為「已寫入」卻無聲消失（v1.13.54）。*

### 3. 模式與拓撲切換

- [ ] 用**另一種模式**跑同一件事：模式 A 寫下的狀態，模式 B 讀得懂嗎？
  *API 模式歸檔的 `stream_id` 為 `NULL`，而判斷規則 `stream_id NOT LIKE '<前置碼>%'` 永遠比對不到，導致在 API 與 OpenSearch 兩種歸檔間切換時，同一批 log 被存兩次（v1.13.55）。*
- [ ] 兩種模式對**邊界**的認知一致嗎？
  *API 區塊由請求時間切分（10:43:58–11:43:58），OpenSearch 區塊對齊整點（11:00–12:00），因此「單一歸檔完整包含此區塊」跨模式永遠不成立（v1.13.55）。*
- [ ] 共置同一台主機 vs. 分散在不同主機。
  *規格建議曾為「執行在另一台主機上的 OpenSearch」編列約 8 GB 的幽靈需求（v1.13.47）。*
- [ ] 宣稱「繞過」某元件的快速路徑，仍然會操到同一台機器。
  *Bulk 匯入當初刻意設計為「無 back-pressure」，理由是它繞過 Graylog——但它操的是同一個 OpenSearch 與同一份記憶體，而且快 5–10 倍（v1.13.48）。*
- [ ] 是否把**部分性**的資料當成完整？經串流篩選的歸檔或同前置碼的姊妹索引都只有該時段的一部分，若視為已涵蓋，會略過匯出並遺失其餘資料（v1.13.55）。

### 4. NULL、邊界與格式

- [ ] SQL 三值邏輯：`NULL NOT LIKE 'x%'` 的結果是 NULL,**不是成立**。請明確比對 `IS NULL` 或以 `COALESCE` 包裹（v1.13.55）。
- [ ] `0` 是否為合法值，卻被當成「未知」處理？
  *`if remaining:` 把數量 0 當成假值丟棄，導致已完全歸檔的索引仍執行一次必然為空的掃描（v1.13.53）。*
- [ ] 遠端系統所要求的日期／時間**格式**。
  *Graylog 將 `timestamp` 對應為 `uuuu-MM-dd HH:mm:ss.SSS`，傳入 ISO-8601 會回報 `parse_exception`；範圍篩選必須帶明確的 `format`，否則會出錯——更糟的是完全篩不到（v1.13.53）。*
- [ ] 時區：歸檔時間是無時區的本地時間，重新匯入的訊息在 Asia/Taipei 會落在約 8 小時之前。任何時間斷言都必須納入此偏移。
- [ ] 網格對齊的差一錯誤（`k = max(0, floor((first - t_from)/step))`）。

### 5. 中斷與不一致

- [ ] 取消必須在長時間操作**內部**輪詢，而非只在單位之間檢查。
  *在忙碌主機上，一個 500 筆的批次可能耗時數十秒，使「取消」看起來像沒有反應（v1.13.45）。*
- [ ] 長時間等待必須可中斷（固定的 `sleep(5)` 與 30 秒暫停迴圈曾忽略取消與使用者的繼續操作）。
- [ ] 資料庫與磁碟說法不一致：某份歸檔的**檔案**被刪除時，不能永遠略過該時段。
  *`verify` 會標記為 `missing`，而重複判斷只採計 `completed`，因此下次匯出會精準補回該時段——已由 e2e 步驟 [6] 斷言。*
- [ ] 單一毀損或截斷的項目應只讓**該項目**失敗，而非中止整個作業。
- [ ] 鎖、佔用標記與記憶體中的登錄表，都要在 `finally` 釋放。

### 6. 資源上限

- [ ] 限制的是**請求大小**，還是只有筆數？
  *`batch_docs=10000` 在 9 KB 的 Windows 事件記錄下會產生約 93 MB 的 `_bulk` 請求；OpenSearch 預設 `http.max_content_length` 為 100 MB，且整個請求會先放在協調節點的 heap（v1.13.49）。*
- [ ] **讀取端**也要問同樣的問題。
  *一頁 10,000 筆的搜尋結果，在寬欄位文件下約 90 MB——這是 fetch 階段的 heap 尖峰，加上我方同等規模的解析（v1.13.49）。*
- [ ] 看**尖峰**記憶體而非穩定值——OOM killer 看的是尖峰。
- [ ] 磁碟：目前**設定的保留期間**真的放得下嗎？
  *`retention_days` 預設 1095 天（3 年）；以實測每月約 557 GB 計算需要約 19.6 TB，因此在 2.8 TB 的磁碟上，清理作業其實約 5 個月就開始刪資料（v1.13.52）。*

### 7. 無聲失敗

- [ ] 關鍵邏輯外層不可有 `except: pass`——請記錄下來。
  *少了一個 `import json` 就讓分頁大小防護完全失效，而所有測試仍然全過（v1.13.50）。*
- [ ] 失敗是否真的會**呈現**給操作者？
  *排程匯出的失敗路徑呼叫 `create_job`，卻被包在一個總是失敗的 try/except 中，因此匯出壞掉時「作業歷程」空無一物，只有 `last_run` 有更新。*
- [ ] 「成功」是否代表資料真的在？請在**目的端**驗證。
  *Bulk 回報 4,900 筆已寫入，而那些文件隨後被 Graylog 取代（v1.13.54）。*
- [ ] 清理／維運指令，真的刪得掉它自己建立的東西嗎？
  *`streams-cleanup` 以串流**名稱**比對，但 Bulk 建立的串流叫「jt-glogarch Restored (&lt;前置碼&gt;)」——它找到 0 筆，在唯一的用途上無聲失效（v1.13.51）。*

### 8. 進度與感受

- [ ] 進度的**分母**是否等於實際要處理的量，分子是否也會因**被略過**的工作而前進？（「0%」持續 14 小時——v1.13.53。）
- [ ] 不要把介面綁在單一傳輸通道上。
  *進度條只由 SSE 串流更新，串流一卡住進度條就凍結，即使工作仍在前進、輪詢也有最新資料（v1.13.44）。*
- [ ] 暫停或節流狀態有沒有**明講**？靜止的進度條會被讀成「卡死」（v1.13.42）。
- [ ] 顏色要正確傳達嚴重性：資訊性文字不可看起來像警告（橘色資訊行曾讓客戶誤解——v1.13.41）。

### 9. 測試盲點

- [ ] **每一條**匯入／匯出路徑都有對應的 e2e 步驟嗎？
  *Bulk 從未被涵蓋，因此整檔 `json.load()` 的 OOM 風險存活了很多個版本（v1.13.48）。*
- [ ] 測試是否替**產品本身該建立**的狀態代勞？
  *e2e 自行預建 Bulk 的索引與別名，既遮蔽了首次匯入的錯誤，又與 Graylog 的建置產生競爭（v1.13.54）。*
- [ ] 如果該功能被無聲停用，這個測試還會通過嗎？若會，它就沒有在測那個功能。
- [ ] 測試會自行清理嗎？殘留狀態會改變下一次執行的程式路徑——這正是首次匯入錯誤被掩蓋數個版本的原因。

### 10. 圖表與繪圖

- [ ] 圖表有沒有用站台可能有的「最大」資料量畫過，而不只是寫程式時的資料量？
  好幾年的天數、上千個點、只有 1 個點、全部是 0、極大的數值、時間完全相同。
  *每根長條扣掉固定間隔，超過 2,667 天就變成負值，一個有八年歸檔的站台時間軸整條空白（1.41.4）。*
- [ ] 有沒有尺寸是「寬度分到的份額減掉固定值」或「設了最小值」？份額一變小兩者都會出錯：
  負的寬度不會畫，最小值會把最新的記號擠出圖外。
- [ ] 沒有上限的清單用 `Math.max(...list)`、`Math.min(...list)`，超過約 10 萬筆會丟出例外。
- [ ] 加進 `tests/test_chart_extremes.py`（圖表）或 `tests/test_graph_extremes.py`（關係圖）了嗎？

## 執行測試

```bash
# 完整測試 + 產生 TEST-RESULTS.md（每次 push GitHub 前必須執行）
./scripts/run-tests.sh

# 或手動執行：
python3 -m pytest tests/ -v

# 測試不會連線到其他機器（tests/conftest.py 會拒絕）。實際環境的來回測試：
GL_PASS=<密碼> bash scripts/e2e-archive-test.sh

# 版本 + 結構檢查
./scripts/check-version.sh
```

## 測試結果檔

`TEST-RESULTS.md` 由 `./scripts/run-tests.sh` 自動產生，每次 push GitHub
前必須一起 commit。記錄：通過/失敗狀態、版本、時間、平台、完整 pytest
輸出、版本檢查結果。

最新結果：[TEST-RESULTS.md](TEST-RESULTS.md)

## SBOM（每次發版）

`./scripts/run-tests.sh` 會依**已安裝**的套件產生 `github/sbom.cdx.json`（CycloneDX 1.5）。
它從 `/tmp` 執行，避免原始碼目錄裡過時的 `*.egg-info` 被讀到；已安裝的 jt-glogarch
不是要發的版本時就停止發版（先用 `--force-reinstall` 重新安裝）。每次推送都要跟
`TEST-RESULTS.md` 一起提交。

- [ ] `github/sbom.cdx.json` 的版本是這次發的版本，且列出 `pyproject.toml` 的每個執行
      相依套件（`tests/test_sbom.py` 會檢查這兩項）。
- [ ] 離線安裝包裡有 `sbom.cdx.json`，沒有就 `build-offline-bundle.sh` 中止。裡面列出包內
      每個 wheel 的 SHA-256、Chromium 版本和字型。
- [ ] 在測試主機執行 `sudo -u jt-glogarch glogarch sbom -o /tmp/s.json`，得到有效的 JSON，
      版本是部署的版本（`glogarch sbom > 檔案` 也一樣：警告輸出到 stderr）。

## 安全掃描（較大版本異動）

每次**較大版本異動**（minor／major，例如 `1.11.0`、`2.0.0`——例行 patch 除非動到 Web 介面否則不需）
在視為完成前，都必須通過 **OWASP ZAP** 掃描。**所有 findings 都要修到「高／中／低」風險為零**
（或以文件化理由抑制誤判）。

```bash
# Baseline（被動：spider ＋被動規則，不送攻擊 payload、不會改資料）
docker run --rm -t zaproxy/zaproxy zap-baseline.py -t https://<host>:8990

# Full 主動掃描會送 SQLi/XSS payload、可能透過 API 建立/修改資料——
# 只在乾淨／測試實例、且經明確同意後才執行。
```

應用已透過 `SecurityHeadersMiddleware`（`glogarch/web/app.py`）設好完整的標頭/cookie 基線：
嚴格 CSP、HSTS、`X-Frame-Options: DENY`、`nosniff`、Referrer/Permissions-Policy、COOP/COEP，
以及 `HttpOnly; SameSite=Strict; Secure` cookie——因此 ZAP 最常見的標頭/cookie findings 已先擋掉。

`scripts/zap-scan.sh` 會先刪除先前的報告；ZAP 沒有寫出報告，或報告不是這個網站的，就算失敗。

ZAP 預設會使用主機四分之一的記憶體。`scripts/zap-scan.sh` 將它限制在 4 GB。測試主機同時執行 Graylog 或 OpenSearch 時，
掃描、完整測試與瀏覽器測試要依序執行，也不要把整個專案複製到 `/dev/shm`（該處使用的是記憶體）。

每次掃描報告存到 `zap/<YYYY-MM-DD>/`（JSON ＋摘要）。**不要 commit 到 GitHub**（含掃描目標主機）——`zap/` 已在 gitignore。

### 每一頁使用者看到與點到的東西（v1.45.1）

- [ ] 叢集維運：開啟時停在「總覽」並列出項目；五個分頁各自只顯示自己的內容，網址的 `#` 會跟著變；`/cluster-ops#refused` 直接開到該分頁；總覽的按鈕會帶到對應的分頁（`scripts/ui-sim-test.py`、`tests/test_cluster_ops.py`）。
- [ ] 叢集維運：在「找不到記錄」觀察進行中，切到其他分頁再切回來，觀察沒有中斷。
- [ ] `scripts/ui-sim-test.py`：在 15 個頁面實際點擊每個看得到的下拉清單，必須打開（用程式設定值不算）；清單圓點不超出外框、同一列的欄位與按鈕等高、所有 `num` 數字欄靠右。
- [ ] 叢集維運 → 測試連接埠：按鈕與旁邊的欄位一樣高。
- [ ] 叢集維運 → 各索引集的欄位數：索引上限是該索引自己的設定（`GET <prefix>_deflector/_settings/index.mapping.total_fields.limit?include_defaults=true`），不是搜尋的上限；沒有 OpenSearch 連線的伺服器顯示「讀不到」（`tests/test_clause_limit.py`）。
- [ ] 叢集維運 → 已在索引集固定的欄位顯示「已固定」，沒有固定按鈕（`tests/test_cluster_ops.py`）。
- [ ] 封包擷取進行中、下拉清單已打開：下一次自動更新後仍維持打開。

### 叢集維運：效能分析（v1.46.0）

- [ ] `tests/test_ops_perf.py`：每條規則都有該成立與不該成立的數字、每項診斷都有三種語言、瓶頸是最後一個堆滿的階段、計數器歸零、缺少的指標、趨勢的缺口（中斷要留缺口，改變間隔則不留）、保留天數、設定、Graylog 沒有回應時的量測、以真正的函式送通知。
- [ ] `tests/test_chart_extremes.py`：趨勢圖只有 1 點、全部為 0、極大值、有缺口、7 天。
- [ ] `scripts/ui-sim-test.py`：打開「效能分析」，按「立即量測」後六個階段都有數字，每個階段點了都會展開細節，趨勢圖有畫出來，PDF 可以下載。
- [ ] **在拋棄式 Graylog 做負載測試，不可在正式環境**：（A）限制 OpenSearch 的 CPU 或磁碟並持續送記錄：瓶頸要指向 OpenSearch/Output Buffer，不是後面跟著堆滿的 Process Buffer。（B）只留一個處理執行緒並加上很慢的管線：瓶頸要指向 Process Buffer，並指出花時間的步驟是管線。
- [ ] 節點自己的 API 位址連不到時，CPU、記憶體與磁碟顯示「讀不到」，頁面其他部分仍正常。
- [ ] AI 說明：在智慧問答開啟，只使用頁面上的數字，指出的瓶頸與頁面相同。
- [ ] PDF 每一頁都要讀過。
- [ ] 在設定關閉效能量測後不再取樣，頁面會說明。
- [ ] `tests/test_perf_cluster_metrics.py`：Graylog 會漏掉來不及回應的節點，所以要分批查詢並重問缺少的節點；很少執行的慢速查詢不算原因；個別項目出現在頁面、PDF 與提供給模型的資料中。
- [ ] `tests/test_ops_perf.py`：只有「Journal 丟棄了還沒處理的記錄」這個項目可以出現「遺失」；兩個診斷項目不得共用同一個參數名稱表示不同的意思。
- [ ] 在有 100 個以上 Extractor 的站台按「立即量測」：每個節點都要列出「個別的 Extractor 與 Lookup Table」。測試環境的 Extractor 太少，測不出這個問題。
- [ ] `tests/test_reports.py`：PDF 折線圖中單獨的一個數值會畫成點。
- [ ] 頁面的 JS 檔之間沒有重複的函式名稱（`tests/test_static_sweeps.py::test_no_page_function_is_defined_twice`）：這些檔案共用同一個範圍，後面的會無聲地蓋掉前面的。
- [ ] `scripts/ui-sim-test.py`：用滑鼠實際點擊資安事件的「確認」、「結案」、「重新開啟」，每次都送出對應的狀態，清單也跟著更新。
- [ ] `scripts/ui-sim-test.py`：報表編輯表單中並排的欄位，在兩種內容模式、有無「時間範圍」欄位、三種語言下都對齊。
- [ ] `scripts/ui-sim-test.py`：每一頁並排的控制項高度一致、分頁列沒有捲軸、表格不超出卡片。
- [ ] `scripts/ui-sim-test.py`：兩種主題下，把游標移到每個看得見的按鈕上，文字對比至少 3:1。

### 登入安全與系統記錄（v1.47.0）

- [ ] `tests/test_login_security.py`：雜湊有加鹽；舊版雜湊仍可登入，成功後才改存；設定檔無法寫入時仍可登入；損毀的雜湊一律拒絕。
- [ ] `tests/test_login_security.py`：失敗五次會暫停該帳號，暫停會自行結束且最長 5 分鐘，其他位址與帳號不受影響，Graylog 無法連線時不計入。
- [ ] `tests/test_login_security.py`：未知的輸入名稱不會出現在稽核記錄與系統記錄；已知帳號會記錄。
- [ ] `tests/test_login_security.py`：一個事件一行、非終端機不輸出顏色碼、錯誤追蹤不含區域變數、任何記錄都沒有密碼或權杖。
- [ ] `tests/test_login_security.py`：只回報新的歸檔缺口，啟動時已存在的只統計一次。
- [ ] 升級：`config.yaml` 內是舊版的 `localadmin` 雜湊時，升級後登入、重新啟動、再登入。
- [ ] 實機：以 `localadmin` 輸入六次錯誤密碼，三種語言、兩種主題都顯示暫停與秒數；暫停結束後正確密碼可登入。
- [ ] 實機：`journalctl -u jt-glogarch` 有啟動版本與登入記錄，沒有顏色碼。
- [ ] `scripts/ui-sim-test.py`：登入失敗過多的暫停畫面，三種語言都顯示等待秒數。

### 被拒收的欄位：一次多個、小數、原因（v1.62.0）

- [ ] `tests/test_cluster_ops.py`：型別競爭不論方向都算同一列；值太長會列出欄位；其他失敗都保留簡短原因，不含文件編號與機密。
- [ ] `tests/test_cluster_ops.py`：只出現數字型別的欄位才建議固定成小數，其餘都是字串。
- [ ] `tests/test_cluster_ops.py`：清單中有一筆不合規則時，在送出任何請求前就拒絕；Graylog 拒絕其中一個欄位時，先前已設定的會留下記錄並顯示為已固定。
- [ ] `scripts/ui-sim-test.py`：以實際點選測試勾選、全選、每個索引集各確認一次，以及已固定的標示。回應由測試產生，不會變更任何欄位型別。
- [ ] 在測試用 Graylog 實測：沒有固定時，剛換索引就並行送出整數與小數，會有部分訊息被拒收；固定成小數後，連續四次換索引都沒有。
- [ ] 升級：較早版本統計的「其他」失敗，會註明沒有保留原因。

### 行為稽核的連接埠被占用（v1.69.0）

- [ ] `tests/test_audit_bind.py`：UDP 連接埠被占用，或設定的位址不屬於本機時，服務照常啟動，`/api/audit/status` 與 `/api/health` 說明原因，健康狀態維持正常；連接埠可用後會自動開始接收。
- [ ] `tests/test_audit_bind.py`：重試五次後只送出一則通知，內容是連接埠而不是 nginx。

### 兩步驟登入（v1.69.0）

- [ ] `tests/test_two_step.py`：驗證碼與 RFC 6238 及另一套獨立函式庫相同；QR Code 與另一套獨立函式庫逐點相同。
- [ ] `tests/test_two_step.py`：驗證碼只能使用一次，同時送出 40 個請求也一樣；錯誤五次後暫停，暫停期間正確的驗證碼也無效，等待時間逐次延長，最長 1 小時。
- [ ] `tests/test_two_step.py`：只有密碼時，所有頁面與 API 都不回應，也不能重新設定或停用兩步驟登入；等待驗證碼的狀態會自行到期，登出或服務重新啟動後也會失效。
- [ ] `tests/test_two_step.py`：登入過程中資料庫發生錯誤時，不會讓任何人登入，頁面會說明資料庫無法寫入。
- [ ] `tests/test_two_step.py`：暫停期間可以使用備用碼；主機時鐘曾經過快時留下的暫停與已用過的驗證碼，不會鎖住帳號。
- [ ] `tests/test_two_step.py`：期間有開啟頁面，工作階段仍在登入後 8 小時結束；啟用兩步驟登入只會結束同一個帳號的其他工作階段，以指令停用過之後也一樣。
- [ ] `tests/test_two_step.py`：不論帳號名稱怎麼輸入，或以 API token 登入，都視為同一個 Graylog 帳號。
- [ ] `tests/test_two_step.py`：要求所有帳號使用前必須先為自己啟用；尚未啟用的帳號在登入時設定；管理者不能用管理功能停用自己的帳號。
- [ ] `tests/test_two_step.py`：金鑰與備用碼不會出現在 API 回應、之後的頁面、稽核記錄或指令輸出。
- [ ] `scripts/ui-sim-test.py`：以實際點選測試從側邊欄啟用、錯誤驗證碼、備用碼登入、系統設定的清單與停用。這是最後一個部分，結束後帳號恢復原狀。
- [ ] 實機：用手機掃描 QR Code，以三種語言、兩種主題登入，也要檢查手機寬度。
- [ ] `scripts/ui-sim-test.py`：在驗證碼欄位按 Enter，不會替使用者決定要產生新的備用碼還是停用。
- [ ] 升級：所有帳號照舊只用密碼就能登入，系統設定顯示沒有帳號啟用。

### 讀不到資料的頁面（v1.71.0）

- [ ] `scripts/ui-sim-test.py` 的 1a 段讓所有 `/api/` 要求都回覆 HTTP 500，再開啟全部 15 個頁面：每一頁都要顯示錯誤，不能還留著「載入中」，也不能有 JS 錯誤。新增頁面時，要在同一版加進這份清單。
- [ ] 同一段：在通知頁與七個設定表單按下「儲存」，都不能送出任何內容，因為表單沒有填入資料。把 `formWasRead()` 關閉時，這項檢查會列出全部七個位址。
- [ ] 手動：清單顯示在畫面上時停止服務，原有的列會保留；重新整理之後，頁面會寫明載入失敗。

### 日期在未來的歸檔，以及 ISO 27001 稽核佐證容易漏掉的內容（v1.71.0）

- [ ] `tests/test_archives_dated_ahead.py`：有一個日期在明年的歸檔時，兩種模式的排程歸檔都從日期正常的最新歸檔接續；卡片、告警與報表不會因此多算缺漏天數；磁碟估計採用實際有歸檔的天數。
- [ ] `tests/test_report_evidence.py`：歸檔中斷時列出最後一個歸檔之後的天數並標示「部分紀錄」；最後一天沒有歸檔不列出；列出的是最新的缺漏日期，不是最舊的。
- [ ] `tests/test_report_evidence.py`：手動驗證列入表格，遭竄改的歸檔有自己的欄位，舊版留下的驗證結果也會算出件數。
- [ ] `tests/test_report_evidence.py`：寫入稽核記錄的每一種動作，都列在「變更」或「不構成變更」其中一份清單；沒有列出的會顯示為「其他操作」。
- [ ] `tests/test_security_settle.py`：較新的事件必須包含舊事件的所有位址、帳號與主機，才能取代它（同一個誘餌有兩個訪客）。
- [ ] `tests/test_settings_api.py`：尚未設定本機管理員密碼時，不能刪除最後一個伺服器。
- [ ] 實機：排程的完整性驗證遇到遭竄改的歸檔時結果為失敗，三種語言都寫明件數，而且只收到一則通知。

### 設定精靈、其他網站與檔案權限（v1.70.0）

- [ ] `tests/test_settings_api.py`：設定緊急密碼之後，舊的 cookie 與另一個瀏覽器都不能使用精靈。沒有任何 Graylog 伺服器時，精靈需要先登入，而且沒有設定密碼的步驟。
- [ ] `tests/test_settings_api.py`：帶有 `Sec-Fetch-Site: cross-site` 或 `same-site` 的變更會被拒絕，讀取與本系統自己的頁面照常使用。
- [ ] `tests/test_upgrade.py`：資料庫不再允許其他帳號讀取，群組的權限保留；備份檔的權限是 0640，先前的備份只移除其他帳號的權限，別人的檔案維持原狀；備份失敗時不留下檔案。
- [ ] `tests/test_os_upgrade_paths.py`：兩個升級指令碼都能在已安裝的套件無法使用時完成備份；檔案系統拒絕變更權限時不會中斷升級。
