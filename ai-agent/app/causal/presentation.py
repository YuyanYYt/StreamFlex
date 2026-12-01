"""Turn a grounded story answer into prose and seekable clips."""

import re

from .evidence import _list, _str, parse_json, trace_reply


VIEWER_ANSWER = """你在和刚看过这部影片的观众聊天。先直接答他问的事，再按需要把经过讲清楚。
简单问题用一到三句。因果问题讲清相关的起因、变化和结果，每个事实只讲一次。
问到对白时保留有用的原话。事实和推测要区分，证据不足时只指出具体缺少的信息。
正文用自然中文，避免输出技术字段、证据编号、核验标签、毫秒、长串画面清单或无关字幕。
把值得回看的关键剧情短语写成 [短语](#clip-C1) 这样的链接。不同剧情点对应不同片段，
按实际发生的时间选短而准确的范围。片段标题用几个字说清该段发生了什么。
只返回 JSON：{"answer":"面向观众的正文","clips":[{"id":"C1","source":"所用的原片窗口编号",
"title":"片段标题","start_ms":0,"end_ms":3000}],"partial":false}。
在 clips 里填一到四个能支持正文的片段，编号从 C1 到 C4，时间使用原片绝对毫秒。
每个链接的编号须对应一个片段。片段没有可靠时码时省略对应的链接和片段。"""

_CARD_ID = re.compile(r"C[1-4]\Z")


def viewer_result(reply, film, windows, trace, stage):
    data = parse_json(reply)
    trace.append(trace_reply(reply, stage, "xhigh", json_valid=bool(data)))
    answer = _str(data.get("answer"), 8000)
    if not answer:
        raise ValueError("Qwen4-Max returned no final answer in the required JSON")

    clips = {}
    used_ranges = set()
    for item in _list(data.get("clips")):
        if not isinstance(item, dict):
            continue
        card_id = _str(item.get("id"))
        source = _str(item.get("source"))
        title = " ".join(_str(item.get("title"), 80).split())
        start, end = item.get("start_ms"), item.get("end_ms")
        if not _CARD_ID.fullmatch(card_id) or card_id in clips or source not in windows or not title:
            continue
        low, high = windows[source]
        if type(start) is not int or type(end) is not int or not low <= start < end <= high:
            continue
        if (start, end) in used_ranges:
            continue
        used_ranges.add((start, end))
        clips[card_id] = {"id": card_id, "film": film, "start_ms": start, "end_ms": end, "title": title}

    return {
        "answer": answer,
        "citations": sorted(clips.values(), key=lambda clip: (clip["start_ms"], clip["end_ms"])),
        "trace": trace,
        "status": "partial" if data.get("partial") is True else "answered",
    }
