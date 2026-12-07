"""Answer dialogue-led questions from the full timed dialogue when it fits."""
from collections import defaultdict
import hashlib
from pathlib import Path
from time import monotonic

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .intent import QuestionIntent, classify
from .relation_clues import normalize_kinship_query
from .provider import ArkError, final_effort
from .presentation import VIEWER_STYLE, clean_prose, matches_viewer_language, read_answer, viewer_language
from .route import Index, context_sources, json_object, normalized, retrieve, run as evidence_loop, save
from .three_valves import answer as answer_with_relations


MAX_DIALOGUE_CHARACTERS = 22000


class AnswerState(TypedDict, total=False):
    intent: QuestionIntent
    intent_seconds: float
    intent_error: str
    fallback_reason: str
    index: Index
    dialogue: str
    references: dict
    coverage: dict
    edge: list
    prompt: str
    retrieval_seconds: float
    reply: dict
    response_seconds: float
    result: dict


def clock(ms):
    sec = int(ms) // 1000
    return f"{sec//60:02d}:{sec%60:02d}"


def usable_findings(decision, references, question):
    findings = decision.get("key_findings")
    if not isinstance(findings, list):
        return []
    usable = []
    for finding in findings[:3]:
        if not isinstance(finding, dict):
            continue
        point, ref = finding.get("point"), finding.get("ref")
        if (not isinstance(point, str) or not isinstance(ref, str) or ref not in references
                or not ref.startswith("D")):
            continue
        point = clean_prose(point).strip()
        if point and matches_viewer_language(question, point):
            usable.append((finding.get("kind"), point, ref))
    return usable


def keep_key_findings(answer, refs, findings):
    """Retain sourced findings that the model omitted from its own final prose."""
    seen = {ref for ref in refs if isinstance(ref, str)}
    for _, point, ref in findings:
        if ref in seen:
            continue
        if normalized(point) not in normalized(answer):
            answer = answer.rstrip() + ("" if answer.rstrip().endswith(("。","！","？",".","!","?")) else "。")
            answer += point if point.endswith(("。","！","？",".","!","?")) else point + "。"
        refs.append(ref)
        seen.add(ref)
    return answer, refs


