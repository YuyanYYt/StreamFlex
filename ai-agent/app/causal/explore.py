"""Find the missing link between verified endpoints and test a competing scene."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .evidence import Candidate, _list, _spread, _str, candidates, cut_bounds, listen, parse_json, trace_reply, transcript
from .presentation import VIEWER_ANSWER, viewer_result


DIRECT_VIEW_MAX_MS = 24_000


@dataclass(frozen=True)
class Lane:
    key: str
    fact: str
    query: str
    alternate: str
    anchored: bool


@dataclass(frozen=True)
class Probe:
    lane: str
    target: str
    candidate: Candidate
    start_ms: int
    end_ms: int
    rival: bool = False


def _catalog(corpus, film, duration):
    entries = candidates(corpus.range(film, 0, duration, kinds=("chapter",), limit=80))
    if not entries:
        width = max(60000, duration // 32)
        for start in range(0, duration, width):
            entries.extend(candidates(corpus.range(
                film, start, min(duration, start + width), kinds=("scene",), limit=2
            )))
    return "\n".join(entry.describe() for entry in entries)[:14000]


def _plan(corpus, cloud, film, question, anchor, duration, trace):
    catalog = _catalog(corpus, film, duration)
    prompt = f"""原题：{question}
指定时刻：{anchor if anchor is not None else "无"} ms。影片长度 {duration} ms。
下面是可能有错的影片时间目录，用来制定回看计划。针对跨场因果或物件呼应，分别找开端和结果；
之后才查把它们连在一起的中间情节。同时提出一个容易错认的同类场景、角色身份或动作方向，
让后续材料能够区分它们。事件先后与在影片中被讲出的顺序可以不同。
若是局部问题，建立一个查证项。所有检索词使用问题、目录和通用原语词，别猜电影中的真相。
只输出 JSON：{{"chain":true,"lanes":[{{"fact":"待查事实","query":"检索线索",
"alternate":"用于找相似的另一场的线索","anchored":false}}]}}。
章节目录（仅供定位）：\n{catalog}"""
    reply = cloud.chat(prompt, model=cloud.main_model, effort="xhigh", json_output=True, max_tokens=4600)
    data = parse_json(reply)
    lanes = []
    for row in _list(data.get("lanes"))[:3]:
        if isinstance(row, dict) and (fact := _str(row.get("fact"))):
            lanes.append(Lane(
                f"L{len(lanes) + 1}", fact, _str(row.get("query")) or fact,
                _str(row.get("alternate")), anchor is not None and row.get("anchored") is True,
            ))
    if not lanes:
        lanes = [Lane("L1", question, question, "", anchor is not None)]
    chain = data.get("chain") is True and len(lanes) >= 2
    trace.append(trace_reply(reply, "plot_plan", "xhigh", chain=chain,
                             lanes=[vars(lane) for lane in lanes]))
    return lanes, chain


def _find(corpus, film, lane, anchor, duration, prior):
    if lane.anchored:
        at = Candidate("time", anchor, anchor, "题面时刻", "")
        contextual = corpus.range(film, max(0, anchor - 8000), min(duration, anchor + 8000),
                                  kinds=("asr", "frame", "clip"), limit=12)
        return [at, *_spread(candidates(contextual), 5)]
    hits = candidates(corpus.search(
        film, lane.query, kinds=("asr", "frame", "clip", "event", "scene"), limit=18
    ))
    if lane.alternate:
        hits.extend(candidates(corpus.search(
            film, lane.alternate, kinds=("asr", "event", "scene", "clip"), limit=8
        )))
    if prior:
        unread = [
            hit for hit in hits
            if not any(item["start_ms"] <= hit.center < item["end_ms"] for item in prior)
        ]
        hits = unread or hits
    if not hits:
        center = anchor if anchor is not None else duration // 2
        hits = [Candidate("fallback", center, center, "回看定位", "")]
    return _spread(hits, 9)


def _select(cloud, question, lanes, reverse, pools, duration, anchor, trace):
    records = "\n\n".join(
        f"{lane.key} {lane.fact}\n" + "\n".join(item.describe() for item in pools[lane.key]) for lane in lanes
    )
    prompt = f"""原题：{question}
