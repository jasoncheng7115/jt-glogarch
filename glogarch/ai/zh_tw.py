# SPDX-License-Identifier: AGPL-3.0-or-later
"""Simplified characters a model slips into a Traditional Chinese answer, turned back.

The prompt asks for Taiwan Traditional Chinese, but a model trained mostly on Simplified text still
writes a 认证 or a 网络 now and then. Only characters that do not occur in Traditional text are
mapped (one meaning each); a character that is also a Traditional character (后 准 余 范 系 只 台 ...)
is left as written. Code spans and fenced blocks are left alone: they quote log text and queries,
which must stay exactly as Graylog holds them.
"""
from __future__ import annotations

import re

_PAIRS = (
    "认認证證这這为為们們说說时時间間过過对對还還进進发發现現应應设設络絡据據实實际際网網务務录錄"
    "统統计計数數库庫档檔类類显顯访訪问問题題报報错錯误誤败敗处處机機线線连連请請执執结結检檢测測"
    "试試详詳细細条條规規则則关關闭閉开開启啟动動运運转轉换換变變旧舊删刪选選项項码碼编編辑輯输輸"
    "读讀写寫储儲载載传傳邮郵账帳号號户戶级級别別权權组組员員维維护護监監视視险險胁脅击擊扫掃协協"
    "议議书書签簽钥鑰节節点點负負缓緩层層态態状狀况況异異个個两兩么麼吗嗎没沒会會当當从從与與将將"
    "让讓给給该該样樣经經历歷东東车車门門闻聞页頁顶頂预預领領频頻额額风風飞飛产產业業丢丟严嚴临臨"
    "举舉义義乐樂习習书書买買乱亂争爭亚亞亲親亿億仅僅仓倉价價众眾优優伤傷体體侧側侦偵儿兒党黨兰蘭"
    "兴興养養册冊军軍农農净淨减減凭憑创創刚剛剧劇办辦劳勞势勢区區医醫华華单單卖賣卫衛却卻压壓厂廠"
    "厅廳县縣参參双雙叶葉听聽响響团團园園围圍图圖圆圓场場坏壞块塊坚堅备備夺奪头頭夹夾奋奮妇婦学學"
    "宁寧宝寶审審导導尔爾尽盡届屆属屬岁歲岛島币幣师師带帶帮幫广廣庆慶废廢弃棄张張弹彈归歸彻徹径徑"
    "忆憶怀懷总總恶惡悬懸惊驚战戰扩擴扰擾担擔拟擬择擇损損携攜摄攝断斷无無晓曉术術杀殺杂雜来來极極"
    "构構标標栏欄树樹桥橋楼樓欢歡残殘毁毀气氣汇匯汉漢汤湯沟溝济濟浏瀏浓濃涂塗润潤涨漲满滿灭滅灵靈"
    "灾災炉爐热熱爱愛独獨环環盖蓋盘盤础礎确確离離种種积積称稱穷窮竞競笔筆简簡纪紀约約纯純纳納纸紙"
    "练練终終绑綁绕繞绝絕继繼续續综綜缩縮罗羅职職联聯胜勝脑腦脚腳荐薦获獲虑慮虚虛补補装裝览覽观觀"
    "触觸订訂讨討训訓讯訊记記讲講许許论論评評识識诉訴诊診词詞译譯诚誠话話询詢语語课課调調谁誰谈談"
    "谓謂谢謝财財责責货貨质質购購费費资資赛賽赶趕趋趨跃躍践踐踪蹤轨軌轮輪软軟轻輕较較边邊达達迁遷"
    "远遠迟遲递遞逻邏遗遺邻鄰释釋钟鐘钱錢链鏈销銷锁鎖键鍵镜鏡长長闲閒阅閱队隊阶階陆陸随隨隐隱难難"
    "须須顺順验驗骤驟内內黄黃并並鉴鑑扬揚态態踊踴宽寬帧幀鸣鳴碍礙赖賴滚滾溃潰"
)
S2T = {_PAIRS[i]: _PAIRS[i + 1] for i in range(0, len(_PAIRS) - 1, 2)}
# then the mainland words the conversion turns into Traditional characters, in Taiwan usage
TERMS = (("網絡", "網路"), ("默認", "預設"), ("缺省", "預設"), ("服務器", "伺服器"), ("數據庫", "資料庫"),
         ("軟件", "軟體"), ("硬件", "硬體"), ("日誌", "記錄"), ("端口", "連接埠"), ("內存", "記憶體"),
         ("信息", "資訊"), ("鏈接", "連結"), ("視頻", "影片"), ("刷新", "重新整理"), ("優先級", "優先順序"))
_SIMP = re.compile("[" + "".join(sorted(S2T)) + "]")
# fenced blocks and code spans are quoted material (log values, queries): kept as written, except a
# dashboard or diagram the model drew for the page (html, svg, mermaid), whose text is what the reader sees
_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
_DRAWN = re.compile(r"```[ \t]*(?:html|svg|mermaid)\b", re.I)


def has_simplified(text: str) -> bool:
    return bool(_SIMP.search(text or ""))


def _fix(part: str) -> str:
    part = _SIMP.sub(lambda c: S2T[c.group(0)], part)
    for bad, good in TERMS:
        part = part.replace(bad, good)
    return part


def traditional(text: str) -> str:
    """The text with the mapped Simplified characters and mainland words replaced, outside code spans
    and fenced blocks, and inside html / svg / mermaid blocks."""
    if not text or not (_SIMP.search(text) or any(b in text for b, _ in TERMS)):
        return text
    out, last = [], 0
    for m in _CODE.finditer(text):
        out.append(_fix(text[last:m.start()]))
        block = m.group(0)
        out.append(_fix(block) if _DRAWN.match(block) else block)
        last = m.end()
    out.append(_fix(text[last:]))
    return "".join(out)


def deep(obj):
    """traditional() on every string of a JSON-like value (a summary report the model wrote)."""
    if isinstance(obj, str):
        return traditional(obj)
    if isinstance(obj, list):
        return [deep(x) for x in obj]
    if isinstance(obj, dict):
        return {k: deep(v) for k, v in obj.items()}
    return obj
