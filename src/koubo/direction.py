"""Derive editable, timed visual actions from the actual spoken words."""
from __future__ import annotations

import re

from .matcher import analyze_content_slots
from .speech_sync import locate_phrase_time

_CN_DIGIT_MAP = {
    "零": "0",
    "一": "1",
    "二": "2",
    "两": "2",
    "三": "3",
    "四": "4",
    "五": "5",
    "六": "6",
    "七": "7",
    "八": "8",
    "九": "9",
}


def _normalize_cn_numerals(text: str) -> str:
    """把常用中文数词归一化为阿拉伯数字（二十→20、十五→15、十二→12、十→10、零一二两…→0-9）。"""
    s = str(text or "")

    def _repl_tens(m: re.Match[str]) -> str:
        left, right = m.group(1), m.group(2)
        tens = int(_CN_DIGIT_MAP[left]) if left else 1
        ones = int(_CN_DIGIT_MAP[right]) if right else 0
        return str(tens * 10 + ones)

    def hundreds(m):
        rest = m[2].lstrip("零")
        return str(100 * int(_CN_DIGIT_MAP[m[1]]) + int(_normalize_cn_numerals(rest) or 0))

    s = re.sub(r"([一二两三四五六七八九])百([零一二两三四五六七八九十]*)", hundreds, s)
    s = re.sub(r"([一二两三四五六七八九])?十([一二两三四五六七八九])?", _repl_tens, s)
    return "".join(_CN_DIGIT_MAP.get(ch, ch) for ch in s)


# 每个动作由时间轴驱动，画面稿可以独立改写动作、标签与观察点。
_NUMBER = r"(?:\d+(?:\.\d+)?|[一二两三四五六七八九]百(?:零?[一二两三四五六七八九]?十?[一二三四五六七八九]?)|[一二两三四五六七八九]?十[一二三四五六七八九]?|[零一二两三四五六七八九])"
_OPERATORS = {"大于号": ">", "小于号": "<", "大于等于": ">=", "小于等于": "<=", "等于": "==", "不等于": "!="}
_PATTERNS = {
    "measure": rf"百分之{_NUMBER}|(?<![\d.,\-十百千万亿]){_NUMBER}\s*(?:%|％|万元|亿元|元|倍|万|亿|秒|分钟|小时|次|条|件|×)|(?:(?<=满)|(?<=刚好)|(?<=达到)){_NUMBER}(?![\d.十百千万亿])",
    "check": r"测试通过|全部通过|全绿通过|验收通过|成功|完成|已解决|修复成功",
    "error": r"测试失败|测试没有通过|未通过|报错|出错|失败|异常|故障|错误|(?:(?<=仍然)|(?<=却还)|(?<=仍在))(?:扣款|收运费|收费)",
    "edit": r"改成(?:大于等于|小于等于|不等于|等于)|修复|修改|调整|重试|重写|替换|纠正|改掉|改回|改成",
    "scan": r"运行测试|执行测试|单元测试|测试|重新运行|再跑一次|核查|检查|验证|扫描|检测|搜索|查找|对比|定位",
    "flow": r"自动同步|同步|汇入|传输|汇总|整理|合并|收集|转入|导入|导出|分发|汇聚|发送|转发",
    "list": r"待办列表|待办|任务清单|清单|表格|报表|列表|会议纪要|周报",
    "input": r"编写代码|写代码|代码|编程|输入|打字|编写|录入|写入|提示词",
    "focus": r"点击运行|点击|选中|勾选|打开|选择|切换|登录|扫码|绑定|点开|大于号|小于号",
    "reject": r"划掉|取消|删除|去掉|删掉",
    "loop": r"闭环|循环|迭代|往复|反复",
    "gather": r"群聊消息|群消息|微信消息|聊天记录|消息|邮件|订单|文件|数据|文档|素材",
    "split": r"拆解|拆开|拆成|拆分|分成|分为|分类|分组",
    "growth": r"翻倍|增长|增加|上涨|升高|上升|变长|越来越长|变多|扩大|涨到",
    "decline": r"降低|下降|下跌|减少|缩短|缩小|变少|跌到|掉到",
}
_ACTIONS = re.compile("|".join(f"(?P<{key}>{val})" for key, val in _PATTERNS.items()))
DESCRIPTIONS = {
    "measure": "同单位共用刻度，标尺伸缩到实际数值",
    "check": "原位置绘出通过标记，停稳显示结果",
    "error": "定位异常行，红线交叉标出故障",
    "edit": "保留定位线，旧内容抽出，新内容补入",
    "scan": "扫描线逐行检查，在目标行停住",
    "flow": "分散的信息沿弧线汇向同一入口",
    "list": "汇入的信息逐条对齐成清单",
    "input": "光标沿输入行推进，字符依次出现",
    "focus": "指针移向操作位置，点击后圈定目标",
    "reject": "划线删除当前对象，切换前清场",
    "loop": "轨迹回到起点，落稳后保留完整回路",
    "gather": "分散的信息从画面两侧聚拢",
    "word": "主题字沿基线展开，前一重点退出",
    "split": "一个整体沿切口拆成独立部分，错层展开",
    "growth": "同一轮廓由短变长，保留原位置作参照",
    "decline": "同一轮廓向内收缩，保留原位置作参照",
}