根据候选的时码选择真正要裁剪的片段。每项先选一段正向候选，再整题至多选一段容易混淆、
却能排除错误解释的独立候选。同一候选在不同项下可以复用，跨场问题尽量让各段落来自不同事件。
回看间隔一般 6–12 秒。有明确限定时刻的项须含 {anchor if anchor is not None else "无"} ms。
反证线索：{reverse or "无"}。
只输出 JSON：{{"checks":[{{"lane":"L1","candidate":"候选 ID","start_ms":0,
"end_ms":8000,"rival":false}}]}}。
\n{records}"""
    reply = cloud.chat(prompt, model=cloud.main_model, effort="xhigh", json_output=True, max_tokens=4200)
    data = parse_json(reply)
    trace.append(trace_reply(reply, "bidirectional_select", "xhigh", choices=data))
    choices = [row for row in _list(data.get("checks")) if isinstance(row, dict)]
    selected = []
    for lane in lanes:
        lane_choices = [row for row in choices if row.get("lane") == lane.key]
        first = next((row for row in lane_choices if row.get("rival") is not True), {})
        candidate = next((item for item in pools[lane.key] if item.key == first.get("candidate")),
                         pools[lane.key][0])
        start, end = cut_bounds(candidate, duration, 8000, first.get("start_ms"), first.get("end_ms"))
        if lane.anchored and not start <= anchor <= end:
            candidate = pools[lane.key][0]
            start, end = cut_bounds(candidate, duration, 8000)
        selected.append(Probe(lane.key, lane.fact, candidate, start, end))
    for lane in lanes:
        if lane.anchored:
            continue
        rival = next((row for row in choices if row.get("lane") == lane.key and row.get("rival") is True), None)
        if rival is None:
            continue
        candidate = next((item for item in pools[lane.key] if item.key == rival.get("candidate")), None)
        if candidate and all(abs(item.candidate.center - candidate.center) >= 9000 for item in selected):
            start, end = cut_bounds(candidate, duration, 8000, rival.get("start_ms"), rival.get("end_ms"))
            selected.append(Probe(lane.key, lane.fact, candidate, start, end, True))
            break
    return selected


def _inspect(corpus, cloud, film, question, probes, seen, trace):
    offset = len(seen)

    def verify(index_and_probe):
        index, probe = index_and_probe
        clip = corpus.clip(film, probe.start_ms, probe.end_ms)
        evidence_id = f"P{offset + index + 1}"
        audio, audio_call = listen(cloud, question, clip, evidence_id)
        prompt = f"""原题：{question}
当前只在 {evidence_id} 核验：{probe.target}
片段绝对起止 {clip.start_ms}–{clip.end_ms} ms。
{ "这是可能容易错认的另一场，请检验它实际能否支持该事实。" if probe.rival else "" }
同期原声复听：{audio or "无可用原声"}
自动转写（辅助）：{transcript(corpus, film, clip.start_ms, clip.end_ms)}
观察实际片段中的角色、施受方向、同一物品的可辨特征、动作、原话和条件。把“看见或听到的”
与“发生联系的推断”分开。片段如实质接近但主体或时间不同，指出能区分它的细节。
只输出 JSON：{{"verdict":"direct|inferred|partial|other|contradicted","observation":"可核画面",
"quote":"确切且相关的原话或空","distinction":"相似处与不同处"}}。"""
        reply = cloud.chat(prompt, model=cloud.main_model, effort="xhigh", video=(clip.video,),
                           json_output=True, max_tokens=4300)
        data = parse_json(reply)
        verdict = data.get("verdict")
        if verdict not in ("direct", "inferred", "partial", "other", "contradicted"):
            verdict = "partial"
        record = {
            "evidence_id": evidence_id, "film": film, "start_ms": clip.start_ms, "end_ms": clip.end_ms,
            "lane": probe.lane, "rival": probe.rival, "verdict": verdict,
            "quote": _str(data.get("quote"), 950), "distinction": _str(data.get("distinction"), 950),
            "observation": _str(data.get("observation"), 1800), "audio": audio,
        }
        calls = [
            trace_reply(reply, "verify_original", "xhigh", **record),
        ]
        if audio_call is not None:
            calls.insert(0, audio_call)
        return record, calls

    with ThreadPoolExecutor(max_workers=min(len(probes), 3)) as pool:
        for record, calls in pool.map(verify, enumerate(probes)):
            trace.extend(calls)
            seen.append(record)


def _connected_queries(corpus, cloud, film, question, chain, lanes, seen, duration, trace):
    findings = "\n".join(
        f"{row['evidence_id']} {row['lane']} {row['start_ms']}–{row['end_ms']} ms {row['verdict']} "
        f"{row['observation']} {row['quote']} {row['distinction']}" for row in seen
    )
    prompt = f"""原题：{question}
