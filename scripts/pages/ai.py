"""ai.html: the AI chat in depth, with how to use it, on a page of its own with more and clearer
screenshots. Screenshots are taken on the demo stack at twice the pixel density and shown
uncropped (`bigshot`); tool names come from the web UI's own i18n.js so the page says what the UI says."""
import json
import os
import re

from lib import D, GH, code, dialogs, footer, header, page, reg, section, sponsor_btn, t, ticks, tk, PREFIX

HERE = os.path.dirname(os.path.abspath(__file__))
I18N = os.path.normpath(os.path.join(HERE, "..", "..", "glogarch", "web", "static", "js", "i18n.js"))


def _ui_tool_names():
    """{tool: (en, zh, ja)} from the ai_tn_* keys of the web UI."""
    src = open(I18N, encoding="utf-8").read()
    spans = (src[src.index("    en: {"):src.index("    'zh-TW': {")], src[src.index("    'zh-TW': {"):src.index("    ja: {")],
             src[src.index("    ja: {"):])
    out = {}
    for i, b in enumerate(spans):
        for name, label in re.findall(r"^\s+ai_tn_([a-z_]+): '((?:[^'\\]|\\.)*)'", b, re.M):
            out.setdefault(name, ["", "", ""])[i] = label.replace("\\'", "'")
    return {k: tuple(v) for k, v in out.items()}


SECTIONS = (("what", "an_what", ("What it does", "能做什麼", "できること")),
            ("how", "an_how", ("How it works", "運作方式", "仕組み")),
            ("tools", "an_tools", ("Tools", "工具一覽", "ツール一覧")),
            ("setup", "an_setup", ("Set up", "開始使用", "設定")),
            ("ask", "an_ask", ("Asking", "怎麼問", "質問のしかた")),
            ("read", "an_read", ("Reading an answer", "看懂答案", "回答の読み方")),
            ("people", "an_people", ("People and hosts", "人員與主機", "人とホスト")),
            ("outputs", "an_out", ("Taking it further", "延伸運用", "回答の活用")),
            ("manage", "an_manage", ("Conversations", "對話管理", "会話の管理")),
            ("mcp", "an_mcp", ("MCP", "MCP", "MCP")),
            ("safety", "an_safety", ("Security", "安全與隱私", "安全性")),
            ("models", "an_models", ("Models", "模型與限制", "モデルと制約")),
            ("faq", "an_faq", ("FAQ", "常見問題", "よくある質問")))


def nav():
    out = []
    for sid, k, (en, zh, ja) in SECTIONS:
        reg(k, en, zh, ja)
        if sid in ("what", "setup", "ask", "read", "faq"):     # a short top bar
            out.append(f'<a href="#{sid}" data-t="{k}">{en}</a>')
        if sid == "what":                                       # the demo videos follow "what it does"
            reg("an_videos", "Demo videos", "示範影片", "デモ動画")
            out.append('<a href="#videos" data-t="an_videos">Demo videos</a>')
    out.append('<a href="how.html" id="how-link" data-t="nav_how">How it works</a>')
    return "".join(out)


def bigshot(name, cap):
    """One screenshot shown whole (not cropped to a thumbnail), following the language."""
    return (f'<figure class="bigshot"><a class="shotlink" href="screenshots/{name}_en.png" data-shot="{name}">'
            f'<img src="screenshots/{name}_en.png" alt="" loading="lazy"></a><figcaption>{cap}</figcaption></figure>')


def pair(a, b):
    return f'<div class="bigpair">{a}{b}</div>'


def hero():
    chips = "".join(f'<a class="chip" href="#{sid}">{tk(k)}</a>' for sid, k, _ in SECTIONS)
    return f'''<div class="hero small"><div class="wrap one">
  <div>
    <h1>{t("AI chat: ask Graylog in plain language", "智慧問答：用自然語言問 Graylog", "AI チャット：Graylog に自然な言葉で聞く")}</h1>
    {t("Ask a question the way you would ask a colleague. The model looks things up in Graylog through read-only tools, as your own Graylog account, and answers with the numbers Graylog computed. Every lookup is listed under the answer and opens in Graylog with one click. It runs on your own LLM server and is off by default.",
       "像問同事一樣發問。模型以您自己的 Graylog 帳號、透過唯讀工具向 Graylog 查詢，再用 Graylog 算出的數字回答。每一次查詢都列在答案下方，點一下就能在 Graylog 開啟同樣的查詢。使用您自己的 LLM 伺服器，預設關閉。",
       "同僚に聞くように質問してください。モデルはあなた自身の Graylog アカウントで、読み取り専用ツールを通して Graylog を調べ、Graylog が計算した数字で答えます。調べた内容はすべて回答の下に並び、ワンクリックで Graylog で開けます。自前の LLM サーバーで動き、既定では無効です。", tag="p", cls="lead")}
    <div class="btns"><a class="btn primary" href="index.html" id="home-btn">← {tk("nav_home")}</a><a class="btn" href="how.html" id="how-btn">{tk("nav_how")}</a><a class="btn" href="{GH}">GitHub</a>{sponsor_btn("hero")}</div>
    <div class="chips">{chips}</div>
  </div>
</div></div>
'''


def what():
    cards = [      # eight cards = two full rows; texts kept about the same length so the rows line up
        ("Σ", t("Exact numbers", "精確的數字", "正確な数字"),
         t("Counts, top values, breakdowns by up to three fields and trends over time come from Graylog's aggregation API. The model reads the results; nothing is sampled.",
           "筆數、前幾名、最多三個欄位的分組與時間趨勢，都由 Graylog 的聚合 API 計算。模型只讀結果，不抽樣。",
           "件数、上位の値、最大 3 フィールドの内訳と推移は Graylog の集計 API が計算します。モデルは結果を読むだけで、抽出はしません。")),
        ("⌕", t("Right field first", "先找對欄位", "まずフィールドを確認"),
         t("Before it filters, it checks which fields the messages really have and where a word appears, with its exact value. A query that finds nothing is checked first.",
           "篩選前先查記錄實際有哪些欄位、某個字在哪個欄位，以及確切的值。查無結果的查詢會先檢查原因。",
           "絞り込む前に、実際にあるフィールドと、単語がどのフィールドにどんな値で現れるかを確かめます。結果ゼロのクエリは先に原因を調べます。")),
        ("☰", t("Every lookup on show", "每次查詢都看得到", "クエリを全部表示"),
         t("Under each answer: the query, time range, records found and time taken, a copy button and a link that opens the same search in Graylog.",
           "每則答案下方列出查詢、時間範圍、筆數與耗時，可以複製，也能一鍵在 Graylog 開啟同樣的搜尋。",
           "各回答の下にクエリ、時間範囲、件数、所要時間を表示します。コピーでき、同じ検索をワンクリックで Graylog で開けます。")),
        ("▦", t("Dashboards, PDFs, cases", "看板、PDF、案件", "ボード・PDF・ケース"),
         t("Turn an answer into a Graylog dashboard, a summary PDF whose charts are queried from Graylog again, or a case with the matching logs attached.",
           "答案可以轉成 Graylog 看板、圖表重新向 Graylog 查詢的摘要 PDF，或附上相符記錄的調查案件。",
           "回答を Graylog ダッシュボード、グラフを Graylog に問い直す要約 PDF、該当ログを添付した調査ケースにできます。")),
        ("◫", t("Pages and diagrams", "網頁與圖表預覽", "ページと図を表示"),
         t("An HTML dashboard or Mermaid diagram the model writes shows beside the chat as it is written, in a sandbox with no network.",
           "模型寫的 HTML 看板或 Mermaid 圖，撰寫中就在對話旁預覽，並在無法連網的沙箱中執行。",
           "モデルが書く HTML ボードや Mermaid 図は、書いている途中から会話の横に表示されます。ネットワークのないサンドボックスで動きます。")),
        ("⤳", t("Attack paths, process trees", "攻擊鏈與程序樹", "攻撃経路と起動関係"),
         t("From one address: the hosts it got into and their later connections, up to six hops. A process tree shows what started what on Windows. Drawn from Graylog's counts.",
           "追蹤一個位址連進的主機與後續連線，最多 6 跳；程序樹顯示 Windows 上誰啟動了誰。圖依 Graylog 統計繪製。",
           "1 つのアドレスから入り込んだホストとその後の接続を最大 6 ホップ追います。プロセスツリーは Windows の起動関係を示します。図は Graylog の集計から描きます。")),
        ("⚇", t("One person, every name", "跨系統認人", "同じ人を名前違いでも"),
         t("Accounts, e-mail addresses and UUIDs differ between systems. A question about a person searches all of their names, using the site's own lookup rules.",
           "同一個人在各系統的帳號、e-mail、UUID 寫法不同。問到某人時會依站台自己的對應規則一併查詢，不靠模型猜。",
           "アカウント、メール、UUID はシステムごとに書き方が違います。人について聞くと、サイト自身の対応ルールで全部の名前を検索します。")),
        ("⇄", t("Your own LLM servers", "自備 LLM 伺服器", "自前の LLM サーバー"),
         t("llama.cpp, vLLM, LM Studio, Ollama or any OpenAI-compatible server, and the Claude API. Set up several and pick one per question.",
           "支援 llama.cpp、vLLM、LM Studio、Ollama 等 OpenAI 相容伺服器與 Claude API，可設多台、逐題選用。",
           "llama.cpp、vLLM、LM Studio、Ollama などの OpenAI 互換サーバーと Claude API に対応。複数設定し、質問ごとに選べます。")),
    ]
    grid = '<div class="grid four">' + "".join(
        f'<div class="card"><h3><span class="ic">{ic}</span>{h}</h3><p>{b}</p></div>' for ic, h, b in cards) + "</div>"
    shot = bigshot("ai_overview", t("A question, the answer with its numbers, and the lookups behind it",
                                    "一個問題、附數字的答案，以及背後的查詢",
                                    "質問と、数字付きの回答、その裏で行った問い合わせ"))
    return section("what", t("What it does", "能做什麼", "できること"),
                   t("A chat page in jt-glogarch, for people who know what they want to find out but not the query that finds it.",
                     "jt-glogarch 裡的對話頁，給知道自己想查什麼、但不一定會寫查詢語法的人使用。",
                     "jt-glogarch の会話ページです。知りたいことは分かっているが、それを探すクエリまでは書けない人のためのものです。"),
                   grid + shot)