def _candidates(shot, skeleton):
    text = shot["said"]
    start, end = shot["start"], shot["end"]
    matches = []
    for m in _ACTIONS.finditer(text):
        word, kind = m[0], m.lastgroup
        # 否定句中不把“没有通过”误画成绿色成功。
        neg = re.search(r"(?:没有|并未|未能|无法|不能|未|不|没)$", text[:m.start()])
        if neg and kind in {"check", "error", "reject"}:
            word, kind = neg[0] + word, "word"
        matches.append((word, kind))
    counts = {}
    cues = []
    for word, kind in matches:
        counts[word] = counts.get(word, 0) + 1
        occurrence = counts[word]
        hit = locate_phrase_time(skeleton, word, window_start=start, window_end=end, occurrence=occurrence)
        if not hit and word.endswith(("%", "％", "×")):
            hit = locate_phrase_time(skeleton, word[:-1], window_start=start, window_end=end, occurrence=occurrence)
        if not hit:
            continue
        t = hit["t"]
        if not start <= t < end:
            continue
        # 过近的两个动作只留结果，防止上一个主体还没看清就被抹掉。
        if cues and t - cues[-1]["t"] < .48:
            if kind in {"word", "gather", "input"}:
                continue
            cues.pop()
        interval = t - (cues[-1]["t"] if cues else start)
        lead = min(.55, interval * .68, end - start)
        if cues:
            lead = min(lead, interval - .34)
        label = word
        if kind == "measure":
            label = _normalize_cn_numerals(word.removeprefix("百分之"))
            if word.startswith("百分之"):
                label += "%"
        elif kind == "input" and word == "输入" and "输入提示词" in text:
            label = "提示词"
        cues.append({
            "id": f"cue_{len(cues) + 1}", "at_word": hit["phrase"], "occurrence": occurrence,
            "t": t, "local_t": round(t - start, 3),
            "duration": round(max(.05, lead), 3),
            "finish_at": True, "action": f"「{word}」{DESCRIPTIONS[kind]}",
            "visual": {"kind": kind, "label": label},
        })
    if not cues:
        # 转写里的词可能跨越字幕分行。只使用本幕能重新定位的连续原词。
        parts = re.findall(r"[A-Za-z][\w.+-]*|\d+|[\u4e00-\u9fff]+", text, flags=re.ASCII)
        choices = sorted(parts, key=len, reverse=True) + [c["at_word"] for c in shot["speech_cues"]]
        for phrase in choices:
            hit = locate_phrase_time(skeleton, phrase, window_start=start, window_end=end)
            if hit:
                cues.append(dict(id="cue_1", at_word=phrase, t=hit["t"], local_t=round(hit["t"]-start, 3),
                                 duration=.45, finish_at=True, action=f"「{phrase}」{DESCRIPTIONS['word']}",
                                 visual={"kind": "word", "label": phrase}))
                break
    return cues