已读的影片证据如下。{ "请用实际观测到的名字、动作和物件分别从开端向后和结果向前找连接。留意对话发生中的桥段、对照线索，或已经足以表述联系的复述。" if chain else "为还不清楚的事实查完整话轮或不同原片场景。" }
把可能引向相似场景的解释明列，用对应线索排除。保持题目的说话人和施受方向。
如果材料已能充分回答，三个检索字段填空。否则输出 JSON：
{{"fact":"应进一步核实的原事实或因果连接","forward":"从最早已观察事实搜到后续情节的关键词",
"backward":"从结果回查其触发的关键词","rival":"检查另一种解释的线索"}}。
{findings}"""
    reply = cloud.chat(prompt, model=cloud.main_model, effort="xhigh",
                       json_output=True, max_tokens=4600)
    data = parse_json(reply)
    trace.append(trace_reply(reply, "find_link", "xhigh", queries=data))
    successful = {row["lane"] for row in seen if row["verdict"] in ("direct", "inferred")}
    unresolved = next((lane for lane in lanes if lane.key not in successful), None)
    forward = _str(data.get("forward"))
    backward = _str(data.get("backward"))
    rival = _str(data.get("rival"))
    if not (forward or backward or rival):
        if unresolved is None:
            return []
        forward, backward = unresolved.query, unresolved.alternate

    supports = [row for row in seen if row["verdict"] in ("direct", "inferred")]
    timed = sorted(supports or seen, key=lambda row: row["start_ms"])
    bound_start = max(0, timed[0]["start_ms"] - 12000)
    bound_end = min(duration, timed[-1]["end_ms"] + 12000)
    bridge = Lane(
        "bridge", _str(data.get("fact")) or (unresolved.fact if unresolved else question),
        forward or backward or rival, rival,
        bool(unresolved and unresolved.anchored),
    )
    search_kinds = ("asr", "scene", "event", "frame", "clip")
    local = []
    if forward:
        local.extend(candidates(corpus.search(
            film, forward, kinds=search_kinds, limit=9, start_ms=bound_start, end_ms=bound_end
        )))
    if backward:
        local.extend(candidates(corpus.search(
            film, backward, kinds=search_kinds, limit=9, start_ms=bound_start, end_ms=bound_end
        )))
    broad = _find(corpus, film, bridge, None, duration, seen) if not bridge.anchored else []
    if bridge.anchored:
        previous = next(row for row in seen if row["lane"] == unresolved.key)
        center = (previous["start_ms"] + previous["end_ms"]) // 2
        seed = Candidate("prior-anchored", center, center, "扩展指定时点", "")
        start, end = cut_bounds(seed, duration, 17000)
        return [Probe(unresolved.key, bridge.fact, seed, start, end)]

    used = [(row["start_ms"], row["end_ms"]) for row in seen]
    fresh = [hit for hit in (*local, *broad)
             if not any(start <= hit.center < end for start, end in used)]
    if not fresh:
        if unresolved:
            old = next(row for row in seen if row["lane"] == unresolved.key)
            seed = Candidate("prior", old["start_ms"], old["end_ms"], "扩读此前片段", "")
            start, end = cut_bounds(seed, duration, 17000)
            return [Probe(unresolved.key, bridge.fact, seed, start, end)]
        return []
    pool = _spread(fresh, 10, gap=2500)
    target_lane = Lane(bridge.key if unresolved is None else unresolved.key,
                       bridge.fact, bridge.query, bridge.alternate, False)
    return _select(cloud, question, [target_lane], rival, {target_lane.key: pool},
                   duration, None, trace)


def _answer_short(corpus, cloud, film, question, anchor, duration):
    clip = corpus.clip(film, 0, duration)
    audio, audio_call = listen(cloud, question, clip, "FULL")
    trace = [audio_call] if audio_call is not None else []
    captions = transcript(corpus, film, clip.start_ms, clip.end_ms, limit=120)
    prompt = f"""观众的问题：{question}
