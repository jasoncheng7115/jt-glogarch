# jt-glogarch 設定參考

**語言**： [English](CONFIG.md) | **繁體中文**

設定檔位於 `/opt/jt-glogarch/config.yaml`，檔案擁有者必須是 `jt-glogarch`。

大部分設定可在 Web UI 的「排程作業」和「通知設定」頁面完成，不需手動編輯。
以下為完整欄位說明，供需要手動調整或自動化部署時參考。

---

## servers — Graylog 連線

```yaml
servers:
  - name: log4                          # 自訂名稱（用於歸檔目錄分類）
    url: "http://192.168.1.10:9000"    # Graylog REST API URL
    auth_token: "your-api-token"        # API Token（建議）
    # username: admin                   # 或帳號密碼（二擇一）
    # password: admin
    verify_ssl: false                   # HTTPS 驗證

default_server: log4                    # 預設使用的伺服器
```

> API Token 取得：Graylog → System → Users → 你的帳號 → Edit Tokens → Create Token

### 多台伺服器（多來源歸檔）

把每台 Graylog 伺服器都列在 `servers:` 下。每個匯出工作（手動或排程）都鎖定**一台**伺服器（在 Web UI 匯出／排程對話框選擇，或用 `glogarch export --server <名稱>`）。要自動歸檔多台，就**為每台各建一個匯出排程**。

每台伺服器還能透過 per-server 的 `opensearch:` 區塊帶**自己的** OpenSearch 叢集（供 OpenSearch 直連模式使用）；未填時則退回全域的 `opensearch:` 區塊：

```yaml
servers:
  - name: graylog-main
    url: "http://192.168.1.10:9000"
    auth_token: "TOKEN_A"
    verify_ssl: false
    opensearch:                         # 此伺服器背後的叢集
      hosts:
        - "http://192.168.1.10:9200"
        - "http://192.168.1.11:9200"   # 「同一個叢集」的容錯節點
      username: admin
      password: "OS_PASSWORD_A"
      verify_ssl: false

  - name: graylog-siteB
    url: "http://10.0.0.5:9000"
    auth_token: "TOKEN_B"
    verify_ssl: false
    opensearch:
      hosts: ["http://10.0.0.5:9200"]
      username: admin
      password: "OS_PASSWORD_B"
      verify_ssl: false

default_server: graylog-main
```

---

## export — 匯出設定

```yaml
export_mode: opensearch                 # api 或 opensearch

export:
  base_path: /data/graylog-archives     # 歸檔存放路徑
  batch_size: 1000                      # API 模式每次查詢筆數
  chunk_duration_minutes: 60            # 每個歸檔檔案涵蓋的時間長度（分鐘）
  gap_refill_hours: 168                 # API 排程匯出：補匯續傳點之前這幾小時內、先前執行留下的空缺
                                        # （失敗的區段）；0 = 關閉
  max_file_size_mb: 50                  # 單一檔案超過此大小自動分割
  min_disk_space_mb: 500                # 磁碟空間低於此值停止匯出
  delay_between_requests_ms: 5          # API 請求間隔（毫秒）
  query: "*"                            # 查詢條件（預設全部）
  streams: []                           # 限定串流（空 = 全部）
  index_sets: []                        # OpenSearch 模式：限定這些 index set ID。
                                        # 空 = 歸檔「所有」index set（安全預設；限縮清單會記錄略過哪些）
  fields: []                            # 限定欄位（空 = 全部）

  # --- 自動調節反壓守護（見下方說明） ---
  jvm_memory_threshold_pct: 75.0        # heap 軟門檻：持續高於此 % 才暫停
  jvm_memory_hard_pct: 90.0             # heap 硬上限：單次 >= 此 % 立即暫停
  health_heap_sustained_samples: 2      # 軟門檻連續超過幾次才暫停
  health_heap_signal: auto              # auto＝Graylog 有提供 GC 指標時改用 GC 指標判斷 heap
                                        # （見下方「Graylog 7 的 heap 壓力」）；used＝一律用原始使用率
  health_gc_overhead_pct: 10.0          # GC 指標：GC 時間持續 >= 總時間的此 % 即暫停
  health_pace_start_pct: 70.0           # API 匯出：GC 後 heap 超過此 % 開始放慢
  health_pace_max_delay_sec: 5.0        # API 匯出：GC 後 heap 到硬上限時，每頁等待秒數
  health_search_cache_flush_sec: 310    # 因 heap 暫停超過此秒數：每分鐘送幾次只抓 1 筆的搜尋，
                                        # 讓 Graylog 清掉過期的搜尋結果（0＝關閉）
  health_guard_enabled: true            # 守護總開關
  health_sample_interval_sec: 15        # 固定取樣節奏（秒）——非每個 chunk！
  health_rise_samples: 3                # 連續成長幾次才算「持續上升」
  health_journal_min_delta: 200         # journal 每次成長 >= 此筆數才算上升
  health_buffer_min_delta: 64           # buffer 每次成長 >= 此值才算上升
  health_pause_interval_sec: 15         # 暫停時多久重讀一次
  health_max_pause_min: 30              # 高負載持續超過此分鐘數即停止匯出
  health_stop_retry_min: 60             # 排程因此停止時，隔這麼久再試一次（0＝等下一次排程）
  health_resume_drain_ratio: 0.7        # 訊號回落到 峰值 × 此比例 以下才恢復
  connection_failure_limit: 10          # 連續連線失敗達此次數即中止
```

### 自動調節反壓守護

大量匯出會對 Graylog 用來索引的**同一個** OpenSearch 叢集造成負載。在繁忙或 HDD
儲存的叢集上，這會餓死 ingestion——disk journal 與環形緩衝區積壓、Graylog 停止
收 log（最糟需重啟才能恢復）。守護會在每個 chunk／批次之間讀取 Graylog 自身的健康
訊號，**一旦 ingestion 落後就暫停匯出，降下來才續跑**。

**`export_mode: api` 與 `export_mode: opensearch` 皆適用**——同一個守護、同一組門檻
（如下）。OS 直連一樣會壓叢集，所以照樣監看同一組 Graylog 訊號。

**取樣是固定時間節奏**（`health_sample_interval_sec`，15 秒），**不是每個 chunk**。
兩種模式都在每個 batch 檢查，但只每 15 秒真正讀一次 Graylog——所以再長的 chunk 也
全程被監看，下面那些趨勢門檻的反應時間才有意義（若只在 chunk 邊界檢查，兩次讀之間可能
隔好幾分鐘，門檻等於失效）。

各訊號與「暫停」的條件：