def how():
    L = lambda *a: a  # noqa: E731
    d = D(1000, 380, L("One question, step by step", "一個問題的處理過程", "1 つの質問の流れ"))
    d.box(20, 150, 150, 70, "ext", L("You", "您", "あなた"), L("question, in any language", "用任何語言發問", "どの言語でも"))
    d.box(250, 20, 220, 64, "svc", L("LLM server", "LLM 伺服器", "LLM サーバー"), L("yours, or the Claude API", "您自己的，或 Claude API", "自前、または Claude API"))
    d.box(250, 150, 220, 70, "core", L("AI chat", "智慧問答", "AI チャット"), L("budgets · loop guard · paging", "用量控制・防止重複・分頁", "予算・ループ防止・ページング"))
    d.box(250, 290, 220, 64, "file", L("Answer", "答案", "回答"), L("with every lookup listed", "附上每一次查詢", "すべての問い合わせ付き"))
    d.box(560, 100, 200, 64, "core", L("jt-glogarch tools", "jt-glogarch 工具", "jt-glogarch のツール"), L("counts · aggregations · fields", "計數・聚合・欄位", "件数・集計・フィールド"))
    d.box(560, 200, 200, 64, "core", L("mcp_graylog tools", "mcp_graylog 工具", "mcp_graylog のツール"), L("streams · health · events", "串流・健康狀態・事件", "ストリーム・状態・イベント"))
    d.box(840, 150, 140, 70, "ext", L("Graylog", "Graylog", "Graylog"), L("as your account", "以您的帳號", "あなたのアカウントで"))
    d.box(560, 300, 200, 54, "file", L("Own database", "本站資料庫", "自身の DB"), L("incidents · archives", "資安事件・歸檔", "インシデント・アーカイブ"))
    d.edge("M170,185 L250,185", "main", L("ask", "發問", "質問"), 210, 175)
    d.edge("M330,150 L330,84", "main", L("prompt + results", "提示與結果", "プロンプトと結果"), 322, 122, anchor="end")
    d.edge("M400,84 L400,150", "", L("tool calls", "工具呼叫", "ツール呼び出し"), 408, 122, anchor="start")
    d.edge("M470,170 L515,170 L515,132 L560,132", "")
    d.edge("M470,200 L515,200 L515,232 L560,232", "")
    d.edge("M515,232 L515,327 L560,327", "")
    d.edge("M760,132 L800,132 L800,175 L840,175", "main", L("read only", "唯讀", "読み取りのみ"), 806, 122, anchor="start")
    d.edge("M760,232 L800,232 L800,195 L840,195", "main")
    d.edge("M360,220 L360,290", "", L("checked numbers", "數字已查證", "確認済みの数字"), 368, 260, anchor="start")
    fig = d.render("fig-ai-how")
    st = '<ol class="flow">' + "".join(f"<li><b>{a}</b>{b}</li>" for a, b in [
        (t("You ask.", "您發問。", "質問する。"),
         t(" The question goes to the LLM server you picked, with the list of tools it may use and the conversation so far (trimmed to the model's budget).",
           "問題連同可用的工具清單和先前的對話（依模型的容量裁減）送到您選的 LLM 伺服器。",
           "質問は、使えるツールの一覧とそれまでの会話（モデルの容量に合わせて縮めたもの）と一緒に、選んだ LLM サーバーへ送られます。")),
        (t("The model asks for lookups.", "模型提出查詢。", "モデルが問い合わせを求める。"),
         t(" jt-glogarch runs each one against Graylog as you, checks its arguments against the tool's limits, and records it in the audit log.",
           "jt-glogarch 以您的身分向 Graylog 執行每一個查詢，檢查參數是否在工具的上限內，並寫入稽核記錄。",
           "jt-glogarch は各問い合わせをあなたとして Graylog に実行し、引数をツールの上限と照合して、監査ログに記録します。")),
        (t("Results go back as data.", "結果以資料的形式送回。", "結果はデータとして戻る。"),
         t(" They are wrapped so that text inside a log cannot pose as an instruction. A result too big for the model is kept and read page by page, never cut in half.",
           "結果會先包裝起來，讓記錄裡的文字無法偽裝成指令。太大的結果會保留下來分頁讀取，不會被截斷。",
           "結果は包んで渡すので、ログ中の文字列が指示になりすますことはできません。大きすぎる結果は保持してページごとに読み、途中で切りません。")),
        (t("Empty results are checked.", "查無結果會先檢查。", "空の結果は調べてから渡す。"),
         t(" When a lookup finds nothing, jt-glogarch tries a few cheap checks (unknown field, wrong case, the word is a value of another field) and hands the model the corrected query with its real count.",
           "查詢結果為 0 時，jt-glogarch 先做幾個簡單的檢查（欄位不存在、大小寫不對、這個字其實是另一個欄位的值），把修正後的查詢和它的實際筆數一起交給模型。",
           "結果が 0 件のとき、jt-glogarch は簡単な確認（フィールドがない、大文字小文字の違い、その単語が別フィールドの値）を行い、直したクエリと実際の件数をモデルに渡します。")),
        (t("The answer streams in.", "答案逐字顯示。", "回答が流れてくる。"),
         t(" It keeps running if you leave the page, and you can stop it. A reply cut off by its length is continued; a model that starts repeating itself is stopped and asked once more.",
           "離開頁面時仍會繼續作答，也可以隨時停止。因長度被截斷的回覆會自動接續；模型開始重複時會被中止並重問一次。",
           "ページを離れても続き、いつでも止められます。長さで切れた返答は続きを求め、同じことを繰り返し始めたモデルは止めてもう一度聞き直します。")),
    ]) + "</ol>"
    body = fig + f'<div class="two top"><div>{st}</div><div>{bigshot("ai_progress", t("While it works: each lookup with its time and result, and how long the answer has taken", "作答中：每一次查詢的耗時與結果，以及目前已花的時間", "作業中：各問い合わせの所要時間と結果、回答にかかっている時間"))}</div></div>'
    return section("how", t("How it works", "運作方式", "仕組み"),
                   t("The model never talks to Graylog itself. It asks jt-glogarch to run a tool, and jt-glogarch decides whether and how.",
                     "模型不會直接連 Graylog。它請 jt-glogarch 執行工具，由 jt-glogarch 決定能不能執行、怎麼執行。",
                     "モデルが直接 Graylog に話しかけることはありません。jt-glogarch にツールの実行を頼み、実行するか、どう実行するかは jt-glogarch が決めます。"),
                   body, alt=True)


# what each tool is for, in one line (the UI label comes from i18n.js)
TOOLS = [
    ("own", "stats", [
        ("count_messages", ("Exact number of messages for a query and time range", "某個查詢在時間範圍內的精確筆數", "クエリと時間範囲に一致する正確な件数")),
        ("top_values", ("The most common values of one field, with counts", "某個欄位最常出現的值與筆數", "1 つのフィールドで多い値とその件数")),
        ("aggregate", ("Group by 1 to 3 fields with counts, distinct counts, first and last time, sums, averages, percentiles; or by time", "依 1 到 3 個欄位分組，計算筆數、相異數、首次與最後出現時間、總和、平均、百分位數；或依時間分組", "1〜3 フィールドで分け、件数・異なり数・最初と最後の時刻・合計・平均・パーセンタイルを計算。時間ごとにも")),
        ("find_fields", ("Which fields the messages have, the exact values of state fields, and where a word appears", "記錄有哪些欄位、狀態類欄位的確切值，以及某個字出現在哪裡", "メッセージにあるフィールド、状態フィールドの正確な値、単語の出現場所")),
        ("sample_messages", ("A few of the newest matching messages, to read what they look like", "幾筆最新的符合記錄，用來看內容長什麼樣子", "一致する最新のメッセージ数件。中身の確認用")),
        ("summarize_messages", ("Up to 10,000 newest messages folded into patterns, each with a count", "最多 10,000 筆最新記錄歸納成樣式，各附筆數", "最新の最大 10,000 件をパターンにまとめ、それぞれの件数を付ける")),
        ("read_result", ("Reads more of a result that was too big to show at once", "分頁讀取一次放不下的結果", "一度に表示しきれない結果の続きを読む")),
    ]),
    ("own", "site", [
        ("list_security_incidents", ("Security incidents found by jt-glogarch's detections", "jt-glogarch 偵測到的資安事件", "jt-glogarch の検知によるセキュリティインシデント")),
        ("get_security_incident", ("One incident with its metrics, ATT&amp;CK techniques and Graylog query", "單一事件的指標、ATT&amp;CK 技術與 Graylog 查詢", "1 件のインシデントの指標、ATT&amp;CK 技術、Graylog クエリ")),
        ("list_security_cases", ("Investigations being worked on", "進行中的調查案件", "進行中の調査ケース")),
        ("get_security_case", ("One investigation with its incidents and timeline", "單一調查案件的事件與時間軸", "1 件の調査ケースのインシデントとタイムライン")),
        ("security_risk_ranking", ("Addresses and accounts ranked by risk, with how each point was counted", "依風險排序的位址與帳號，附上每一分的來由", "リスク順のアドレスとアカウント。各点数の根拠付き")),
        ("archive_status", ("How archiving is doing: coverage, gaps, jobs, disk", "歸檔狀況：涵蓋範圍、缺口、作業、磁碟空間", "アーカイブの状況：範囲、欠け、ジョブ、ディスク")),
    ]),
    ("mcpg", "gl", [
        ("list_fields", ("Fields Graylog knows", "Graylog 已知的欄位", "Graylog が知っているフィールド")),
        ("get_streams", ("Streams", "串流", "ストリーム")),
        ("list_inputs", ("Inputs", "Input", "Input")),
        ("list_index_sets", ("Index sets", "索引集", "インデックスセット")),
        ("list_indices", ("Indices", "索引", "インデックス")),
        ("get_system_info", ("Graylog version and node", "Graylog 版本與節點", "Graylog のバージョンとノード")),
        ("get_current_time", ("The current time, for relative ranges", "目前時間，用來換算相對時間", "相対時間の計算に使う現在時刻")),
    ]),
    ("mcpg", "health", [
        ("get_cluster_health", ("Cluster, journal and buffers", "叢集、journal 與緩衝區狀態", "クラスター、ジャーナル、バッファ")),
        ("get_node_metrics", ("Node metrics", "節點指標", "ノードのメトリクス")),
        ("list_indexer_failures", ("Messages OpenSearch refused to index", "OpenSearch 拒絕寫入的記錄", "OpenSearch が書き込みを拒んだメッセージ")),
        ("list_system_notifications", ("Graylog's own warnings", "Graylog 自己的警告", "Graylog 自身の警告")),
        ("find_silent_sources", ("Sources that stopped sending", "停止傳送記錄的來源", "ログを送らなくなった送信元")),
    ]),
    ("mcpg", "events", [
        ("list_event_definitions", ("Alert rules", "告警規則", "アラートルール")),
        ("get_event_definition", ("One alert rule", "單一告警規則", "1 つのアラートルール")),
        ("search_events", ("Alerts that fired, up to 31 days", "已觸發的告警，最長 31 天", "発報したアラート。最大 31 日")),
        ("get_event_source_messages", ("The messages behind an alert", "告警背後的記錄", "アラートの元になったメッセージ")),
        ("list_event_notifications", ("Notifications, without recipients or secrets", "通知設定，不含收件人與密鑰", "通知設定。宛先や秘密情報は含まない")),
    ]),
    ("mcpg", "dash", [
        ("list_dashboards", ("Dashboards", "看板", "ダッシュボード")),
        ("get_dashboard", ("One dashboard's widgets and queries", "單一看板的元件與查詢", "1 つのダッシュボードのウィジェットとクエリ")),
        ("list_content_packs", ("Content packs installed", "已安裝的內容套件", "インストール済みのコンテンツパック")),
        ("get_log_sample", ("A sample of messages", "記錄樣本", "メッセージのサンプル")),
        ("search_logs_paginated", ("Search messages page by page", "分頁搜尋記錄", "ページごとにメッセージを検索")),
        ("analyze_time_patterns", ("Messages over time", "記錄的時間分布", "時間ごとのメッセージ")),
        ("analyze_source_distribution", ("Messages per source", "各來源的記錄量", "送信元ごとのメッセージ")),
        ("analyze_field_distribution", ("Values of one field", "某個欄位的值分布", "1 つのフィールドの値")),
        ("get_log_statistics", ("Overview statistics", "總覽統計", "概要の統計")),
        ("get_log_level_analysis", ("Messages per log level", "各記錄等級的筆數", "ログレベルごとの件数")),
        ("analyze_error_patterns", ("Errors: counts, sources, common words and the newest ones",
                                    "錯誤：筆數、來源、常見字詞與最新幾筆", "エラーの件数、送信元、よく出る語、最新のもの")),
    ]),
]
GROUPS = {
    "stats": ("Counting and searching", "計數與搜尋", "件数と検索"),
    "site": ("jt-glogarch's own data", "jt-glogarch 自己的資料", "jt-glogarch 自身のデータ"),
    "gl": ("Graylog configuration", "Graylog 設定", "Graylog の設定"),
    "health": ("Graylog health", "Graylog 健康狀態", "Graylog の状態"),
    "events": ("Alerts and events", "告警與事件", "アラートとイベント"),
    "dash": ("Dashboards, packs and analysis", "看板、套件與分析", "ダッシュボード・パック・分析"),
}


