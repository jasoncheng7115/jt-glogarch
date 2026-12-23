# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The findings of perf.py in words (en, zh-TW, ja): one place for the page, the notification, the PDF
and the AI explanation. `describe(finding, lang)` gives {title, evidence, advice}."""
from __future__ import annotations

LANGS = ("en", "zh-TW", "ja")


def _i(lang: str) -> int:
    return LANGS.index(lang) if lang in LANGS else 0


def num(v, digits: int = 1) -> str:
    v = float(v)
    s = f"{v:,.{0 if abs(v) >= 100 or v == int(v) else digits}f}"
    return s


def ms(v) -> str:
    v = float(v)
    return f"{v / 1000:,.1f} s" if v >= 1000 else f"{v:,.0f} ms" if v >= 100 else f"{v:,.1f} ms" if v >= 1 else f"{v:.3f} ms"


def rate(v) -> str:
    """Calls per second: a rare one keeps its decimals (0.06 is not 0.1)."""
    return f"{float(v):.2f}" if 0 < float(v) < 1 else num(v)


def size(v) -> str:
    v = float(v)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if v < 1024 or u == "TB":
            return f"{v:,.0f} {u}" if u in ("B", "KB", "MB") or v >= 100 else f"{v:,.1f} {u}"
        v /= 1024
    return ""


def span(sec, lang: str) -> str:
    sec = max(0, float(sec))
    n, k = (sec / 86400, 2) if sec >= 2 * 86400 else (sec / 3600, 1) if sec >= 5400 else (sec / 60, 0)
    v = f"{n:.1f}".rstrip("0").rstrip(".") if n < 10 and k else f"{max(1, round(n))}"
    return f"{v} " + (("min", "h", "days"), ("分鐘", "小時", "天"), ("分", "時間", "日"))[_i(lang)][k]


STEP = {"decode": ("decoding", "解碼", "デコード"), "extractors": ("extractors", "Extractor", "Extractor"),
        "static": ("static fields", "靜態欄位", "静的フィールド"), "streams": ("stream matching", "Stream 比對", "Stream の照合"),
        "pipelines": ("pipelines", "管線", "パイプライン"), "geoip": ("GeoIP lookup", "GeoIP 查詢", "GeoIP の検索"),
        "dns": ("DNS lookup of the sender", "來源主機的 DNS 查詢", "送信元の DNS 参照")}
REASON = {"io": ("disk busy {v}%", "磁碟忙碌 {v}%", "ディスク使用中 {v}%"), "cpu": ("CPU {v}%",) * 3,
          "heap": ("heap {v}%",) * 3, "thr": ("merge throttled {v}% of the time", "合併被限速的時間佔 {v}%", "マージの制限時間 {v}%"),
          "rej": ("{v} writes refused", "拒絕寫入 {v} 次", "書き込み拒否 {v} 件"),
          "queue": ("write queue {v}", "寫入佇列 {v}", "書き込みキュー {v}")}
STAGE = {"input": ("Input",) * 3, "ib": ("Input Buffer",) * 3, "journal": ("Disk Journal",) * 3,
         "pb": ("Process Buffer",) * 3, "ob": ("Output Buffer",) * 3, "os": ("OpenSearch",) * 3}

# id -> (title, advice lines) in the three languages
T = {
    "out_os": (
        ("OpenSearch cannot store as fast as Graylog delivers",
         ["Look at the OpenSearch node named above first: more CPU or a faster disk there, before touching Graylog.",
          "More processors or CPU for Graylog do not help here, the messages only wait earlier.",
          "Check shards per index set and the refresh interval; many small shards cost write speed."]),
        ("OpenSearch 寫入速度跟不上",
         ["先處理上面列出的 OpenSearch 節點：增加 CPU 或換用較快的磁碟，再考慮調整 Graylog。",
          "這時增加 Graylog 的 CPU 或處理執行緒沒有幫助，記錄只是提早開始等待。",
          "檢查各 Index Set 的分片數與重新整理間隔；分片又多又小會拖慢寫入。"]),
        ("OpenSearch の書き込みが追いついていません",
         ["まず上記の OpenSearch ノードを確認してください。Graylog より先に、CPU の増強や高速なディスクを検討します。",
          "Graylog の CPU や処理スレッドを増やしても効果はなく、待つ場所が手前に移るだけです。",
          "インデックスセットのシャード数と更新間隔を確認してください。小さなシャードが多いと書き込みが遅くなります。"])),
    "out_slow": (
        ("OpenSearch answers slowly, but its nodes do not look busy",
         ["Check the network between Graylog and OpenSearch, and OpenSearch's own log for long pauses.",
          "Check the disk of the OpenSearch data path; its load could not be read or looks normal here."]),
        ("OpenSearch 回應緩慢，但節點看起來不忙",
         ["檢查 Graylog 與 OpenSearch 之間的網路，以及 OpenSearch 自己的記錄有沒有長時間暫停。",
          "檢查 OpenSearch 資料目錄所在的磁碟；這裡讀不到它的負載，或讀到的數值正常。"]),
        ("OpenSearch の応答が遅いものの、ノードは忙しく見えません",
         ["Graylog と OpenSearch の間のネットワークと、OpenSearch 自身のログに長い停止がないかを確認してください。",
          "OpenSearch のデータディスクを確認してください。ここでは負荷を読み取れないか、正常に見えます。"])),
    "out_unknown": (
        ("The output buffer is full; OpenSearch's figures could not be read",
         ["Usually OpenSearch stores too slowly: check CPU, disk and heap of its nodes.",
          "Set up the OpenSearch connection of this server to have the cause named here.",
          "If a stream has its own output (such as GELF), check that its target accepts data."]),
        ("Output Buffer 已滿；讀不到 OpenSearch 的數值",
         ["通常是 OpenSearch 寫入太慢：請檢查它各節點的 CPU、磁碟與 heap。",
          "為這台伺服器設定 OpenSearch 連線後，這裡就能指出原因。",
          "如果 Stream 另外設定了輸出（例如 GELF Output），請確認接收端能正常收資料。"]),
        ("Output Buffer が満杯です。OpenSearch の値は読み取れませんでした",
         ["多くの場合、OpenSearch の書き込みが遅いためです。各ノードの CPU、ディスク、heap を確認してください。",
          "このサーバーの OpenSearch 接続を設定すると、原因をここに表示できます。",
          "Stream に独自の出力（GELF Output など）がある場合は、送信先が受信できているか確認してください。"])),
    "out_stream": (
        ("The output buffer is full while OpenSearch and the writing threads are idle",
         ["A stream output (such as GELF or syslog) is probably waiting for its target: check the outputs of the streams and whether the target accepts data.",
          "Pause the output to test: the buffer should empty within a minute."]),
        ("Output Buffer 已滿，但 OpenSearch 與寫入執行緒都不忙",
         ["很可能是 Stream 的輸出（例如 GELF、Syslog）在等接收端：請檢查各 Stream 的輸出，以及接收端是否正常收資料。",
          "可以先停用該輸出來確認：若是它造成的，Buffer 很快就會消化。"]),
        ("Output Buffer が満杯ですが、OpenSearch と書き込みスレッドは空いています",
         ["Stream の出力（GELF、Syslog など）が送信先を待っている可能性があります。各 Stream の出力と、送信先が受信できているかを確認してください。",
          "その出力を一時停止して確認できます。原因であれば Buffer はすぐに減ります。"])),
    "out_threads": (
        ("The output buffer is full and OpenSearch has room: too few writing threads",
         ["Raise `outputbuffer_processors` in Graylog's server.conf by one or two, or `output_batch_size`, then restart that node.",
          "Change one value at a time and compare the trend below."]),
        ("Output Buffer 已滿，但 OpenSearch 還有餘力：寫入執行緒太少",
         ["在 Graylog 的 server.conf 將 `outputbuffer_processors` 增加 1 到 2，或調高 `output_batch_size`，再重新啟動該節點。",
          "一次只改一個值，並比較下方的趨勢圖。"]),
        ("Output Buffer が満杯ですが、OpenSearch には余裕があります：書き込みスレッドが不足しています",
         ["Graylog の server.conf で `outputbuffer_processors` を 1～2 増やすか、`output_batch_size` を上げて、そのノードを再起動してください。",
          "一度に変える値は 1 つにして、下の推移グラフで比べてください。"])),
    "proc_cpu": (
        ("Not enough CPU for the processing work",
         ["Improve the slowest step first: simplify its regular expressions, or stop running it on messages it does not concern.",
          "If that is not enough, give this node more CPU cores, or add a Graylog node behind the load balancer.",
          "After adding cores, raise `processbuffer_processors` to match."]),
        ("CPU 不夠應付處理工作",
         ["先改善最花時間的步驟：簡化其中的正規表示式，或讓它只處理相關的記錄。",
          "還是不夠時，為這個節點增加 CPU 核心，或在負載平衡後面增加 Graylog 節點。",
          "增加核心之後，也要一併調高 `processbuffer_processors`。"]),
        ("処理に対して CPU が不足しています",
         ["まず最も時間のかかる処理を改善してください。正規表現を簡単にするか、関係のないメッセージには実行しないようにします。",
          "それでも足りない場合は、このノードの CPU コアを増やすか、ロードバランサーの後ろに Graylog ノードを追加してください。",
          "コアを増やした後は `processbuffer_processors` も合わせて上げてください。"])),
    "proc_threads": (
        ("All processing threads are busy while the CPU has room",
         ["Raise `processbuffer_processors` in Graylog's server.conf, then restart that node. Keep the sum of all processors at or below the number of CPU cores.",
          "Graylog in a container: check its CPU limit first, it is not visible in these figures.",
          "The slowest step below is worth improving in any case."]),
        ("處理執行緒全部忙碌，但 CPU 還有餘力",
         ["在 Graylog 的 server.conf 調高 `processbuffer_processors`，再重新啟動該節點。各種 processors 的總和不要超過 CPU 核心數。",
          "Graylog 若在容器內執行，請先檢查容器的 CPU 上限，這裡的數值看不出來。",
          "下面列出最花時間的步驟，也值得一併改善。"]),
        ("処理スレッドはすべて使用中ですが、CPU には余裕があります",
         ["Graylog の server.conf で `processbuffer_processors` を上げて、そのノードを再起動してください。processors の合計は CPU コア数以下にします。",
          "Graylog をコンテナーで動かしている場合は、先に CPU の上限を確認してください。ここの値には表れません。",
          "下に示す最も時間のかかる処理も、あわせて改善する価値があります。"])),
    "proc_wait": (
        ("Processing waits for an outside answer, the CPU is not the problem",
         ["Check the DNS server, lookup table or web service the pipelines ask; a slow or unreachable one holds up every message.",
          "Give the lookup table a cache (also for empty results) and a short timeout.",
          "More CPU does not help here. Graylog in a container: check its CPU limit as well."]),
        ("處理程序在等待外部回應，問題不在 CPU",
         ["檢查管線會去查詢的 DNS 伺服器、Lookup Table 或網路服務；其中一個變慢或連不上，每筆記錄都會卡住。",
          "為 Lookup Table 設定快取（查無結果也要快取）與較短的逾時。",
          "這時增加 CPU 沒有幫助。Graylog 若在容器內執行，也請檢查容器的 CPU 上限。"]),
        ("処理が外部の応答を待っています。CPU の問題ではありません",
         ["パイプラインが参照する DNS サーバー、Lookup Table、Web サービスを確認してください。1 つでも遅いか接続できないと、すべてのメッセージが待たされます。",
          "Lookup Table にキャッシュ（結果なしも含む）と短いタイムアウトを設定してください。",
          "CPU を増やしても効果はありません。コンテナーで動かしている場合は CPU の上限も確認してください。"])),
    "proc_unknown": (
        ("The process buffer is full; this node's CPU could not be read",
         ["Look at the CPU of this Graylog host: near 100% means it needs more CPU or a lighter slowest step; low means too few `processbuffer_processors` or a slow lookup."]),
        ("Process Buffer 已滿；讀不到這個節點的 CPU",
         ["請查看這台 Graylog 主機的 CPU：接近 100% 表示要增加 CPU 或改善最花時間的步驟；很低則表示 `processbuffer_processors` 太少，或某個查詢太慢。"]),
        ("Process Buffer が満杯です。このノードの CPU は読み取れませんでした",
         ["この Graylog ホストの CPU を確認してください。100% に近ければ CPU の増強か最も重い処理の改善が必要です。低ければ `processbuffer_processors` が少ないか、参照が遅いことを示します。"])),
    "paused": (
        ("Message processing is paused on this node",
         ["Messages stay in the journal and are not searchable. Resume it under System → Nodes when the reason for the pause is over."]),
        ("這個節點已暫停處理記錄",
         ["記錄會留在 Journal，搜尋不到。暫停的原因排除後，請到 System → Nodes 恢復處理。"]),
        ("このノードはメッセージ処理を一時停止しています",
         ["メッセージはジャーナルに残り、検索できません。停止の理由がなくなったら System → Nodes で再開してください。"])),
    "in_journal": (
        ("The input buffer is full: writing to the journal is too slow",
         ["Put the journal (`message_journal_dir`) on a faster disk, separate from OpenSearch data.",
          "Check what else uses that disk, and raise `inputbuffer_processors` only when the disk has room."]),
        ("Input Buffer 已滿：寫入 Journal 太慢",
         ["將 Journal（`message_journal_dir`）放到較快的磁碟，並與 OpenSearch 的資料分開。",
          "檢查還有什麼程式在使用該磁碟；確認磁碟有餘力時才調高 `inputbuffer_processors`。"]),
        ("Input Buffer が満杯です：ジャーナルへの書き込みが遅すぎます",
         ["ジャーナル（`message_journal_dir`）を高速なディスクに置き、OpenSearch のデータと分けてください。",
          "そのディスクを他に何が使っているか確認し、余裕がある場合だけ `inputbuffer_processors` を上げてください。"])),
    "lost": (
        ("The journal dropped messages that were never processed",
         ["These messages are lost. Remove the bottleneck named here first, then consider a larger journal (`message_journal_max_size`, `message_journal_max_age`)."]),
        ("Journal 丟棄了還沒處理的記錄",
         ["這些記錄已經遺失。請先排除這裡指出的瓶頸，再考慮加大 Journal（`message_journal_max_size`、`message_journal_max_age`）。"]),
        ("ジャーナルが未処理のメッセージを破棄しました",
         ["これらのメッセージは失われました。まずここに示すボトルネックを解消し、その後ジャーナルの拡大（`message_journal_max_size`、`message_journal_max_age`）を検討してください。"])),
    "journal_grows": (
        ("More comes in than goes out, the journal keeps growing",
         ["The journal bridges a short peak. If this lasts, messages are dropped once it is full or older than its age limit.",
          "Remove the bottleneck named above; if there is none, look for a sender with unusually many messages."]),
        ("進來的比出去的多，Journal 持續增加",
         ["Journal 可以撐過短暫的尖峰；如果一直持續，等它滿了或超過保留時間，就會丟棄記錄。",
          "先排除上面指出的瓶頸；沒有列出瓶頸時，檢查是否有來源送出異常大量的記錄。"]),
        ("入ってくる量が出ていく量を上回り、ジャーナルが増え続けています",
         ["ジャーナルは短いピークを吸収します。続く場合は、満杯になるか保存時間を超えた時点でメッセージが破棄されます。",
          "上に示すボトルネックを解消してください。示されていない場合は、異常に多く送っている送信元を探してください。"])),
    "journal_backlog": (
        ("Messages are waiting in the journal",
         ["New messages show up in Search late until this has been worked off. No action is needed while the number falls."]),
        ("Journal 內有記錄在排隊",
         ["消化完之前，新記錄會較晚才搜尋得到。數量持續下降時不用處理。"]),
        ("ジャーナルでメッセージが待っています",
         ["処理し終わるまで、新しいメッセージは遅れて検索に表示されます。件数が減っていれば対応は不要です。"])),
    "graylog_memory": (
        ("Graylog spends its time on memory cleanup",
         ["Raise Graylog's heap (`-Xms` and `-Xmx`, equal values), and leave at least half of the host's memory for the system.",
          "Check for a very large lookup table or many heavy dashboards open at the same time."]),
        ("Graylog 記憶體不足，時間花在回收記憶體",
         ["調高 Graylog 的 heap（`-Xms` 與 `-Xmx` 設成相同的值），並保留至少一半的主機記憶體給系統。",
          "檢查是否有非常大的 Lookup Table，或同時開啟許多耗資源的看板。"]),
        ("Graylog がメモリの回収に時間を使っています",
         ["Graylog の heap（`-Xms` と `-Xmx` は同じ値）を上げ、ホストのメモリの少なくとも半分はシステムに残してください。",
          "非常に大きな Lookup Table や、同時に開かれている重いダッシュボードがないか確認してください。"])),
    "steal": (
        ("The virtualization host takes CPU time away from this machine",
         ["The physical host has more virtual CPUs to serve than it can. Move this VM or others to another host, or give it reserved CPU.",
          "Adding more virtual cores to this VM can make it worse."]),
        ("虛擬化主機沒有給足這台機器 CPU 時間",
         ["實體主機要分配的虛擬 CPU 超過它的能力。請將這台或其他 VM 移到別的主機，或為它保留 CPU。",
          "這時再增加這台 VM 的虛擬核心，反而可能更慢。"]),
        ("仮想化ホストがこのマシンの CPU 時間を奪っています",
         ["物理ホストが処理できる以上の仮想 CPU が割り当てられています。この VM か他の VM を別のホストへ移すか、CPU を予約してください。",
          "この VM の仮想コアを増やすと、かえって悪化することがあります。"])),
    "swap": (
        ("Much of the swap space is in use",
         ["Graylog and OpenSearch become very slow when their memory is swapped out. Check that the heap sizes together leave room for the system.",
          "Swap that was filled once and is not read again does no harm: compare with the trend of the response times."]),
        ("置換空間（swap）使用偏多",
         ["Graylog 或 OpenSearch 的記憶體被置換到磁碟時會非常慢。請確認各程式 heap 的總和有留空間給系統。",
          "若只是以前寫入、之後沒有再讀取，則沒有影響：請對照處理時間的趨勢。"]),
        ("スワップの使用量が多くなっています",
         ["Graylog や OpenSearch のメモリがスワップされると非常に遅くなります。heap の合計がシステムに余裕を残しているか確認してください。",
          "以前に書き込まれ、その後読まれていないスワップは影響しません。処理時間の推移と比べてください。"])),
    "cpu": (
        ("The CPU is nearly used up, the buffers still keep up",
         ["There is no room for a peak. Improve the slowest step or plan more CPU before the message rate rises."]),
        ("CPU 接近用盡，目前 Buffer 還跟得上",
         ["已經沒有餘力應付尖峰。請在記錄量增加之前，改善最花時間的步驟或規劃增加 CPU。"]),
        ("CPU がほぼ使い切られていますが、Buffer はまだ追いついています",
         ["ピークに耐える余裕がありません。メッセージ量が増える前に、最も重い処理の改善か CPU の増強を計画してください。"])),
    "disk": (
        ("The disk of the journal is nearly full",
         ["Free some space or enlarge it: a full disk stops Graylog from receiving."]),
        ("Journal 所在的磁碟快滿了",
         ["請清出空間或加大磁碟：磁碟滿了，Graylog 就無法接收記錄。"]),
        ("ジャーナルのディスクがほぼ満杯です",
         ["空き容量を増やすかディスクを拡張してください。満杯になると Graylog は受信できなくなります。"])),
    "threads_over_cores": (
        ("More processing threads than CPU cores",
         ["The three `*_processors` values together should not be higher than the number of cores. While nothing is waiting this does no harm."]),
        ("處理執行緒比 CPU 核心還多",
         ["三個 `*_processors` 的總和不應超過核心數。沒有記錄在排隊時不受影響。"]),
        ("処理スレッドが CPU コアより多くなっています",
         ["3 つの `*_processors` の合計はコア数以下にしてください。待ちが発生していない間は影響ありません。"])),
    "unread": (
        ("CPU, memory and disk of this node could not be read",
         ["Graylog gives these only at the node's own address. Allow jt-glogarch to reach that address and port, then the diagnosis covers this node as well."]),
        ("讀不到這個節點的 CPU、記憶體與磁碟",
         ["Graylog 只在節點自己的位址提供這些數值。請開放 jt-glogarch 連到該位址與連接埠，診斷才能涵蓋這個節點。"]),
        ("このノードの CPU、メモリ、ディスクを読み取れませんでした",
         ["Graylog はこれらの値をノード自身のアドレスでのみ提供します。jt-glogarch からそのアドレスとポートへの接続を許可すると、このノードも診断できます。"])),
    "no_answer": (
        ("This node did not answer Graylog's own cluster request",
         ["Check that the Graylog service runs on this node and that the nodes reach each other's API address."]),
        ("這個節點沒有回應 Graylog 叢集的查詢",
         ["請確認這個節點的 Graylog 服務正在執行，而且各節點連得到彼此的 API 位址。"]),
        ("このノードは Graylog クラスターの問い合わせに応答しませんでした",
         ["このノードで Graylog サービスが動作しているか、各ノードが互いの API アドレスに接続できるかを確認してください。"])),
    "os_busy": (
        ("An OpenSearch node is heavily loaded, writing still keeps up",
         ["Watch it: this node is the first to give way when the message rate rises."]),
        ("OpenSearch 節點負載偏高，目前寫入還跟得上",
         ["請持續觀察：記錄量增加時，這個節點會最先撐不住。"]),
        ("OpenSearch ノードの負荷が高いものの、書き込みは追いついています",
         ["注意して見てください。メッセージ量が増えると、最初に限界に達するのはこのノードです。"])),
    "os_disk": (
        ("The disk of an OpenSearch node is nearly full",
         ["OpenSearch stops placing shards at 85%, moves them away at 90% and makes indices read-only at 95% by default. Shorten the retention or enlarge the disk."]),
        ("OpenSearch 節點的磁碟快滿了",
         ["預設用到 85% 就不再配置分片，90% 開始搬離分片，95% 會將索引設為唯讀。請縮短保留期間或加大磁碟。"]),
        ("OpenSearch ノードのディスクがほぼ満杯です",
         ["既定では 85% でシャードの配置を止め、90% で移動を始め、95% でインデックスを読み取り専用にします。保持期間を短くするか、ディスクを拡張してください。"])),
    "os_unread": (
        ("OpenSearch's figures could not be read",
         ["Set up the OpenSearch connection for this server in the system settings, so that a slow OpenSearch node can be named."]),
        ("讀不到 OpenSearch 的數值",
         ["請在系統設定為這台伺服器設定 OpenSearch 連線，才能指出是哪個 OpenSearch 節點變慢。"]),
        ("OpenSearch の値を読み取れませんでした",
         ["システム設定でこのサーバーの OpenSearch 接続を設定すると、遅い OpenSearch ノードを特定できます。"])),
    "uneven": (
        ("One node receives most of the messages",
         ["Spread the senders over the nodes (load balancer), or the other nodes' CPU stays unused."]),
        ("大部分記錄都集中在一個節點",
         ["請用負載平衡將來源分散到各節點，否則其他節點的 CPU 用不到。"]),
        ("ほとんどのメッセージが 1 台のノードに集中しています",
         ["ロードバランサーで送信元を各ノードに分散してください。そうしないと他のノードの CPU が使われません。"])),
}

# parameter -> one evidence line, in the order shown
E = (
    ("ob", ("Output buffer {v}% full", "Output Buffer 使用 {v}%", "Output Buffer 使用率 {v}%"), num),
    ("pb", ("Process buffer {v}% full", "Process Buffer 使用 {v}%", "Process Buffer 使用率 {v}%"), num),
    ("ib", ("Input buffer {v}% full", "Input Buffer 使用 {v}%", "Input Buffer 使用率 {v}%"), num),
    ("cpu", ("CPU {v}%",) * 3, num),
    ("own", ("Graylog itself uses {v} CPU cores", "Graylog 本身用掉 {v} 個 CPU 核心", "Graylog 自体が {v} コアを使用"), num),
    ("cores", ("{v} CPU cores", "共 {v} 個 CPU 核心", "CPU コア数 {v}"), num),
    ("pbp", ("processbuffer_processors = {v}",) * 3, num),
    ("obp", ("outputbuffer_processors = {v}",) * 3, num),
    ("pb_busy", ("Processing threads {v}% busy", "處理執行緒忙碌 {v}%", "処理スレッドの使用率 {v}%"), num),
    ("proc_ms", ("{v} per message", "每筆記錄處理 {v}", "1 件あたりの処理 {v}"), ms),
    ("es_ms", ("Writing one batch to OpenSearch takes {v}", "寫入一批到 OpenSearch 需要 {v}", "OpenSearch への 1 回の書き込みに {v}"), ms),
    ("jw_ms", ("Writing to the journal takes {v}", "寫入 Journal 需要 {v}", "ジャーナルへの書き込みに {v}"), ms),
    ("steal", ("CPU time taken by the host {v}%", "被虛擬化主機占用的 CPU 時間 {v}%", "ホストに奪われた CPU 時間 {v}%"), num),
    ("lost", ("{v} messages lost in the last minutes", "最近幾分鐘遺失 {v} 筆", "直近数分で {v} 件を損失"), num),
    ("j_n", ("{v} messages waiting", "{v} 筆等待處理", "{v} 件が待機中"), num),
    ("grow", ("growing by {v} per second", "每秒增加 {v} 筆", "毎秒 {v} 件増加"), num),
    ("tin", ("in {v}/s", "進 {v} 筆/秒", "入力 {v} 件/秒"), num),
    ("tout", ("out {v}/s", "出 {v} 筆/秒", "出力 {v} 件/秒"), num),
    ("j_pct", ("journal {v}% of its limit", "Journal 已用上限的 {v}%", "ジャーナルは上限の {v}%"), num),
    ("gc", ("memory cleanup {v}% of the time", "回收記憶體佔 {v}% 的時間", "メモリ回収に時間の {v}%"), num),
    ("heap", ("heap {v}% used", "heap 使用 {v}%", "heap 使用率 {v}%"), num),
    ("heap_max", ("heap size {v}", "heap 大小 {v}", "heap サイズ {v}"), size),
    ("mem_total", ("host memory {v}", "主機記憶體 {v}", "ホストのメモリ {v}"), size),
    ("mem", ("memory {v}% used", "記憶體使用 {v}%", "メモリ使用率 {v}%"), num),
    ("used", ("swap used {v}", "swap 已用 {v}", "スワップ使用量 {v}"), size),
    ("disk", ("disk {v}% used", "磁碟使用 {v}%", "ディスク使用率 {v}%"), num),
    ("free", ("{v} free", "剩餘 {v}", "空き {v}"), size),
    ("total", None, None),
    ("share", ("{v}% of all messages", "佔全部記錄的 {v}%", "全メッセージの {v}%"), num),
    ("nodes", ("{v} nodes in the cluster", "叢集共 {v} 個節點", "クラスターのノード数 {v}"), num),
)
W = {
    "slow": ("Slowest step: {s} ({m} each)", "最花時間的步驟：{s}（每次 {m}）", "最も時間のかかる処理：{s}（1 回 {m}）"),
    "top": ("{k} {t}: {m} each, {r}/s", "{k} {t}：每次 {m}，每秒 {r} 次", "{k} {t}：1 回 {m}、毎秒 {r} 回"),
    "extractor": ("Extractor",) * 3, "lookup": ("Lookup table", "Lookup Table", "Lookup Table"),
    "wait": ("Waiting for: {s} ({m} each)", "正在等待：{s}（每次 {m}）", "待機中：{s}（1 回 {m}）"),
    "os": ("OpenSearch node {n}: {r}", "OpenSearch 節點 {n}：{r}", "OpenSearch ノード {n}：{r}"),
    "eta": ("full in about {v} at this rate", "照目前速度約 {v}後會滿", "このままだと約 {v} で満杯"),
    "age": ("messages older than {v} are dropped", "超過 {v}的記錄會被丟棄", "{v} を超えたメッセージは破棄されます"),
    "drain": ("worked off in about {v}", "約 {v}後消化完", "約 {v} で処理完了"),
    "threads": ("input {a} + process {b} + output {c} = {t} threads, {n} cores", "input {a} + process {b} + output {c} = {t} 個執行緒，{n} 個核心",
                "input {a} + process {b} + output {c} = {t} スレッド、{n} コア"),
    "why": ("Reason: {v}", "原因：{v}", "理由：{v}"),
    "sep": (", ", "、", "、"),
}


def step_name(x: dict, lang: str) -> str:
    i = _i(lang)
    if "step" in x:
        return STEP.get(x["step"], (x["step"],) * 3)[i]
    return f"{W[x.get('kind') or 'lookup'][i]} " + str(x['title'])


def reasons(rs: list, lang: str) -> str:
    i = _i(lang)
    return W["sep"][i].join(REASON[k][i].replace("{v}", num(v)) for k, v in rs if k in REASON)


def evidence(f: dict, lang: str) -> list[str]:
    i, p, fid = _i(lang), f.get("p") or {}, f["id"]
    out = []
    if fid == "threads_over_cores":
        return [W["threads"][i].format(a=p.get("ibp"), b=p.get("pbp"), c=p.get("obp"), t=p.get("total"), n=num(p.get("cores") or 0))]
    for n, rs in p.get("os") or []:
        out.append(W["os"][i].replace("{n}", str(n)).replace("{r}", reasons(rs, lang)))
    if p.get("reasons"):
        out.append(reasons(p["reasons"], lang))
    if p.get("wait"):
        out.append(W["wait"][i].replace("{s}", step_name(p["wait"], lang)).replace("{m}", ms(p["wait"]["ms"])))
    for k, words, fmt in E:
        # busy threads are timed when a call ends: blocked ones would read as idle
        if words is None or p.get(k) is None or (k == "pb_busy" and p[k] < 50):
            continue
        out.append(words[i].replace("{v}", fmt(p[k])))
    if p.get("slow"):
        out.append(W["slow"][i].replace("{s}", step_name(p["slow"], lang)).replace("{m}", ms(p["slow"]["ms"])))
    for x in p.get("tops") or []:
        if (x.get("share") or 0) >= 1:
            out.append(W["top"][i].replace("{k}", W[x["kind"]][i]).replace("{t}", str(x["title"])).replace("{m}", ms(x["ms"]))
                       .replace("{r}", rate(x["per_s"])))
    if p.get("eta") is not None:
        out.append(W["eta"][i].replace("{v}", span(p["eta"], lang)))
    if p.get("age"):
        out.append(W["age"][i].replace("{v}", span(p["age"] / 1000, lang)))
    if p.get("drain"):
        out.append(W["drain"][i].replace("{v}", span(p["drain"], lang)))
    if p.get("why") and p["why"] != "none":
        out.append(W["why"][i].replace("{v}", str(p["why"])))
    return out


def describe(f: dict, lang: str) -> dict:
    title, advice = T[f["id"]][_i(lang)]
    return {"title": title, "evidence": evidence(f, lang), "advice": list(advice)}


# ---------------------------------------------------------------- the way of a message, with its numbers

FLOW = {
    "input": (("Receives and parses", "Syslog, GELF and other inputs"), ("接收並解析", "Syslog、GELF 等輸入"), ("受信と解析", "Syslog、GELF などの入力")),
    "ib": (("Queue in memory", "before the journal"), ("記憶體中的佇列", "寫入 Journal 之前"), ("メモリ上のキュー", "ジャーナルへの書き込み前")),
    "journal": (("Queue on disk", "bridges peaks and outages"), ("磁碟上的佇列", "撐過尖峰與中斷"), ("ディスク上のキュー", "ピークや停止を吸収")),
    "pb": (("Message Processors", "extractors, streams, pipelines"), ("Message Processors 依序執行", "Extractor、Stream、管線"), ("Message Processors を順に実行", "Extractor、Stream、パイプライン")),
    "ob": (("Waits to be written", "in batches"), ("等待寫出", "整批送出"), ("書き出し待ち", "まとめて送信")),
    "os": (("Stores and indexes", "the active write index"), ("寫入並建立索引", "目前的寫入索引"), ("保存と索引作成", "現在の書き込みインデックス")),
}
ORDER = ("input", "ib", "journal", "pb", "ob", "os")
F = {
    "in": ("{v} msg/s in", "每秒進 {v} 筆", "毎秒 {v} 件受信"), "out": ("{v} msg/s out", "每秒出 {v} 筆", "毎秒 {v} 件出力"),
    "wait": ("{v} waiting", "{v} 筆等待", "{v} 件待ち"), "none": ("not read", "讀不到", "読み取れません"),
    "thr": ("{v} threads", "{v} 個執行緒", "{v} スレッド"), "of": ("{a} of {b}", "{a} / {b}", "{a} / {b}"),
    "per": ("{v} per message", "每筆 {v}", "1 件 {v}"), "batch": ("{v} per batch", "每批 {v}", "1 回 {v}"),
}


def flow(n: dict, d: dict, lang: str) -> list[dict]:
    """The six stages of one node: value, second line, state (ok | warn | bad | none) and whether it is the bottleneck."""
    i = _i(lang)

    def w(k, **kw):
        s = F[k][i]
        for a, b in kw.items():
            s = s.replace("{" + a + "}", str(b))
        return s

    def pct(v):
        return None if v is None else f"{num(v)}%"

    def thr(k):
        v = (n.get("conf") or {}).get(k)
        return w("thr", v=v) if v else ""
    j_n = n.get("j_n")
    osc = [o["cpu"] for o in d.get("os") or [] if o.get("cpu") is not None]
    vals = {
        "input": (None if n.get("in") is None else w("in", v=num(n["in"])), ""),
        "ib": (pct(n.get("ib")), thr("ibp")),
        "journal": (None if j_n is None else w("wait", v=num(j_n)),
                    w("of", a=size(n["j_size"]), b=size(n["j_limit"])) if n.get("j_size") is not None and n.get("j_limit") else ""),
        "pb": (pct(n.get("pb")), "　".join(x for x in (thr("pbp"), w("per", v=ms(n["proc_ms"])) if n.get("proc_ms") else "") if x)),
        "ob": (pct(n.get("ob")), "　".join(x for x in (thr("obp"), w("batch", v=ms(n["es_ms"])) if n.get("es_ms") else "") if x)),
        "os": (None if n.get("out") is None else w("out", v=num(n["out"])), f"CPU {num(max(osc))}%" if osc else ""),
    }
    st = n.get("stages") or {}
    return [{"id": k, "name": STAGE[k][i], "what": FLOW[k][i][0], "what2": FLOW[k][i][1], "value": vals[k][0] or w("none"),
             "sub": vals[k][1].replace("　", " · "), "level": st.get(k) or "none", "bottleneck": n.get("bottleneck") == k}
            for k in ORDER]