| 訊號 | 暫停條件 | 預設門檻 |
|---|---|---|
| JVM heap（GC 指標，Graylog 有提供時的預設） | GC 剛結束 heap 仍 `>=` 硬上限；距上次讀取發生過 Full GC；GC 時間持續 `>=` 總時間的 N% | `jvm_memory_hard_pct: 90`、`health_gc_overhead_pct: 10` + `health_heap_sustained_samples: 2` |
| JVM heap %（硬）：無 GC 指標或設為 `health_heap_signal: used` | 單次讀到 `>=` 硬上限 | `jvm_memory_hard_pct: 90` |
| JVM heap %（軟）：同上 | **持續** N 次 `>=` 軟門檻 | `jvm_memory_threshold_pct: 75` + `health_heap_sustained_samples: 2` |
| disk journal（未提交筆數） | **持續上升** | `health_rise_samples: 3` + `health_journal_min_delta: 200` |
| input／process／output buffer | 任一**持續上升** | `health_rise_samples: 3` + `health_buffer_min_delta: 64` |
| 讀不到 Graylog | 立即暫停（**fail-safe**） | — |

- **兩段式 heap**（原始使用率，沒有 GC 指標時）：軟門檻（75%）遠早於天花板就退載，但要連續 `health_heap_sustained_samples`
  次都偏高才暫停，避免單一 GC 鋸齒尖峰誤觸；硬上限（90%）單次就暫停以抓突發飆高。
  反應：軟 ≈ 2×15 秒 = 30 秒、硬 ≤ 15 秒。
- **「持續上升」**＝ `health_rise_samples + 1` = **4 次連續讀數**（15 秒節奏下約 60 秒），
  每次至少成長 min-delta（journal 每次 ≥ 200 筆 → 淨增 ≥ 600；buffer 每次 ≥ 64）。可濾掉
  正常抖動，只在真正積壓時觸發。
- **暫停中**每 `health_pause_interval_sec`（15 秒）重讀一次。
- **恢復**需：heap `<` 門檻、沒有任何訊號在上升，且每個 journal／buffer 訊號都回落到
  暫停期間峰值 × `health_resume_drain_ratio`（0.7 → 從峰值退 ≥ 30%）以下。也就是必須真的
  降下來，不是只停止上升。
- **放棄**：高負載持續 `health_max_pause_min`（30 分鐘）未降，這次執行就在這裡結束，而且只停一次，
  不會一個區段、一個 index 地重來。已歸檔的每個小時都保留，正在寫的那一小時會丟棄，下次從那裡接續。
  排程執行會在 `health_stop_retry_min`（60 分鐘）後**再試一次**（1 分鐘後就重試只會碰到同樣的負載），
  還是不行就留給下一次排程。不論哪種情況都只發一則通知，作業紀錄會寫明停止前已歸檔多少筆。
- **斷路器**：`connection_failure_limit`（10）次連續連線失敗即中止，不再對死掉的伺服器猛打。
- **fail-safe**：讀不到 Graylog（正是它可能出狀況的當下）視為有壓力並暫停，**不會**把
  「讀不到」當成健康。

#### Graylog 7 的 heap 壓力：GC 指標、控速與暫存的搜尋結果

- **看 GC 指標，不看使用率**：`health_heap_signal: auto`（預設）用 Graylog 自己的 GC 指標判斷
  heap（`jvm.*` 指標；可辨識 G1、Parallel、Serial）。使用率會把下一次 young GC 就會回收的垃圾
  也算進去：健康的 3 GB Graylog 沒有匯出時也會在 75%～95% 之間來回，所以舊的判斷讓每晚的
  API 匯出暫停了一半以上的時間。沒有 GC 指標時，沿用上方的兩段式使用率判斷。
- **API 匯出為什麼會把 Graylog 的 heap 撐滿**：Graylog 7 會把每次搜尋的完整結果，在最後一次
  讀取後保留 5 分鐘（最多 1,000 次搜尋）。所以 API 匯出佔用的 heap，大約等於它自己最近 5 分鐘
  的匯出量。實測在訊息約 2.4 KB 的站台，每匯出 1 筆約佔 Graylog 10 KB heap；3 GB 的 Graylog
  在每秒約 760 筆時，GC 後 heap 就到 90%。
- **控速（只有 API 匯出）**：GC 後 heap 超過 `health_pace_start_pct`，匯出就在每頁之間等待，
  等待時間線性增加，到 `jvm_memory_hard_pct` 時為 `health_pace_max_delay_sec`。匯出速度因此
  會穩定在這台 Graylog 撐得住的程度，而不是一路衝到 Full GC。延遲改變時，記錄會出現
  `export pacing adjusted`。OpenSearch 直連不會對 Graylog 搜尋，所以不控速。
- **光靠暫停放不掉這些 heap**：Graylog 只有在處理下一次搜尋時，才會清掉過期的結果。匯出一暫停
  就沒人搜尋，留下來的 heap 就一直留著：實際站台在整整 30 分鐘的暫停裡，GC 後 heap 都停在
  90%～91%（GC 跑了幾十輪，判斷全都還在使用），送出 4 次小搜尋後 5 分鐘內就降到 74%。所以
  因 heap 暫停超過 `health_search_cache_flush_sec`（310 秒，剛好超過 5 分鐘的保留時間）時，
  會每分鐘送幾次只抓 1 筆的搜尋，並記錄 `asked Graylog to release expired search results`。
  因 journal 或 buffer 暫停時不會送。
- **API 模式的上限在 Graylog 每次搜尋的固定成本**：Graylog 7 每次搜尋都會讀取所涵蓋的每個
  index 的欄位型別，和每頁筆數無關：119 個 index、15 萬個欄位的站台每次約 550 毫秒，小站台
  約 40 毫秒。每頁 1,000 筆時，API 模式最多約每秒 890 筆。保留的 index 少一點、不同的欄位少
  一點，Graylog 所有的搜尋都會變快，不只是匯出。

每次暫停都會寫入系統記錄，並在執行中的作業上顯示是哪個訊號觸發。

---

## import — 匯入設定

```yaml
import:
  gelf_host: localhost                  # GELF 目標主機
  gelf_port: 32202                      # GELF 埠號
  gelf_protocol: tcp                    # tcp（預設，有 backpressure）或 udp
  batch_size: 500                       # 每批發送筆數
  delay_between_batches_ms: 100         # 批次間隔（毫秒）
```

> GELF 模式的主機、埠號、速率都可在 Web UI 匯入對話框中覆寫。

---

## opensearch — OpenSearch 直連

```yaml
opensearch:
  hosts:                                # 「同一個叢集」的容錯節點
    - "http://192.168.1.10:9200"       # （並非多個叢集）
    - "http://192.168.1.11:9200"
  username: admin
  password: "your-password"
  verify_ssl: false
```

> 不使用 OpenSearch 直連模式可整段不填。