def tools():
    names = _ui_tool_names()
    src = {"own": t("jt-glogarch", "jt-glogarch", "jt-glogarch", cls="srcb own"),
           "mcpg": t("mcp_graylog", "mcp_graylog", "mcp_graylog", cls="srcb mcpg")}
    rows = []
    for origin, grp, items in TOOLS:
        rows.append(f'<tr class="grp"><td colspan="3">{t(*GROUPS[grp])}</td></tr>')
        for name, use in items:
            label = names.get(name)
            if not label or not all(label):
                raise SystemExit(f"ai.py: tool {name} has no ai_tn_ label in all three languages of i18n.js")
            rows.append(f"<tr><td>{t(*label)}<br><code>{name}</code></td><td>{src[origin]}</td><td>{t(*use)}</td></tr>")
    head = (f'<tr><th>{t("Name in the page", "介面上的名稱", "画面での名前")}</th><th>{t("From", "來源", "提供元")}</th>'
            f'<th>{t("What it is for", "用途", "用途")}</th></tr>')
    table = f'<div class="tblwrap"><table class="vtbl tooltbl"><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table></div>'
    notes = ticks([
        t("<b>jt-glogarch tools</b> are written for exact answers: they use Graylog's aggregation API, or jt-glogarch's own database for incidents and archives.",
          "<b>jt-glogarch 工具</b>為精確回答而寫：使用 Graylog 的聚合 API，資安事件與歸檔則讀 jt-glogarch 自己的資料庫。",
          "<b>jt-glogarch のツール</b>は正確な回答のためのもので、Graylog の集計 API を使います。インシデントとアーカイブは jt-glogarch 自身の DB を読みます。"),
        t("<b>mcp_graylog</b> is Jason Tools' open-source Graylog MCP server, embedded unmodified. It covers Graylog's configuration, health, alerts and dashboards.",
          "<b>mcp_graylog</b> 是 Jason Tools 開源的 Graylog MCP 伺服器，原封不動內嵌，負責 Graylog 的設定、健康狀態、告警與看板。",
          "<b>mcp_graylog</b> は Jason Tools のオープンソース Graylog MCP サーバーで、改変せずに組み込んでいます。Graylog の設定・状態・アラート・ダッシュボードを扱います。"),
        t("Hover over a tool name in the chat to see its real name and where its data comes from.",
          "在對話中把滑鼠移到工具名稱上，可以看到工具原名與資料來源。",
          "会話の中でツール名にマウスを重ねると、本来の名前とデータの出どころが表示されます。"),
        t("<b>Web search, when turned on.</b> <code>web_search</code> looks up what the logs cannot tell, such as a CVE newer than the model, through your own mcp_searxng server. The answer names the pages it used, and a search text with an internal address, an internal host name or a blocked word is refused before it is sent.",
          "<b>網路搜尋（開啟時）。</b><code>web_search</code> 透過您自己的 mcp_searxng 伺服器，查詢記錄無法回答的內容，例如比模型更新的 CVE。回答會列出參考的網頁；含內部位址、內部主機名稱或封鎖字詞的搜尋文字，會在送出前被拒絕。",
          "<b>Web 検索（有効時）。</b><code>web_search</code> はご自身の mcp_searxng サーバーを通じて、ログではわからないこと（モデルより新しい CVE など）を調べます。回答には参照したページを示し、内部アドレス・内部ホスト名・ブロック語を含む検索文は送信前に拒否します。"),
        t("<b>Vulnerability records, when turned on.</b> <code>cve_lookup</code> reads a CVE id's official records from NVD, CISA's Known Exploited Vulnerabilities catalog and Microsoft's Security Update Guide: score, affected products and fixed builds, and whether it is exploited in the wild. Only the CVE id is sent.",
          "<b>弱點紀錄（開啟時）。</b><code>cve_lookup</code> 從 NVD、CISA 已知遭利用弱點目錄與微軟安全性更新指南讀取 CVE 編號的官方紀錄：分數、受影響產品與修正版本，以及是否已遭實際利用。只會送出 CVE 編號。",
          "<b>脆弱性の記録（有効時）。</b><code>cve_lookup</code> は NVD、CISA の既知の悪用された脆弱性カタログ、Microsoft のセキュリティ更新プログラム ガイドから CVE 番号の公式記録（スコア、影響を受ける製品と修正ビルド、実際に悪用されているか）を読みます。送信するのは CVE 番号だけです。"),
        t("There are no write tools. A model with a small context gets only the core set (counting, fields, incidents, cluster health, alerts).",
          "沒有任何寫入工具。上下文較小的模型只會拿到核心工具（計數、欄位、資安事件、叢集狀態、告警）。",
          "書き込みツールはありません。コンテキストの小さいモデルには中核のツール（件数、フィールド、インシデント、クラスター状態、アラート）だけを渡します。"),
    ])
    return section("tools", t("The tools the model can use", "模型可用的工具", "モデルが使えるツール"),
                   t("Two groups: tools written in jt-glogarch, and the embedded mcp_graylog. The page shows each one by the name below.",
                     "分成兩組：jt-glogarch 自己寫的工具，以及內嵌的 mcp_graylog。對話頁上以下列名稱顯示。",
                     "2 つのグループがあります。jt-glogarch で書いたツールと、組み込みの mcp_graylog です。会話ページでは下の名前で表示します。"),
                   notes + table)


