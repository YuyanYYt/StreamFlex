"""Scoped, source-backed direct answers with optional original-media verification."""
from concurrent.futures import ThreadPoolExecutor
import re
from subprocess import SubprocessError
from time import monotonic

from .attribution import INSTRUCTIONS as ATTRIBUTION_INSTRUCTIONS
from .evidence_context import DIRECT, evidence_line, original_line
from .presentation import VIEWER_STYLE, clean_prose, matches_viewer_language, read_answer, viewer_language
from .provider import ArkError
from .relation_clues import kinship_sources, normalize_kinship_query, subject_starts
from .review_location import match_review_hint
from .route import Index, Row, explicit_time, json_object, retrieve, review_targets, save, source_observation
from .valve_context import Evidence, anchor_context, assemble, numbered_narration, read_initial, read_related_originals

REASONING_EFFORT = "medium"
REVIEW_MODES = {
    "visual": ("video",),
    "audio": ("audio",),
    "audiovisual": ("video", "audio"),
}
PLACEHOLDERS = re.compile(r"\[([^\]\n]+)\]\(#\)|［([^］\n]+)］\(#\)")


def prepare(index, hits, vector, relations, query, question, user_times, scope):
    evidence = Evidence(person_aliases=tuple(entity.aliases for entity in getattr(relations, "entities", {}).values()
                                             if not entity.is_object))
    seeds, centers = read_initial(index, hits, query, user_times, scope, evidence)
    sequence_count, sequence_refs = numbered_narration(index, evidence)
    required = list(dict.fromkeys([*sequence_refs, *anchor_context(index, hits, evidence)]))
    base_refs = list(evidence.entries)
    prior = "\n".join(line[6:] for line in question.splitlines() if line.startswith("user: "))
    expanded = relations.expand(index, query, prior, vector, seeds)
    additions, witnesses, evidence.relative_aliases, bridge = kinship_sources(
        index, relations, query, vector, seeds, {r.id for r in expanded}, allow_bridge=scope == "whole" and not user_times)
    mentioned = {a for names in evidence.person_aliases if any(n in query for n in names) for a in names}
    evidence.participant_aliases = tuple(sorted(mentioned | set(evidence.relative_aliases)))
    evidence.subject_times = tuple(subject_starts(index, relations, evidence.relative_aliases or mentioned))
    graph_refs = read_related_originals(index, [*expanded, *additions], evidence, set(base_refs), centers)
    for row in witnesses:
        ref = evidence.add(row, "kinship_original")
        if ref not in required:
            required.append(ref)
    if bridge:
        event, reading = bridge
        anchor = evidence.add(event, "subject_status_bridge")
        ref = evidence.add(reading, "subject_status_reading", anchor=anchor)
        if ref not in required:
            required.append(ref)
        evidence.status_review = (anchor, min(event.end_ms - 1, reading.start_ms + 6000))
    return evidence, base_refs, graph_refs, required, sequence_count


def intent_targets(index, evidence, hits, user_times, scope, modes, question):
    if user_times:
        refs = [evidence.add(Row(f"time:{t}", "frame", t, t + 1, "", "", "", set()), "viewer_time")
                for t in user_times[:2]]
    else:
        if modes == ("audio",):
            ranked = sorted((hit for hit in hits if original_line(hit[0])),
                            key=lambda hit: (-hit[1]["weighted_terms"], hit[0].start_ms))
        else:
            ranked = sorted((hit for hit in hits if hit[0].kind == "frame"),
                            key=lambda hit: (-hit[1]["cosine"], hit[0].start_ms))
        edge = index.edge_scenes(scope)
        rows = [row for row, _ in ranked if not edge or any(
            scene.start_ms <= row.mid < scene.end_ms for scene in edge)]
        rows = rows or edge or [row for row, _ in hits if original_line(row)]
        refs = [evidence.add(rows[0], "review_location")] if rows else []
    return [{"ref": ref, "mode": mode, "hint": question} for ref in refs for mode in modes]


def observe(index, output, provider, review_model, question, current_question, evidence, user_times, targets, record):
    specifications = review_targets(index, evidence.entries, targets, user_times=user_times,
                                    origins=evidence.origins, question=current_question)
    if not specifications:
        return []
    observations = []
    with ThreadPoolExecutor(max_workers=min(4, len(specifications))) as pool:
        jobs = [pool.submit(source_observation, index, output, provider, review_model, question, target)
                for target in specifications]
        for job in jobs:
            try:
                observation, details = job.result()
            except (ArkError, OSError, SubprocessError, ValueError) as exc:
                record("source_review_failed", error_type=type(exc).__name__)
                continue
            ref = evidence.add(observation, "source_review")
            observations.append(ref)
            record("source_review", ref=ref, **details)
    return observations