**全域 vs per-server。** 這個頂層 `opensearch:` 區塊是**全域後備**。若某台伺服器設了自己的 `servers[].opensearch:` 區塊，就會改用該區塊。`hosts` 清單永遠是**同一個叢集的容錯節點** —— 要歸檔**不同的** OpenSearch 叢集，請各自建立獨立的伺服器條目，並為其設定 per-server 的 `opensearch:` 區塊（見[多台伺服器](#多台伺服器多來源歸檔)）。

| 你要歸檔的是… | 設定方式 |
|---|---|
| 一個叢集、多個節點 | `hosts: [節點1, 節點2, …]`（容錯備援） |
| 多個獨立叢集 | 每個叢集各建一個 `servers[]` 條目，各自帶 `opensearch:` 區塊 |

> CLI：`glogarch test-opensearch --server <名稱>` 會測試該伺服器解析到的叢集。

### Graylog Data Node（用戶端憑證，beta）

Data Node 的 OpenSearch 只接受用戶端憑證。**請在網頁介面設定**（系統設定 → Graylog 伺服器 → 編輯 → Graylog Data Node（beta）→ 連接 Data Node），它會寫入下面這個 per-server 區塊，請不要手動修改：

```yaml
servers:
  - name: graylog-dn
    url: "http://192.168.1.20:9000"
    username: admin                     # 必須是 Graylog Admin（ca_clientcert:create）
    password: "..."
    opensearch:
      hosts: ["https://datanode1:9200"] # Graylog 回報的 transport_address，或 IP
      verify_ssl: false                 # true = 同時檢查 Data Node 主機名稱
      client_cert_file: /opt/jt-glogarch/certs/datanode/graylog-dn/client.crt
      client_key_file:  /opt/jt-glogarch/certs/datanode/graylog-dn/client.key   # 0600
      ca_file:          /opt/jt-glogarch/certs/datanode/graylog-dn/ca.crt       # 一律驗證
      datanode: true                    # 經由 Graylog 簽發，自動更新
      datanode_principal: jt-glogarch-<主機>-graylog-dn
      datanode_roles: [all_access]
      datanode_lifetime_days: 90
      cert_not_after: '2027-02-12T15:42:21'
```

| 鍵 | 說明 |
|---|---|
| `client_cert_file` / `client_key_file` | 雙向 TLS 用的 PEM 憑證與未加密金鑰。設定後不會再送 Basic 認證。 |
| `ca_file` | 伺服器憑證一律以這個 CA 驗證；`verify_ssl` 只再加上主機名稱檢查。 |
| `datanode` | `true`：jt-glogarch 會在剩下三分之一有效期時更新憑證（每次 OpenSearch Direct 作業之前，以及每天 04:45），OpenSearch 拒絕時會重新簽發。排程的 OpenSearch Direct 作業若仍無法使用，會改用 Graylog API 歸檔並通知。 |
| `datanode_roles` | `all_access`：唯讀的 `readall` 無法列出索引與別名（7.2.2 實測）。Graylog 只接受已有角色對應的角色。 |

這三個檔案放在 `config.yaml` 旁的 `certs/` 底下，升級不會動到。同一個對話框的「中斷連線」會把憑證名稱從角色對應中移除並刪除檔案。匯入目標網址是這台伺服器的網址時，Bulk 匯入也會使用這個區塊。

---

## schedule — 排程

```yaml
schedule:
  export_cron: "0 3 * * *"             # 匯出排程（Cron 格式）
  export_days: 180                      # 每次匯出涵蓋最近 N 天
  cleanup_cron: "0 4 * * *"            # 清理排程
```

> 排程可在 Web UI「排程作業」頁面新增、編輯、立即執行。
> 此處為初始預設值，Web UI 儲存後會覆寫。

---

## retention — 保留策略

```yaml
retention:
  enabled: true
  retention_days: 1095                   # 超過此天數的歸檔自動刪除（預設：3 年）
```

---

## integrity — 歸檔防竄改（選用，預設關閉）

在裸 SHA256 之上加一層**帶秘鑰的 HMAC-SHA256**，讓「同時改歸檔檔案與 DB checksum」也無法
偽造出正確的完整性值——只有握有秘鑰的人才算得出來。預設關閉，依部署需求啟用。

```yaml
integrity:
  enabled: false                          # 需自行啟用;啟用後新歸檔才會 HMAC 封存
  hmac_key_file: /opt/jt-glogarch/.hmac_key   # 權限 0600;未設 JT_HMAC_KEY 環境變數時使用
  ledger_enabled: true                    # 每次封存寫入 integrity_ledger 表
```

設定步驟：

```bash
glogarch integrity-init            # 產生金鑰檔（請備份到機器外！）
# 在 config.yaml 設 integrity.enabled: true,然後:
glogarch integrity-seal            # 封存既有歸檔（僅證明「從現在起」未被動）
glogarch verify                    # 會回報 TAMPERED（HMAC 不符）與 CORRUPTED（SHA256）之別
glogarch integrity-manifest -o /安全/機器外/manifest.json   # 把清單存到歸檔主機以外
```

- **金鑰優先序：** 環境變數 `JT_HMAC_KEY`（base64／hex）> `hmac_key_file`。
- **防 root 模式：** 不要把金鑰檔留在機器上——僅在封存／驗證時以 `JT_HMAC_KEY` 提供，並把
  manifest 存到機器外。這樣即使 root／服務帳號把檔案與 DB 全改了，也能用機外副本揪出。
- **誠實界線：** 對已被竄改的舊檔補封，只能證明「從現在起」未被動，無法回溯證明過去。遺失
  金鑰則 HMAC 檢查退回僅 SHA256。

---

## rate_limit — 速率限制

```yaml
rate_limit:
  requests_per_second: 2.0             # API 模式每秒請求數
  adaptive: true                        # 依 CPU 使用率自動調整
  max_cpu_percent: 80                   # CPU 超過此 % 自動降速
  backoff_seconds: 10                   # 降速後等待秒數
```

---

## notify — 通知

```yaml
notify:
  language: zh-TW                       # en、zh-TW 或 ja
  link_base_url: ""                     # 例如 https://192.0.2.10:8990：資安通知附上各事件的連結（留空＝不附連結）
  on_export_complete: true
  on_import_complete: true
  on_cleanup_complete: false
  on_error: true
  on_verify_failed: true

  telegram:
    enabled: false
    bot_token: ""
    chat_id: ""

  discord:
    enabled: false
    webhook_url: ""

  slack:
    enabled: false
    webhook_url: ""

  teams:
    enabled: false
    webhook_url: ""

  nextcloud_talk:
    enabled: false
    server_url: ""
    token: ""
    username: ""
    password: ""

  zulip:
    enabled: false
    server_url: ""       # 例如 https://chat.example.com
    bot_email: ""        # bot 的電子郵件（Zulip：個人設定 → Bots）
    api_key: ""          # bot 的 API 金鑰（Web UI 中以遮罩顯示）
    stream: ""           # bot 已加入的串流（頻道）
    topic: "jt-glogarch"

  webhook:              # v1.38.0: JSON POST {source, host, title, message, time}
    enabled: false
    webhook_url: ""
    secret: ""           # 簽章金鑰：X-JT-Signature = sha256=HMAC-SHA256(金鑰，X-JT-Timestamp + "." + 內容)
    verify_ssl: true

  email:
    enabled: false
    smtp_host: ""
    smtp_port: 587
    smtp_tls: true
    smtp_user: ""
    smtp_password: ""
    from_addr: ""
    to_addrs: []
    subject_prefix: "[jt-glogarch]"
```

> 所有通知管道都可在 Web UI「通知設定」頁面完成，不需手動編輯。

---

## op_audit — 行為稽核（Graylog 操作追蹤）

```yaml
op_audit:
  enabled: true                           # 啟用行為稽核（接收 nginx syslog）
  listen_port: 8991                       # syslog UDP 監聽埠號
  max_body_size: 65536                    # 每筆記錄最大 request body（bytes）
  alert_sensitive: true                   # 偵測到敏感操作時發送通知（刪除使用者/stream/input 等）
```

> 稽核記錄會在排程清理（cleanup）執行時一併清除，使用與歸檔檔案相同的 `retention.retention_days` 保留天數，不需要單獨設定。

### 運作方式

每台 Graylog 前端的 nginx 反向代理將 access log 透過 syslog UDP 傳送至 jt-glogarch。
jt-glogarch 解析 log、從 Authorization header 解碼 Graylog 帳號、分類操作類型，
並儲存至 SQLite。敏感操作（刪除使用者/stream/input、登入登出等）會觸發通知。

IP 白名單**完全自動**：從 `servers[].url` + Graylog Cluster API
（`GET /api/system/cluster/nodes`）取得，每 5 分鐘自動更新，無需手動設定。

Token 認證會自動解析為實際 Graylog 帳號（透過 Users API 快取，每 10 分鐘更新）。

### nginx 設定

請至 Web UI「API 稽核」頁面 →「設定說明」查看完整 nginx 設定範例，
或使用 CLI：`glogarch audit-status`。

---

## security — 資安事件（v1.20.0，預設關閉）

```yaml
security:
  enabled: false              # 開啟後，本機會依間隔查詢下方的 Graylog
  server: ""                  # 空白 = default_server
  interval_minutes: 15        # 5 到 1440
  window_minutes: 60          # 每次統計最近 N 分鐘
  fast_enabled: false         # v1.67.0：兩次分析之間進行快速檢查，只執行「正在發生的攻擊」相關偵測
  fast_minutes: 5             # 2 到 30；必須小於 interval_minutes，否則不會執行快速檢查
  reopen_hours: 24            # 沉寂這麼久就視為事件結束；之後再出現會開新事件
  settle_auto: false          # v1.68.0：每次分析後自動關閉已結束的事件（保留原因，可以復原）
  settle_days: 7              # 3 到 90：沉寂幾天才算結束，手動清單也依此判斷
  new_days: 90                # 偵測項目 N 天內沒看過這個來源，就標示「首次出現」
  notify_min_severity: high   # high｜medium｜low｜off
  renotify_hours: 24          # 持續中的事件，隔 N 小時再提醒一次
  retention_days: 180
  exclude_query: ""           # 所有偵測都排除的 Graylog 查詢
  detectors:                  # 每項偵測可設 enabled、min_count、exclude（皆可省略）
    account_multi_host:
      exclude: "user_name:/.*[$]/"   # 預設值：排除電腦帳號（DC1$）
    waf_scanner:
      blocked_min_count: 1000        # v1.35.0：被 WAF 擋下的掃描，在分析時間範圍內未達這個筆數就記成「低」
                                     #   （預設的通知門檻下不會通知）
    account_new_source:              # v1.29.0，預設關閉（記下每組帳號與來源；7 天學習期）
      enabled: false
    volume_anomaly:                  # v1.30.0，預設關閉（每次分析多兩次所有記錄的彙總；
      enabled: false                 #   為每台主機與類別保存每小時紀錄，7 天學習期）
      min_count: 500                 # 每「小時」的筆數（另需達平常的 5 倍、穩健 z 分數 >= 4）
    source_silent:                   # v1.26.0，預設關閉（每次分析要彙總一整天的所有記錄）
      enabled: false
      min_count: 50                  # 最近 2 小時之前的 24 小時內的筆數
    account_off_hours:               # v1.52.0，預設關閉（window_minutes 需在 180 以內；每個帳號要先有
      enabled: false                 #   兩週內 10 天的登入記錄）
    account_dormant:                 # v1.52.0，預設關閉（30 天沒有登入；最近 30 天內要有 20 天讀過
      enabled: false                 #   登入記錄）
    account_new_host:                # v1.52.0，預設關閉（每個帳號與主機先學習 14 天）
      enabled: false
    impossible_travel:               # v1.52.0，預設關閉（登入來源要有 Graylog 的 GeoIP 位置；
      enabled: false                 #   每個帳號先學習 7 天）
    new_destination:                 # v1.52.0，預設關閉（只看資產清單中列為關鍵或高的位址；
      enabled: false                 #   每個位址先學習 7 天）
    beaconing:                       # v1.71.0，預設關閉（需要含有來源與目的位址的防火牆記錄；先學習 7 天；
      enabled: false                 #   每次分析多 1 個查詢，另有最多 20 個讀取時間的查詢）
      min_count: 12                  # 一次分析中間隔固定的連線次數，至少 8
      exclude: "destination_port:123"  # 預設值：校時服務
    multi_attack:                    # v1.66.0，預設啟用：同一個外部位址在 24 小時內用了兩種以上的手法；
      enabled: true                  #   讀取既有事件，不另外查詢
    ai_service_probe:                # v1.66.0，預設關閉（自己有 AI 服務的站台會看到自己的用戶端）
      enabled: false
    log_prompt_injection:            # v1.66.0，預設關閉（記錄中出現對 AI 下指令的文字）
      enabled: false
  ai_auto: false              # v1.22.0：每次分析後由 AI 分析（需要 ai.analysis_enabled）
  ai_auto_min_severity: high  # high、medium 或 low：從這個嚴重程度起的新增或升級事件
  ai_auto_max_per_run: 3      # 1 到 10；每件呼叫一次模型，並對 Graylog 查詢約十次
  ai_investigate: false       # v1.51.0：AI 下判斷前，從固定清單中再選幾項檢查
  ai_investigate_rounds: 3    # 1 到 6 輪，每輪最多 3 項；最多 30 次查詢、60,000 token、15 分鐘
  ai_notify_verdicts: []      # v1.29.0：例如 [malicious, suspicious]，自動分析後送出一則後續通知
  block_enabled: false        # v1.56.0：給防火牆讀取的封鎖名單，請見 BLOCKLIST-zh_TW.md
  block_hours: 24             # 沒有另外選擇時，一筆封鎖持續幾小時
  block_ai_propose: false     # AI 分析可以提案封鎖位址，由人核准
  block_auto: "off"           # v1.67.0：off、observe（只觀察）、on：固定條件全部成立時，不經人核准就封鎖
  block_auto_hours: 4         # 1 到 24
  block_auto_max_per_hour: 5  # 每小時 1 到 50 個位址
  block_protected: []         # 不可封鎖的位址與網段
  block_readers: []           # 可讀取名單的防火牆；空白代表知道網址的都可讀取
  use_wazuh_vulns: false      # v1.59.0：從 Wazuh 記錄保存每台主機未修補的弱點，並提高其風險排名
  own_addresses: []           # v1.39.0：自家公網位址與網段（最多 10,000 筆）
  decoys: {}                  # v1.71.0：誘餌，只為了被碰到而存在的名稱，每一種最多 20 個：
                              #   {account: [adm_backup2], address: [10.20.30.250], path: [/old-admin],
                              #   file: [finance/payroll_all.xlsx], text: [JT-DECOY-7Q4X2M9K]}
                              #   沒有輸入時，偵測項目 decoy_path 與 decoy_used 不會查詢 Graylog。
  service_accounts: []        # v1.58.0：給程式使用的帳號（"svc_*"，* 代表任意文字），
                              #   service_interactive 只看這裡列出的帳號
  field_map: {}               # v1.35.0：內建偵測讀取的資料在本站的哪個欄位（設定 → 欄位對應）；
                              #   項目 q_auth_failure、q_auth_success、q_ids_passed、q_web_attack（搜尋條件），
                              #   f_peer、f_waf_peer（逗號分隔）、f_account、f_host、f_ids_signature、
                              #   f_ids_severity、f_ids_peer、f_uri、f_vhost、f_category；未設定＝GIM 預設
                              #   （1.35）q_waf_blocked：哪些網站攻擊被 WAF 擋下（在 q_web_attack 之內判斷）；
                              #   f_status：HTTP 回應碼（事件細節用）
                              #   （1.61）q_waf_normal：WAF 判定為一般的請求，不影響網站掃描的等級
  sigma_field_map: {}         # v1.27.0：Sigma 欄位 -> Graylog 欄位（在 Sigma 分頁編輯）
  sigma_max_rules: 50         # 可啟用的 Sigma 規則數，每條每次分析做一次彙總查詢
  corr_max_rules: 20          # v1.49.0：可啟用的關聯規則數
  sigma_library_enabled: false   # v1.33.0：下載 SigmaHQ 規則套組（每天檢查，只連 github.com）
  sigma_library_package: core    # core | core+ | core++ | emerging_threats | all
  sigma_library_auto_update: true  # 從規則庫加入的規則隨新版本更新
  ti_enabled: false           # v1.28.0：下載威脅情資清單（不會送出這個站台的任何資料）
  ti_feeds: [spamhaus_drop, tor_exit, feodo]
  ti_refresh_hours: 24        # 1 到 168
  archive_index: false        # v1.53.0：為歸檔中的位址、名稱與雜湊值建立索引（供歷史比對使用）
  retro_auto: false           # v1.53.0：每次威脅清單更新後比對歸檔（需先啟用上面兩項）
  digest_enabled: false       # v1.32.0：透過通知管道寄送每週摘要
  digest_cron: "0 8 * * 1"    # POSIX cron，本地時間（每週一 08:00）；儲存時會檢查格式
  briefing_enabled: false     # v1.50.0：透過通知管道寄送每日簡報
  briefing_cron: "0 8 * * *"  # POSIX cron，本地時間（每天 08:00）；儲存時會檢查格式
```

每次分析都使用 Graylog 的彙總 API（`POST /api/search/aggregate`，Graylog 6.x 與 7.x；
已在 6.3.15 與 7.2.2 實測）：6 次查詢；若有來源大量登入失敗，需要再查一次登入成功，則是 7 次。
只讀取筆數，不讀取記錄內容。Graylog 的 heap 達到 `export.jvm_memory_hard_pct` 以上時會略過該次分析（並註明原因）；
Graylog 連不上算一次失敗，連續三次失敗會送出一則「資安事件分析沒有在運作」的通知。第一次分析後的 24 小時為學習期，
不標示「首次出現」。通知使用 `notify.on_security_incident` 開關（預設開啟）與原有的通知管道。
這些設定也可以在「資安事件」頁面修改。

開啟 `ai_auto` 後，該次分析新增或升級的事件會在通知送出之後交給 AI 模型分析（不會在通知之前，因為模型可能要
好幾分鐘）。遇到第一個失敗（LLM 連不上、token 額度用完）就停止該次的其餘分析。

開啟 `ai_investigate` 後，每次分析（手動或自動）先執行固定的查詢，再讓模型從固定清單中選擇其他檢查，只能針對證據裡
已經出現的名稱與位址。關閉這個設定時，正在進行的追查會在下一輪開始前結束。

---

## ai — 智慧問答與 MCP 端點（v1.21.0，預設關閉）

```yaml
ai:
  enabled: false              # 「智慧問答」頁面
  llm_servers:                # v1.36.0：一台或多台 LLM 伺服器
    - name: local             # 顯示在對話時的伺服器選單
      kind: openai            # openai（llama.cpp、vLLM、LM Studio、Ollama /v1）| anthropic（Claude API）
      url: http://10.0.0.5:8080/v1   # anthropic：留空 = https://api.anthropic.com
      model: ""
      api_key: ""             # API 回傳時遮罩；儲存時收到遮罩值會保留，只限同類型、同網址
      timeout_seconds: 300    # 10 到 900
      allow_external: false   # 內網以外的伺服器預設拒絕，設為 true 才允許（記入稽核）；Claude 必須開啟
      temperature: 0.2        # 只用於 openai（Claude API 不接受取樣參數）
      context_tokens: 0       # 0 = 詢問伺服器（llama.cpp /props、/v1/models、LM Studio、Ollama、Claude）
      effort: ""              # 只用於 anthropic：low|medium|high|xhigh|max；"" = 模型預設
      daily_tokens: 0         # 此伺服器自己的上限；0 = 不限
      monthly_tokens: 0
  default_llm: local          # 資安事件分析使用，也是對話的預設
  url: ""                     # 1.21～1.35 的單一伺服器：載入時成為 llm_servers 第一台；
  model: ""                   #   儲存時把預設的 OpenAI 相容伺服器寫回這裡，
  api_key: ""                 #   退回舊版仍找得到
  max_tool_rounds: 6          # 用完後模型必須依現有資料作答
  max_range_hours: 24         # 會拉取記錄的工具最長時間範圍；精確計數可到 31 天
  daily_tokens: 0             # 全站（所有使用者與伺服器合計）；0 = 不限；以 UTC 日計算
  monthly_tokens: 0
  user_daily_tokens: 0        # v1.36.0：每位使用者；0 = 不限
  user_monthly_tokens: 0
  chat_retention_days: 90     # 0 = 永久保留
  mcp_enabled: false          # 給外部 AI 用戶端的 POST /mcp
  mcp_graylog_tools: []       # 空白 = 預設的唯讀工具組
  analysis_enabled: false     # v1.22.0：「資安事件」頁面的 AI 按鈕
```

智慧問答以登入者的身分讀取 Graylog（在頁面上登入 Graylog；密碼會換成 Graylog 工作階段，不會儲存）。
`/mcp` 接受 `Authorization: Bearer <Graylog API token>`（或 Basic `<token>:token`），依
`web.allowed_graylog_roles` 檢查 token 的角色，並以 `X-Graylog-Server` 標頭選擇伺服器（未指定則用預設伺服器）；
每個 token 每分鐘 120 次請求。不論來自智慧問答或 MCP，每次工具呼叫都以 `ai_tool_call` 記入稽核。
對話只保存問題、答案和用到的工具名稱，不保存工具查回的資料。mcp_graylog 的兩個除錯工具、大量匯出工具和內容套件
詳細資料一律不開放；`find_silent_sources` 最多回溯 31 天。`get_log_statistics`、`get_log_level_analysis` 與
`analyze_error_patterns` 預設開放：它們用彙總查詢計算整段時間的筆數，不逐筆讀取記錄。先前已儲存的
`mcp_graylog_tools` 清單維持原樣，所以新加入預設的工具，在這類站台要勾選後才會提供。
查詢只有 `*` 或 `*:*` 時，送給 mcp_graylog 的是空白查詢；其他以萬用字元開頭的查詢一律拒絕。

資安事件的 AI 分析（`analysis_enabled`）使用偵測所用的伺服器連線讀取 Graylog，以針對該事件的固定查詢（最多該事件
最後 24 小時）取得：精確計數與前幾名、同一來源或帳號的成功登入、8 筆範例記錄，以及這個對象先前的事件。範例記錄
會送給模型，但不會保存；計數、模型的回覆與模型名稱會和事件一起保存（事件刪除時一併刪除）。使用與智慧問答相同的
LLM 伺服器、逾時與 token 額度（1.36 起使用預設的 LLM 伺服器）。

**v1.36.0。** 每次請求依模型的上下文長度（`context_tokens`，或伺服器回報的值）決定回答長度、每個工具結果放多少、
帶入多少前文、提供哪些工具。放不下的工具結果會在記憶體保留 30 分鐘（只限同一位使用者、同一管道、同一台 Graylog，
不寫入磁碟），模型以 `read_result` 分頁讀取。`aggregate` 與 `summarize_messages` 在 jt-glogarch 端做計數與樣式歸納：
`aggregate` 的分組最多 10,000 列、500 個時間區間（OpenSearch 上限為 65,535 個 bucket）；`summarize_messages` 最多讀
10,000 筆（Graylog 的分頁上限）、最多 60 秒。Claude 伺服器需要 Python 套件 `anthropic`（1.36.0 起為相依套件，只有設定了
這類伺服器時才載入）。

**v1.39.7：上下文長度檢查。** LLM 卡片（以及「測試連線」）會比對三組數字：伺服器實際每次請求的長度（llama.cpp
`/props` 與 slot 數、vLLM `max_model_len`、LM Studio、Ollama `/api/ps`/Modelfile `num_ctx`/模型本身上限）、本頁設定的
`context_tokens`，以及智慧問答需要的長度（系統規則與工具清單，依程式實際計算，再加上查詢結果與回答的空間）。每項發現都會
指出要改哪一端：**本頁設定**（數字大於伺服器的長度時，Ollama 會從前面截掉較長的請求，llama.cpp 與 vLLM 會拒絕；改為 0
即可使用伺服器的值）、**LLM 伺服器**（附上該伺服器的設定方式：`OLLAMA_CONTEXT_LENGTH`/`num_ctx`、`-c` 與 `--parallel`、
`--max-model-len`、LM Studio 的 Context Length），或模型本身上限不足時的**模型**。若某次回答最大的請求超過伺服器的長度，
問答頁會提示，LLM 卡片也會列出，直到服務重新啟動。Ollama 尚未載入模型時只能讀到 Modelfile 或 Ollama 的預設值：請先問一題，
再測試一次。

---

## ipam — jt-ipam（v1.39，預設關閉）

透過 MCP 端點讀取 [jt-ipam](https://github.com/jasoncheng7115/jt-ipam) 的名稱、設備與網段。請在「系統設定」頁設定，儲存前可以先測試連線。

```yaml
ipam:
  enabled: false
  url: ""                    # jt-ipam 的 MCP 端點
  api_key: ""                # 唯讀金鑰；能修改資料的金鑰會被拒絕
  verify_ssl: true
  timeout_seconds: 15
  use_internal: true         # jt-ipam 的網段視為內部網路（每天讀取一次）
  use_enrich: true           # 事件中的位址附上主機、設備、擁有者與交換器連接埠
  use_assets: false          # v1.59 起：資產清單旁顯示設備與 Wazuh 代理程式（每天讀取一次）
  use_chat: true             # 智慧問答可以使用 jt-ipam 的讀取工具
  allow_external_llm: false  # 允許把 jt-ipam 的資料送到私有網路以外的 LLM
  enrich_max_per_run: 20     # 每次資安分析最多查詢幾個位址
  internal_customers: []     # 只有這些客戶的網段視為內部；空白 = 全部
  internal_sections: []      # 只有這些區段的網段；空白 = 全部
```

## misp — MISP 威脅情資（v1.61，預設關閉）

把 [MISP](https://www.misp-project.org/) 伺服器的指標當成另一份威脅情資清單。請在「系統設定」頁設定，儲存前可以先測試連線。不需要啟用 `security.ti_enabled`，那是公開清單的開關。

```yaml
misp:
  enabled: false
  url: ""                    # https://misp.example.com
  api_key: ""                # 唯讀金鑰；能修改資料的金鑰會被拒絕
  verify_ssl: true
  cert_sha256: ""            # 只接受這個 SHA-256 指紋的憑證（自簽憑證時使用）
  timeout_seconds: 120
  days: 90                   # 最近幾天內有變更的指標；0 = 全部
  to_ids_only: true          # 只取 MISP 標示為可用於偵測的指標
  published_only: true       # 只取已發布的事件
  skip_events: ["- level 1 -", "- level 2 -"]   # 標題包含這些文字的事件不取
  refresh_hours: 24
```

請在 MISP 建立角色為唯讀的使用者，再替它建立勾選「Read only」的 Auth Key，並以這台主機的位址作為允許的 IP。最多保留 100,000 個指標，較新的優先。

## web_search — 智慧問答網路搜尋（v1.40，預設關閉）

```yaml
web_search:
  enabled: false
  url: http://searxng-mcp:8021/mcp   # 執行中的 mcp_searxng 伺服器（MCP streamable HTTP）
  verify_ssl: true
  timeout_seconds: 45                # 5-120
  max_results: 8                     # 每次搜尋筆數，1-10
  language: en-US                    # en-US | zh-TW | ja-JP；模型可以指定其他語言
  max_per_question: 4                # 一個問題可搜尋次數，1-10
  ai_only_accounts: false            # 只能用智慧問答的帳號也可以搜尋
  blocked_words: []                  # 一律不送出：公司、客戶、專案名稱（不分大小寫）
```

智慧問答多了 `web_search` 工具，透過 MCP streamable HTTP 呼叫
[mcp_searxng](https://github.com/jasoncheng7115/jasontools-mcp/tree/main/mcp_searxng) 伺服器的 `web_search`。
伺服器是直接呼叫，不內嵌：它的搜尋快取與每分鐘、每小時次數上限由所有使用它的程式共用。搜尋文字送出前會檢查，
含本站位址（私有、loopback、link-local 等非公開網段，開啟 jt-ipam 連線時也包含 jt-ipam 網段）、
`security.internal_domains` 下的主機名稱或電子郵件，或含封鎖字詞時一律拒絕。這個工具只在智慧問答提供
（`/mcp` 與事件分析都沒有）。在「系統設定 → 網路搜尋」設定；「測試」只列出伺服器的工具，不會搜尋。
每次搜尋都以 `ai_tool_call` 記入稽核。

---

## cve_lookup — 智慧問答的弱點查詢（v1.40.1，預設關閉）

```yaml
cve_lookup:
  enabled: false
  nvd: true                          # NVD CVE API 2.0
  kev: true                          # CISA 已知遭利用弱點目錄
  msrc: true                         # 微軟安全性更新指南
  nvd_api_key: ""                    # 可不填：NVD 每 30 秒 50 次，未填為 5 次
  verify_ssl: true
  timeout_seconds: 20                # 每個來源的請求，5-120
  max_per_question: 6                # 每個問題可查詢的次數，1-20
  ai_only_accounts: false            # 只能用智慧問答的帳號也能查詢
```

智慧問答多了 `cve_lookup` 工具，每次最多讀取 5 個 CVE 編號的官方紀錄，來源為 `services.nvd.nist.gov`、
`www.cisa.gov`（KEV 目錄，約 2 MB，最多每 6 小時下載一次並保留在記憶體）與 `api.msrc.microsoft.com`。
只會送出 CVE 編號，位址固定。主機需要能以 HTTPS 連到這些位址（會使用環境變數 `HTTPS_PROXY` 的代理）。
某個來源失敗時標示為未查到。NVD API 金鑰在頁面與 API 上都會遮蔽；要清除請勾選「移除已儲存的金鑰」。
在「系統設定 → 弱點查詢」設定；「測試」會在每個來源查詢 CVE-2021-44228。每次查詢都以 `ai_tool_call` 記入稽核。

---

## privacy — 個人資料遮罩（v1.65，預設關閉）

```yaml
privacy:
  mask_tw_id_notify: false           # 通知裡的身分證字號
  mask_tw_id_ai: false               # 提供給語言模型的記錄內容
```

網站與 WAF 記錄的網址常帶有身分證字號或居留證號碼。開啟後，送出本機的內容會把 `A123456789` 改成
`A1xxxxxx89`。請在「系統設定 → 個人資料遮罩」設定。

- 會遮罩：檢查碼正確而且獨立出現的號碼，包含接在網址跳脫字元（`%3D`）後面的號碼；身分證字號與新舊兩種居留證號碼都適用。
- `mask_tw_id_notify` 適用所有通知管道。附加的 PDF 報表不遮罩。
- `mask_tw_id_ai` 適用智慧問答、事件分析、威脅獵捕、摘要，以及 `/mcp` 端點傳回的內容。使用者在問題裡輸入的號碼會照原樣送出，
  因為搜尋需要它。
- 不會更動：Graylog 的記錄、歸檔檔案，以及 jt-glogarch 自己頁面上顯示的內容。
- 限制：被截短而只剩一半的號碼無法辨識；格式相同（一個英文字母加九個數字）的其他編號，約有十分之一的檢查碼剛好相符，也會被遮罩。

---

## offsite — 歸檔的異地副本（v1.65，預設關閉）

```yaml
offsite:
  enabled: false
  kind: path                         # path（已掛載在本機的 NAS）| s3（S3 相容儲存）
  path: ""                           # /mnt/nas/jt-glogarch
  s3_endpoint: ""                    # https://s3.ap-northeast-1.amazonaws.com、https://minio.example.com:9000
  s3_region: us-east-1
  s3_bucket: ""
  s3_prefix: ""                      # 可不填：儲存貯體裡的資料夾
  s3_access_key: ""
  s3_secret_key: ""
  s3_path_style: true                # https://host/bucket/key；false = https://bucket.host/key
  verify_ssl: true
  check_hours: 1                     # 每隔幾小時檢查新的歸檔，1-24
  max_mb_per_second: 0               # 0 = 不限速
  timeout_seconds: 60                # 每個請求，10-600
```

把每個歸檔複製到第二個儲存空間，本機毀損時仍保有歸檔。請在「異地副本」頁面設定（先測試連線，再儲存）。
`site_id` 由頁面寫入，請勿更動。

- 每個檔案都會讀回（NAS）或由儲存端核對（S3）SHA-256，相符才算完成。本機歸檔已經與自己的 SHA-256 不符時，會列為問題，不會複製。
- 第一次執行會複製現有的全部歸檔，之後只複製新的。中斷後會從停下的地方繼續。
- jt-glogarch 不會刪除或覆寫儲存端的副本。本機的保留期限不影響副本，儲存端需要自己的生命週期規則或清理方式。
- 如果儲存端中斷很久，本機的保留期限可能在複製之前就刪除歸檔。頁面會顯示等待複製的數量，持續失敗時會送出通知。
- 儲存端會有一個小的標記檔（`.jt-glogarch-offsite`）。找不到時會停止執行，因為沒有掛載的網路磁碟看起來就是空資料夾。
  屬於另一套 jt-glogarch 的儲存空間，需要你確認才能使用。

**NAS 資料夾**：請先掛載在本機，並讓服務帳號可以寫入。systemd 單元只允許服務寫入自己的資料夾，需要加入掛載點：

```bash
sudo systemctl edit jt-glogarch
# [Service]
# ReadWritePaths=/mnt/nas/jt-glogarch
sudo systemctl restart jt-glogarch
```

**S3**：金鑰需要列出儲存貯體，以及讀取與寫入該前置碼底下物件的權限，不需要刪除權限。測試會留下一個小物件（`.test`）。
接受 Signature V4 的儲存（AWS S3、MinIO 等）與啟用 Object Lock 的儲存貯體都可以使用。

**取回副本**：儲存端的資料夾結構與歸檔資料夾相同。複製回來後重建資料庫的記錄：

```bash
sudo rsync -a --exclude='.jt-glogarch-offsite*' /mnt/nas/jt-glogarch/ /data/graylog-archives/
sudo chown -R jt-glogarch:jt-glogarch /data/graylog-archives
sudo -u jt-glogarch glogarch db-rebuild
```

沒有紀錄的檔案會補上紀錄。先前標為遺失或損毀的歸檔，只要複製回來的檔案與登記的雜湊值相符，就會恢復可用（摘要中的
`restored`）。

---

## restore_drill — 還原演練（v1.65，預設關閉）

```yaml
restore_drill:
  enabled: false
  interval_days: 30                  # 1-365
  hour: 5                            # 可以開始的時間（本地時間的小時），0-23
  source: local                      # local | offsite（讀取異地副本）
  max_messages: 200000               # 只挑選不超過這個筆數的歸檔，100-1,000,000
  target_url: ""                     # 空白 = 歸檔來源伺服器的 OpenSearch
  target_username: ""
  target_password: ""
  verify_ssl: false
```

定期還原一個歸檔，並與歸檔時的內容比對。請在「異地副本」頁面的「還原演練」分頁設定；演練記錄可以下載為 CSV，作為稽核佐證。

- 通過的條件：檔案符合 SHA-256、筆數與記錄相同、全部寫入並能依時間查到，而且抽樣的 20 筆內容沒有改變。
- 資料會寫入暫時索引 `jt-restore-drill-…`（1 個分片、沒有複本）。它不屬於任何 Graylog 索引集，結束時會刪除。
  不想用到正式叢集時，請填入另一套 OpenSearch 作為目標。
- 叢集為紅色狀態、記憶體堆積達 90% 或磁碟達 85% 時不會執行，隔天再試。
- 演練不包含匯入 Graylog 本身（輸入、串流、欄位型別）。
- 演練失敗時會透過通知管道送出。

---

## web — Web UI

```yaml
web:
  host: 0.0.0.0                         # 監聽位址
  port: 8990                            # 監聽埠號
  ssl_certfile: /opt/jt-glogarch/certs/server.crt
  ssl_keyfile: /opt/jt-glogarch/certs/server.key
  localadmin_password_hash: ""          # 緊急登入密碼（加鹽的 scrypt 雜湊）
  allowed_graylog_roles: [Admin]        # 可登入的 Graylog 角色（1.18.2 起）
  two_step_required: false              # v1.69.0：所有帳號都必須使用兩步驟登入
```

### 誰可以登入

Graylog 帳號必須具有 `allowed_graylog_roles` 列出的角色（不分大小寫，預設 `Admin`），
或具有 `*` 權限（Graylog 內建的 `admin` 有）才能登入。每次登入時 jt-glogarch 都會向 Graylog
讀取該帳號的角色，密碼登入與 API 權杖登入都一樣；讀不到角色時拒絕登入。

- 要讓某個角色的成員登入，就把角色加進去，例如 `allowed_graylog_roles: [Admin, Archive Operators]`。
- `["*"]` 讓所有 Graylog 帳號都能登入，並使用這裡的所有功能。不建議。
- 升級到 1.18.2 會讓所有人登出一次。沒有允許角色的帳號會看到「這個 Graylog 帳號不能使用 jt-glogarch」；
  請改用 Graylog 管理員帳號或 `localadmin` 登入，或把角色加進設定。

### 登入失敗次數限制（1.47.0 起）

同一個位址以同一個帳號在 15 分鐘內登入失敗五次，會暫停該位址以該帳號登入：第一次 1 分鐘，
之後 2 分鐘，最長 5 分鐘。同一個位址不論帳號累計失敗三十次，也會以同樣方式暫停該位址。暫停會自行
結束，暫停期間再嘗試不會延長時間，其他位址不受影響，重新啟動服務也會清除。沒有任何 Graylog 伺服器
回應的登入不計入失敗次數。

如果前面有反向代理且沒有傳遞用戶端位址，所有使用者會共用代理的位址。

登入失敗時，只有已知帳號的名稱會寫入稽核記錄；其他情況記為 `(not recorded: no known account)`，
因為密碼有時會誤填到帳號欄位。

### 緊急本機管理員

Graylog 離線時 Web UI 無法登入（認證委派給 Graylog API）。設定緊急密碼可在 Graylog 不可用時 fallback 登入：

```bash
# 產生 hash
glogarch hash-password
# 輸入兩次密碼，把產生的 hash 貼入 config.yaml
```

1.47.0 起密碼以加鹽的 scrypt 雜湊儲存（`scrypt$...`）。舊版產生的雜湊（64 個十六進位字元）仍可使用，
下次 `localadmin` 登入成功時會改存為新格式。1.47.0 之前的版本讀不懂新格式：如果改回舊版，請重新設定密碼。

**登入帳密：** 帳號 `localadmin`，密碼為你設定的緊急密碼。

`localadmin` 不論 Graylog 是否連得上都能登入（1.12.10 起），也不受上面的角色檢查限制。Graylog 連不上時，登入頁面會顯示橘色警告，提示改用它。

### 兩步驟登入

1.69.0 起，帳號可以在輸入密碼後再要求第二個步驟：驗證器 App 顯示的六位數驗證碼（TOTP）。由各帳號自行啟用，
點選側邊欄下方的帳號名稱即可。管理者可以在 **系統設定 → 兩步驟登入** 要求所有帳號使用；尚未啟用的帳號會在下次登入時設定，
已登入的工作階段不受影響，直到結束為止。工作階段在登入後 8 小時結束；啟用兩步驟登入時，該帳號的其他工作階段也會結束。

要求所有帳號使用之前，請先為自己的帳號啟用，頁面也會檢查這一點。只有在頁面無法開啟時，才需要直接修改設定檔的
`two_step_required`。

手機遺失時，請以備用碼登入，或請管理者按下該帳號旁的 **停用**。如果沒有任何管理者能登入，請在主機上執行：

```bash
sudo -u jt-glogarch glogarch two-step                  # 列出已啟用的帳號
sudo -u jt-glogarch glogarch two-step --off 帳號       # 停用其中一個帳號
```

注意事項：

- 主機與手機的時間差不能超過約 30 秒，主機請使用 NTP 校時。
- 帳號以 Graylog 的使用者名稱辨識，不分大小寫，所有 Graylog 伺服器共用。以該帳號的 API token 登入網頁時，同樣需要驗證碼。
  Graylog 上如果也有名為 `localadmin` 的使用者，會顯示為 `graylog:localadmin`。
- 要求所有帳號使用後，尚未設定的帳號只憑密碼就能進行設定。請通知使用者儘快登入，系統設定會列出已啟用的帳號。
- 只保護本系統的網頁。登入 Graylog 本身、Graylog 的 API token，以及 jt-glogarch 的 `/mcp` 位址都不會要求驗證碼。
- 知道密碼但沒有驗證碼的人，可以用錯誤的驗證碼讓該帳號必須等待。稽核記錄會以警告顯示，這時請變更密碼。等待期間仍可使用備用碼登入。
- 金鑰存放在 jt-glogarch 的資料庫。1.70.0 起，服務會移除主機上其他帳號讀取資料庫的權限，備份檔也只有擁有者可以讀取。資料庫的複本請以相同的標準保管。如果改用全新的資料庫，所有帳號都會回到未啟用。

---

## 其他

```yaml
database_path: /opt/jt-glogarch/jt-glogarch.db   # SQLite DB 路徑
log_level: INFO                                    # DEBUG / INFO / WARNING / ERROR
```

---

## Config 搜尋順序

1. CLI `--config` 參數指定的路徑
2. `./config.yaml`（目前目錄）
3. `~/.jt-glogarch/config.yaml`
4. `/etc/jt-glogarch/config.yaml`

找到第一個存在的檔案就使用。

## 注意事項

- 從 Web UI 儲存設定會**覆寫整個 config.yaml**。手動編輯後若在 Web UI 按儲存，手動修改會被覆蓋。
- 檔案擁有者必須是 `jt-glogarch`，否則 Web UI 無法寫入：`chown jt-glogarch:jt-glogarch /opt/jt-glogarch/config.yaml`