def setup():
    st = '<ol class="flow vlist">' + "".join(f"<li><b>{a}</b><span>{b.strip()}</span></li>" for a, b in [
        (t("Turn it on.", "開啟。", "有効にする。"),
         t(" Open the AI chat page, then <i>AI settings</i>, and tick <i>Turn on AI chat</i>.",
           "開啟智慧問答頁，按「AI 設定」，勾選「開啟智慧問答」。",
           "AI チャットのページで「AI の設定」を開き、「AI チャットを有効にする」にチェックします。")),
        (t("Add an LLM server.", "新增 LLM 伺服器。", "LLM サーバーを追加する。"),
         t(" OpenAI-compatible: the server's URL (ending in <code>/v1</code> for llama.cpp, vLLM, LM Studio, Ollama; OpenAI or Google Gemini work too, see the FAQ), an API key if it needs one, then pick the model from the list it returns. Claude API: an Anthropic key and a model. For a server you run, leave the context length at 0 and jt-glogarch asks the server. Test shows the server's real context length next to what AI chat needs; when it is too small it says whether to change the server (and which setting) or this page.",
           "OpenAI 相容：填入伺服器的網址（llama.cpp、vLLM、LM Studio、Ollama 以 <code>/v1</code> 結尾；也可以是 OpenAI 或 Google Gemini，見常見問題），需要時填 API 金鑰，再從伺服器回傳的清單選模型。Claude API：填 Anthropic 金鑰並選模型。自架伺服器的上下文長度保留 0，jt-glogarch 會向伺服器查詢。按「測試連線」會列出伺服器實際的上下文長度與智慧問答需要的長度；長度不足時會說明要改伺服器（以及哪項設定）還是本頁。",
           "OpenAI 互換：サーバーの URL（llama.cpp、vLLM、LM Studio、Ollama は <code>/v1</code> で終わる。OpenAI や Google Gemini も使えます。よくある質問を参照）、必要なら API キーを入れ、サーバーが返す一覧からモデルを選びます。Claude API：Anthropic のキーとモデル。自分で動かすサーバーならコンテキスト長を 0 のままにすると jt-glogarch がサーバーに問い合わせます。「接続テスト」でサーバーの実際のコンテキスト長と AI チャットに必要な長さを表示し、足りないときはサーバー（とその設定項目）とこのページのどちらを変えるべきかを示します。")),
        (t("Set the limits.", "設定上限。", "上限を決める。"),
         t(" Tool rounds per question, the longest time range for tools that pull messages (24 hours by default; aggregations may cover 31 days), daily and monthly token limits for the site, per user and per server, and how long conversations are kept.",
           "每個問題的工具呼叫輪數、拉取記錄的最長時間範圍（預設 24 小時，聚合可到 31 天）、全站、每位使用者與每台伺服器的每日與每月 token 上限，以及對話保留天數。",
           "質問ごとのツール呼び出し回数、メッセージを取得するツールの最長時間範囲（既定 24 時間、集計は 31 日まで）、サイト・ユーザー・サーバーごとの日次と月次のトークン上限、会話の保持日数。")),
        (t("Sign in with a Graylog account.", "以 Graylog 帳號登入。", "Graylog アカウントでサインインする。"),
         t(" The chat queries Graylog as the person asking. A Graylog login carries that identity; the local <code>localadmin</code> account is asked to sign in to Graylog on the page first.",
           "智慧問答以發問者的身分查詢 Graylog。用 Graylog 帳號登入就帶有這個身分；本機的 <code>localadmin</code> 帳號會被要求先在頁面上登入 Graylog。",
           "AI チャットは質問した人として Graylog を調べます。Graylog アカウントでのログインにはその身元が付きます。ローカルの <code>localadmin</code> は、まずページで Graylog にサインインするよう求められます。")),
        (t("Optional.", "選用。", "任意。"),
         t(" Allow an LLM outside your network (off by default, audited), turn on the MCP endpoint for external AI tools, AI analysis of security incidents, and the look of the summary PDF.",
           "允許使用內網以外的 LLM（預設關閉，會記入稽核）、為外部 AI 工具開啟 MCP 端點、資安事件 AI 分析，以及摘要 PDF 的外觀。",
           "社外の LLM を許可（既定はオフ、監査に記録）、外部 AI ツール向けの MCP エンドポイント、インシデントの AI 分析、要約 PDF の見た目。")),
    ]) + "</ol>"
    shots = pair(bigshot("ai_settings", t("AI settings, grouped; each group folds", "AI 設定分組顯示，每組可收合", "AI の設定はグループごとに折りたためます")),
                 bigshot("ai_llm", t("LLM servers: several at once, context length read from the server", "LLM 伺服器：可設多台，上下文長度向伺服器查詢", "LLM サーバー：複数設定でき、コンテキスト長はサーバーから取得")))
    req = ticks([
        t("A Graylog 6.x or 7.x server already configured in jt-glogarch", "jt-glogarch 已設定好 Graylog 6.x 或 7.x 伺服器", "jt-glogarch に設定済みの Graylog 6.x または 7.x"),
        t("An LLM server that supports tool calls (function calling). Measured with Qwen running on the strata framework, 262,144-token context (GPU under Models and limits)",
          "支援工具呼叫（function calling）的 LLM 伺服器。實測環境為以 strata 框架運作的 Qwen，上下文 262,144 tokens（GPU 見「模型與限制」）",
          "ツール呼び出し（function calling）に対応した LLM サーバー。strata フレームワークで動く Qwen、コンテキスト 262,144 トークンで実測（GPU は「モデルと制約」を参照）"),
        t("Signing in requires a Graylog role allowed by <code>web.allowed_graylog_roles</code> (Admin by default)",
          "登入需要 <code>web.allowed_graylog_roles</code> 允許的 Graylog 角色（預設為 Admin）",
          "サインインには <code>web.allowed_graylog_roles</code> で許可された Graylog ロールが必要です（既定は Admin）"),
    ])
    # five cards in a half column left one alone and the requirements floating: the steps read top to bottom,
    # the requirements beside them
    body = (f'<div class="two top setup-grid"><div>{st}</div>'
            f'<div class="reccard"><h3>{t("You need", "需要準備", "必要なもの")}</h3>{req}</div></div>' + shots)
    return section("setup", t("Setting it up", "開始使用", "設定のしかた"),
                   t("Five steps, all on the AI chat page.", "五個步驟，都在智慧問答頁完成。", "5 つの手順で、すべて AI チャットのページで行います。"), body, alt=True)


def ask():
    good = ticks([
        t("<b>Say the time.</b> “in the last 24 hours”, “yesterday 09:00 to 12:00”. Without one, the model picks a short range.",
          "<b>說明時間。</b>「過去 24 小時」「昨天 09:00 到 12:00」。沒說的話，模型會選較短的範圍。",
          "<b>時間を書く。</b>「過去 24 時間」「昨日 9:00〜12:00」。書かないとモデルは短い範囲を選びます。"),
        t("<b>Name the source.</b> A host, a device, a product: “the firewall fw1”, “AdGuard on dns-01”.",
          "<b>指出來源。</b>主機、設備或產品：「防火牆 fw1」「dns-01 上的 AdGuard」。",
          "<b>送信元を挙げる。</b>ホスト、機器、製品：「ファイアウォール fw1」「dns-01 の AdGuard」。"),
        t("<b>Say the shape you want.</b> “top 10 with counts”, “per hour”, “as a table”, “draw a timeline”, “make an HTML dashboard”.",
          "<b>說明想要的形式。</b>「前 10 名附筆數」「每小時」「用表格」「畫時間軸」「做成 HTML 看板」。",
          "<b>欲しい形を書く。</b>「上位 10 件と件数」「1 時間ごと」「表で」「タイムラインを描いて」「HTML ダッシュボードにして」。"),
        t("<b>Follow up.</b> The conversation is kept, so “now only the blocked ones” works. Under the last answer are 2 or 3 suggested next questions; one click asks them.",
          "<b>接著問。</b>對話會保留，所以「只看被擋下的」這種追問可以直接問。最後一則答案下方有 2 到 3 個建議的下一個問題，點一下就會詢問。",
          "<b>続けて聞く。</b>会話は保持されるので「ブロックされたものだけ」のような追加の質問が通じます。最後の回答の下に次の質問の候補が 2〜3 個あり、クリックで質問します。"),
        t("<b>Draw it.</b> Under the last answer, besides the suggested questions, are up to three requests to draw the result as a chart, each a different kind (heatmap, scatter, links, percentiles, this period against the last). One click asks it.",
          "<b>畫成圖表。</b>最後一則回答下方除了建議的追問，還有最多 3 個把結果畫成圖表的提示詞，每個是不同圖種（熱力圖、散佈圖、關係圖、百分位、本期對前期）。點一下就會送出。",
          "<b>グラフにする。</b>最後の回答の下には次の質問の候補のほか、結果をグラフにする依頼が最大 3 つ、それぞれ別の種類（ヒートマップ、散布図、関係図、パーセンタイル、前期との比較）で出ます。クリックで質問します。"),
    ])
    ex = [
        ("Which sources failed to log in most in the last 24 hours, and which accounts did they try?",
         "過去 24 小時哪些來源登入失敗最多？各嘗試了哪些帳號？",
         "過去 24 時間でログイン失敗が多い送信元は？それぞれどのアカウントを試した？"),
        ("What did AdGuard block today? Top 20 domains with counts.",
         "AdGuard 今天擋了哪些網站？列出前 20 個網域與次數。",
         "AdGuard が今日ブロックしたサイトは？上位 20 ドメインと件数。"),
        ("Compare messages per hour from each firewall over the last 3 days.",
         "比較過去 3 天每台防火牆每小時的記錄量。",
         "過去 3 日間、ファイアウォールごとの 1 時間あたりのメッセージ数を比べて。"),
        ("Did any source stop sending logs this week?", "這週有沒有哪個來源停止送記錄？", "今週、ログを送らなくなった送信元はある？"),
        ("Is Graylog healthy? Journal, buffers, indexer failures.", "Graylog 目前狀態正常嗎？看 journal、緩衝區與索引失敗。",
         "Graylog は正常？ジャーナル、バッファ、インデックスの失敗を見て。"),
        ("Summarise the open high-severity incidents and what to check first.", "整理目前未結案的高風險資安事件，以及應該先查什麼。",
         "未解決の重大度高のインシデントをまとめ、最初に確認すべきことを挙げて。"),
        ("Make an HTML dashboard of web attacks by site and status code, last 7 days.", "把過去 7 天各網站的網頁攻擊依狀態碼做成 HTML 看板。",
         "過去 7 日間の Web 攻撃をサイトとステータスコード別に HTML ダッシュボードにして。"),
        ("Draw a timeline of what 192.0.2.10 did yesterday.", "畫出 192.0.2.10 昨天做了哪些事的時間軸。", "192.0.2.10 が昨日したことをタイムラインにして。"),
    ]
    exl = '<ul class="qlist">' + "".join(f"<li>{t(*q)}</li>" for q in ex) + "</ul>"
    ctl = ticks([
        t("<b>LLM picker</b> beside the input: which server answers (remembered in your browser). A label says whether log data stays inside your network.",
          "輸入框旁的 <b>LLM 選單</b>：選擇由哪台伺服器回答（記在這個瀏覽器）。標籤會說明記錄資料是否留在內網。",
          "入力欄の横の <b>LLM 選択</b>：どのサーバーが答えるか（ブラウザに記憶）。ログデータが社内に留まるかをラベルで示します。"),
        t("<b>Show thinking</b>: shows a reasoning model's thinking while it works; folded otherwise, one click opens it.",
          "<b>顯示思考過程</b>：推理模型作答時顯示它的思考；關閉時預設折起，點一下展開。",
          "<b>思考過程を表示</b>：推論モデルの考えを作業中に表示します。オフでも折りたたんで残り、クリックで開きます。"),
        t("<b>Stop</b>, <b>answer again</b>, <b>edit and ask again</b>. An answer keeps running when you leave the page; come back and it is there.",
          "<b>停止</b>、<b>重新回答</b>、<b>編輯後再問一次</b>。離開頁面時答案仍在進行，回來就看得到。",
          "<b>停止</b>、<b>もう一度回答</b>、<b>編集してもう一度質問</b>。ページを離れても回答は続き、戻れば表示されます。"),
        t("<b>Prompt ideas</b>: the light-bulb button left of Send opens common questions by topic and tips on asking; a click puts one in the box to adjust before sending.",
          "<b>問題範例</b>：送出鈕左邊的燈泡按鈕會開啟依主題分類的常用問題與寫問題的訣竅；點一下會帶進輸入框，可以先修改再送出。",
          "<b>質問の例</b>：送信ボタンの左の電球ボタンで、テーマ別のよく使う質問と質問のコツを開きます。クリックすると入力欄に入り、直してから送れます。"),
        t("When the model server is busy with someone else, the page says it is waiting for the server instead of looking stuck.",
          "模型伺服器正在處理其他人的請求時，頁面會顯示正在等候伺服器，不會看起來像卡住。",
          "モデルサーバーが他の人の処理中なら、止まって見えないよう「サーバー待ち」と表示します。"),
    ])
    # one long column beside a short one: two lists of five side by side,
    # then the examples in two columns and the suggested-questions picture (cropped to them) full width
    exl = exl.replace('<ul class="qlist">', '<ul class="qlist cols">')
    body = (f'<div class="two top"><div><h3>{t("Questions that work well", "好問題的寫法", "うまくいく質問")}</h3>{good}</div>'
            f'<div><h3>{t("Controls", "操作", "操作")}</h3>{ctl}</div></div>'
            f'<h3 class="ex-h">{t("Examples", "範例", "例")}</h3>{exl}'
            + bigshot("ai_followups", t("Under the last answer: suggested next questions, then chart ideas, each a different kind",
                                        "最後一則回答下方：建議的追問，以及不同圖種的畫圖提示詞",
                                        "最後の回答の下：次の質問の候補と、種類の違うグラフの提案"))
            + bigshot("ai_tips", t("Prompt ideas: common questions by topic and tips on asking; a click fills the box without sending",
                                   "問題範例：依主題分類的常用問題與寫問題的訣竅，點一下會帶進輸入框、不直接送出",
                                   "質問の例：テーマ別のよく使う質問と質問のコツ。クリックで入力欄に入り、すぐには送信しません")))
    return section("ask", t("How to ask", "怎麼問", "質問のしかた"),
                   t("Any language works; the answer comes back in the language you asked in.", "用任何語言都可以，答案會用您發問的語言回覆。",
                     "どの言語でも質問でき、回答は質問した言語で返ります。"), body)