def verified_state_material(evidence, query, required, observations):
    """Use original identity and status evidence for a verified person's state."""
    supported = [ref for ref in required if any(origin["phase"] in {"kinship_original", "subject_status_reading"}
                                              for origin in evidence.origins[ref])]
    refs = sorted(set([*supported, *observations]),
                  key=lambda ref: (evidence.entries[ref].start_ms, ref))
    return "\n".join(evidence_line(ref, evidence.entries[ref], query, 900) for ref in refs), refs


def answer(index, output, provider, model, review_model, intent, relations, question, current_question, query, record,
           *, intent_error="", handoff=None):
    began = monotonic()
    query = normalize_kinship_query(query, relations)
    user_times = list(dict.fromkeys(t for t in explicit_time(current_question) if 0 <= t < index.duration))
    vector_holder = []

    def embed(text):
        vector = provider.embed_query(text)
        vector_holder.append(vector)
        return vector

    hits, embedding_seconds, _ = retrieve(index, query, embed)
    record("three_valves_base_retrieved", seconds=round(monotonic() - began, 3),
           embedding_seconds=round(embedding_seconds, 3))
    evidence, base_refs, graph_refs, required, sequence_count = prepare(
        index, hits, vector_holder[0], relations, query, question, user_times, intent.scope)
    search_seconds = monotonic() - began
    record("three_valves_retrieval", seconds=round(search_seconds, 3), embedding_seconds=round(embedding_seconds, 3),
           graph_originals=len(graph_refs), base_rows=len(base_refs), numbered_narration=sequence_count)
    act = REVIEW_MODES.get(intent.evidence, ())
    observations, review_seconds, final_seconds = [], 0.0, 0.0

    def review(targets, modes):
        nonlocal review_seconds
        start = monotonic()
        found = observe(index, output, provider, review_model, question, current_question,
                        evidence, user_times, targets, record)
        review_seconds += monotonic() - start
        checked = {evidence.entries[ref].source.split(":", 1)[0] for ref in found}
        if "原片流信息" in checked:
            checked.add("audio")
        return found if set(modes).issubset(checked) else []

    focused_status = evidence.status_review and intent.subject_status and not user_times and act in ((), ("video",))
    if focused_status:
        anchor, at = evidence.status_review
        observations = review([{"ref": anchor, "at_ms": at, "mode": "video",
                                "hint": "只记录眼前实拍的仪表读数和同一人的动作，忽略音轨和对白字幕；省略受伤、动机及死因等未直接观察到的内容。"}], ("video",))
        if act and not observations:
            return None
    elif act:
        chosen = None
        if not user_times:
            # This path runs before the first writing call. It needs the same
            # timed evidence and location checks as a model-requested review.
            assemble(index, evidence, query, base_refs, graph_refs, required)
            chosen, reason = match_review_hint(index, evidence, None, current_question, current_question, intent.scope)
            record("review_location", requested_ref=None, selected_ref=chosen, reason=reason, hint=current_question)
        targets = ([{"ref":chosen, "hint":current_question, "mode":need} for need in act] if chosen else
                   intent_targets(index, evidence, hits, user_times, intent.scope, act, current_question))
        observations = review(targets, act)
        if not observations:
            return None

    review_anchors = [evidence.refs[row.id] for row, score in hits if row.kind in {"frame", "clip", "scene", "event"}][:12]
    anchors = "\n".join(f"{ref} [{evidence.entries[ref].start_ms},{evidence.entries[ref].end_ms}]"
                        for ref in review_anchors)
    if intent_error or intent.evidence == "uncertain":
        intent_note = "问题意图待定；直接读本轮原问题，用已有证据回答。仅在关键疑点需要核验时请求回看。"
    else:
        intent_note = f"问题意图：{intent.evidence}，范围：{intent.scope}。"
    if focused_status and observations:
        labels = {entity.aliases[0] for entity in relations.entities.values() if not entity.is_object
                  and set(entity.aliases).intersection(evidence.relative_aliases)}
        if len(labels) == 1:
            intent_note += f"片内关系证据确认要回答的人物是{labels.pop()}。"
        intent_note += ("用一小段回答，直接称呼被问人物，使用片内确认的姓名，省去题面中用来指代此人的其他人物。"
                        "按实际读数、随后动作、可能原因的顺序写，片段链接负责显示时码，正文无需念出时间。"
                        "保留读数的原值、测量对象和时点。仪表只证明当时测到的状态，不用它断言之后的读数或外部环境。"
                        "用「从画面看，很可能……」表达有依据的因果推断，省去画外音、未核实的伤势、医学诊断和人物意图。")
    explain_change = intent.attitude_change and not intent_error
    if explain_change or intent_error or intent.evidence == "uncertain":
        intent_note += ("若问态度或立场为何改变，先解释原因。结合外部经历与当事人自己的实际选择，"
                        "在原始证据里找能解释其动机的具体行为；言行有反差或变化已有铺垫时，把这个行为和推断一起讲清。"
                        "按时码区分先后，是后来才给出的解释就按后来写。")
    for attempt in range(2):
        if focused_status and observations:
            material, submitted = verified_state_material(evidence, query, required, observations)
        else:
            material, submitted = assemble(index, evidence, query, base_refs, graph_refs, required,
                                           user_times=user_times, observations=observations)
        if handoff is not None:
            handoff.clear()
            for ref in [*observations, *evidence.protected]:
                # Use an actual constituent in the fallback, which builds its own
                # reference namespace and validates IDs against the film index.
                raw = max((evidence.entries[r] for r in evidence.members.get(ref, (ref,))), key=lambda r: len(r.body))
                if raw.id not in handoff:
                    handoff[raw.id] = raw
                if len(handoff) >= 20:
                    break
        direct = {ref for ref in submitted if evidence.entries[ref].kind in DIRECT and original_line(evidence.entries[ref])}
        if not direct or not set(observations).issubset(direct):
            return None
        delivery = {"submitted": {ref: evidence.describe(ref) for ref in submitted},
              "material": material, "numbered_narration": sequence_count,
              "intent": {"evidence":intent.evidence, "scope":intent.scope,
                         "attitude_change":None if intent_error else intent.attitude_change, "error":intent_error},
              "available_review_anchors":review_anchors, "source_observations":list(observations)}
        if attempt == 0:
            save(output / "three-valves-first-delivery.json", delivery)
        save(output / "three-valves-delivery.json", delivery)
        prompt = (f"{VIEWER_STYLE}\n{viewer_language(query)}\n观众的问题和上文：{question}\n{intent_note}\n"
                  "上文只用于理解指代。逐项写出原话或原片核验支持的原因与结果，特别留意相邻字幕的主语、动作和对象。"
                  "别人的猜测应当写明是谁猜的；人物自己的解释优先。不同时间的对白各归各场，"
                  "日期、见面方式或行动人的身份缺少依据时略去。选最能回答问题的情节，不逐句转述或引用语气词。"
                  "如果证据提供了连续编号的步骤，请按序号完整回答。"
                  "scene 和 chapter 给出标注时段内的场景背景，一个窗口可能有转场。核定发言人时，"
                  "把同一话轮的原句、称呼和应答关系与同期场景记录对齐：谁开口、对谁说、提到谁。"
                  "这些线索相互印证时可以写出姓名或身份。转场后重新辨认，单凭在场、相似衣着或上一个镜头不能指认。"
                  "解释成因时，把遇事前后的状态、原始读数与结果按时间对照，区分亲眼可见的状态和由此推断的原因。"
                  "只问归属时直接给身份和最能区分发言人的同期依据，无需重述整场。"
                  "若姓名只是枝节，直接用有依据的角色称谓讲清剧情。若观众正在问谁说的，或归属会改变结论，"
                  "而同期线索仍冲突或分不清，就以该句原话编号和时段请求最合适的音画核验。"
                  "图谱和概要供定位、解释；只给原句或 observation 的编号绑定引用。"
                  "如果关键疑点需要亲眼看或听才能回答，并且尚无对应原片核验记录，"
                  "在 review 里填写 mode（frames、video、audio 或 audiovisual）、已有 ref、具体 hint 和 at_ms。"
                  "时码未知填 -1。未定位可填空 ref。已有充分依据或本题已做过对应核验时，"
                  "使用 mode=none，ref 和 hint 留空。text 只写正文，禁止自造 Markdown 引用。\n"
                  f"本题已完成的原片核验记录编号：{observations}\n可复核的原片时段（毫秒）：\n{anchors}\n"
                  f"证据材料（原片绝对毫秒）：\n{material}\n\n本轮要回答：{current_question}\n")
        if explain_change:
            prompt += ("把正文分在 answer_parts（促成变化的原因）、conduct_parts（过程中当事人做过的具体事及其含义）、"
                       "outcome_parts（后来表现）。各段直接展示给观众。有同期原话解释当事人为何这样做时，"
                       "把行为和那句理由连起来，写出它如何帮助理解转变。用最有说明力的例子，缺少某类依据可留空。")
        else:
            prompt += ("直接回答本轮的问题。问某句的发言人时，已有原话称呼和场景线索能共同确认姓名就给出姓名；"
                       "用该句的同期原话或核验记录作为引用。只在身份关键而依据有歧义时请求回看。")
        prompt += "\n" + ATTRIBUTION_INSTRUCTIONS
        pass_number = attempt + 1
        record("three_valves_synthesis_started", pass_number=pass_number)
        first_content_seen = False

        def first_content(seconds):
            # A dropped HTTP stream can retry within the same synthesis pass.
            nonlocal first_content_seen
            if not first_content_seen:
                first_content_seen = True
                record("three_valves_first_content", pass_number=pass_number, first_content_seconds=round(seconds, 3))

        starting = monotonic()
        try:
            reply = provider.chat(model, prompt, stage="valves_final", synthesis_effort=REASONING_EFFORT,
                                  explain_change=bool(explain_change), on_first_content=first_content)
            response = json_object(reply["text"], reject_arrays=True)
            save(output / f"three-valves-response-{attempt+1}.json", {"response":response,
                 "request_id":reply.get("request_id"),"model":reply.get("model"),"usage":reply.get("usage")})
        except (KeyError, ValueError) as exc:
            record("three_valves_invalid_reply", error_type=type(exc).__name__)
            return None
        except ArkError as exc:
            if exc.code not in {"Incomplete", "NonJSON"}:
                raise
            record("three_valves_invalid_reply", error_type=exc.code)
            return None
        final_seconds += monotonic() - starting
        check = response.get("review")
        if not isinstance(check, dict) or not isinstance(check.get("mode"), str):
            return None
        mode = check.get("mode")
        record("three_valves_final", seconds=round(final_seconds, 3), model=reply.get("model"),
               review=mode, request_id=reply.get("request_id"), first_content_seconds=reply.get("first_content_seconds"))
        if mode != "none":
            if attempt or observations or mode not in ("audio", "video", "frames", "audiovisual"):
                return None
            modes = ("video", "audio") if mode == "audiovisual" else (mode,)
            ref = check.get("ref")
            supplied = ref if isinstance(ref, str) and (ref in submitted or ref in review_anchors) else None
            hint = str(check.get("hint") or current_question)
            if user_times:
                targets = intent_targets(index, evidence, hits, user_times, intent.scope, modes, hint)
            else:
                chosen, reason = match_review_hint(index, evidence, supplied, hint, current_question, intent.scope)
                record("review_location", requested_ref=supplied, selected_ref=chosen, reason=reason, hint=hint)
                if not chosen:
                    return None
                targets = [{**check, "ref":chosen, "hint":hint, "mode":need,
                            "at_ms":check.get("at_ms") if chosen == supplied else None} for need in modes]
            observations = review(targets, modes)
            if not observations:
                return None
            continue

        parts = response.get("answer_parts")
        if not isinstance(parts, list):
            return None
        if explain_change:
            parts = list(parts)
            for field in ("conduct_parts", "outcome_parts"):
                paragraph = response.get(field, [])
                if not isinstance(paragraph, list):
                    return None
                if paragraph and parts:
                    parts.append({"text":"\n\n", "ref":""})
                parts.extend(paragraph)
            response["answer_parts"] = parts
        for part in parts:
            if not isinstance(part, dict) or not isinstance(part.get("text"), str):
                return None
            part["text"] = PLACEHOLDERS.sub(lambda match: match[1] or match[2], part["text"])
            if not isinstance(part.get("ref"), str) or part["ref"] not in direct:
                part["ref"] = ""
        text, refs, links = read_answer(response, direct_refs=direct)
        if not text.strip() or not refs or not matches_viewer_language(query, text):
            return None
        if observations and not set(observations).intersection(refs):
            refs += observations
        return {"question":question, "answer":text, "refs":refs, "links":links,
                "model":reply.get("model", model), "request_id":reply.get("request_id"),
                "source_sha256":index.sha, "branch":"three_valves", "final_effort":REASONING_EFFORT,
                "timings":{"search_seconds":round(search_seconds, 3), "gate_seconds":0,
                           "review_seconds":round(review_seconds, 3), "final_seconds":round(final_seconds, 3)},
                "citation_ranges":[{"ref":ref, "start_ms":evidence.display(ref).start_ms,
                                    "end_ms":evidence.display(ref).end_ms,
                                    "title":("本题已核验的原片" if ref in observations else
                                             clean_prose(evidence.display(ref).body).strip()[:42] or "查看原片证据")}
                                   for ref in dict.fromkeys(refs)]}
    return None

