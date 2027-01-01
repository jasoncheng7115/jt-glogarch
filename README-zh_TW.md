# jt-glogarch v1.71.2

**語言**： [English](README.md) | **繁體中文** | [日本語](README-ja.md)  
**網站**： <https://jasoncheng7115.github.io/jt-glogarch/>

**Graylog Open Archive** — Graylog Open (6.x / 7.x) 的記錄歸檔與還原工具

[![贊助](https://img.shields.io/badge/%E8%B4%8A%E5%8A%A9-Sponsor-e57000)](https://p.ecpay.com.tw/4CADF26)
[![License](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.71.2-green.svg)]()
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)]()

Graylog Open 版本不支援 Enterprise 版的 Archive 功能。
**jt-glogarch** 補上這個缺口，提供完整的記錄歸檔與還原工具，支援**兩種匯出模式**：

1. **Graylog REST API** — 標準方式，適用任何 Graylog Open 安裝
2. **OpenSearch Direct** — 繞過 Graylog 直接查詢 OpenSearch （約 5 倍速）

匯出的記錄會壓縮為 `.json.gz` 並有 SHA256 完整性驗證，可透過 GELF (UDP / TCP) 還原回任何 Graylog 實例。

> **作者：** Jason Cheng ([Jason Tools](https://github.com/jasoncheng7115))
> **授權：** AGPL-3.0-or-later



---



## 目錄

- [功能特色](#功能特色)
- [架構與運作原理](#架構與運作原理)
- [使用情境](#使用情境)
- [快速開始](#快速開始)
  - [設定行為稽核（nginx）](#設定行為稽核nginx)
- [安裝詳細說明](#安裝詳細說明)
- [設定](#設定)
- [Web UI 使用說明](#web-ui-使用說明)
  - [儀表板](#儀表板)
  - [歸檔清單](#歸檔清單)
  - [記錄搜尋](#記錄搜尋歸檔清單頁的第二個分頁)
  - [作業歷程](#作業歷程)
  - [排程作業](#排程作業)
  - [通知設定](#通知設定)
  - [系統記錄](#系統記錄)
  - [行為稽核](#行為稽核)
- [匯入(還原)流程](#匯入還原流程)
- [效能與調校](#效能與調校)
- [CLI 指令參考](#cli-指令參考)
- [疑難排解 / 常見問題](#疑難排解--常見問題)
- [贊助](#贊助)
- [授權與作者](#授權與作者)



---



## 功能特色


### 雙模式匯出

| 功能 | Graylog API | OpenSearch Direct |
|---|---|---|
| 速度 | ~730 筆/秒 | ~3,300 筆/秒 |
| 分頁方式 | 時間視窗（突破 10K offset 限制） | `search_after` （無限制） |
| 串流篩選 | ✅ 支援 | ❌ 不支援（依 index) |
| 需要 | Graylog API Token | OpenSearch 帳密 |
| 記憶體保護 | 依 GC 指標判斷 Graylog heap：自動控速，真的有壓力才暫停 | 不需要 |
| 適用 | 串流篩選匯出、OpenSearch 鎖定的環境 | 大量歷史匯出、時間敏感任務 |
| Graylog 7 Data Node | ✅ 支援 | ✅ beta：先連接 Data Node（見下方說明） |

> **Graylog 7 Data Node（beta，1.19.0 起）：** Data Node 的 OpenSearch 只接受用戶端憑證，jt-glogarch 可以請你的 Graylog 簽發一張：**系統設定 → Graylog 伺服器 → 編輯 → Graylog Data Node（beta）→ 連接 Data Node**。連接後，這台伺服器就能使用 **OpenSearch Direct 匯出**與 **OpenSearch Bulk 匯入**；連接之前，請用 Graylog API 匯出與 GELF 匯入。
>
> - **需要：** 這台伺服器設定的 Graylog 帳號是 Admin（Graylog 權限 `ca_clientcert:create`），而且這台主機連得到每個 Data Node 的 9200 埠。對話框會帶入 Graylog 回報的位址（`https://<主機名稱>:9200`）；若這台主機解析不到主機名稱，請改填 IP 位址。
> - **取得的權限：** Graylog 用叢集自己的 CA 簽發憑證，並對應到 OpenSearch 角色 `all_access`。唯讀角色 `readall` 無法列出索引與別名（7.2.2 實測），不足以匯出。金鑰、憑證與 CA 存在 `config.yaml` 旁的 `certs/datanode/<伺服器>/`，權限 0600、只有服務帳號能讀，介面與 API 都不會顯示。伺服器憑證一律以這個 CA 驗證；勾選「同時檢查 Data Node 主機名稱」才會再驗證名稱。
> - **更新：** 自動進行，在剩下三分之一有效期時更新（預設有效 90 天），時機是每次 OpenSearch Direct 作業之前，以及每天 04:45 的檢查。憑證若被拒絕（例如角色對應被移除）會重新簽發；若仍無法使用，排程的 OpenSearch Direct 作業會改用 Graylog API 歸檔並通知你，歸檔不會中斷。
> - **中斷連線**會把憑證從 OpenSearch 角色對應中移除並刪除檔案；若有排程以 OpenSearch Direct 匯出這台伺服器，會先詢問。
> - 偵測改讀 `GET /api/system/cluster/datanodes`；舊的 `GET /api/datanodes` 在 7.2.2 回 404，所以先前的版本在那裡認不出 Data Node。
> - 已用 `scripts/e2e-datanode-test.py` 在 Graylog 6.3.15、7.0.15、7.1.11、7.2.2 及各自的 Data Node（OpenSearch 2.15.0、2.19.3、2.19.5、3.7.0）完整實測：OpenSearch Direct 匯出、Bulk 匯入（Graylog 搜尋找得到）、憑證更新、角色對應被移除後的復原，以及排程改用 API 的備援。Graylog 6.3 的憑證申請只接受單一角色，jt-glogarch 兩種格式都能處理。

> **Graylog API 模式與 `index.max_result_window`：** Graylog API 匯出採用時間視窗位移分頁，受 OpenSearch 的 `index.max_result_window`（預設 **10000**）限制。jt-glogarch 會自動將每次請求控制在此上限內，因此在預設叢集上**無需任何調整**。但若您的叢集已將 `max_result_window` **調低**於 10000，API 模式匯出可能出現 `500 Result window is too large` 錯誤。請將其還原為至少預設值：
>
> ```
> PUT <index>/_settings
> { "index.max_result_window": 10000 }
> ```
>
> 若遇到極端的單一毫秒突發（超過 10000 筆訊息共用同一毫秒，位移分頁無法切分），請改用 **OpenSearch Direct** 模式。


### 智慧重複資料刪除

- **同模式重複資料刪除** — 精確比對防止重複匯出相同時間範圍
- **跨模式重複資料刪除** — 切換 API/OpenSearch 模式不會重複匯出
- **斷點續傳** — 已完成的區段絕不重做


### 歸檔管理

- **串流寫入** — 不會將所有訊息載入記憶體
- 自動分檔（預設 50MB）
- SHA256 完整性驗證（含 `.sha256` 附檔，支援 `--workers N` 平行驗證）
- **選用的防竄改機制** — 帶秘鑰 HMAC-SHA256 + 機外雜湊清單，能偵測「蓄意竄改」而非僅「損毀」（見下方）
- 排程定期 SHA256 重新檢查
- 保留天數自動清理（含寫入中檔案保護，避免清理與匯出競態）
- **異地副本（選用）** — 每個歸檔另外複製到 NAS 資料夾或 S3 相容儲存，並以 SHA-256 核對
- **還原演練（選用）** — 定期把一個歸檔還原到暫時索引並比對，演練記錄可下載為 CSV
- 從磁碟重新掃描歸檔（偵測殘留檔案 / 遺失檔案）
- **DB 備份** — `glogarch db-backup` 線上快照，支援自動清理舊備份
- **DB 重建** — `glogarch db-rebuild` 從歸檔檔案重建 metadata DB（災難復原用）
- **SBOM** — `glogarch sbom` 以 CycloneDX 1.5 列出這台主機實際在跑的元件（見「軟體物料清單」）


### 歸檔防竄改（選用，自 v1.12.0）

預設每個歸檔都帶 **SHA256**（可偵測損毀）。你可以另外啟用**帶秘鑰的 HMAC-SHA256**，讓
「同時能改歸檔檔案**與**資料庫」的內部人也無法蒙混——裸 SHA256 擋不住（他只要把兩邊都
改成相符即可）。**預設關閉**，只有需要的部署才啟用。

```yaml
# config.yaml
integrity:
  enabled: true
  hmac_key_file: /opt/jt-glogarch/.hmac_key   # 或以 JT_HMAC_KEY 環境變數提供金鑰
  ledger_enabled: true
```

```bash
sudo -u jt-glogarch glogarch integrity-init      # 產生秘鑰——請備份到「機器外」
# 在 config.yaml 設 integrity.enabled: true，然後：
sudo -u jt-glogarch glogarch integrity-seal      # 封存既有歸檔（僅證明「從現在起」未被動）
sudo -u jt-glogarch glogarch verify              # 會回報 TAMPERED（HMAC 不符）與 CORRUPTED（SHA256）之別
sudo -u jt-glogarch glogarch integrity-manifest -o /機器外/manifest.json   # 把雜湊清單存到主機以外
```

- **金鑰優先序：** 環境變數 `JT_HMAC_KEY`（base64/hex）> `hmac_key_file`（權限 0600）。
- **防 root 模式：** 不要把金鑰檔留在機器上——僅在封存/驗證時以 `JT_HMAC_KEY` 提供，並把
  manifest 存到機器外；如此即使 root/服務帳號把檔案與 DB 全改了，也能拿機外副本揪出。
- **`verify`**（與排程驗證）會把「已封存但 HMAC 不再相符」的歸檔標為 **`TAMPERED`**
  （紅色徽章 + 🚨 通知），與 `CORRUPTED`（SHA256）區分。
- **誠實界線：** 對已被竄改的舊檔補封，只能證明「從現在起」未被動，無法回溯證明過去；
  遺失金鑰則退回僅 SHA256。

詳見 [CONFIG-zh_TW.md](CONFIG-zh_TW.md) 的 `integrity` 段落。


### 匯入(還原)

兩種匯入模式（對話框中選擇）：

- **GELF (Graylog 管線)** — 預設。每筆訊息透過 GELF TCP/UDP 經過完整的
  Graylog input → process → indexer 處理流程。相容管線規則、extractors、
  stream routing 與 alerts。
- **OpenSearch Bulk** — 直接透過 `_bulk` API 寫入 OpenSearch。速度快 5-10×，
  完全跳過 Graylog 處理流程。適合「原樣還原」場景。

兩種模式都會：
- 完整保留原始 `timestamp`、`source`、`level`、`facility` 及所有自訂欄位
- 在送任何資料前先跑完整的 pre-flight 合規檢查
- 匯入後對帳：零 indexer failures = 合規通過

GELF 模式還有：
- **流量控制** — 暫停/繼續、即時調整速率
- **Journal 監控** — 依目標 Graylog journal 狀態自動限速（透過 Graylog API)


### Web 管理介面

- **儀表板** — Grafana 風格的迷你圖表卡片、伺服器狀態、最近工作
- **歸檔清單** — 篩選、排序、批次操作、可拖曳選取的時間軸
- **記錄搜尋** — 不必還原就能直接在歸檔檔案內查記錄：指定時間範圍、關鍵字與欄位條件，命中處就地醒目提示，整批結果可下載為 CSV 或 JSON Lines
- **作業歷程** — 即時進度（SSE）、耗時、取消、來源/模式標籤
- **排程作業** — Cron 編輯器、行內進度、立即執行
- **通知設定** — 7 種管道含語言選擇
- **系統記錄** — 即時記錄檢視器 + 稽核記錄
- **行為稽核** — 追蹤 Graylog 上的所有操作（誰在什麼時候做了什麼），支援篩選、敏感操作通知（60+ 種操作類型）
- **報表** — 從 Graylog 儀表板與歸檔統計產生品牌化 PDF 報表；手動「產製」可指定只用於該次的起迄時間，不改動報表設定（漸層封面、目錄、KPI 摘要、頁首/頁尾/頁碼、繁中字型）。支援排程與 Email 寄送。需選用的渲染引擎（Chromium，在背景執行）：執行 `sudo bash scripts/install-report-engine.sh` 啟用。**v1.70.0 起**，報表可以加入 ISO 27001 稽核佐證（預設關閉）：依附錄 A 的 12 項控制措施整理歸檔涵蓋、完整性驗證、還原演練、登入與變更、監控與事件處理的紀錄；只呈現紀錄，不判定是否符合標準。
- **內容套件（v1.18.0 起）** — 檢視、修改、安裝、解除安裝、下載和上傳每台已連接 Graylog 上的內容套件，另有 Jason Tools 套件庫（內含下列公開套件，站台自己的套件只留在地端）。可預覽看板版面，安裝前先看會對該 Graylog 造成什麼影響，每次修改都能先看差異；修改會存成新修訂版，已安裝的內容不受影響。
  - **公開的套件**：這裡只列出作者已公開的套件。
    - 內建在 Jason Tools 套件庫（v1.18.1 起）：**Windows Active Directory**、**Linux 登入與 SSH**、**Apache HTTP Server**、**QNAP NAS**、**SQL Server**、**Windows 登入事件**、**Synology NAS**（這三個 v1.36.0 起）、**FortiADC**、**FortiWAN**、**Proxmox VE**、**Microsoft DNS Server**、**NetFlow**、**PCAP 封包分析**（這六個 v1.37.0 起）、**BIND DNS**、**UCS 網域控制站**（這兩個 v1.39.2 起，說明含 BIND 與 UCS 端的設定）、**Wazuh**、**UniFi**、**Nginx**、**IIS**、**Hyper-V**（這五個 v1.41.2 起）、**VMware vCenter**（v1.41.3 起）、**Linux auditd**（v1.41.4 起）。在內容套件頁面直接安裝，下載時附 SOP（.md），涵蓋新安裝、舊版升級與解除安裝。
    - 另外下載：[CubeCOS / OpenStack Log Pipeline](https://github.com/jasoncheng7115/it-scripts/blob/master/graylog/cubecos_contentpack_graylog63.json)，CubeCOS、OpenStack、Ceph、Masakari 記錄用的 1 條管線與 147 條規則（套件標示適用 Graylog 6.3 以上）。請從該連結下載，再到內容套件頁面上傳。
- **叢集維運（v1.42.0 起）** — 找出 Graylog 寫不進去的訊息是誰送的。Graylog Open 不記錄寫入失敗的 Input 與來源，這個頁面從同一欄位已寫入的訊息推斷來源（確定/高度可能/無法判斷），依欄位與日期統計失敗筆數，在掉訊息之前列出在不同索引型別不同的欄位，並顯示各索引集的欄位數與這個叢集自己的上限（超過時沒有指定欄位的查詢會被拒絕；上限是 OpenSearch 的 indices.query.bool.max_clause_count，從 OpenSearch 讀取）。「固定成字串」或「固定成小數」（v1.62.0 起，可一次勾選多個欄位）用 Graylog 本身的自訂欄位型別設定索引集（下次換索引時生效，以登入者的 Graylog 帳號執行，記入行為稽核）。定期檢查預設開啟，每小時一次（可在頁面上關閉）；發現新的來源時通知一次。
- **叢集維運：送出的記錄在搜尋裡找不到（v1.43.0 起）** — 觀察 Graylog 輸入，讓設備送一筆記錄，頁面會告訴您停在哪一步：輸入沒有執行、沒有收到、格式無法解讀、被規則丟棄、處理暫停或積壓、被 OpenSearch 拒收，或已存入但時間不對。也可以在 jt-glogarch 主機上暫時開一個 UDP/TCP 連接埠，看設備實際送了什麼、可能是什麼格式、該用哪一種輸入。只讀取，不變更 Graylog 的設定。
- **叢集維運：被拒收訊息的原文與送出者（v1.44.0 起）** — 可以選擇在每台 Graylog 主機安裝擷取代理程式，它把輸入連接埠最近的流量留在記憶體，只交出被 OpenSearch 拒收的訊息。頁面會顯示是誰送的、內容是什麼，也可以把它們重新送進專用的索引集（`jt_failures`），被拒收的值會以文字儲存，可以搜尋。代理程式使用的帳號只有讀取封包的權限，不開連接埠，也不寫入磁碟。啟用 TLS 的輸入與 Beats 輸入無法讀取。
- **叢集維運：效能分析（v1.46.0 起）** — 指出 Graylog 慢在哪個階段與原因：把一筆記錄從 Input、各個 Buffer、Disk Journal 到 OpenSearch 的過程畫成流程圖，帶有即時數字並標出瓶頸，再加上每個節點的 CPU、記憶體與磁碟、趨勢圖，以及附上依據數字的建議。瓶頸持續時會送出通知，也可以下載 PDF 報告，或由您的語言模型撰寫說明。只讀取，不會變更 Graylog 或 OpenSearch 的設定。
- **告警管理（v1.17.0 起）** — 批次管理 Graylog 的事件定義與通知方式：快速篩選、依標題標籤（`[廠商]`/`產品 - `）點選、多關鍵字搜尋（`checkpoint -notif:Zulip`）、Shift 點選範圍與全選符合的結果，再對數百個定義一次加入/移除/替換通知方式。每次變更都先預覽，每個定義維持原本的啟用/停用狀態；預覽之後被人在 Graylog 改過的定義會略過；以作業執行並記錄在作業歷程，可在「變更紀錄」復原。健檢會列出啟用中卻沒有人會收到通知的定義、已刪除或沒人使用的通知方式，以及從未或已久未觸發的定義。所有變更都以登入者自己的 Graylog 帳號執行（套用該帳號的權限）；登入時密碼會換成 Graylog 工作階段，不會儲存。
- **資安事件（v1.20.0 起，預設關閉）** — 定時統計 Graylog 裡的資安相關記錄（登入失敗、未被阻擋的 IDS 告警、WAF 記錄），彙整成資安事件：同一來源的暴力破解、密碼噴灑（同一來源嘗試多個帳號）、同一來源或同一帳號在多台主機登入失敗、同一來源登入失敗後又登入成功、IDS 告警未被阻擋、網站掃描。只讀取筆數（Graylog 的彙總 API，每次 6 到 7 次查詢），不讀取記錄內容；Graylog 記憶體吃緊時會略過該次分析。每件事件記錄首次與最後發現時間、「首次出現」標記（90 天內沒出現過），並可直接連到 Graylog 搜尋查看這些記錄；持續中的事件只通知一次，不會每次分析都通知。「涵蓋狀況」表會列出每項偵測在此站台的記錄裡有沒有需要的欄位，無法運作的偵測會直接標示出來，而不是顯示 0 件。欄位名稱依 GIM 慣例（`event_category`、`event_outcome`、`source_ip`、`user_name`），每項偵測也會嘗試常見的替代欄位（`client_ip`），並可依站台調整門檻或排除條件。
- **資安總覽（v1.29.0 起）** — 「資安事件」頁先開啟總覽：未處理事件、進行中的調查、監看中的 ATT&CK 技術、最近 14 天依嚴重程度的每日新增事件圖表、最常見的偵測與技術，以及風險最高的對象。
- **威脅情資（v1.28.0 起，預設關閉）** — 每天下載公開的惡意位址清單（Spamhaus DROP IPv4 與 IPv6、Tor 出口節點、abuse.ch Feodo Tracker；v1.41 起另可在頁面勾選 CINS Army、blocklist.de、Emerging Threats 遭入侵主機、IPsum 與 C2IntelFeeds）；事件來源在清單上時會標示、提高風險分數，並告訴 AI 分析。
- **MISP（v1.61.0 起，預設關閉）** — 每天以唯讀金鑰讀取一次自家 MISP 伺服器的指標，用法與公開清單相同；事件上的標示會列出 MISP 事件的名稱。
- **用文字描述產生關聯規則（v1.54.0 起）** — 用自己的話說明規則要找什麼，LLM 伺服器依本站的欄位與查詢條件寫成草稿，jt-glogarch 先經 Graylog 檢查，再於編輯畫面開啟供確認。不會自動儲存或啟用。
- **AI 威脅獵捕（v1.55.0 起）** — 手動或每天執行，以固定的查詢找出最近 24 小時新出現、前 7 天沒有的帳號、登入來源、程式、事件動作、入侵偵測特徵與查詢頻繁的 DNS 名稱，以及 7 天內首次變更設定或寄信的帳號，再由 LLM 伺服器進一步追查，列出需要由人查看的項目，附上原因與記錄連結。不會建立事件，也不會變更任何設定。預設關閉。
- **誘餌（v1.71.0 起）** — 輸入沒有人有理由使用的帳號、位址、路徑、檔案或文字，只要有一筆記錄提到它，就會建立事件並寫明來源。儲存前可以先檢查最近 30 天是否出現過，也可以由站台的 LLM 依照這裡的命名習慣建議名稱。預設沒有任何名稱。
- **定時連到同一個外部位址（v1.71.0 起，預設關閉）** — 被遠端控制的程式會以固定的間隔連到它的伺服器。這項偵測先學習 7 天，之後回報以固定間隔連往新網段的主機。需要防火牆記錄。
- **兩次分析之間的快速檢查（v1.67.0 起）** — 每隔幾分鐘，只用「正在發生的攻擊」相關偵測（密碼猜測、已放行的 IDS 警示、網站掃描、複合攻擊）查詢最近幾分鐘的記錄，門檻與完整分析相同，較早發現這類攻擊。Graylog 負載過高時會略過。預設關閉。
- **給防火牆讀取的封鎖名單（v1.56.0 起）** — 以保密網址提供一份文字格式的位址名單，供 FortiGate、PAN-OS、OPNsense、pfSense 等防火牆讀取，由防火牆上的規則執行封鎖。AI 分析可以提案，由人核准後才放進名單，每一筆都有到期時間。v1.67.0 起，固定條件與 AI 研判都成立時，也可以不經人核准自動封鎖幾小時（另有開關，預設關閉，可先只觀察）。內部位址、公用 DNS、受保護的位址與本站自有位址不能封鎖。jt-glogarch 不保存防火牆帳號。預設關閉。請見 [BLOCKLIST-zh_TW.md](BLOCKLIST-zh_TW.md)。
- **攻擊結果與攻擊來源（v1.66.0 起）** — 網站掃描、猜測密碼與 IDS 警示的事件，會依本站的記錄說明攻擊者做到什麼程度：已擋下、未見成功跡象、需要查看或無法判斷，並列出有回應的路徑、登入成功的帳號與反向連線的內部主機。「攻擊來源」分頁把未結案的事件依外部位址歸在一起，需要查看的排在最前面。同一位址用多種手法攻擊時合併成一件事件；也可以偵測探測 AI 服務的請求，以及記錄中對 AI 下指令的文字。
- **關閉已結束的事件（v1.68.0 起）** — 列出有理由關閉的未結案事件，例如記錄中未見成功跡象的攻擊，或已恢復傳送的主機，看過之後一次關閉；同一次關閉的事件可以重新開啟。也可以在每次分析後自動執行（預設關閉）。需要由人處理的事件不會列入。
- **關聯規則（v1.49.0 起）** — 把同一個帳號、位址或主機在一段時間內的多種事件連成一件資安事件，例如多次登入失敗之後登入成功。可用表單或 YAML 編寫，保留版本並附範例；觀察模式只列出規則找到的結果，回溯測試可用過去 7、30 或 90 天的記錄測試（Sigma 規則也可使用）。
- **Sigma 規則（v1.27.0 起）** — 貼上 Sigma 偵測規則：轉換成 Graylog 查詢（先顯示結果、可用最近 24 小時測試、儲存後預設不啟用），啟用後隨每次資安分析執行；符合的結果會開成事件，帶有規則的標題、等級與 ATT&CK 標籤。無法轉換的部分會拒絕並說明原因；條件對 OpenSearch 來說太大時，改用範圍較寬的條件並標示。每個站台可以設定欄位對應，把 Sigma 的欄位名稱對到你的欄位。
- **SigmaHQ 規則庫（v1.33.0 起，預設關閉）** — 下載 SigmaHQ 官方規則套組（每天檢查），用你的欄位對應轉換每條規則，並標出 Graylog 從未出現過的欄位，讓你挑出在這裡真的能比對到的規則；加入的規則預設停用，並隨新版本更新。
- **每週資安摘要（v1.32.0 起，預設關閉）** — 依排程透過通知管道寄送一週摘要：新增與未處理的事件、調查案件、最常見的偵測與對象、AI 判定、抑制規則，最重要的是分析到底有沒有在執行。
- **每日資安簡報（v1.50.0 起，預設關閉）** — 最近 24 小時與前 7 天的比較：新增事件、等待確認的事件、風險最高的三個來源/對象與原因，以及停止傳送記錄的主機。
- **抑制規則（v1.31.0 起）** — 把某項偵測在某個對象（或網段）上標為已知且接受，需填原因與到期日：偵測照常執行，並把符合次數記在抑制規則上，但不開事件、不送通知。v1.41 起抑制規則可以加上條件（Graylog 查詢，例如某個位址加某個埠）：只排除符合條件的記錄，其餘記錄照常偵測。這份已知正常清單連同安全設定中的自家公網位址（v1.57.1 起最多 10,000 筆），也會提供給智慧問答、定期問答與 AI 事件分析，讓已接受的流量不會被當成威脅回報。v1.57 起也可以在事件出現前先建立規則。
- **欄位對應（v1.35.0 起）** — 內建偵測讀取 GIM 欄位名稱（Jason Tools 解析套件寫入的名稱）。若您的記錄把對方位址、帳號或事件類型放在其他欄位，可在「資安事件 → 設定 → 欄位對應」指定；「找欄位」會查看 Graylog 最近 7 天符合的事件，列出哪些欄位放了什麼、有幾筆事件有值，並指出哪些輸入的事件完全沒有拆出欄位（需要解析規則）。v1.48.0 起，「依記錄格式填入」可帶入現成的值：Windows（Winlogbeat、NXLog）、Fortinet FortiGate、Sophos Firewall、Suricata、ModSecurity 2/3。
- **記錄量異常（v1.30.0 起，預設關閉）** — 某台主機或某個事件類別的記錄量，遠高於這個時段平常的量（至少是最近 14 天同一時段中位數的 5 倍，而且超出平常的波動範圍）時開出事件；要先累積 7 天的紀錄。
- **與平常行為比較（v1.52.0 起，預設關閉）** — 五項偵測會先學習，再列出不同之處：在平常不會登入的時間登入、30 天沒用的帳號登入、帳號登入沒用過的主機、短時間內從相距太遠的地點登入，以及重要主機連到新的外部網段。事件中會說明平常的情況。
- **更多異常行為（v1.58.0 起，預設關閉）** — 服務帳號在本機或透過遠端桌面登入、帳號 90 天來首次使用管理權限，以及開啟的檔案數、DNS 查詢量或對外傳輸量遠高於這個時段平常的量。
- **資產清單結合 jt-ipam 與 Wazuh（v1.59.0 起，預設關閉）** — 資產清單顯示 jt-ipam 的裝置類型與 Wazuh agent 狀態，並建議可加入的裝置；偵測盲點會列出沒有記錄的裝置，以及沒有正常 agent 的重要資產。Wazuh 高重要度告警會成為事件，有未修補嚴重或高風險弱點的主機排名會提高。
- **規則維護（v1.60.0 起）** — 列出每條規則最近 30 天的事件數、人員判定無害的數量與查詢耗時；查詢失敗、多為無害、事件過多、查詢緩慢或未曾符合的規則排在前面。
- **偵測盲點（v1.52.0 起）** — 由您啟動的檢查，列出沒有解析的記錄來源、對應偵測沒有啟用的來源、沒有送記錄的資產、執行失敗或沒有命中的規則，以及時鐘超前的來源。
- **歷史比對（v1.53.0 起，預設關閉）** — 為歸檔中的位址、名稱與檔案雜湊值建立索引，可查某個值是否曾出現在任何已歸檔的記錄中，Graylog 已刪除的也查得到。威脅清單每次更新後，也可以重新比對歸檔。
- **帳號從新的來源登入（v1.29.0 起，預設關閉）** — 帳號從 30 天內沒用過的來源登入成功時開出事件（ATT&CK T1078）；每個帳號先有 7 天學習期。
- **記錄來源停止傳送（v1.26.0 起，預設關閉）** — 前一天有送記錄、最近 2 小時卻完全沒有的主機會開出事件（ATT&CK T1685）：記錄停止傳送，可能是攻擊者在隱藏行蹤，也可能是轉送程式壞了。
- **資產與風險排名（v1.25.0 起）** — 標記重要的位址、網段、主機與帳號及其重要性；與它們有關的事件會標示出來，AI 分析也會得知；風險排名依未結案事件為各來源/對象排序，每一分都看得到來源（嚴重程度、外部來源、資產重要性、AI 判斷、經過時間）。v1.50.0 起分數會隨時間降低，每個來源/對象也有自己的檢視：最近 30 天的分數、分數由哪些事件組成、登入來源與帳號，以及所有記錄的時間軸。
- **調查案件（v1.24.0 起）** — 把多件資安事件歸到同一個案件，設定負責人、狀態與結論；只增不改的時間軸記錄筆記和每一次變更，案件可下載成 Markdown 交接報告。加入案件的事件會作為證據保留，不受保留期限影響；每一次變更都記入稽核。
- **MITRE ATT&CK 對應（v1.23.0 起）** — 每件資安事件會標示它可作為哪些 ATT&CK 技術的證據（IDS 告警依簽章關鍵字對應）；ATT&CK 檢視依戰術列出各項偵測涵蓋的技術，以及在這個站台是否真的有在監看（偵測已開啟，且記錄有它需要的欄位）。
- **資安事件 AI 分析（v1.22.0 起，預設關閉）** — 每件資安事件旁的 AI 按鈕會請模型給出判斷（惡意、可疑、無害或無法判斷）、把握程度、重點發現、建議處置，以及在什麼情況下可能無害。證據來自針對這件事件的固定查詢（事件時間範圍內的精確計數與前幾名、同一來源或帳號的成功登入、幾筆範例記錄、這個對象先前的事件），模型不自行決定查詢；每次分析約對 Graylog 查詢十次。範例記錄會送給模型，但不會保存。回覆會經過驗證；回覆提到證據裡沒有的位址時，頁面會標示出來。也可以設定在每次分析後，自動分析新增或升級的事件（每次最多 3 件，在通知送出後才執行）。v1.51.0 起，模型可以先進一步追查再下判斷（預設關閉）：從固定清單中選擇檢查項目，只能針對證據裡已經出現的名稱與位址，並有輪數、查詢次數與時間的上限；每個步驟都會列出。人員可以標示判斷正確或錯誤，也可以寫下關於這個環境的備註，供 AI 參考。只提供建議，不會變更任何設定。按「到智慧問答詢問」可以在智慧問答繼續追查。
- **智慧問答與 MCP 伺服器（v1.21.0 起，預設關閉）** — 在「智慧問答」頁面用自然語言詢問記錄和資安事件：模型以唯讀工具查詢（透過 Graylog 彙總 API 的精確計數與前幾名、資安事件、歸檔涵蓋範圍，以及原封不動收進來的 [mcp_graylog](https://github.com/jasoncheng7115/jasontools-mcp/tree/main/mcp_graylog) 工具），回答時附上它用的查詢。每個回答下方都可以展開它實際執行的查詢、時間範圍和結果，並在 Graylog 開啟同樣的搜尋；回答會邊寫邊顯示。查詢使用你自己的 Graylog 帳號，套用 Graylog 權限，每一次查詢都會記入稽核。任何 OpenAI 相容的 LLM 伺服器都能用（llama.cpp、vLLM、LM Studio、Ollama 的 `/v1`）；內網以外的伺服器預設拒絕，除非你允許，因為工具查回的記錄資料會送到那台伺服器。同一組工具也透過 `/mcp` 提供給外部 AI 用戶端（Claude Desktop、Open WebUI、opencode），以各使用者的 Graylog API token 驗證。mcp_graylog 1.10.2 也能查看 Graylog 本身的狀況：叢集與節點指標、索引失敗、系統通知，以及停止傳送記錄的來源。**v1.37.0 起**，回答中的查詢可以建立成真正的 Graylog 看板（在對話框選名稱、時間範圍、圖表與圖表類型；由 jt-glogarch 產生，以你自己的 Graylog 工作階段建立，只會新增）；整段對話可以用報表引擎產製摘要 PDF（模型寫發現，圖表是重新查詢的結果，內文中資料裡找不到的數字或位址會標示在第一頁）；有開始/結束時間的表格可以畫成時間軸。
- **智慧問答：回答的後續操作（v1.45.0 起）** — 把回答提到的外部位址存成封鎖清單檔（FortiGate、pfSense / OPNsense、純文字、CSV，只產生檔案，不會連線到防火牆）、存成 Graylog 已存搜尋、把結論傳送給同事、與先前時段比較，以及把自己最近的對話整理成值班交接。較長的對話可以自動壓縮（預設關閉）。
- 深色/淺色主題、English/繁體中文/日本語 三種介面語言
- 可收摺側邊欄、HTTPS、Session 認證


### 通知

Telegram • Discord • Slack • Microsoft Teams • Nextcloud Talk • Zulip • 標準 webhook（HMAC）• Email (SMTP)

觸發事件：匯出完成、匯入完成、清理完成、錯誤、驗證失敗、敏感操作、稽核警報。
訊息語言（English/繁體中文/日本語）。


### 排程作業 (APScheduler)

- **匯出** — Cron 排程，支援 API 或 OpenSearch 模式
- **清理** — 自動移除過期歸檔
- **驗證** — 定期 SHA256 完整性檢查
- 預設頻率（每小時、每日、每週、每月第一個週六、自訂 cron)
- 所有類型都支援「立即執行」


### 安全與效能

- **緊急本機登入** — Graylog 離線時可用 `localadmin` 帳號登入 Web UI（密碼以加鹽的 scrypt 雜湊儲存，需預先設定，以 `glogarch hash-password` 產生）
- **兩步驟登入** — 各帳號可在密碼之後再要求驗證器 App 的驗證碼（TOTP），並有備用碼；管理者可以要求所有帳號使用（預設關閉，見 [CONFIG-zh_TW.md](CONFIG-zh_TW.md#兩步驟登入)）
- **健康檢查端點** — `GET /api/health`（免認證），回傳 DB/磁碟/排程器狀態，可供 Prometheus / Uptime Kuma 監控
- **Graylog heap 保護**：依 Graylog 的 GC 指標判斷 heap，GC 後 heap 超過 70% 就逐頁放慢 API 匯出，發生 Full GC 或達到 90% 才暫停，壓力解除後自動繼續（30 分鐘仍未解除才停止）
- **OpenSearch 暫態錯誤自動重試** — 500/502/503/429 自動 backoff retry
- 同伺服器並行匯出鎖定 + 同歸檔並行匯入鎖定
- 自動調節速率限制（依 CPU 使用率）
- 密碼/Token 脫敏 — 錯誤訊息自動篩除敏感資訊
- 歸檔目錄權限自動修復（root 建的目錄自動 chown）
- **`glogarch streams-cleanup`** — 清理 bulk 匯入建立的殘留 Stream / Index Set
- 執行緒安全 SQLite（WAL 模式）
- 磁碟空間監控



---



## 架構與運作原理

### 整體流程

```
+-----------------+     +------------------+     +-----------------+
|  Graylog Open   |     |   jt-glogarch    |     |  Graylog Open   |
|  (Production)   |     |                  |     |  (Query / DR)   |
|                 |     |  +------------+  |     |                 |
|  Logs --------->|---->|  | .json.gz   |  |---->|  Restored Logs  |
|                 | API |  | Archives   |  | GELF|                 |
|  OpenSearch     | or  |  | + SHA256   |  |  or |  Searchable in  |
|  Indices        | OS  |  +------------+  | Bulk|  Graylog UI     |
+-----------------+     +------------------+     +-----------------+
```

> **正式環境** Graylog 透過 API 或 OpenSearch 匯出 →
> **jt-glogarch** 壓縮歸檔（`.json.gz` + SHA256）→
> **查詢/DR 環境** Graylog 透過 GELF 或 OpenSearch Bulk 匯入還原

### 內部架構

```
+--------------------------------------------------------------------+
|                            jt-glogarch                             |
|                                                                    |
|   +-------------+         +------------------------------+         |
|   |   Web UI    | <-----> |  FastAPI + Jinja2 + JS SPA   |         |
|   |   (HTTPS)   |         +------------------------------+         |
|   +-------------+                                                  |
|                                                                    |
|   +-------------+    +-----------------+    +-------------+        |
|   |  REST API   |    |   APScheduler   |    |     CLI     |        |
|   +------+------+    +--------+--------+    +------+------+        |
|          |                    |                    |               |
|          +--------------------+--------------------+               |
|                               |                                    |
|                               v                                    |
|   +------------------------------------------------------------+   |
|   |          Export / Import / Cleanup / Verify                |   |
|   +-------+----------------+----------------+------------------+   |
|           |                |                |                      |
|           v                v                v                      |
|   +-------------+  +---------------+  +---------------+            |
|   |   SQLite    |  |   Streaming   |  |  GELF Sender  |            |
|   |     DB      |  |    Writer     |  |  (UDP / TCP)  |            |
|   +-------------+  +-------+-------+  +-------+-------+            |
|                            |                  |                    |
+----------------------------+------------------+--------------------+
                             v                  v
                    +----------------+  +----------------+
                    |    .json.gz    |  |    Graylog     |
                    | Archive Files  |  |   GELF Input   |
                    +----------------+  +----------------+
```


### 匯出流程 (Graylog API 模式)

1. 把要求的時間範圍切成每小時的區段
2. 對每個區段：
   - 已歸檔則跳過（同模式重複資料刪除）
   - 已被 OpenSearch 歸檔覆蓋則跳過（跨模式重複資料刪除）
   - 用 Graylog Universal Search 查詢（含串流篩選與時間範圍）
   - 串流寫入 gzip 檔案（不全量緩衝）
   - 計算 SHA256、寫入 `.sha256` 附檔
   - 寫入 SQLite DB
3. 約每 15 秒檢查 Graylog（依 GC 指標判斷 heap、journal、buffer）；GC 後 heap 升高就放慢，真的有壓力才暫停，解除後繼續
4. 發送結果通知


### 匯出流程 (OpenSearch Direct 模式)

1. 列出指定 prefix 的所有 OpenSearch indices
2. 跳過 active write index
3. 篩選「最近 N 份」index（或依時間範圍）
4. 對每個 index，**單次掃描**整個 index 並依 timestamp 排序
5. 隨掃描進度將文件依小時切分成歸檔檔案
6. 每個小時檔案完成立即記錄（支援斷點續傳）
7. 發送結果通知



---



## 使用情境


### 1. 法規遵循 — 長期記錄保留

資安要求保留 1 年的認證記錄，但 Graylog Open 為了效能只設了 90 天保留期。
排程每日匯出認證 stream，讓 jt-glogarch 把超過 90 天的歸檔到便宜儲存。

> 設定：排程 → 每日 03:00 → API 模式 → 串流篩選 `authentication-stream`


### 2. 鑑識調查 — 還原過去的記錄供調查

6 個月前發生的資安事件需要調查，但相關記錄已超過 Graylog 的保留期限。在歸檔清單頁面
找到相關歸檔，點「匯入」，指向目前的 Graylog 與 GELF UDP，即可重新注入。

> 流程：歸檔清單 → 篩選時間範圍 → 選擇歸檔 → 批次匯入 → GELF UDP


### 3. 遷移 — 從舊 Graylog 叢集搬到新叢集

從舊叢集用 OpenSearch Direct 大量快速匯出，然後透過 GELF 匯入到新叢集。

> 流程：OpenSearch Direct 模式 → 依 index 匯出 → 傳輸檔案 → 匯入新 GELF


### 4. 災難復原 — 異地備份

排程每日匯出到掛載的 NFS / S3 / 雲端儲存。即使 Graylog 掛了，你還有可搜尋的歸檔。

> 設定：把遠端儲存掛載到 `/data/graylog-archives` → 排程每日匯出


### 5. 降低成本 — 減少熱儲存

OpenSearch hot tier 很貴。把舊 indices 歸檔到壓縮儲存（約 10 倍壓縮率），
OpenSearch 只保留最近的資料供搜尋。

> 設定：OpenSearch 模式 → 匯出「保留最近 30 份 index」 → 清理保留 90 天


### 6. 行為稽核 — 獨立追蹤 Graylog 上的所有操作

法規（ISO 27001、PCI-DSS、個資法等）要求保留管理者操作軌跡，但 Graylog 內建的 audit log 由 Graylog 本身管理，**具有 admin 權限者可以自行刪除或竄改**，從稽核角度不可信。jt-glogarch 透過 nginx access log → syslog 旁路，獨立側錄所有經過 nginx 進入 Graylog 的 API 操作（建立/修改/刪除 stream、管線、user、search、content pack、lookup table…等 60 種以上），存進 SQLite，**Graylog 端 admin 無權限存取此資料庫**。也支援敏感行為即時通知（多管道）與心跳偵測（nginx 轉送中斷立即告警）。

> 設定：行為稽核頁 → 取得 nginx 設定範本 → 套用至各 Graylog 節點 → 啟用通知



---



## 快速開始


### 系統需求

- Python 3.10+
- Graylog 6.x 或 7.x (Open 版）
- OpenSearch 2.x （選用，Direct 模式需要）
- Linux：Ubuntu 24.04 以上、Debian 12 以上（亦測試過 RHEL 9）


### 安裝(5 分鐘)

```bash
# 1. clone 專案
sudo git clone https://github.com/jasoncheng7115/jt-glogarch.git /opt/jt-glogarch
cd /opt/jt-glogarch

# 2. 執行安裝指令碼(建立使用者、目錄、SSL 憑證、systemd 服務)
sudo bash deploy/install.sh

# 3. 編輯設定檔填入 Graylog 資訊
sudo vi /opt/jt-glogarch/config.yaml

# 4. 啟動服務
sudo systemctl enable --now jt-glogarch

# 5. 開啟 Web UI
echo "Open: https://$(hostname):8990"
```

使用 Graylog 帳號登入。


### 升級

```bash
sudo bash /opt/jt-glogarch/deploy/upgrade.sh
```

會從本 repo 拉最新版本，先把 `jt-glogarch.db` 線上快照備份到
`/var/backups/jt-glogarch/`，再把 `config.yaml` 補上新版引入的預設值，
然後 force-reinstall Python 套件並重啟服務。**升級過程中沒有資料銷毀
步驟**，可以在 jt-glogarch 運作中執行。


### 移除

```bash
sudo bash /opt/jt-glogarch/deploy/uninstall.sh
```

會停掉服務、移除 systemd unit、`pip uninstall` 套件，然後**逐一詢問**
是否刪除以下項目：

- `/data/graylog-archives`（實際 `.json.gz` 歸檔檔案）
- `/etc/jt-glogarch`（config 目錄，視部署方式可能有可能沒）
- `/opt/jt-glogarch`（原始碼 + DB + 憑證；刪掉這個等於放棄 job/稽核歷史與 SSL keypair）
- 系統使用者 `jt-glogarch`

每個破壞性提示**預設都是不刪**。若您先前在 Graylog 節點 nginx 設定了
`access_log syslog:server=...` 把稽核 syslog 拋進 port 8991，記得也
把那行從 nginx 設定移除並 reload nginx。


### 設定行為稽核（nginx）

jt-glogarch 內建行為稽核功能，可追蹤誰在 Graylog 上做了什麼操作。原理是接收各 Graylog 伺服器上 nginx 反向代理的存取記錄。**預設已啟用** — 只需設定 nginx 即可。

> 如果不需要行為稽核功能，可跳過此段。

**在每一台 Graylog 伺服器上**，安裝並設定 nginx 作為反向代理：

```bash
# 1. 安裝 nginx（如已安裝可跳過）
sudo apt install -y nginx

# 2. 建立 SSL 憑證（如已有可跳過）
sudo openssl req -x509 -newkey rsa:2048 -nodes \
    -keyout /etc/ssl/private/graylog.key \
    -out /etc/ssl/certs/graylog.crt \
    -days 3650 -subj "/CN=$(hostname)"

# 3. 在 /etc/nginx/nginx.conf 中加入稽核記錄格式
#    放在 http { } 區塊內，所有 "include" 之前：
```

```nginx
    log_format graylog_audit escape=json
            '{'
            '"time":"$time_iso8601",'
            '"remote_addr":"$remote_addr",'
            '"method":"$request_method",'
            '"uri":"$uri",'
            '"args":"$args",'
            '"status":$status,'
            '"body_bytes_sent":$body_bytes_sent,'
            '"request_body":"$request_body",'
            '"http_authorization":"$http_authorization",'
            '"http_cookie":"$cookie_authentication",'
            '"user_agent":"$http_user_agent",'
            '"request_time":$request_time,'
            '"server_name":"$server_name"'
            '}';
```

```bash
# 4. 建立 Graylog 站台設定檔：/etc/nginx/sites-available/graylog
```

```nginx
server {
        listen 443 ssl;
        server_name graylog.example.com;

        ssl_certificate /etc/ssl/certs/graylog.crt;
        ssl_certificate_key /etc/ssl/private/graylog.key;

        location / {
                proxy_pass http://127.0.0.1:9000/;
                proxy_http_version 1.1;
                proxy_set_header Host $host;
                proxy_set_header X-Real-IP $remote_addr;
                proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
                proxy_set_header X-Graylog-Server-URL https://$host/;
                proxy_pass_request_headers on;
                proxy_buffering off;
                client_max_body_size 8m;
        }

        # 行為稽核 — 將存取記錄傳送至 jt-glogarch
        access_log syslog:server=JT_GLOGARCH_IP:8991,facility=local7,tag=graylog_audit graylog_audit;
        client_body_buffer_size 64k;
}

# 選用：HTTP 自動轉導至 HTTPS
server {
        listen 80;
        return 301 https://$host$request_uri;
}
```

```bash
# 5. 將上述設定中的 JT_GLOGARCH_IP 替換為 jt-glogarch 伺服器的實際 IP

# 6. 啟用站台並測試
sudo ln -sf /etc/nginx/sites-available/graylog /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# 7. 在 jt-glogarch 伺服器上開放 UDP 8991 連接埠
#    （在 jt-glogarch 伺服器上執行，不是 Graylog 伺服器）
sudo ufw allow 8991/udp

# 8. 重要：封鎖外部直接存取 Graylog 的 9000 連接埠
#    只允許 localhost（nginx）及其他 Graylog 叢集節點。
#    這樣可強制所有使用者經由 nginx 存取，確保完整的稽核涵蓋率。
#    將 CLUSTER_NODE_IP 替換為你叢集中每台 Graylog 節點的 IP。
sudo ufw deny 9000
sudo ufw allow from 127.0.0.1 to any port 9000
sudo ufw allow from CLUSTER_NODE_IP to any port 9000
# 對叢集中的每台 Graylog 節點重複上面這行
```

設定完成後，開啟 jt-glogarch Web UI → **行為稽核** 頁面，確認資料正常流入。

> **重要事項：**
> - `log_format` 區塊必須放在 `nginx.conf` 中 `include` 行**之前**
> - 將 `JT_GLOGARCH_IP` 替換為 jt-glogarch 伺服器的實際 IP
> - 將 `CLUSTER_NODE_IP` 替換為每台 Graylog 叢集節點的 IP
> - **必須封鎖 9000 連接埠的外部存取** — 如果使用者可以繞過 nginx，其操作將不會被稽核
> - 若為 Graylog 叢集，需在**每一台** Graylog 節點上重複步驟 3-8
> - 封鎖 9000 連接埠後，請改用 `https://<hostname>`（443 連接埠）存取 Graylog
> - 完整的操作追蹤清單請參閱 [AUDIT-OPERATIONS.md](AUDIT-OPERATIONS.md)



---



## 安裝詳細說明


### 手動安裝

如果你不想用 `install.sh`:

```bash
# 1. 安裝 Python 依賴
pip install --no-build-isolation --no-cache-dir /opt/jt-glogarch

# 2. 建立系統使用者
useradd -r -s /bin/false -d /opt/jt-glogarch jt-glogarch

# 3. 建立歸檔儲存目錄
mkdir -p /data/graylog-archives
chown -R jt-glogarch:jt-glogarch /data/graylog-archives

# 4. 產生自簽 SSL 憑證
mkdir -p /opt/jt-glogarch/certs
openssl req -x509 -newkey rsa:4096 -nodes \
  -keyout /opt/jt-glogarch/certs/server.key \
  -out /opt/jt-glogarch/certs/server.crt \
  -days 3650 -subj '/CN=jt-glogarch'

# 5. 複製設定範本
cp /opt/jt-glogarch/deploy/config.yaml.example /opt/jt-glogarch/config.yaml
chown jt-glogarch:jt-glogarch /opt/jt-glogarch/config.yaml

# 6. 安裝 systemd 服務
cp /opt/jt-glogarch/deploy/jt-glogarch.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now jt-glogarch
```


### 驗證安裝

```bash
# 服務狀態
systemctl status jt-glogarch

# 即時記錄
journalctl -u jt-glogarch -f

# 測試 Web UI（應回傳 HTTP 200）
curl -sk https://localhost:8990/login -o /dev/null -w '%{http_code}\n'

# 健康檢查（應回傳版本號 + healthy）
curl -sk https://localhost:8990/api/health
```


### 升級

jt-glogarch 提供**兩種**升級方式。兩者都會先備份資料庫、絕不覆寫 `config.yaml`、最後重啟服務 —— 差別只在「新版程式如何送進主機」。

#### 1. 線上升級（主機可連外網）

**建議做法 —— 直接執行最新版升級指令碼（任何版本都一次到位）：**

```bash
curl -fsSL https://raw.githubusercontent.com/jasoncheng7115/jt-glogarch/main/deploy/upgrade.sh | sudo bash
```

此法會抓取並執行**最新版**的 `upgrade.sh`，所以即使是大跨版（例如 1.7.9 → 最新）也能在**一次執行**內裝好程式碼與所有執行環境（含 PDF 報表的 Chromium＋中文字型），且包含最新的資料安全修正。接著會 git pull、將 `jt-glogarch.db` 快照到 `/var/backups/jt-glogarch/`、套用新設定預設值、force-reinstall 套件並重啟。服務執行中也可安全執行。

<details><summary>替代做法：執行主機上的指令碼</summary>

```bash
sudo bash /opt/jt-glogarch/deploy/upgrade.sh
```

也可以，但**第一次**執行時跑的是你主機上的**舊**指令碼：

- 若目前版本 **< 1.10.4**：建議改用上方 `curl | sudo bash`，因為舊指令碼的 git stash 步驟可能動到未追蹤檔案。自 1.10.4 起，指令碼會在任何 git 操作前先忽略 `config.yaml`/`certs/`/DB。
- 若目前版本 **< 1.10.0**：請再執行**第二次**，讓已更新的指令碼安裝 PDF 報表相依（出現 `=== PDF Reports runtime deps (Chromium + CJK font) ===` 即成功）。1.10.x 之間互升則一次到位。

</details>

> - DB schema 會在服務啟動時自動升級（`_migrate()`）
> - 建議升級後檢查 [CHANGELOG](CHANGELOG-zh_TW.md) 確認是否有需要注意的變更

#### 2. 離線/封閉網路升級（主機無法連外網）

適用於**無法連外網**的客戶站台。做法是在任一台可連外網的機器上打包成**自帶所有相依套件的離線包**，用實體方式帶進去（USB/內部檔案分享/scp），在目標主機本機執行 —— pip 全程不連網路（`--no-index`）。

**步驟 1 —— 在可連外網的機器上**（Python 的**主要與次要版本**及 CPU 架構都必須與目標主機相同，例如 CPython 3.10 ＋ linux x86_64）：

```bash
# 下載最新原始碼（不需要 git）並打包——已實測可用：
curl -L -o jt-glogarch-src.tar.gz \
  https://github.com/jasoncheng7115/jt-glogarch/archive/refs/heads/main.tar.gz
tar xzf jt-glogarch-src.tar.gz && cd jt-glogarch-main
bash scripts/build-offline-bundle.sh
# → 產生 dist/jt-glogarch-<版本>-offline.tar.gz（約 370 MB，大部分是 Chromium）
sha256sum dist/jt-glogarch-*-offline.tar.gz   # 記下校驗值，帶入後核對
```

（有 git 時等價做法：`git clone https://github.com/jasoncheng7115/jt-glogarch.git && cd jt-glogarch`。）

離線包內含 jt-glogarch wheel、**所有相依套件的 wheel**（共 46 個）、**原始碼樹**、離線安裝指令碼，以及 PDF 報表所需的元件 —— Playwright wheel、對應版本的 **Chromium** 與中日韓字型。升級需要的東西全部打包在內。

**步驟 2 —— 將 `jt-glogarch-<版本>-offline.tar.gz` 帶到目標主機**（USB、內部檔案分享、scp，依貴站台的隔離政策而定）。

**步驟 3 —— 在目標主機上（以 root 執行）：**

```bash
tar xzf jt-glogarch-<版本>-offline.tar.gz
cd jt-glogarch-<版本>-offline

# 主機尚未安裝 jt-glogarch —— 首次安裝（v1.14.5 起支援）：
sudo bash install-offline.sh

# 主機已在執行 jt-glogarch —— 升級：
sudo bash upgrade-offline.sh
```

`install-offline.sh` 會建立服務帳號、把原始碼樹放進 `/opt/jt-glogarch`、僅以離線包內的 wheel 安裝所有套件、產生自簽憑證並安裝 systemd unit；接著執行 `systemctl enable --now jt-glogarch`，開啟 `https://<主機>:8990/` 進入首次設定精靈。它會拒絕覆蓋既有安裝，並在**動任何檔案之前**先比對離線包與主機的 Python 版本。

`upgrade-offline.sh` 會：備份 DB → 更新 `/opt/jt-glogarch` 原始碼樹 → **僅從離線包內的 wheel** 安裝套件與缺少的相依（完全不連網）→ 重啟服務 → 確認 `GET /api/health` 回報新版本。在尚未安裝的主機上，它會指向 `install-offline.sh` 而不是就此中止。

> 離線包內的編譯型相依 wheel（uvloop、httptools、watchfiles、pydantic-core…）與平台
> 相關，**打包機器的 Python 次要版本與 CPU 架構必須與目標主機相同** —— `cp310` 的
> wheel 無法安裝在 Python 3.12 上。報表元件的部分，打包機器另需 `python3-venv` 與
> 中日韓字型（`fonts-wqy-zenhei`）；缺少時指令碼會印出警告並繼續，只是打包出來的
> 離線包會少掉那些元件。

**PDF 報表元件確實包含在離線包內。** 內含 Playwright wheel、PyMuPDF、Pillow、與該
Playwright 版本相符的 Chromium（約 277 MB）以及中日韓字型，`upgrade-offline.sh` 會
一併安裝 —— 這也是離線包約 370 MB 的主要原因。

**唯一無法打包進去的是 Chromium 需要的作業系統共用函式庫**（`libnss3`、
`libatk1.0-0`、`libxkbcommon0`、`libgbm1`、`libasound2` 等）。可連外網的主機是靠
`playwright install-deps` 取得，那需要套件管理程式與網路；封閉網路的主機必須改由貴
站台自己的安裝媒體安裝。少了它們，報表會在實際產生時才失敗。

**v1.14.5 起，安裝程式會替你檢查這件事。** 所有安裝/升級路徑都會執行
`verify_report_engine`：以 `jt-glogarch` 身分啟動 Chromium 並實際產出一份 PDF。若無法
啟動，指令碼會（透過 `ldd`）指出缺少哪些共用函式庫，結尾摘要也會明講這台主機的 PDF
報表無法運作，同時說明歸檔、還原與 Web UI 都不受影響。舊版本會印出「完成」，而失敗
要等到幾小時後的排程報表才浮現。

隨時想重新檢查：

```bash
sudo bash -c 'source /opt/jt-glogarch/deploy/report-deps.sh && verify_report_engine'
```



---



## 設定

設定檔在 `/opt/jt-glogarch/config.yaml`，**檔案擁有者必須是 `jt-glogarch`**。

安裝後只需填寫 Graylog 連線資訊即可啟動，其餘設定都可在 Web UI 完成。

```yaml
# === 必填：Graylog 連線 ===
servers:
  - name: log4
    url: "http://你的GRAYLOG_IP:9000"
    auth_token: "你的_GRAYLOG_API_TOKEN"

default_server: log4

# === 必填：歸檔存放路徑 ===
export:
  base_path: /data/graylog-archives

# === 選填：OpenSearch 直連模式（不用可不填）===
opensearch:
  hosts:
    - "http://你的OS_IP:9200"
  username: admin
  password: "你的_OS_密碼"

# === 選填：DB 路徑（預設即可）===
database_path: /opt/jt-glogarch/jt-glogarch.db
```

> 排程、通知、匯入、保留策略等設定都可在 Web UI 的「排程作業」和「通知設定」頁面完成。
> 完整設定參考請見 [CONFIG-zh_TW.md](CONFIG-zh_TW.md) 或 [`deploy/config.yaml.example`](deploy/config.yaml.example)。

### 歸檔多個來源

jt-glogarch 可同時歸檔**多台 Graylog 伺服器**，每台還能各自對應**自己的 OpenSearch 叢集**。把每台伺服器都列在 `servers:` 下，再**為每台各建一個匯出排程**（Web UI 的匯出與排程對話框都可選擇要歸檔哪一台）。

```yaml
servers:
  # 伺服器 A —— 帶自己的 OpenSearch 叢集（供 OpenSearch 直連模式使用）。
  - name: graylog-main
    url: "http://192.168.1.10:9000"
    auth_token: "TOKEN_A"
    verify_ssl: false
    opensearch:                       # 此伺服器專屬叢集；底下 hosts 是
      hosts:                          # 「同一個叢集」的多節點容錯備援
        - "http://192.168.1.10:9200"
        - "http://192.168.1.11:9200"
      username: admin
      password: "OS_PASSWORD_A"
      verify_ssl: false

  # 伺服器 B —— 另一個站點，使用不同的 OpenSearch 叢集。
  - name: graylog-siteB
    url: "http://10.0.0.5:9000"
    auth_token: "TOKEN_B"
    verify_ssl: false
    opensearch:
      hosts:
        - "http://10.0.0.5:9200"
      username: admin
      password: "OS_PASSWORD_B"
      verify_ssl: false

default_server: graylog-main

# 全域後備 —— 給「沒有自己 opensearch: 區塊」的伺服器使用。
opensearch:
  hosts:
    - "http://192.168.1.10:9200"
  username: admin
  password: "OS_PASSWORD_A"
  verify_ssl: false
```

**注意事項：**
- **Graylog API 模式**完全不需要 OpenSearch —— 只要把每台列在 `servers:` 下，再為每台各排一個匯出即可。
- **OpenSearch 直連模式**會優先使用該伺服器自己的 `opensearch:` 區塊，沒有才退回全域 `opensearch:` 區塊。單一區塊內的 `hosts` 清單是**同一個叢集的容錯節點**，並非多個叢集；要歸檔不同叢集，請各自建立獨立的伺服器條目。
- CLI：`glogarch export --server graylog-siteB --mode opensearch` 與 `glogarch test-opensearch --server graylog-siteB` 會針對該伺服器的叢集運作。



---



## Web UI 使用說明

Web UI 是**主要操作介面**，CLI 用於自動化和指令碼。

登入使用您的 Graylog 帳號密碼 — 沒有獨立的使用者資料庫，身份驗證委派給 Graylog REST API。

![登入](images/login_zhtw.png)


### 儀表板

![儀表板](images/dashboard_zhtw.png)

首頁顯示六個關鍵統計卡片（多數含 sparkline）：

| 卡片 | 顯示內容 |
|---|---|
| **歸檔總數** | 已完成的歸檔檔案數量 |
| **記錄總數** | 已歸檔的記錄總筆數 |
| **歸檔前大小** | 壓縮前的總大小 |
| **壓縮後大小** | 磁碟上的總大小（gzip 後） |
| **歸檔涵蓋天數** | 有歸檔的日數、最早與最新的日期，以及中間有幾天沒有歸檔（滑鼠移上去看日期） |
| **可用磁碟空間** | 歸檔磁區的剩餘空間 |

每張卡片背後的 sparkline 顯示最近 30 天的每日活動。
滑鼠移到任一長條可看該日的精確數值。

下方區塊：
- **伺服器** — 已連接的 Graylog 伺服器與狀態
- **OpenSearch** — 連線測試狀態（右鍵點主機可設為 primary)
- **通知** — 已啟用的通知管道與「傳送測試通知」按鈕
- **最近工作** — 最近 5 個工作含進度、來源/模式標籤、耗時


### 歸檔清單

![歸檔清單](images/archives_zhtw.png)

這是管理所有歸檔的地方。

**頂部區域：**
- **歸檔路徑** — 目前儲存位置，有「設定」（變更路徑）和「重新掃描」（從磁碟同步）
- **歸檔時間軸** — 顯示所有歸檔的每日分布圖
  - 長條高度 = 該日記錄數
  - **拖曳**選取時間範圍（精確到小時） — 自動填入篩選並套用
  - **滑鼠移到**任一欄位可看日期、歸檔數、記錄數、檔案大小
  - 紅色標記 = 該日無歸檔（資料缺口）
  - 點**清除選取**重設

**篩選：** 伺服器、串流、起始、結束。點「篩選」套用。

**表格：**
- 可排序欄位（伺服器端排序，跨頁保持）
- **批次選取** — 用核取方塊，Shift+全選可跨頁批次
- **每列動作：** 匯入（單筆）、刪除

**批次動作**（勾選列後出現）：
- **批次匯入** — 開啟匯入 modal 含 GELF 設定 + 流量控制
- **批次刪除** — 從磁碟移除檔案並標記為已刪除

**欄位設定** — 可開關欄位顯示（存在 localStorage)


### 記錄搜尋（歸檔清單頁的第二個分頁）

![記錄搜尋](images/record_search_zhtw.png)
![記錄搜尋 — 展開單筆記錄](images/record_search_expanded_zhtw.png)

**直接在歸檔檔案裡找記錄，不必先匯回 Graylog。** 適合「六個月前那台主機到底發生什麼事」
這種一次性的查證——把整段時間匯回去要花好幾十分鐘，這裡幾秒到幾分鐘就有答案。

**時間範圍是必填的**，而且刻意如此：歸檔沒有索引，範圍就是唯一能先篩掉大部分檔案的
依據。在上方的歸檔時間軸拖曳，或直接填起始/結束。

**兩個輸入框，各做各的事：**

| 欄位 | 意義 | 範例 |
|---|---|---|
| 關鍵字 | 自由文字，比對整筆記錄的任何位置，不分大小寫 | `error`、`firewall deny`（兩個都要出現）、`"connection refused"`（完整片語） |
| 欄位條件 | 指定某個欄位，值必須**完全相符** | `source=fw01`、`source=fw01 level=4`（都要符合） |

欄位條件若誤填進「關鍵字」欄，會被當成一般文字比對，結果會是零筆——所以兩者分開。
關鍵字本身含空格時要加雙引號。

**搜尋前會先說明代價**：涵蓋幾份歸檔、約幾筆記錄、預估多久。範圍越窄越快。

**命中的關鍵字與欄位值會以醒目提示標出**，記錄欄與展開的完整記錄都會標，不必重讀整行
就看得出這筆為什麼被找出來。

**下載全部符合的記錄**：CSV（時間、來源、等級、記錄、歸檔檔名，含 UTF-8 BOM 讓 Excel
不會亂碼）或 JSON Lines（每一筆的全部欄位）。**匯出的是所有分頁的全部結果，不是畫面上
這一頁**，並直接串流寫入磁碟，不論幾百筆或上百萬筆，記憶體用量都一樣。

> **這不是查詢引擎。** 沒有儀表板、圖表、統計聚合，也沒有查詢語言；不支援萬用字元、
> 正規表示式、OR/NOT、依欄位排序。需要完整分析時，請把該時段的歸檔匯回 Graylog，
> 用它原本的搜尋功能。
>
> 搜尋會**讓路給歸檔**：偵測到匯出或匯入正在執行時，會在每份歸檔之間放慢，
> 並在畫面上說明。歸檔才是本體，搜尋是輔助。


### 作業歷程

![作業歷程](images/tasks_zhtw.png)
![作業歷程 — 執行中的任務細節](images/tasks2_zhtw.png)

顯示所有匯出、匯入、清理、驗證作業。

| 欄位 | 說明 |
|---|---|
| ID | Job UUID 前 8 碼 |
| 類型 | export / import / cleanup / verify 含標籤（手動/排程，API/OpenSearch) |
| 狀態 | running / completed / failed / cancelled |
| 進度 | 行內進度條 + 百分比；執行中顯示目前 chunk/index |
| 記錄數 | 已完成/總數（粗體+灰色總數） |
| 開始時間 | 工作開始時間 |
| 完成時間 | 工作結束時間 |
| 耗時 | 執行時間 |
| 錯誤 | 失敗時的錯誤訊息 |
| 動作 | 執行中工作的取消按鈕 |

完成時記錄數為 **0** 的工作會以淡色顯示「無新資料」 — 排程匯出在沒有新累積資料時是正常現象。


### 排程作業

![排程作業](images/schedules_zhtw.png)

管理自動化工作。支援三種類型：

#### 匯出排程

```
名稱:     auto-export
類型:     Export
頻率:     Daily 03:00
模式:     OpenSearch Direct
保留:     最近 60 份 Index   ← API 模式則為「天數」
```

OpenSearch 模式可選擇**保留最近 N 份 index**。下方的「可用 indices」時間軸顯示
目前存在的 index（及作為 active write index 的那一份，永遠排除）。

#### 清理排程

```
名稱:     auto-cleanup
類型:     Cleanup
頻率:     每月 1 號 04:00
保留天數:  1095 天
```

刪除超過保留天數的歸檔檔案並更新 DB。

#### 驗證排程

```
名稱:     auto-verify
類型:     Verify
頻率:     每月第一個週六 03:00
```

重新驗證所有歸檔的 SHA256 校驗碼。校驗失敗的會在 DB 標記為**損毀**，在歸檔清單以紅色警告 icon 顯示。

**立即執行按鈕** — 所有排程類型都支援手動立即執行。
匯出工作的行內進度會直接顯示在排程列上。


### 通知設定

![通知設定](images/notification_zhtw.png)

設定通知要送到哪裡。

**通知語言** — 可選 English、繁體中文或日本語。會套用到**所有**通知訊息（測試通知、匯出完成、錯誤等）。

**觸發事件** — 勾選哪些事件要發送通知：
- 匯出完成
- 匯入完成
- 清理完成
- 錯誤
- 驗證失敗
- 敏感操作（行為稽核 — 刪除使用者、認證服務變更等）
- 稽核警報（行為稽核 — 超過 10 分鐘未收到 syslog）

**通知管道** — 設定每個管道。取消勾選「**啟用**」會自動收摺該管道的設定欄位，讓頁面更整潔。

> **欄位敏感資料遮罩：** 所有敏感欄位（Bot Token、Chat ID、Webhook URL、
> Nextcloud token / 帳號 / 密碼、SMTP host / 帳號 / 密碼 等）預設以遮罩顯示
> 為密碼欄位。點擊欄位右側的眼睛按鈕可暫時顯示內容。瀏覽器自動填入功能也已
> 在這些欄位上停用，避免不小心被填入舊值。

| 管道 | 必填欄位 |
|---|---|
| Telegram | Bot Token、Chat ID |
| Discord | Webhook URL |
| Slack | Webhook URL |
| Microsoft Teams | Webhook URL |
| Nextcloud Talk | Server URL、Token、Username、Password |
| Zulip | 伺服器 URL、Bot 電子郵件、Bot API 金鑰、串流（主題選填，預設 `jt-glogarch`） |
| 標準 webhook（v1.38.0） | 網址、簽章金鑰（選填）、驗證 TLS。內容為 JSON `{source, host, title, message, time}`；設定金鑰時附 `X-JT-Signature: sha256=<HMAC-SHA256(金鑰，X-JT-Timestamp + "." + 內容)>` |
| Email (SMTP) | Host、Port、TLS、User、Password、From、To |

點**傳送測試通知**驗證所有已啟用的管道。測試訊息會以設定的語言發送。


### 系統記錄

![系統記錄](images/syslog_zhtw.png)

即時 tail `journalctl -u jt-glogarch` 加上稽核記錄（登入、匯出開始、設定儲存等）。


### 行為稽核

![行為稽核](images/op_audit_zhtw.png)

追蹤 Graylog 上的所有操作 — 獨立於 Graylog 的合規等級稽核。

**主要特點：**
- 記錄完整 request body — 可以看到改了什麼設定、搜尋了什麼 query、建帳號的完整內容
- 稽核記錄獨立存放 — 管理員無法刪除自己的操作記錄

**運作原理：**
- 每台 Graylog 上的 nginx 透過 UDP syslog 送出 JSON 存取記錄到 jt-glogarch（port 8991）
- jt-glogarch 接收、解析、分類為 60+ 種操作類型、解析使用者名稱、存入 SQLite
- IP 允許清單自動從 Graylog Cluster API 取得 — 零設定
- 只記錄有意義的操作；背景輪詢、靜態資源、指標數據自動過濾

**頁面佈局：**

1. **狀態列** — Listener 狀態（運行中/停用）、UDP 埠號、最後收到時間、記錄筆數、保留天數、心跳警報
2. **統計卡片**（最近 24h）— 總操作數、不重複使用者、登入失敗數、敏感操作數，附迷你趨勢圖
3. **篩選列** — 時間範圍、使用者、HTTP 方法、URI 模式、狀態碼、僅顯示敏感操作
4. **結果表格** — 時間、伺服器、使用者、方法（色碼標記）、URI、狀態碼（色碼）、操作分類、項目名稱（人類可讀的資源名稱）、敏感標記
5. **明細 Modal** — 點擊任一列可查看完整明細，包含格式化的 JSON request body（語法上色）及複製按鈕
6. **設定區** — nginx 設定範本（含複製按鈕）、listener 開關

![行為稽核明細](images/op_audit_detail_zhtw.png)

**帳號解析：**

| 方式 | 說明 |
|------|------|
| Basic Auth | 從 `Authorization` header 取出使用者名稱 |
| Token Auth | 透過 Graylog 使用者 Token API 解析，以 token 開頭字元快取 |
| Session Auth | 從 `Authorization` header 取出 session ID，透過 Graylog Sessions API 解析 |
| Cookie Session | 從 nginx log 中的 `$cookie_authentication` cookie 取出 session ID |
| IP 快取 | 以用戶端 IP 對應最後已知使用者 |
| 單一使用者 | 僅有一個人類帳號時自動歸屬 |

**項目名稱解析：**

URI 中的資源 ID 自動透過 Graylog API 快取解析為人類可讀名稱（每 6 分鐘重新整理）：
inputs、streams、index sets、dashboards/views、管線、管線規則、event definitions、event notifications、lookup tables/adapters/caches、content packs、authentication services、outputs、users、roles。

**敏感操作警報：**

啟用 `op_audit.alert_sensitive` 時，敏感操作（刪除使用者、刪除 stream、認證服務變更、系統關機等）會透過所有已設定的通知管道發送警報。

**心跳監控：**

若 listener 正在運行且 Graylog 可達，但超過 10 分鐘未收到 syslog，將觸發警報 — 表示稽核流程出現無聲故障（如 nginx 設定錯誤、網路問題）。

**設定：**
```yaml
op_audit:
  enabled: true          # 預設啟用
  listen_port: 8991      # UDP syslog 埠號
  retention_days: 180    # 獨立於歸檔保留期限（預設 180 天）
  max_body_size: 65536   # 最大存入的 request body 大小（64KB）
  alert_sensitive: true  # 敏感操作發送警報
```

**保留策略：** 稽核記錄由排程清理作業自動清除。`op_audit.retention_days`（預設 180 天）與歸檔保留策略（預設 1095 天）獨立。預估儲存空間：每筆約 2 KB，每日 1000 筆操作每年約 360 MB。

> 完整的 60+ 種操作類型清單請參考 [AUDIT-OPERATIONS-zh_TW.md](AUDIT-OPERATIONS-zh_TW.md)。
>
> nginx 設定說明請參考[快速開始 — 設定行為稽核](#設定行為稽核nginx)。



---



## 匯入(還原)流程

匯入流程圍繞「**合規流程**」設計，目標是 **零訊息遺失 + 零 indexer failures**。
所有保護措施都在送任何 GELF 訊息**之前**自動執行：

1. **Cluster health check** — 對方 OpenSearch 是 RED 直接拒絕匯入
2. **GELF input 驗證** — 必須存在於指定 port 且為 RUNNING 狀態
3. **Capacity check** — 用對方 rotation strategy 估算這次匯入會建立幾份
   index；如果**刪除型 retention 會把剛匯入的資料刪掉**直接 abort
4. **欄位 mapping 衝突自動修正** — 從 DB 讀每份歸檔記錄好的 `field_schema`，找出歸檔內部矛盾（同欄位有 numeric 和 string）或對方目前是 numeric 而歸檔有字串值的欄位，**透過 Graylog custom field mappings API 自動把這些欄位 pin 為 `keyword`**
5. **OpenSearch 欄位上限突破** — 自動 PUT 一個 OpenSearch index template 把
   `index.mapping.total_fields.limit` 拉到 10000，徹底解決套用大量 custom
   mappings 時撞到 Graylog 預設 1000 欄位上限導致 index rotation 失敗的問題
6. **Index rotation** — cycle deflector 一次，讓新 mappings 在新的 active
   write index 上生效
7. **GELF send** — 用 TCP backpressure + Graylog journal 監控（對方
   uncommitted entries > 50 萬時自動暫停）
8. **匯入後對帳** — 撈 Graylog indexer failures 數字跟匯入前 baseline 比對，
   差異 > 0 就把 compliance violation 訊息寫進 job 的 `error_message`

### 必填：目標 Graylog API 帳密

從 v1.3.0 開始，匯入對話框**必填** Graylog API URL + Token（或帳號/密碼）。同一組帳密同時用於 preflight、journal 監控、與對帳。**沒有「不監控」這個選項了**。

### 兩種匯入模式(v1.3.0 起)

匯入對話框上方有**模式選擇器**：

| 模式 | 速度 | 經過 | 適用情境 |
|---|---|---|---|
| **GELF (Graylog 管線)**（預設） | ~5,000 筆/秒 | Graylog Input → Process buffer → Output buffer → OpenSearch | 你需要 Graylog 規則（管線、extractors、stream routing、alerts）在匯入資料上跑 |
| **OpenSearch Bulk** | ~30,000-100,000 筆/秒 | 直接 OpenSearch `_bulk` API | 還原已處理過的歷史資料，要最快速度 |

**Bulk 模式取捨：**
- ✅ **5-10 倍速度**（沒有 GELF framing、沒有 Graylog journal 寫入磁碟、沒有 buffer 壓力）
- ✅ **每筆精確對帳**從 `_bulk` response（不依賴 Graylog 的 circular failure buffer)
- ✅ **不會誤觸 alert**（訊息不經過 stream routing)
- ❌ **跳過所有 Graylog 處理規則** — 管線、extractors、stream routing、alerts。資料原樣從歸檔進到 OpenSearch。
- ❌ **需要 OpenSearch 帳密**（預設會自動偵測）。

**Bulk 匯入的資料寫到哪：**
- Bulk 模式寫進**專屬 index pattern**（預設 `jt_restored_*`），不是即時的
  `graylog_*` index。讓還原資料跟即時流量完全隔離。
- 每個 daily index 命名 `<pattern>_YYYY_MM_DD`，依訊息 timestamp 決定。
- Preflight 階段 jt-glogarch 會自動：
  1. 寫一個 OpenSearch index template `<pattern>_*`，設
     `total_fields.limit: 10000` 並把所有字串型欄位 pin 為 `keyword`
  2. 預先建立每個 daily index(Graylog 環境的 OpenSearch 通常設
     `action.auto_create_index = false`)
  3. **自動建立 Graylog Index Set** 對應這個 prefix，還原資料立刻可在
     Graylog UI 上搜尋。不需手動到「System / Indices」設定。

**重複資料刪除機制：**
- 歸檔保留的 `gl2_message_id` 會被 bulk 模式拿來當 OpenSearch 文件 `_id`。
  重複匯入同一份歸檔會 overwrite 既有文件，不會產生重複。
- 也可以選 `不重複資料刪除`（允許重複）或 `偵測到重複就中止` 兩種策略。



### 步驟 1 — 選擇歸檔

進入**歸檔清單**，可選擇性地依時間範圍或串流篩選，然後勾選歸檔。點**批次匯入**。


### 步驟 2 — 設定 GELF 目標

```
GELF Host:    192.168.1.10
Port:         32202   ← TCP 預設值;切換到 UDP 會自動變成 32201
Protocol:     TCP   ← 預設。可靠,有 backpressure
              UDP   ← 較快但 buffer 滿時會丟封包
目標名稱:      log-recovery
```

> Port 欄位會跟著 Protocol 自動切換（TCP → 32202、UDP → 32201）。如果你
> 手動改過 port，你的值會被保留。請確認目標 Graylog 有設定對應的 GELF
> Input 監聽這些 port。

> **⚠️ UDP vs TCP — 重要警告：**
> - **TCP（建議，預設）：** 有內建 backpressure。當目標 Graylog input buffer 滿
>   時，TCP 寫入會自然暫停傳送，jt-glogarch 會跟著降速，所以 buffer 滿了**也不會掉訊息**。
>   只有匯入途中連線斷掉（例如 Graylog 重啟）時，當下還在傳送中的訊息可能遺失；這時匯入結果
>   會明確說明，不會標示為「已驗證」。吞吐量通常由目標 Graylog 的 input 決定，實測送到小型
>   Graylog 7.1 約每秒 4,600 筆。
> - **UDP（不建議用於大量匯入）：** 較快（~5,000~10,000 筆/秒）但 buffer 滿時會**無聲地丟掉封包**，jt-glogarch 完全收不到任何錯誤回報 — `messages_done` 會說「我送了 X 筆」，但目標 Graylog 可能只收到一部分。症狀：匯入後的時間軸會看到一段一段空白。**百萬筆等級的匯入若沒有流量控制，UDP 損失率常見 20-30%。**
>
> 即使使用 UDP，Journal 監控（透過 Graylog API）永遠開啟，當對方未處理的
> journal entries 超過 50 萬時會自動降速。但 UDP 在初始衝量時還是無法完全
> 避免丟封包。


### 步驟 3 — 設定初始速率

用**批次延遲（ms)** 滑桿設定批次之間的等待時間。
- 5-50ms = 積極（僅在有監控時使用）
- 100ms = 平衡預設值
- 500-1000ms = 保守


### 步驟 4 — 提供目標 Graylog API 帳密(必填)

從 v1.3.1 開始**必填**。同一組帳密用於 preflight、journal 監控、匯入後對帳。

```
Graylog API URL:  http://192.168.1.10:9000
API Token:        你的_TOKEN          ← 用 Token...
   — 或 —
帳號:            admin                ← ...或帳號 + 密碼
密碼:            ******
```

> 沒填這些對話框不會讓你按開始匯入。後端也會回 HTTP 400 拒絕。


### 步驟 5 — 開始與監控

點**開始匯入**後，modal 切換到控制面板：

- **暫停 / 繼續** — 暫停匯入而不丟失進度
- **速率滑桿** — 即時調整延遲，不需重啟
- **Journal 標籤** — 顯示目前 Graylog journal 狀態：
  - 🟢 normal — 全速
  - 🟡 slow — uncommitted entries 10萬-50萬，延遲加 3 倍
  - 🟠 paused — uncommitted entries 50萬-100萬，自動暫停 30 秒
  - 🔴 stop — uncommitted entries >100萬，中止匯入並通知管理員


### 自動限速規則

| Journal `uncommitted_entries` | 動作 |
|---|---|
| < 100,000 | 正常速度（你設定的延遲） |
| 100,000 — 500,000 | 慢速模式（延遲 × 3) |
| 500,000 — 1,000,000 | 暫停 30 秒 |
| > 1,000,000 | 停止匯入並發送通知 |



---



## 效能與調校

### 硬體規格建議（單機共置）

最常見的部署方式，是把 jt-glogarch 與目標 Graylog + OpenSearch（＋MongoDB）放在**同一台 VM**。此時**記憶體是關鍵瓶頸**：兩個 JVM 加上 OpenSearch 所依賴的檔案快取，很容易超出一台小主機的容量；一旦執行大量匯入，就會落入**使用 swap**（匯入變得極慢）或被 **OOM killer** 終止（工作顯示為「Interrupted by service restart」）。

**jt-glogarch 會直接為您這台主機算出建議規格**——請見儀表板的**硬體規格建議**卡片（或 `GET /api/sizing`）。它會讀取 `/proc/meminfo`、CPU 核心數，以及執行中的 Graylog/OpenSearch `-Xmx`，並依您的歸檔份數估算。概略對照：

| 部署型態 | 記憶體 | 核心數 |
|---|---|---|
| 純歸檔主機（Graylog/OpenSearch 在其他機器） | 4 GB | 4 |
| 單機共置，輕量（< 10K 份歸檔） | 16 GB | 8 |
| 單機共置，大量（≥ 10K 份歸檔/大批匯入） | **32 GB** | **16 以上** |

比表格更重要的原則：

- **絕對不要讓主機用到 swap。** 只要持續使用 swap，匯入就會變得極慢——請增加記憶體或調降 heap。這是判斷匯入是否會出問題最準的指標。
- **兩個 JVM heap 合計 ≤ 記憶體的 50%。** OpenSearch 需要約與其 heap 相當的檔案快取（Lucene 透過 page cache 讀取）；快取不足正是「看起來還有可用記憶體，索引與搜尋卻很慢」的原因。
- **兩個 JVM 都把 `-Xms` 設為與 `-Xmx` 相同**，且單一 heap ≤ 31 GB（compressed oops）。
- 另外保留 2–3 GB 給 MongoDB、核心與各式代理程式。

jt-glogarch 本身占用不高（穩定約 200 MB——採串流方式讀取歸檔，不會整份載入），並會依目標端 backpressure 與本機記憶體自動節流；記憶體吃緊時會**自動調小批次**繼續執行，而非直接停止。

### Benchmark(預設設定)

| 模式 | batch_size | delay | 速度 | 1 小時（~175K 筆） |
|---|---|---|---|---|
| Graylog API | 1,000 | 5ms | ~730 筆/秒 | ~4 分鐘 |
| OpenSearch Direct | 10,000 | 2ms | ~3,300 筆/秒 | ~1 分鐘 |


### 何時用哪種模式

**用 Graylog API 模式當：**
- 需要串流層級的篩選
- OpenSearch 已鎖定（無直接存取權）
- 想讓匯出依 Graylog 的 heap 自動調整速度

**用 OpenSearch Direct 模式當：**
- 需要快速大量匯出歷史資料
- 有 OpenSearch 帳密
- 想要 index 層級的粒度


### 調校建議

**Graylog API 模式** — 如果你的 Graylog 叢集有充裕資源：
```yaml
export:
  batch_size: 2000              # 預設 1000
  delay_between_requests_ms: 0  # 預設 5ms
  jvm_memory_threshold_pct: 90.0
```
> ⚠️ 注意 JVM 記憶體保護 — 如果 Graylog OOM，降低這些值。

**OpenSearch Direct 模式** — 預設值已經很積極。如果 OpenSearch 機器很強，可以推到 batch_size 20000+。



---



## CLI 指令參考

CLI 提供給自動化和指令碼使用。Web UI 才是日常操作的主要介面。

```bash
glogarch --help
```

| 指令 | 說明 |
|---|---|
| `glogarch server` | 啟動 Web UI + 排程器 (systemd 跑的就是這個） |
| `glogarch export` | 手動匯出 (`--mode api|opensearch --days 180`) |
| `glogarch import` | 匯入歸檔 (`--archive-id N --target-host HOST`) |
| `glogarch list` | 列出歸檔（支援篩選） |
| `glogarch verify` | 驗證所有歸檔——SHA256，並在啟用防竄改時加驗帶秘鑰 HMAC（會回報 `TAMPERED`） |
| `glogarch cleanup` | 移除過期歸檔 |
| `glogarch integrity-init` | 產生防竄改用的 HMAC 金鑰（選用功能） |
| `glogarch integrity-seal` | 為既有歸檔補上 HMAC 封存（計算 + 寫入 ledger） |
| `glogarch integrity-manifest` | 匯出完整性 ledger（雜湊清單）以存到機器外 |
| `glogarch status` | 顯示系統狀態 |
| `glogarch schedule` | 管理排程作業 |
| `glogarch config` | 印出設定範本 |


### 範例：CLI 一次性匯出

```bash
sudo -u jt-glogarch glogarch export \
  --mode opensearch \
  --days 30
```


### 範例：從 CLI 還原歸檔

```bash
sudo -u jt-glogarch glogarch import \
  --archive-id 42 \
  --target-host 192.168.1.10 \
  --target-port 12201
```



---



## 疑難排解 / 常見問題

### 升級作業系統（例如 Ubuntu 22.04 → 24.04）之後，服務一直重新啟動

`journalctl -u jt-glogarch` 顯示 `ModuleNotFoundError: No module named 'glogarch'`（或 `fastapi`、
`click` 等）。作業系統大版本升級會換掉 `python3`（22.04 是 3.10，24.04 是 3.12），之前用 pip 為舊
Python 安裝的所有套件，新的 Python 都看不到。資料不會遺失，歸檔、資料庫與設定都沒有被動到，但在為新的
Python 重新安裝之前，服務無法啟動。請在作業系統升級（並重新開機）**之後**，執行一次一般的升級：

```bash
sudo bash /opt/jt-glogarch/deploy/upgrade.sh
```

它會說明 Python 已經換了版本、先備份資料庫，再為新的 Python 重新安裝 jt-glogarch 與所有相依套件（包括
PDF 報表用的瀏覽器），重新啟動服務，並確認服務健康、每個排程都已註冊。完成後就不再使用
`/usr/local/lib/python3.10/`。**無法連網**的主機，需要用和主機目前相同的 Python 版本製作離線安裝包（例如
在 `docker run ubuntu:24.04` 裡製作 3.12 版）；舊 Python 版本的安裝包會在動到任何東西之前就被拒絕。


### 升級後 PDF 報表失敗：「Executable doesn't exist at …/chromium_headless_shell-NNNN/…」

只有 PDF 報表受影響，歸檔、還原與其他功能都照常運作。升級時裝上了較新的 Playwright，它需要的
Chromium 版本比 `/opt/jt-glogarch/.playwright/` 裡的新（例如現有 `chromium-1228`，需要 `…-1243`）。
v1.16.2 以前，升級只看到「已經有 Chromium」就跳過；v1.16.2 起會檢查確切版本並自動下載。連得上網路的
主機現在可以這樣修正：

```bash
sudo PLAYWRIGHT_BROWSERS_PATH=/opt/jt-glogarch/.playwright python3 -m playwright install chromium
sudo chown -R jt-glogarch:jt-glogarch /opt/jt-glogarch/.playwright
sudo bash -c 'source /opt/jt-glogarch/deploy/report-deps.sh && verify_report_engine'
```

不需要重新啟動服務。無法連網的主機，請用為新版本製作的離線安裝包升級，裡面附有相符的 Chromium。


### 清理作業遠比我設定的保留期更早刪除資料——或是磁碟被塞爆

`retention.retention_days` 預設為 **1095 天（3 年）**，而幾乎沒有歸檔磁碟真的放得下。兩個限制先碰到哪一個就以哪一個為準，而落敗的那一方是無聲的：

- **磁碟放不下該保留政策。** 以實測每月約 557 GB 計算，三年需要約 19.6 TB。在 2.8 TB 的磁碟上，清理作業實際上約 5 個月就會讓資料過期——與設定的政策相差甚遠，而過去介面上完全沒有任何提示。儀表板的**硬體規格建議**卡片現在會明確報告：目前設定的保留期需要多少空間、磁碟真正能存幾個月，以及兩者不符時的警告。請擴充磁碟，或調低 `retention_days` 讓政策誠實反映現況。
- **確認真正生效的值。** 排程頁會顯示清理排程自身的 `retention_days`。在 v1.13.56 之前，該數值只是顯示、從未被套用——實際採用的是 `config.yaml` 中的值。升級時，若畫面上顯示的值**短於**真正生效的值，系統會將其對齊為生效值（並記錄警告），因此升級不會刪除前一版本原本保留的歸檔。若您確實想要較短的保留期，請在介面中重新設定一次。

預設值刻意維持 1095：調低它會讓所有未曾明確設定過的站台，保留期被無聲縮短，而下一次清理作業就會刪掉這些站台仍預期存在的資料。



### 升級時出現「Not possible to fast-forward, aborting」

已發布的歷史在 2026-09-13 被改寫過（把舊 commit 訊息裡的 session 連結清掉），因此在那
之前 clone 的安裝，手上握有 GitHub 已經沒有的 commit。`git pull --ff-only` 無法跨越這種
情況，升級會在還沒動到任何東西之前停下來；執行中的服務不受影響，排程歸檔照常進行。

v1.14.11 之後會自動復原。若要從更舊的版本升上來，可以改用離線更新包（完全不經過 git），
或是把 clone 指回已發布的歷史一次：

```bash
cd /opt/jt-glogarch
sudo git fetch origin
sudo git reset --hard origin/main
sudo bash deploy/upgrade.sh
```

`config.yaml`、資料庫、`certs/`、`reports/` 都已被 gitignore，重設不會動到它們。若你曾
修改過被追蹤的檔案，請先自行保存（升級指令碼 stash 起來的內容可用 `git stash list` 查看）。

### OS 升級後服務起不來 — `ModuleNotFoundError: No module named 'glogarch'`

OS 大版本升級（例如 **Ubuntu 22.04 → 24.04**）會換掉系統 Python（3.10 → 3.12）。套件
是**按 Python 版本分目錄**安裝的，舊安裝被留在舊版本下，服務就找不到 `glogarch`。這不是
本工具特有的問題，任何 pip 安裝的程式都會這樣。**解法：重跑安裝程式**，它會在新 Python
下重裝：

```bash
sudo bash /opt/jt-glogarch/deploy/install.sh
```

（在 24.04 上，若 pip 因 Debian 管理的相依套件如 PyYAML 而中止，安裝程式會自動改用
`--ignore-installed` 重試。）


### 連不到 Graylog — 怎麼登入/設定管理員密碼？

初次啟動、尚未設定任何伺服器時，開啟 Web UI 會導向**初次設定精靈**。精靈順序為
① Graylog 伺服器 → ② OpenSearch（選填）→ ③ 歸檔路徑 → ④ **備用管理帳號** → ⑤ 完成；
最後一步設定的本機管理員密碼即 `localadmin` 帳號。你也可以手動產生雜湊：

```bash
sudo -u jt-glogarch glogarch hash-password   # 把雜湊填入 config.yaml → web.localadmin_password_hash
```

平常請以 Graylog 帳號登入；即使 Graylog 離線，也能用帳號 `localadmin` 登入。


### 如何回復出廠值（重新初始化）

先分清楚三樣東西，它們**互相獨立**：

| 項目 | 位置 | 內容 |
| --- | --- | --- |
| 設定 | `/opt/jt-glogarch/config.yaml` | 連線、排程、通知、`localadmin` 密碼、路徑 |
| 資料庫 | `/opt/jt-glogarch/jt-glogarch.db` | 歸檔記錄、作業歷程、稽核 |
| 歸檔檔案 | `/data/graylog-archives/` | 實際的記錄檔（真正的資料） |

**只清設定、保留歸檔（最常見）**:

```bash
sudo systemctl stop jt-glogarch
sudo mv /opt/jt-glogarch/config.yaml /opt/jt-glogarch/config.yaml.bak   # 備份後移除
sudo systemctl start jt-glogarch
```

重啟後 `servers` 為空 → 自動導向初始化精靈，即回到初始狀態。注意：

- **一定要重啟服務才生效** —— 設定啟動時快取在記憶體，只刪檔不重啟不會有變化（這常讓人以為「刪了沒用」）。
- 搜尋順序為 `/opt/jt-glogarch/config.yaml` →（找不到才）`~/.jt-glogarch/config.yaml` → `/etc/jt-glogarch/config.yaml`；若別處還有一份會載入那份，一併移除。
- 歸檔**檔案完全不受影響**。但預設資料庫路徑（`glogarch.db`）與原設定可能不同，歸檔清單會**看起來是空的** —— 舊資料庫與檔案其實都還在。精靈中把歸檔路徑設回原本的位置後，執行下列指令從磁碟重建資料庫，清單即回復：

  ```bash
  sudo -u jt-glogarch glogarch db-rebuild
  ```

**完全清除（連同已歸檔資料一起刪，不可復原）**:

```bash
sudo systemctl stop jt-glogarch
sudo rm -f /opt/jt-glogarch/config.yaml
sudo rm -f /opt/jt-glogarch/jt-glogarch.db /opt/jt-glogarch/glogarch.db*   # 歸檔記錄、作業歷程、稽核
sudo rm -rf /data/graylog-archives/*                                       # ⚠ 這會刪除已歸檔的記錄檔本身！
sudo systemctl start jt-glogarch
```


### 寫入 `/data/graylog-archives/` 出現「Permission denied」

服務以 `jt-glogarch` 使用者執行。確認歸檔目錄擁有者：
```bash
sudo chown -R jt-glogarch:jt-glogarch /data/graylog-archives
```


### Web UI 顯示「Not authenticated」但我剛登入

自簽憑證問題。瀏覽器可能拒絕了 cookie。試試：
1. 點 SSL 警告的「進階」→「繼續前往網站」
2. 用無痕視窗開
3. 或用 Let's Encrypt 換真憑證


### Pip install 顯示 `Successfully installed UNKNOWN-0.0.0`

舊的 `setuptools` 無法讀取 `pyproject.toml` metadata。修法：
```bash
pip install --upgrade setuptools wheel
rm -rf /opt/jt-glogarch/build /opt/jt-glogarch/*.egg-info
pip install --no-build-isolation --no-cache-dir --force-reinstall /opt/jt-glogarch
```


### 排程作業沒有在預期時間執行

`jt-glogarch` 使用 APScheduler，而 APScheduler **會繼承系統時區**。如果你的
系統時區是 UTC，但你寫的 cron 是 `0 3 * * *` 並期待「每天台灣時間凌晨 3 點」
執行，實際上會在 UTC 03:00 觸發（也就是台灣時間早上 11 點）。

**檢查系統時區：**
```bash
timedatectl
```

**設成本地時區：**
```bash
sudo timedatectl set-timezone Asia/Taipei
sudo systemctl restart jt-glogarch
```

重啟後 scheduler 會自動讀到新時區。可用以下指令確認下次觸發時間：
```bash
python3 -c '
from apscheduler.triggers.cron import CronTrigger
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime
s = AsyncIOScheduler()
print("scheduler tz:", s.timezone)
t = CronTrigger.from_crontab("0 3 * * *", timezone=s.timezone)
print("next fire:", t.get_next_fire_time(None, datetime.now(s.timezone)))
'
```


### OpenSearch 模式排程匯出顯示「0 筆」

最有可能是 resume point 跳過了你的 indices。這已在 v1.0.0 修復 — OpenSearch 模式現在依靠 per-chunk dedup 而非 resume point 來避免缺口。確認你的版本 ≥ 1.0.0。


### API 匯出因 JVM heap 壓力暫停或停止

使用 API 模式時，jt-glogarch 約每 15 秒讀取一次來源 Graylog 的狀態。Graylog 7 會把每次搜尋的
完整結果在記憶體保留 5 分鐘，所以 API 匯出佔用的 Graylog heap，和它自己的匯出速度成正比（實測每匯出
1 筆約佔 10 KB）。因此保護機制改用 Graylog 的 GC 指標判斷 heap：GC 剛結束時還用了多少、有沒有
Full GC、GC 花了多少時間，而不是看原始使用率。健康的 JVM 使用率本來就會在 75%～95% 之間來回：

- GC 後 heap 超過 **70%**，匯出會**逐頁放慢**（到 90% 時每頁最多等 5 秒），速度會穩定在 Graylog
  撐得住的程度；
- 發生 **Full GC**，或 GC 後 heap 達 **90%**，就**暫停**。Graylog 只有在處理下一次搜尋時才會清掉
  暫存的結果，所以因 heap 暫停超過 5 分鐘時，會送幾次只抓 1 筆的搜尋，heap 才降得下來；
- 壓力持續 **30 分鐘**（`health_max_pause_min`）仍未解除，這次執行就停止（已歸檔的資料保留不動），排程執行會在 1 小時後再試一次（`health_stop_retry_min`），還是不行就留給下一次排程；不論哪種情況都只發一則通知。

在 3 GB heap 的 Graylog 7.1 實測：控速後每秒 478 筆，6 小時只有 1 次 Full GC，GC 後 heap 最高 86%；
舊的使用率判斷平均每秒 330～360 筆，每晚有一半以上的時間在暫停。所有參數見 CONFIG-zh_TW.md 的
「Graylog 7 的 heap 壓力」。

**方案 1 — 讓 Graylog 的 heap 維持得更低**（不需重啟 Graylog）。API 匯出佔用的 heap 取決於速度，
控速已經在決定速度；想保留更多餘裕，就讓它更早開始放慢：
```yaml
export:
  health_pace_start_pct: 60              # 預設 70：GC 後 heap 到此 % 開始控速
  health_pace_max_delay_sec: 8           # 預設 5：到 jvm_memory_hard_pct 時每頁的等待秒數
```

**方案 2 — 加大 Graylog heap**（伺服器有 ≥16 GB RAM 時建議）：
```bash
# 編輯 /etc/default/graylog-server（或 graylog-server.conf）
GRAYLOG_SERVER_JAVA_OPTS="-Xms8g -Xmx8g"
sudo systemctl restart graylog-server
```

匯出能穩定維持的速度隨 Graylog 的 heap 增加：以 5 分鐘的結果暫存來算，每多 1 GB 大約可多承受每秒 350～400 筆，最多到每秒約 890 筆，那是 Graylog 每次搜尋固定成本決定的 API 模式上限。

**方案 3 — 使用 OpenSearch Direct 模式**（大量匯出首選）：

OpenSearch 模式完全不經過 Graylog — JVM 零影響，速度快 5 倍。適合 OpenSearch 可直接存取的環境。

> **注意：** Graylog 7 Data Node 環境要先在系統設定連接 Data Node（beta），見「雙模式匯出」。


### 歸檔時間軸有紅色標記(缺口)

紅色標記表示該日無歸檔。這是資訊性的。手動執行匯出補上對應時間範圍即可。


### 匯入太慢/太快

匯入時用 modal 裡的**速率滑桿**，可即時調整批次延遲。
大量匯入時，啟用 journal 監控讓它自動限速。


### 驗證回報歸檔為「損毀」

可能是檔案被歸檔後被修改（罕見），或儲存有 bit-rot。損毀的歸檔仍可手動檢視，但無法通過完整性檢查。重新匯出受影響的時間範圍即可替換。


### 可以對同一個 Graylog 跑兩個 jt-glogarch 實例嗎？

可以，但要用不同的歸檔路徑。DB 是獨立的。


### 「stream」和「index」有什麼差別？

- **Stream** = Graylog 的邏輯篩選（例：「所有認證記錄」）
- **Index** = OpenSearch 的儲存單位（會定期 rotation)

API 模式在 stream 上操作。OpenSearch Direct 模式在 index 上操作。


### 可以用 Docker 跑嗎？

目前沒有官方支援，但專案是標準 Python 套件，沒有 OS 特定依賴 — Dockerfile 不難寫。



---



## 贊助

這個專案由 Jason Cheng 開發與維護。如果對你有幫助，歡迎贊助，讓專案能持續更新與修補安全問題。

[![贊助](https://img.shields.io/badge/Sponsor-%E8%B4%8A%E5%8A%A9-e57000?style=for-the-badge)](https://p.ecpay.com.tw/4CADF26)

- 支援信用卡、Apple Pay、ATM 虛擬帳號（新台幣）
- 贊助是自願支持，不包含技術支援或其他服務



---



## 授權與作者

**授權：** [GNU AGPL v3 或更新版本](LICENSE)

**作者：** Jason Cheng — [Jason Tools](https://github.com/jasoncheng7115)

**專案網址：** https://github.com/jasoncheng7115/jt-glogarch

**資安問題：** 請依 [SECURITY.md](SECURITY.md) 通報，不要開公開的 issue。


### 第三方授權

- [Iconoir](https://iconoir.com) — MIT License （內嵌 SVG 圖示）
- [FastAPI](https://fastapi.tiangolo.com) — MIT License
- [APScheduler](https://apscheduler.readthedocs.io) — MIT License

詳見 [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md)。

### 軟體物料清單（SBOM）

jt-glogarch 從 v1.19.1 起在三個地方提供 CycloneDX 1.5 格式的 SBOM：

| 位置 | 列出的內容 |
|---|---|
| 本專案的 [`sbom.cdx.json`](sbom.cdx.json) | 這個版本建置和測試時使用的版本，每次發版都重新產生。 |
| 每個離線安裝包裡的 `sbom.cdx.json` | 這個安裝包實際附帶的檔案：每個 wheel 的版本、授權和 SHA-256，PDF 報表用的 Chromium，以及中文字型。 |
| 在已安裝的主機執行 `glogarch sbom -o sbom.cdx.json` | 這台主機實際在跑的版本。相依套件由 pip 依版本範圍安裝，兩台主機可能裝到不同版本，要交給稽核的請用這份。 |

每份都列出 jt-glogarch、執行時用到的每個 Python 套件（不含開發工具）、套件內附的第三方檔案（Chart.js、Iconoir 圖示、報表的世界地圖），以及 PDF 報表透過 Playwright 使用的 Chromium。`glogarch sbom` 不需要設定檔也不需要網路，可以用服務帳號執行：`sudo -u jt-glogarch glogarch sbom -o /tmp/sbom.cdx.json`。