def read():
    left = ticks([
        t("<b>Lookups</b> under each answer: the tool (by the name in the table above), its query, the absolute time range, how many records or rows, and how long it took.",
          "每則答案下方的<b>查詢清單</b>：工具（名稱同上表）、查詢、絕對時間範圍、筆數或列數，以及花費時間。",
          "各回答の下の<b>問い合わせ一覧</b>：ツール（上の表の名前）、クエリ、絶対時間の範囲、件数や行数、所要時間。"),
        t("<b>Open in Graylog</b> runs the same query over the same range in Graylog's search, so you can check any number yourself. <b>Copy query</b> copies it.",
          "<b>在 Graylog 開啟</b>會在 Graylog 搜尋頁以同樣的查詢與時間範圍搜尋，任何數字都能自己核對。<b>複製查詢</b>可複製查詢。",
          "<b>Graylog で開く</b>は同じクエリと範囲で Graylog の検索を開くので、どの数字も自分で確かめられます。<b>クエリをコピー</b>でコピーできます。"),
        t("<b>Check the conditions.</b> A smaller model can drop a condition from a query. If a query lacks something you asked for, ask again or say which condition is missing.",
          "<b>確認條件。</b>較小的模型可能會在查詢中漏掉條件。若查詢少了您要求的條件，請重問，或直接指出缺了哪個條件。",
          "<b>条件を確かめる。</b>小さなモデルはクエリの条件を落とすことがあります。頼んだ条件が欠けていれば、聞き直すか、足りない条件を伝えてください。"),
        t("<b>Tables</b> copy straight into a spreadsheet; a table with a time column also gets a timeline drawn beside it.",
          "<b>表格</b>可直接複製貼到試算表；含時間欄的表格旁邊會畫出時間軸。",
          "<b>表</b>はそのまま表計算ソフトに貼れます。時刻の列がある表には横にタイムラインを描きます。"),
        t("<b>Figures are checked.</b> Numbers and addresses in an answer that appear in no query result, or an answer written without querying Graylog, are listed under it. A listed figure may be the model's own sum or rounding: check it with the query list.",
          "<b>數值會被核對。</b>回答中在任何查詢結果都找不到的數字與位址，或沒有查詢 Graylog 就寫出的回答，會列在回答下方。被列出的值可能是模型自行加總或四捨五入的結果，請用查詢清單核對。",
          "<b>数値を確認します。</b>どの検索結果にも見つからない回答中の数字やアドレス、または Graylog を検索せずに書かれた回答は、その下に表示します。表示された値はモデル自身の合計や丸めの場合もあるので、問い合わせ一覧で確かめてください。"),
        t("An answer cut short by the model's length limit is marked as such, never passed off as complete.",
          "因模型長度上限而沒寫完的答案會標示出來，不會當成完整答案。",
          "モデルの長さ上限で途中までの回答はその旨を表示し、完全な回答として扱いません。"),
    ])
    why = (f'<div class="reccard"><h3>{t("When a lookup finds nothing", "查詢結果為 0 時", "問い合わせが 0 件のとき")}</h3>'
           + t("In Graylog only <code>message</code>, <code>full_message</code> and <code>source</code> are matched word by word, ignoring case. Every other field must match its whole value, case included: measured on one site, <code>action:blocked</code> found 0 and <code>action:Blocked</code> 35,544 in a day. jt-glogarch checks an empty result before the model reads it and hands over the corrected query with its real count, so the model does not report “no records” when there are thousands.",
               "Graylog 只有 <code>message</code>、<code>full_message</code> 與 <code>source</code> 是逐字比對、不分大小寫；其他欄位必須整個值相符，而且分大小寫。在某個站台實測，一天內 <code>action:blocked</code> 為 0 筆，<code>action:Blocked</code> 有 35,544 筆。jt-glogarch 會在模型讀到之前檢查查無結果的查詢，把修正後的查詢和實際筆數交給模型，避免明明有上萬筆，卻回答「沒有記錄」。",
               "Graylog で単語ごとに大文字小文字を区別せず照合するのは <code>message</code>、<code>full_message</code>、<code>source</code> だけです。他のフィールドは値全体が大文字小文字まで一致する必要があります。あるサイトでの実測では、1 日で <code>action:blocked</code> は 0 件、<code>action:Blocked</code> は 35,544 件でした。jt-glogarch は空の結果をモデルが読む前に調べ、直したクエリと実際の件数を渡すので、何万件もあるのに「記録なし」と答えることを防ぎます。", tag="p")
           + "</div>")
    body = (f'<div class="two top"><div>{left}</div><div>{why}</div></div>'
            + bigshot("ai_calls", t("The lookups behind an answer: Find fields checks how the site writes “blocked” before anything is counted, and each query opens in Graylog",
                                    "答案背後的查詢：計數之前先用「找出欄位」確認本站怎麼記錄「擋下」，每一筆查詢都能在 Graylog 開啟",
                                    "回答の裏の問い合わせ：数える前に「フィールドを探す」でこのサイトが「ブロック」をどう記録しているかを確かめ、どのクエリも Graylog で開けます")))
    return section("read", t("Reading an answer", "看懂答案", "回答の読み方"),
                   t("The numbers come from Graylog, and every one of them can be checked there.", "數字都來自 Graylog，每一個都能回到 Graylog 核對。",
                     "数字はすべて Graylog から来ており、どれも Graylog で確かめられます。"), body, alt=True)


VIDEO_TITLES = {
    "trail": ("One user's trail across systems", "跨系統的人員行為軌跡", "システムをまたぐ人物の行動"),
    "pve": ("PVE cluster troubleshooting", "PVE 叢集故障查修", "PVE クラスタの障害調査"),
    "mail": ("Mail troubleshooting", "郵件問題查修", "メールの障害調査"),
    "intrusion": ("Investigating an intrusion", "入侵事件調查", "侵入事件の調査"),
    "outage": ("Tracing a service outage", "服務中斷排查", "サービス停止の調査"),
    "hardware": ("Hardware faults and OOM", "硬體與 OOM 異常", "ハードウェア障害と OOM"),
    "accounts": ("Account security audit", "帳號安全稽核", "アカウントのセキュリティ監査"),
    "network": ("Spotting a network scan", "網路掃描偵測", "ネットワークスキャンの検知"),
    "egress": ("Late-night outbound traffic spike", "深夜對外流量異常", "深夜の外向き通信の急増"),
}