def direct_shots(script, skeleton):
    shots = script["shots"]
    if not skeleton.get("lines"):
        raise ValueError("自动导演需要带时间的口播字幕")
    shots[0]["start"] = 0.0
    script["art_direction"].update(
        concept="以口播中的对象为主角，同一对象的前后状态沿原位置接续。",
        material_and_lighting="实拍保持现场光，图形使用单色标记与高反差底色。",
        typography="每次一个重点，沿对象运动方向排字，避开字幕。",
        motion_feel="先建立对象，动作在词上收住，保留结果供阅读。",
    )
    script["audio_skeleton"]["silence_notes"] = "结论落稳后给人声留白"
    operator = None
    for i, shot in enumerate(shots):
        if i + 1 < len(shots):
            shot["end"] = shots[i + 1]["start"]
        cues = _candidates(shot, skeleton)
        if not cues:
            raise ValueError(f"{shot['id']} 无法定位具体动作，需核对语音与字幕")
        first, last = cues[0], cues[-1]
        previous = shots[i - 1]["speech_cues"][-1] if i else None
        prior = previous
        for cue in cues:
            v, word = cue["visual"], cue["at_word"]
            old = prior["visual"] if prior else {}
            if word in _OPERATORS:
                operator = _OPERATORS[word]
                v["label"] = operator
            if operator and word.startswith("改成") and word[2:] in _OPERATORS:
                v["change"] = [operator, _OPERATORS[word[2:]]]
                operator = v["label"] = v["change"][1]
            if v["kind"] in {"growth", "decline", "reject"} and old.get("kind") in {"input", "growth", "decline", "word"}:
                v["label"] = old["label"]
            if v["kind"] == "focus" and word.startswith("点击") and len(word)>2:
                v["label"] = word[2:]
            cue["why"] = f"「{word}」出现时，{DESCRIPTIONS[v['kind']]}"
            prior = cue
        topic = analyze_content_slots([{"text": shot["said"], "start": shot["start"], "end": shot["end"]}])[0]
        query = topic["video_queries"][0]
        direction = " → ".join(c["action"] for c in cues)
        if not shot["lexicon_refs"]:
            # 画布路径描边和缓动是实际执行的基础动作。
            shot["lexicon_refs"] = ["#004", "#009"]
        detail = next((c for c in cues if c["visual"]["kind"] in {"error", "focus"}), None)
        if detail and detail["local_t"] >= .25:
            move = min(.42, detail["local_t"], detail["duration"])
            shot["focus_zooms"] = [{
                "at": round(detail["t"] - move, 3), "in_ms": round(move * 1000),
                "target": [.5, .45], "zoom": 1.14, "end": shot["end"], "hard_release": True,
            }]
        shot.update(
            speech_cues=cues,
            visual_vision=" ".join(filter(None, (shot.get("director_note"), direction))),
            camera_and_lighting="沿主体运动方向跟随，结果处锁定。实拍保留原有光影。",
            attention={
                "expect": shot["said"], "focus": last["at_word"],
                "before": previous["action"] if previous else first["action"],
                "cue": last["id"], "after": last["action"],
                "handoff": f"保留「{last['at_word']}」的落点供下一镜接续" if i + 1 < len(shots) else "定格结果",
            },
            why=last["why"],
            asset_needs=[{"kind": "broll_video", "desc": shot["said"], "prompt_en": query}],
        )
    script.pop("_draft", None)


def bind_subjects(shots):
    """把同一对象的前后状态写入每个动作，支持从任意时刻重建画面。"""
    text = " ".join(sh.get("said", "") for sh in shots)
    rule = re.search(rf"满\s*({_NUMBER})\s*元?\s*(免邮|包邮|免单|免运费|减\s*{_NUMBER}元?)", text)
    visuals = [c["visual"] for sh in shots for c in sh["speech_cues"] if c.get("visual")]
    change = next((v["change"] for v in visuals if v.get("change")), None)
    facts = {}
    if rule:
        facts = dict(limit=_normalize_cn_numerals(rule[1]), benefit=rule[2])
    if change:
        facts.update(old=change[0], new=change[1])
    rows = []
    previous = {}
    for shot in shots:
        said = shot.get("said", "")
        outcomes = {_normalize_cn_numerals(m[1]): m[2] for m in
            re.finditer(rf"({_NUMBER})元\s*(收运费|收费|扣款|免邮|包邮|免单|免运费)", said)}
        for cue in shot["speech_cues"]:
            v = cue.get("visual")
            if not isinstance(v, dict) or not v.get("kind") or not isinstance(v.get("label"), str):
                previous = {}
                continue
            kind, label = v["kind"], v["label"]
            prior = previous.get("type")
            subject = {}
            if kind == "measure" and rule and re.fullmatch(r"\d+(?:\.\d+)?元?", label) and (
                    label.removesuffix("元") in outcomes or label.removesuffix("元") == facts["limit"]):
                amount = label.removesuffix("元")
                if amount in outcomes:
                    rows.append([label, outcomes[amount]])
                subject = dict(type="receipt", **facts, amount=amount, rows=rows[-2:],
                               matched=prior == "receipt" and previous.get("amount") == amount)
            elif prior == "receipt" and kind in {"error", "check", "loop"}:
                subject = dict(previous, passed=kind == "check" or previous.get("passed", False))
            elif label == "提示词" and kind in {"input", "growth", "reject"}:
                subject = dict(type="entry", **facts)
            elif (kind == "input" and re.search("代码|编程", label)) or (
                    change and (label in change or kind == "scan" and re.search("定位|改成", said))):
                subject = dict(type="editor", **facts, fixed=bool(v.get("change") or previous.get("fixed")))
            elif prior == "editor" and kind == "error":
                subject = previous
            elif (re.search("测试|运行", said) and kind in {"focus","gather","scan","error","check"}) or (
                    prior == "run" and kind in {"check","error","scan"}):
                subject = dict(type="run", **facts, item=label if kind == "gather" else previous.get("item", ""))
            if subject and "subject" not in v:
                if kind == "input" and subject["type"] == "editor" and rule:
                    conflict = re.search(r"(?:却还|仍然|仍在)(收运费|收费|扣款)", text)
                    if conflict:
                        subject["conflict"] = conflict[1]
                cue["visual"] = {**v, "subject": subject}
            previous = cue["visual"].get("subject") or {}