你收到这部影片的完整画面，原片窗口编号 FULL，范围 0–{duration} 毫秒。
问题明确指定的时刻：{anchor if anchor is not None else "无"}。
直接看画面核对需要回答的事实和所在的时间。每个片段的 source 都填 FULL。
带时码的原声转写：{captions or "无"}
同期原声复听：{audio or "无"}

{VIEWER_ANSWER}"""
    if duration < 2250:
        frame_times = (0, max(0, duration - 120))
        visuals = {"images": tuple(corpus.frame(film, time_ms) for time_ms in dict.fromkeys(frame_times))}
        prompt += f"\n画面按顺序来自原片时刻 {frame_times[0]} 和 {frame_times[-1]} 毫秒。"
    else:
        visuals = {"video": (clip.video,)}
    reply = cloud.chat(prompt, model=cloud.main_model, effort="xhigh",
                       json_output=True, max_tokens=4800, **visuals)
    return viewer_result(reply, film, {"FULL": (0, duration)}, trace, "final_direct")


def investigate(corpus, cloud, film, question, anchor=None):
    """Check the causal link against original footage and a plausible lookalike."""
    duration = corpus.duration_ms(film)
    if duration < 1:
        raise ValueError("The source video has no playable duration.")
    anchor = min(duration, max(0, round(anchor * 1000))) if anchor is not None else None
    if duration <= DIRECT_VIEW_MAX_MS:
        return _answer_short(corpus, cloud, film, question, anchor, duration)

    trace, seen = [], []
    lanes, chain = _plan(corpus, cloud, film, question, anchor, duration, trace)
    pools = {lane.key: _find(corpus, film, lane, anchor, duration, []) for lane in lanes}
    reverse = "核对同名对象、相似场景、因果倒置和交接方向" if chain else ""
    first = _select(cloud, question, lanes, reverse, pools, duration, anchor, trace)
    _inspect(corpus, cloud, film, question, first, seen, trace)
    established = {row["lane"] for row in seen if row["verdict"] in ("direct", "inferred")}
    if chain or len(established) < len(lanes):
        second = _connected_queries(corpus, cloud, film, question, chain, lanes, seen, duration, trace)
        if second:
            _inspect(corpus, cloud, film, question, second, seen, trace)
    observations = "\n\n".join(
        f"{row['evidence_id']} {row['start_ms']}–{row['end_ms']} ms，核验={row['verdict']}。"
        f"\n观察 {row['observation']}\n原话 {row['quote']}\n原声 {row['audio']}"
        f"\n区分候选 {row['distinction']}" for row in seen
    )
    prompt = f"""观众的问题：{question}
根据实际的物件、对白、角色、动作方向和场景连接回答。区别相似候选，避免把先后顺序误认为因果。
clips 的 source 必须是下列原片窗口编号。每个片段的起止时间须落在对应窗口内。

{VIEWER_ANSWER}

原片核验记录：\n{observations}"""
    reply = cloud.chat(prompt, model=cloud.main_model, effort="xhigh",
                       json_output=True, max_tokens=6500)
    windows = {row["evidence_id"]: (row["start_ms"], row["end_ms"]) for row in seen}
    return viewer_result(reply, film, windows, trace, "final")