def videos():
    """Demo videos on YouTube, ids in scripts/pages/videos.json; nothing until an id is filled in."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "videos.json"), encoding="utf-8") as fh:
            items = [v for v in json.load(fh).get("videos", []) if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", v.get("en") or "")]
    except (OSError, ValueError):
        items = []
    if not items:
        return ""
    cards = []
    for v in items:
        en, zh, ja = VIDEO_TITLES.get(v["key"], (v["key"],) * 3)
        zid = v.get("zh-TW") if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", v.get("zh-TW") or "") else ""
        cards.append(f'<div class="outcard"><h3>{t(en, zh, ja)}</h3><div class="yt"><iframe loading="lazy" title="{en}" '
                     f'data-yt-en="{v["en"]}"{f" data-yt-zh={chr(34)}{zid}{chr(34)}" if zid else ""} '
                     f'referrerpolicy="strict-origin-when-cross-origin" allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div></div>')
    return section("videos", t("Demo videos", "示範影片", "デモ動画"),
                   t("Real questions on invented demo data: what was asked, what Graylog was asked, and the answer.",
                     "以虛構的示範資料實際發問：問了什麼、向 Graylog 查了什麼，以及得到的答案。",
                     "架空のデモデータで実際に質問：何を聞き、Graylog に何を問い合わせ、どう答えたか。"),
                   f'<div class="outcards">{"".join(cards)}</div>', alt=True)


def people():
    ident = ticks([
        t("<b>One person, every name.</b> A person is <code>jason</code> in LDAP, <code>jason@example.com</code> in mail, <code>EXAMPLE\\jason</code> in Windows and only a UUID in Nextcloud. jt-glogarch learns this from your own logs and searches all of them when the model searches one.",
          "<b>一個人，所有名稱。</b>同一個人在 LDAP 是 <code>jason</code>、郵件是 <code>jason@example.com</code>、Windows 是 <code>EXAMPLE\\jason</code>，在 Nextcloud 只是一串 UUID。jt-glogarch 從您自己的記錄學到這些對應，模型查其中一個時會一起查全部。",
          "<b>1 人のすべての名前。</b>同じ人が LDAP では <code>jason</code>、メールでは <code>jason@example.com</code>、Windows では <code>EXAMPLE\\jason</code>、Nextcloud では UUID だけ、ということがあります。jt-glogarch は自分のログからこの対応を学び、モデルがひとつを検索するとすべてを検索します。"),
        t("<b>Read from your setup, not guessed.</b> Fields are found by name in each product's convention; a UUID and its display name are linked only where your own pipeline rules look one up from the other. Fields that merely appear together, such as who acted and who it was done to, are never merged.",
          "<b>從您的設定讀出，不是猜的。</b>依各產品的欄位命名找出代表人的欄位；UUID 與顯示名稱只在您自己的管線規則有用 lookup 對應時才連起來。只是同時出現的欄位（例如操作者與被操作者）不會被合併。",
          "<b>推測ではなく設定から読み取ります。</b>各製品の命名規則で人を表すフィールドを見つけ、UUID と表示名はご自身のパイプラインルールが lookup で対応付けている場合だけつなぎます。操作した人と操作された人のように同時に現れるだけのフィールドは結び付けません。"),
        t("<b>Never a namesake.</b> <code>jason</code> does not match <code>jason2</code>, a <code>jason</code> at another company's domain, or a mail bounce address. Each step shows the names it added, and Security → Identities lets you confirm, reject or add names.",
          "<b>不會混進同名的人。</b><code>jason</code> 不會比對到 <code>jason2</code>、其他公司網域的 <code>jason</code> 或郵件退信位址。每個查詢步驟都列出加入了哪些名稱，也可以在「資安事件 → 身分對照」確認、拒絕或補上名稱。",
          "<b>同名の別人は含めません。</b><code>jason</code> は <code>jason2</code>、他社ドメインの <code>jason</code>、メールのバウンスアドレスには一致しません。各ステップに追加した名前を表示し、「セキュリティ → ID 対応」で確認・拒否・追加ができます。"),
    ])
    hosts = ticks([
        t("<b>jt-ipam, when connected.</b> An internal address in a log becomes a host: its name, owner, switch port and whether it can be reached from the internet. Ask “which computer is 10.0.20.55 and where is it?” and the answer comes from jt-ipam.",
          "<b>連接 jt-ipam 時。</b>記錄中的內網位址會對應到主機：名稱、負責人、交換器埠，以及是否可從網際網路連到。直接問「10.0.20.55 是哪台電腦、在哪裡？」，答案就來自 jt-ipam。",
          "<b>jt-ipam に接続しているとき。</b>ログ中の内部アドレスがホストになります：名前、担当者、スイッチポート、インターネットから到達できるか。「10.0.20.55 はどのコンピューターで、どこにありますか？」と聞けば jt-ipam から答えます。"),
        t("<b>Your own networks.</b> jt-ipam's subnets, your own public ranges included, count as internal in incidents; incidents name the host and the person behind an account.",
          "<b>自己的網段。</b>jt-ipam 的網段（包括自有的公有 IP 段）在資安事件中視為內部；事件也會標出主機，以及帳號背後是哪個人。",
          "<b>自社のネットワーク。</b>jt-ipam のサブネット（自社のパブリック範囲を含む）はインシデントで内部として扱い、ホストやアカウントの背後の人物も表示します。"),
        t("<b>Read-only and off by default.</b> A key that can change data in jt-ipam is refused, and jt-ipam data is not sent to an LLM outside your network unless you allow it.",
          "<b>唯讀，預設關閉。</b>可以異動 jt-ipam 資料的金鑰會被拒絕；除非您允許，jt-ipam 的資料不會送給內部網路以外的 LLM。",
          "<b>読み取り専用で既定は無効。</b>jt-ipam のデータを変更できるキーは拒否し、許可しない限り jt-ipam のデータを社外の LLM に送りません。"),
        t("<b>AI chat for more people.</b> Graylog roles or users can be allowed AI chat only: they see that page, search with their own Graylog account and get only what Graylog lets them read.",
          "<b>讓更多人使用智慧問答。</b>可以指定 Graylog 角色或帳號只能使用智慧問答：他們只看得到這一頁，用自己的 Graylog 帳號查詢，只取得 Graylog 允許他們讀取的資料。",
          "<b>より多くの人に AI チャットを。</b>Graylog のロールやユーザーを AI チャット専用にできます。そのページだけが表示され、自分の Graylog アカウントで検索し、Graylog が許可したデータだけを得ます。"),
    ])
    body = (f'<div class="two top"><div><h3>{t("One person across systems", "跨系統的同一個人", "システムをまたぐ同じ人")}</h3>{ident}</div>'
            f'<div><h3>{t("Who an address is", "位址是誰", "アドレスの持ち主")}</h3>{hosts}</div></div>'
            + bigshot("ai_identity", t("Security → Identities: one name tried, every name found (a Nextcloud UUID through the site's own lookup), the fields per input, and a suggestion to confirm",
                                       "資安事件 → 身分對照：試查一個名稱就列出所有名稱（Nextcloud 的 UUID 透過本站自己的 lookup 對應），各來源的身分欄位，以及待確認的建議",
                                       "セキュリティ → ID 対応：ひとつの名前ですべての名前を表示（Nextcloud の UUID はサイト自身の lookup で対応）、入力ごとの ID フィールド、確認待ちの候補")))
    return section("people", t("People and hosts", "人員與主機", "人とホスト"),
                   t("Following one person's trail across systems, and turning internal addresses into hosts.",
                     "跨系統追蹤同一個人的行為軌跡，並把內網位址對應到主機。",
                     "システムをまたいで 1 人の行動を追い、内部アドレスをホストに結び付けます。"), body)


def outputs():
    items = [
        ("ai_dashboard", t("A Graylog dashboard", "Graylog 看板", "Graylog ダッシュボード"),
         t("<i>Create a Graylog dashboard</i> under an answer lists the lookups that make charts. Pick them, the chart type and a time range; jt-glogarch creates a real dashboard in Graylog, as you. The widgets are live Graylog queries, not pictures. Only you can see it until you share it in Graylog.",
           "答案下方的「建立 Graylog 看板」會列出可做成圖表的查詢。勾選查詢、圖表類型與時間範圍後，jt-glogarch 以您的身分在 Graylog 建立真正的看板。元件是即時的 Graylog 查詢，不是圖片。在 Graylog 分享之前只有您看得到。",
           "回答の下の「Graylog ダッシュボードを作成」は、グラフにできる問い合わせを並べます。問い合わせ、グラフの種類、時間範囲を選ぶと、jt-glogarch があなたとして Graylog に本物のダッシュボードを作ります。ウィジェットは画像ではなく Graylog のライブなクエリです。Graylog で共有するまであなたにしか見えません。")),
        ("ai_summary_pdf", t("A summary PDF", "摘要 PDF", "要約 PDF"),
         t("From the conversation header: a PDF report with the findings, conclusions and limits in the report's own words, and charts that are queried from Graylog again, so they agree with the dashboard. Numbers in the text that do not appear in the conversation or in the re-run results are flagged.",
           "從對話標題列產生 PDF 報告：包含發現、結論與限制，圖表會重新向 Graylog 查詢，所以和看板一致。內文中的數字若不在對話或重新查詢的結果裡，會被標示出來。",
           "会話のヘッダーから PDF レポートを作ります。発見、結論、制約を書き、グラフは Graylog に問い直すのでダッシュボードと一致します。本文の数字が会話にも再実行の結果にもなければ印を付けます。")),
        ("ai_preview", t("HTML pages and diagrams", "HTML 網頁與圖表", "HTML ページと図"),
         t("Ask for an HTML dashboard or a Mermaid diagram and it opens beside the chat while it is being written. The preview runs in a sandbox: it cannot reach the network, jt-glogarch or your cookies.",
           "要求 HTML 看板或 Mermaid 圖時，撰寫過程中就會在對話旁開啟預覽。預覽在沙箱中執行，無法連網，也無法讀取 jt-glogarch 或您的 cookie。",
           "HTML ダッシュボードや Mermaid 図を頼むと、書いている途中から会話の横に表示されます。プレビューはサンドボックスで動き、ネットワークにも jt-glogarch にも Cookie にも届きません。")),
        ("ai_case", t("An investigation case", "調查案件", "調査ケース"),
         t("<i>Save as an investigation case</i> creates an investigation with the conversation, each page or diagram the model drew, the lookups, the summary PDFs, and the matching logs of every lookup saved as compressed JSON with a SHA-256 checksum. A lookup the model ran twice is saved once.",
           "「轉存為調查案件」會建立一個調查案件，內含這段對話、模型畫的每個網頁或圖表、所有查詢、摘要 PDF，以及每個查詢相符的記錄（存成壓縮的 JSON，附 SHA-256 校驗）。模型重複執行的同一個查詢只存一份。",
           "「調査案件として保存」は調査ケースを作り、会話、モデルが描いた各ページや図、問い合わせ、要約 PDF、各問い合わせに一致するログ（SHA-256 付きの圧縮 JSON）を収めます。モデルが二度実行した同じ問い合わせは一度だけ保存します。")),
    ]
    wide = {"ai_dashboard", "ai_summary_pdf"}       # composites of two pictures / four pages: full width
    # a short text beside a tall picture left most of the row empty: the two
    # narrow items are now cards side by side, text above the picture
    blocks = "".join(f'<div class="outrow wide"><div><h3>{h}</h3><p>{b}</p></div>{bigshot(n, h)}</div>'
                     for n, h, b in items if n in wide)
    blocks += ('<div class="outcards">' + "".join(f'<div class="outcard"><h3>{h}</h3><p>{b}</p>{bigshot(n, h)}</div>'
                                                  for n, h, b in items if n not in wide) + '</div>')
    extra = ticks([
        t("<b>More actions</b>: a block list of the outside addresses an answer names (FortiGate, pfSense/OPNsense, text or CSV; a file only, nothing is sent to a firewall), a Graylog saved search, the conclusion sent to colleagues, and the same search compared with the day, week or four weeks before.",
          "<b>更多操作</b>：把回答提到的外部位址存成封鎖清單（FortiGate、pfSense/OPNsense、純文字或 CSV，只產生檔案，不會連線到防火牆）、存成 Graylog 已存搜尋、把結論傳送給同事，或與前一天、前一週、四週前比較。",
          "<b>その他の操作</b>：回答に出てきた外部アドレスのブロックリスト（FortiGate、pfSense/OPNsense、テキスト、CSV。ファイルを作るだけで、ファイアウォールには送りません）、Graylog の保存済み検索、結論の同僚への送信、前日・前週・4 週間前との比較。"),
        t("<b>Shift handover</b>: one summary of your own conversations of the last 8 to 72 hours.",
          "<b>值班交接</b>：把自己最近 8 至 72 小時的對話整理成一份交接。",
          "<b>引き継ぎ</b>：自分の直近 8〜72 時間の会話を 1 つにまとめます。"),
        t("<b>Download as Markdown</b>: the whole conversation, with the lookups.", "<b>下載為 Markdown</b>：整段對話，含查詢清單。",
          "<b>Markdown でダウンロード</b>：問い合わせを含む会話全体。"),
        t("<b>Copy</b> an answer, a code block or a table.", "可<b>複製</b>答案、程式碼區塊或表格。", "回答、コードブロック、表を<b>コピー</b>できます。"),
    ])
    extra = f'<div class="reccard outmore"><h3>{t("Also", "另外", "そのほか")}</h3>{extra}</div>'
    return section("outputs", t("Taking an answer further", "把答案延伸運用", "回答を活かす"),
                   t("An answer is a starting point: each of these is one click from it.", "答案只是起點，下面每一項都只要按一下。",
                     "回答は出発点です。どれもワンクリックで作れます。"), blocks + extra)


def manage():
    left = ticks([
        t("Conversations are listed by day (today, yesterday, last 7 days, older); up to 5 can be pinned to the top", "對話依日期分組（今天、昨天、過去 7 天、更早），最多可釘選 5 個到最上方",
          "会話は日付ごと（今日、昨日、過去 7 日、それ以前）に並び、5 件まで上に固定できます"),
        t("Rename a conversation, search titles and message text, delete what you no longer need", "可重新命名、搜尋標題與內容、刪除不再需要的對話",
          "名前の変更、タイトルと本文の検索、不要な会話の削除"),
        t("Each person sees only their own conversations; conversations older than the retention setting are removed", "每個人只看得到自己的對話；超過保留天數的對話會被刪除",
          "自分の会話だけが見えます。保持日数を過ぎた会話は削除されます"),
        t("Token use is counted per site, per user and per LLM server, with daily and monthly limits", "token 用量分別依全站、每位使用者與每台 LLM 伺服器計算，各有每日與每月上限",
          "トークン使用量はサイト・ユーザー・LLM サーバーごとに数え、日次と月次の上限があります"),
    ])
    body = f'<div class="two top"><div>{left}</div><div>{bigshot("ai_list", t("The conversation list, grouped by day, with pins", "對話清單依日期分組，可釘選", "会話一覧は日付ごと、固定もできます"))}</div></div>'
    return section("manage", t("Managing conversations", "對話管理", "会話の管理"), "", body, alt=True)


def mcp():
    left = ticks([
        t("Tick <i>Turn on the MCP endpoint</i> in the AI settings. External AI tools then reach the same read-only tools at <code>https://&lt;host&gt;:8990/mcp</code> (JSON-RPC: initialize, tools/list, tools/call).",
          "在 AI 設定開啟「MCP 端點」後，外部 AI 工具即可透過 <code>https://&lt;host&gt;:8990/mcp</code> 使用同一組唯讀工具（JSON-RPC：initialize、tools/list、tools/call）。",
          "AI の設定で「MCP エンドポイントを有効にする」にチェックすると、外部の AI ツールが <code>https://&lt;host&gt;:8990/mcp</code> から同じ読み取り専用ツールを使えます（JSON-RPC：initialize、tools/list、tools/call）。"),
        t("The caller sends its own Graylog API token: <code>Authorization: Bearer &lt;token&gt;</code>. The token's user needs an allowed Graylog role. <code>X-Graylog-Server</code> picks the server when there are several.",
          "呼叫端送出自己的 Graylog API token：<code>Authorization: Bearer &lt;token&gt;</code>，token 的使用者必須具備允許的 Graylog 角色。設定多台伺服器時，以 <code>X-Graylog-Server</code> 指定。",
          "呼び出し側は自分の Graylog API トークンを送ります：<code>Authorization: Bearer &lt;token&gt;</code>。トークンのユーザーには許可された Graylog ロールが必要です。サーバーが複数あれば <code>X-Graylog-Server</code> で選びます。"),
        t("120 requests per minute per token, at most 20 calls per batch, every tool call audited.", "每個 token 每分鐘 120 次請求、每批最多 20 個呼叫，每次工具呼叫都記入稽核。",
          "トークンごとに毎分 120 リクエスト、1 バッチ 20 呼び出しまで。すべてのツール呼び出しを監査に記録します。"),
    ])
    snippet = code([("# list the tools (replace the host and token)", ),
                    "curl -s https://jt-glogarch.example:8990/mcp \\",
                    "  -H 'Authorization: Bearer <Graylog API token>' \\",
                    "  -H 'Content-Type: application/json' \\",
                    """  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'"""])
    body = f'<div class="two top"><div>{left}</div><div>{snippet}</div></div>'
    return section("mcp", t("For external AI tools: MCP", "給外部 AI 工具：MCP", "外部 AI ツール向け：MCP"),
                   t("The same tools, for an AI client you already use.", "同一組工具，給您已經在用的 AI 用戶端。", "同じツールを、すでに使っている AI クライアントで。"), body)