def collect_dialogue(index):
    captions = index.by_kind["subtitle"]
    alternatives = []
    for row in index.by_kind["asr"]:
        reviewed = "复听" in row.source
        overlapping = [r for r in captions if r.start_ms < row.end_ms and r.end_ms > row.start_ms]
        # Suppress an ASR line only if the local captions actually contain the same words.
        # Equality (not substring) preserves negation and omitted subjects on either side.
        speech = normalized(row.body)
        texts = [normalized(r.body) for r in overlapping]
        same_words = speech in texts or speech == "".join(texts)
        if reviewed or not same_words:
            alternatives.append(row)
    eligible = sorted([*captions,*alternatives], key=lambda r:(r.start_ms,r.end_ms,r.id))
    groups = defaultdict(list)
    last_seen = {}
    for row in eligible:
        key = (row.source,normalized(row.body))
        last = last_seen.get(key)
        last_seen[key] = row.end_ms
        if not key[1] or (last is not None and row.start_ms-last < 650):
            continue
        groups[row.start_ms//10000].append(row)
    summaries, references = [], {}
    retained = 0
    for i,group in enumerate(groups.values(),1):
        label = f"D{i:03d}"
        references[label] = [{"id":r.id,"start_ms":r.start_ms,"end_ms":r.end_ms,"source":r.source} for r in group]
        phrases = []
        for row in group:
            source = ""
            if row.kind == "asr":
                source = "〔复听〕" if "复听" in row.source else "〔声〕"
                if "部分" in row.source or "不清" in row.source:
                    source = "〔部分可辨〕"
            phrases.append(clock(row.start_ms)+" "+row.body+source)
        retained += len(group)
        summaries.append(label+" "+"｜".join(phrases))
    return "\n".join(summaries),references,{"subtitle_rows":len(captions),"alternative_rows":len(alternatives),
            "retained_utterances":retained,"groups":len(groups),"last_end_ms":max((r.end_ms for r in eligible),default=0)}


def run(db_path,media_path,question,model,output_dir,provider,*,gate_model,pg_store,latest_question=None,anchor_question=None,
        intent_model=None, review_model=None, separate_judgment=False, relations=None):
    start = monotonic()
    out = Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    trace = []
    def record(stage, **details):
        trace.append(dict(stage=stage,at_seconds=round(monotonic()-start,3),**details))
        save(out/"trace.json",trace)
    current_question = anchor_question or latest_question or question
    source_handoff = {}

    def route_intent(_state):
        begin = monotonic()
        error = ""
        lookup = normalize_kinship_query(current_question, relations)
        context = question[:-len(current_question)] + lookup if current_question and question.endswith(current_question) else question
        try:
            intent, request_id = classify(provider, intent_model or gate_model, lookup, context)
        except (ValueError, ArkError) as exc:
            if isinstance(exc, ArkError) and exc.status not in {0,429,500,502,503,504} and exc.code not in {
                    "Incomplete", "IntentFormatUnsupported"}:
                raise
            intent = QuestionIntent(evidence="uncertain", scope="whole", attitude_change=False)
            request_id = getattr(exc, "request_id", None)
            error = getattr(exc, "code", type(exc).__name__)
            record("invalid_intent", error=error)
        seconds = round(monotonic() - begin, 3)
        fields = intent.model_dump()
        if error:
            fields["attitude_change"] = None
        record("intent", **fields, request_id=request_id, seconds=seconds)
        reason = {"visual": "需辨认原画", "audio": "需核验原声", "audiovisual": "需核验音画", "uncertain": "需逐项判断证据"}.get(intent.evidence, "")
        return {"intent": intent, "intent_seconds": seconds, "intent_error": error, "fallback_reason": reason}

    def deep(state):
        reason = state["fallback_reason"]
        intent = state["intent"]
        record("evidence_path" if separate_judgment else "fallback", reason=reason)
        result = evidence_loop(db_path, media_path, question, model, out/"evidence-loop", provider,
                               gate_model=gate_model, pg_store=pg_store, anchor_question=current_question,
                               require_visual=intent.evidence in {"visual","audiovisual"},
                               require_audio=intent.evidence in {"audio","audiovisual"},
                               scope=intent.scope, review_model=review_model, source_handoff=source_handoff)
        result["branch"] = "full_evidence_loop"
        if not separate_judgment:
            result["fallback_reason"] = reason
        return {"result": result}

    def three_valves(state):
        index = Index(db_path, media_path, pg_store=pg_store)
        result = answer_with_relations(index, out, provider, model, review_model or gate_model,
                                       state["intent"], relations, question, current_question,
                                       latest_question or current_question, record, intent_error=state["intent_error"],
                                       handoff=source_handoff)
        if result is None:
            return {"fallback_reason": "仍需逐项补证或核验原片"}
        return {"result": result}

    def read_dialogue(_state):
        index = Index(db_path,media_path,pg_store=pg_store)
        dialogue,references,coverage = collect_dialogue(index)
        record("dialogue",**coverage,characters=len(dialogue))
        if not coverage["subtitle_rows"] or len(dialogue)>MAX_DIALOGUE_CHARACTERS:
            return {"fallback_reason": "可用的全片字幕篇幅超出快路范围或缺少屏幕字幕"}
        return {"index": index, "dialogue": dialogue, "references": references, "coverage": coverage}

    def prepare(state):
        index, dialogue = state["index"], state["dialogue"]
        references = dict(state["references"])
        retrieval_start = monotonic()
        hits, _, _ = retrieve(index, current_question, provider.embed_query)
        edge = index.edge_scenes(state["intent"].scope) if state["intent"].scope != "whole" else []
        scenes = list({row.id: row for row in edge + context_sources(hits, index)}.values())[:8]
        edge_ids = {row.id for row in edge}
        parents = [row for row in scenes if row.kind != "chapter"]
        linked = index.linked_dialogue(parents, current_question) if pg_store is not None and parents else {}
        dialogue_refs = {item["id"]: ref for ref, items in references.items() for item in items}
        hints, focused_hints = [], []
        for i,row in enumerate(scenes,1):
            section = focused_hints if row.id in edge_ids else hints
            ref=f"S{i:02d}"
            references[ref]=[{"id":row.id,"start_ms":row.start_ms,"end_ms":row.end_ms,"source":row.source}]
            section.append(f"{ref} {clock(row.start_ms)}–{clock(row.end_ms)}")
            lines = [f'{dialogue_refs[r.id]} {clock(r.start_ms)} {r.body}'
                     for r in linked.get(row.id, []) if r.id in dialogue_refs]
            if lines:
                section.append("同期原文：" + "｜".join(lines))
            section.append("生成提要（供定位）：" + row.body)
        if focused_hints:
            hints += ["题面明确指向的场景。先引用这里的现场对白或动作，再解释原因。"] + focused_hints
        retrieval_seconds=monotonic()-retrieval_start
        record("initial_retrieval",hits=len(hits),scene_hints=len(scenes),
               linked_lines=sum(map(len,linked.values())),seconds=round(retrieval_seconds,3))
        save(out/"reference-map.json",references)
        prompt = (VIEWER_STYLE + "\n" + viewer_language(current_question) + "\n回答这道影片问题：" + question
                  + "\n历史答复只用来理解指代。事件提要帮助定位，以同期原话和可见动作支撑结论。"
                  "用有出处的原话和实际行动解释原因。区分人物之间的解释、人物原本的想法、实际发生的后续行为，"
                  "说明哪一处属于根据行为作出的推断。分清谁说、谁做、为谁、向谁。只在证据支持时认定人物身份。"
                  "对照前后场景及相邻对白，核对事件发生顺序，区分先前行动和人物事后给出的解释。场景提要可能有误，具体原话优先。"
                  "字幕与转写中的人称、动作对象或否定不同时，连读相邻字幕，对照已有复听。"
                  "优先引用直接解释问题的对话或行动。被迫接受、初期鼓励和事后认可，分别只能证明它们自身。"
                  "问某个动作为什么发生，优先写当场发生了什么，让人物接下来这么做，再补充有依据的背景。"
                  "问人物为什么逐渐转变时，分开找双方的线索：别人怎样对待他，以及他自己做过哪件事表现出在意或愿意承担。"
                  "成稿前核对两类线索。只看到初期抵触和事后认可时，继续读命中事件的同期原文，找当事人具体做了什么、替谁着想。"
                  "两类线索都有时各写一个具体例子，包括表面与题面措辞无关的行动。"
                  "相同或相近台词在不同时间出现时，按本场说话人和前后对白判断含义。"
                  "一个关键推断可以由前面引用的多条线索共同支撑。顺带的细节缺失时，直接写已有依据的解释。"
                  "先填 key_findings，再写正文。只列最多三个可以直接用来回答本题的要点，逐条填写 point 和真实存在的对白 ref。"
                  "kind 填 cause（能解释原因的具体事件或原话）、choice（人物自己的主动行动或选择）、"
                  "background（原有态度或场景背景）或 outcome（后来表现或他人评价）。"
                  "point 写成能直接放进最终正文的自然句子。推断在句中用‘从这里看’之类的说法标明。"
                  "人物变化题优先找真正的原因和当事人的主动选择，起初状态、被迫继续和旁人的事后评价只能作背景。"
                  "开头的劝说、退出被阻止或后来留下，只说明当时发生的事，需要和能体现态度变化的证据连起来。"
                  "把每条 key_findings 都写进正文，对应的原话或短动作也绑定同一个 ref。"
                  "下列时间均为分:秒。返回单个 JSON 对象。先判断依据类型 basis。"
                  "只凭对白可答时，basis=dialogue，status=answer，附 answer_parts。用 D 引用原话，场景线索可附 S。至少一项须有 D。"
                  "辨认外观、位置、动作等必须看到画面的细节时，basis=visual，status=review，写明 gap；"
                  "只有问题的主要内容仍依赖核验时才返回 status=review。可作答时须保留外层对象，结构为"
                  '{"key_findings":[{"kind":"cause","point":"一句有依据的关键发现","ref":"对应的对白编号"}],"status":"answer","basis":"dialogue","gap":"","answer_parts":[{"text":"有出处的短语","ref":"对应的对白编号"},{"text":"其余叙述","ref":""}]}。'
                  "\n全片字幕原句，括号说明补充音源。每一行句首为对应原片时码。\n" + dialogue
                  + "\n检索到的场景和事件。优先读下列同期原文确定相关动作和话轮。\n" + "\n".join(hints))
        (out/"model-input.txt").write_text(prompt,encoding="utf-8")
        return {"prompt": prompt, "edge": edge, "references": references, "retrieval_seconds": retrieval_seconds}

    def generate(state):
        prompt = state["prompt"]
        call_start=monotonic()
        try:
            reply=provider.chat(model,prompt,stage="fast_final",low=False)
        except ArkError as exc:
            if exc.code != "Incomplete":
                raise
            record("incomplete_answer",request_id=exc.request_id)
            return {"fallback_reason": "首轮正文为空或未完整返回"}
        response_seconds=monotonic()-call_start
        save(out/"raw-response.json",reply)
        return {"reply": reply, "response_seconds": response_seconds}

    def validate(state):
        reply, references, edge = state["reply"], state["references"], state["edge"]
        response_seconds = state["response_seconds"]
        prompt_hash = hashlib.sha256(state["prompt"].encode()).hexdigest()
        intent = state["intent"]
        format_error = None
        try:
            decision=json_object(reply["text"], reject_arrays=True)
            if decision.get("status") == "answer" and "basis" not in decision:
                raise ValueError("可作答回包缺少 basis")
            if decision.get("status") not in ("answer", "review"):
                raise ValueError("回包缺少有效的 status")
            answer,requested_refs,links=read_answer(decision)
            if not isinstance(requested_refs, list):
                raise ValueError("Expected a list of references")
            if isinstance(answer, str) and answer.strip() and not matches_viewer_language(current_question, answer):
                raise ValueError("首轮答复语言与本轮问题不一致")
            findings = usable_findings(decision, references, current_question)
            if decision.get("status") == "answer" and isinstance(answer, str) and answer.strip():
                answer, requested_refs = keep_key_findings(answer, requested_refs, findings)
            valid_refs=[r for r in requested_refs if isinstance(r,str) and r in references]
            visual_question = decision.get("basis") == "visual"
            direct=any(r.startswith("D") for r in valid_refs)
            coverage_ok = not intent.attitude_change or any(kind in {"cause","choice"} for kind, _, _ in findings)
            scoped = (not edge or any(edge[0].start_ms <= item["start_ms"] < edge[0].end_ms
                for ref in valid_refs for item in references[ref]))
            supported=(decision.get("status")=="answer" and isinstance(answer,str) and answer.strip()
                       and decision.get("basis")=="dialogue" and not visual_question
                       and len(valid_refs)==len(requested_refs) and direct and coverage_ok and scoped)
            if not coverage_ok:
                format_error = "态度变化需要找到原因或当事人的主动选择"
            if not scoped:
                format_error = "首轮引用没有覆盖题面指定场景"
        except (ValueError,TypeError) as exc:
            format_error = str(exc)
            decision={}; valid_refs=[]; supported=False
        record("joint_evidence_and_answer",request_id=reply["request_id"],seconds=round(response_seconds,3),
               model=reply["model"],input_sha256=prompt_hash,refs=valid_refs,status=decision.get("status"))
        if not supported:
            if decision.get("basis") == "visual":
                intent = intent.model_copy(update={"evidence": "visual"})
            return {"fallback_reason": format_error or decision.get("gap") or "没有取得可回查的原始依据", "intent": intent}
        result={"question":question,"answer":answer,"model":reply["model"],"request_id":reply["request_id"],
                "source_sha256":state["index"].sha,"final_effort":final_effort(model),"branch":"full_dialogue",
                "refs":valid_refs,"links":links,"coverage":state["coverage"],"retrieval_backend":"PostgreSQL + pgvector",
                "elapsed_seconds":round(monotonic()-start,3),"timings":{"search_seconds":round(state["retrieval_seconds"],3),
                "final_seconds":round(response_seconds,3)},"usage":reply.get("usage",{})}
        result["citation_ranges"] = [
            {"start_ms": min(line["start_ms"] for line in references[ref]),
             "end_ms": max(line["end_ms"] for line in references[ref]),
             "title": "剧情对白 " + ref if ref.startswith("D") else "查看相关场景", "ref": ref}
            for ref in valid_refs]
        return {"result": result}

    def deliver(state):
        result = state["result"]
        result["elapsed_seconds"] = round(monotonic() - start, 3)
        result.setdefault("timings", {})["intent_seconds"] = state["intent_seconds"]
        save(out/"result.json", result)
        return {"result": result}

    graph = StateGraph(AnswerState)
    graph.add_node("classify", route_intent)
    graph.add_node("investigate", deep)
    graph.add_node("deliver", deliver)
    graph.add_edge(START, "classify")
    if separate_judgment and relations is not None:
        graph.add_node("three_valves", three_valves)
        graph.add_edge("classify", "three_valves")
        graph.add_conditional_edges("three_valves", lambda state: "result" in state,
                                    {True: "deliver", False: "investigate"})
    elif separate_judgment:
        graph.add_edge("classify", "investigate")
    else:
        for name, node in (("read_dialogue", read_dialogue), ("prepare_prompt", prepare),
                           ("generate", generate), ("validate", validate)):
            graph.add_node(name, node)
        for node, success in (("classify", "read_dialogue"), ("read_dialogue", "prepare_prompt"),
                              ("generate", "validate"), ("validate", "deliver")):
            graph.add_conditional_edges(node, lambda state: bool(state.get("fallback_reason")),
                                        {True: "investigate", False: success})
        graph.add_edge("prepare_prompt", "generate")
    graph.add_edge("investigate", "deliver")
    graph.add_edge("deliver", END)
    return graph.compile(name="film_question").invoke({})["result"]