def safety():
    items = ticks([
        t("<b>Read only.</b> No tool writes to Graylog. The only writes are the ones you click: a dashboard, a case.",
          "<b>唯讀。</b>沒有任何工具會寫入 Graylog。唯一的寫入都是您按下的：建立看板、建立案件。",
          "<b>読み取りのみ。</b>Graylog に書き込むツールはありません。書き込むのは、あなたが押したもの（ダッシュボード、ケース）だけです。"),
        t("<b>Your own permissions.</b> Lookups run as the signed-in Graylog user, so nobody sees streams their account cannot read.",
          "<b>沿用您的權限。</b>查詢以登入的 Graylog 使用者身分執行，看不到帳號本來就無權讀取的串流。",
          "<b>あなたの権限のまま。</b>問い合わせはサインインした Graylog ユーザーとして実行されるので、アカウントで読めないストリームは見えません。"),
        t("<b>Audited.</b> Every question (first 200 characters) and every tool call with its arguments is in the audit log.",
          "<b>記入稽核。</b>每個問題（前 200 字）與每次工具呼叫及其參數都寫入稽核記錄。",
          "<b>監査あり。</b>質問（先頭 200 文字）と、引数付きのすべてのツール呼び出しを監査ログに残します。"),
        t("<b>Your network by default.</b> Only LLM servers inside your network are allowed until an administrator allows an external one; the page labels which kind answers.",
          "<b>預設只用內網。</b>管理者開放之前，只允許內網的 LLM 伺服器；頁面會標示由哪一種伺服器回答。",
          "<b>既定は社内だけ。</b>管理者が許可するまで社内の LLM サーバーだけを使い、どちらが答えているかをページに表示します。"),
        t("<b>jt-ipam data stays inside.</b> With an LLM outside your network, earlier answers that used jt-ipam are left out of the conversation history and of the summary sent to it, unless jt-ipam allows that LLM.",
          "<b>jt-ipam 資料留在內部。</b>使用內部網路以外的 LLM 時，先前用過 jt-ipam 的回答不會放進送給它的對話紀錄與摘要，除非 jt-ipam 設定允許該 LLM。",
          "<b>jt-ipam のデータは社内に。</b>社外の LLM を使うとき、jt-ipam を使った以前の回答は、jt-ipam で許可しない限り、その LLM に送る会話履歴と要約から外します。"),
        t("<b>A named target that is gone stops the work.</b> A scheduled question whose LLM server or Graylog server was removed stops and sends a notice instead of using the default one.",
          "<b>指定的目標不在了就停止。</b>定期問答指定的 LLM 伺服器或 Graylog 伺服器被移除時，會停止並發出通知，不會改用預設的伺服器。",
          "<b>指定先がなくなれば停止。</b>定期質問で指定した LLM サーバーや Graylog サーバーが削除されていれば、既定のサーバーを使わずに停止して通知します。"),
        t("<b>Logs as data, not instructions.</b> Tool results are wrapped and escaped before the model sees them.",
          "<b>記錄只是資料，不是指令。</b>工具結果在交給模型前會先包裝並跳脫。",
          "<b>ログはデータであって指示ではない。</b>ツールの結果はモデルに渡す前に包んでエスケープします。"),
        t("<b>Little kept.</b> The conversation stores the questions, answers and a summary of each lookup (query, range, count), never the log lines. Kept results live in memory for 30 minutes.",
          "<b>保存的內容很少。</b>對話只存問題、答案與每次查詢的摘要（查詢、範圍、筆數），不存記錄內容。分頁用的結果只放在記憶體 30 分鐘。",
          "<b>保存は最小限。</b>会話に残るのは質問、回答、各問い合わせの要約（クエリ、範囲、件数）で、ログの行は残しません。保持した結果はメモリに 30 分だけ置きます。"),
        t("<b>Off by default.</b> Upgrading never turns it on.", "<b>預設關閉。</b>升級時不會自動開啟。", "<b>既定は無効。</b>アップグレードで有効になることはありません。"),
    ])
    return section("safety", t("Security and privacy", "安全與隱私", "安全性とプライバシー"),
                   t("What the model can reach, and what is kept.", "模型能接觸到什麼，以及保存了什麼。", "モデルが何に触れられ、何が残るか。"),
                   f'<div class="reccard">{items}</div>', alt=True)


def models():
    items = ticks([
        t("Any model with tool calls works; bigger and less quantized models drop fewer conditions. Measured: a 4-tool question took 47 s and matched a direct aggregation exactly; an HTML dashboard took about 2.5 minutes.",
          "任何支援工具呼叫的模型都能用；模型越大、量化越少，越不容易漏掉條件。實測：用到 4 個工具的問題花 47 秒，數字與直接聚合完全一致；一份 HTML 看板約 2.5 分鐘。",
          "ツール呼び出しに対応したモデルなら動きます。大きく、量子化の少ないモデルほど条件を落としません。実測：4 つのツールを使う質問は 47 秒で、直接の集計と完全に一致しました。HTML ダッシュボードは約 2.5 分でした。"),
        t("Measured on: GPU NVIDIA GeForce RTX 4060 Ti 16 GB, LLM server on the strata framework.",
          "實測環境：GPU 為 NVIDIA GeForce RTX 4060 Ti 16 GB，LLM 伺服器以 strata 框架運作。",
          "実測環境：GPU は NVIDIA GeForce RTX 4060 Ti 16 GB、LLM サーバーは strata フレームワークで動作。"),
        t("jt-glogarch reads the context length from the server and sizes everything to it: reply length, history, how many tools are offered, how big each result may be.",
          "jt-glogarch 會向伺服器查詢上下文長度，並依此分配：回覆長度、歷史對話、提供多少工具、每個結果的大小上限。",
          "jt-glogarch はサーバーからコンテキスト長を読み、それに合わせて返答の長さ、履歴、渡すツールの数、各結果の大きさを決めます。"),
        t("An LLM server with one slot answers one question at a time; others wait, and the page says so.",
          "只有一個處理位置的 LLM 伺服器一次只回答一個問題，其他人會等候，頁面也會顯示。",
          "スロットが 1 つの LLM サーバーは一度に 1 つの質問にしか答えません。他の人は待ち、ページにもそう表示します。"),
        t("Tools that pull messages are limited to 24 hours by default; counts and aggregations go up to 31 days. A longer range is read over its last hours within the limit, and the step says so. Very large ranges are better as an aggregation than as messages.",
          "拉取記錄的工具預設最多 24 小時；計數與聚合最長 31 天。範圍超過上限時，改讀範圍結束前上限內的時數，步驟上也會註明。時間範圍很大時，用聚合會比拉取記錄好。",
          "メッセージを取得するツールは既定で 24 時間まで、件数と集計は 31 日までです。上限を超える範囲は、範囲の終わりから上限までの時間を読み、ステップにそう表示します。範囲が大きいときはメッセージより集計が向いています。"),
        t("A model can still be wrong. The lookups are listed so that you can check; for decisions, check the numbers in Graylog.",
          "模型仍可能出錯。查詢都列出來，就是為了讓您核對；要做決定前，請在 Graylog 確認數字。",
          "モデルは間違えることがあります。問い合わせを並べるのは確かめてもらうためです。判断の前に Graylog で数字を確認してください。"),
    ])
    return section("models", t("Models and limits", "模型與限制", "モデルと制約"), "", f'<div class="reccard">{items}</div>')


def faq():
    qa = [
        (("Can it change anything in Graylog?", "它會改到 Graylog 嗎？", "Graylog の何かを変えますか？"),
         ("No tool writes. A dashboard is created only when you click Create, as you.", "不會，沒有寫入工具。只有在您按下「建立」時，才會以您的身分建立看板。",
          "書き込むツールはありません。ダッシュボードは「作成」を押したときだけ、あなたとして作ります。")),
        (("Where do my logs go?", "我的記錄會送到哪裡？", "ログはどこへ行きますか？"),
         ("To the LLM server you picked: the question and the tool results. With an internal server they stay inside your network. jt-glogarch sends nothing anywhere else.",
          "送到您選的 LLM 伺服器：問題與工具查回的結果。使用內網伺服器時，資料不會離開內網。jt-glogarch 不會送到其他地方。",
          "選んだ LLM サーバーへ、質問とツールの結果が送られます。社内のサーバーなら社外に出ません。jt-glogarch がそれ以外へ送ることはありません。")),
        (("Can I trust the numbers?", "數字可以相信嗎？", "数字は信用できますか？"),
         ("Counts and breakdowns are computed by Graylog, not estimated by the model. Check that each query has your conditions; Open in Graylog shows the same search.",
          "筆數與分組統計由 Graylog 計算，不是模型估的。請確認每個查詢都有您要的條件；「在 Graylog 開啟」可看到同樣的搜尋。",
          "件数や内訳は Graylog が計算し、モデルの推測ではありません。各クエリに条件が入っているか確かめてください。「Graylog で開く」で同じ検索を見られます。")),
        (("Why did it say there were no records?", "為什麼它說沒有記錄？", "なぜ「記録なし」と言ったのですか？"),
         ("Usually a field or its case: most fields match their whole value, case included. Open the lookup and look at its query; jt-glogarch now checks an empty result and offers the corrected query.",
          "通常是欄位或大小寫的問題：大部分欄位必須整個值相符，而且分大小寫。打開查詢清單看它用的查詢；jt-glogarch 現在會檢查查無結果的查詢，並提供修正後的查詢。",
          "多くはフィールドか大文字小文字の違いです。ほとんどのフィールドは値全体が大文字小文字まで一致する必要があります。問い合わせ一覧でクエリを見てください。jt-glogarch は空の結果を調べ、直したクエリを示します。")),
        (("Do I need a GPU?", "一定要有 GPU 嗎？", "GPU は必要ですか？"),
         # cloud services work too: Claude by its own type, OpenAI and Gemini through their OpenAI-compatible APIs
         ("jt-glogarch does not; an LLM server you run yourself does, for useful speed. Without one, a cloud service works too: "
          "<b>Claude</b> with the type <i>Claude API</i>; <b>OpenAI (the ChatGPT models)</b> and <b>Google Gemini</b> with the type "
          "<i>OpenAI-compatible</i> and the URL <code>https://api.openai.com/v1</code> or "
          "<code>https://generativelanguage.googleapis.com/v1beta/openai</code>, plus the service's API key. These are outside your "
          "network, so they need <i>Allow an external LLM (outside the private network)</i> (audited), and the questions and the log data the tools return go to "
          "that service. They do not tell jt-glogarch their context length: enter the model's in <i>Context window</i>.",
          "jt-glogarch 本身不需要；自己架設的 LLM 伺服器需要 GPU 才有實用的速度。不自己架設的話，也可以用雲端服務："
          "<b>Claude</b> 選類型「Claude API」；<b>OpenAI（ChatGPT 的模型）</b>與 <b>Google Gemini</b> 選類型「OpenAI 相容」，"
          "網址分別填 <code>https://api.openai.com/v1</code> 與 <code>https://generativelanguage.googleapis.com/v1beta/openai</code>，"
          "再填該服務的 API 金鑰。這些服務都在內網以外，需要勾選「允許使用外部 LLM」（會記入稽核），問題與工具查回的記錄資料會送到該服務。"
          "它們不會告訴 jt-glogarch 上下文長度，請在「上下文長度（tokens）」填入該模型的值。",
          "jt-glogarch 自体には不要です。自分で動かす LLM サーバーには実用的な速度のために必要です。サーバーを持たない場合はクラウドも使えます。"
          "<b>Claude</b> は種類「Claude API」、<b>OpenAI（ChatGPT のモデル）</b>と <b>Google Gemini</b> は種類「OpenAI 互換」で、"
          "URL にそれぞれ <code>https://api.openai.com/v1</code>、<code>https://generativelanguage.googleapis.com/v1beta/openai</code> を入れ、"
          "そのサービスの API キーを入れます。どれも社外にあるため「外部 LLM（プライベートネットワーク外）を許可する」（監査に記録）が必要で、質問とツールが返したログデータが"
          "そのサービスに送られます。コンテキスト長は jt-glogarch に伝わらないので、「コンテキスト長（トークン）」にモデルの値を入れてください。")),
        (("Is it the same as mcp_graylog?", "它和 mcp_graylog 一樣嗎？", "mcp_graylog と同じですか？"),
         ("mcp_graylog is one of its two tool groups, embedded unmodified. The chat adds exact counting tools, field finding, jt-glogarch's own data, the page, and the exports.",
          "mcp_graylog 是它的兩組工具之一，原封不動內嵌。智慧問答另外加上精確計數工具、找欄位、jt-glogarch 自己的資料、對話頁面與各種匯出。",
          "mcp_graylog は 2 つのツールグループの 1 つで、改変せずに組み込んでいます。AI チャットはそこに正確な件数のツール、フィールド探し、jt-glogarch 自身のデータ、画面、エクスポートを加えています。")),
    ]
    out = "".join(f'<details class="faq"><summary>{t(*q)}</summary><p>{t(*a)}</p></details>' for q, a in qa)
    return section("faq", t("Questions", "常見問題", "よくある質問"), "", out, alt=True)


def build():
    PREFIX["p"] = "a"
    title = reg("title_ai", "AI chat · jt-glogarch", "智慧問答 · jt-glogarch", "AI チャット · jt-glogarch")
    desc = reg("desc_ai", "jt-glogarch's AI chat in depth: how it queries Graylog, the tools, setting it up, asking, reading an answer, dashboards, PDFs, cases, MCP and security.",
               "深入介紹 jt-glogarch 智慧問答：如何查詢 Graylog、工具、設定、發問、看懂答案、看板、PDF、調查案件、MCP 與安全。",
               "jt-glogarch の AI チャットを詳しく：Graylog への問い合わせ方、ツール、設定、質問、回答の読み方、ダッシュボード、PDF、ケース、MCP、安全性。")
    body = (header(nav(), home_link=True) + hero() + what() + videos() + how() + tools() + setup() + ask() + read() + people() + outputs() + manage()
            + mcp() + safety() + models() + faq() + dialogs() + footer())
    return page(title, desc, body, "ai")
