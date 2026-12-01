"""Answer dialogue-led questions from the full timed dialogue when it fits."""
from collections import defaultdict
import hashlib
import json
import re
from pathlib import Path
from time import monotonic

from .provider import ArkError
from .presentation import VIEWER_STYLE, read_answer
from .route import Index, json_object, normalized, retrieve, run as evidence_loop, save


MAX_DIALOGUE_CHARACTERS = 22000
VISUAL_TERMS = ("什么颜色", "哪种颜色", "手势", "左手", "右手", "哪只手", "穿着", "表情", "画面中",
                "画面里", "站在左", "站在右", "镜头前", "谁入画", "海报上", "长什么样")


def needs_picture(question):
    return any(term in question for term in VISUAL_TERMS) or bool(re.search(
        r"颜色|什么色|[红橙黄绿青蓝紫黑白灰粉棕褐金银](?:色|的).{0,12}(?:还是|或)|什么样子|什么款式", question))


def clock(ms):
    sec = int(ms) // 1000
    return f"{sec//60:02d}:{sec%60:02d}"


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


def run(db_path,media_path,question,model,output_dir,provider,*,gate_model,pg_store,latest_question=None,anchor_question=None):
    start = monotonic()
    out = Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    trace = []
    def record(stage, **details):
        trace.append(dict(stage=stage,at_seconds=round(monotonic()-start,3),**details))
        save(out/"trace.json",trace)
    visual_question = needs_picture(latest_question or question)
    def fallback(reason):
        record("fallback",reason=reason)
        result = evidence_loop(db_path,media_path,question,model,out/"evidence-loop",provider,gate_model=gate_model,pg_store=pg_store,
                               anchor_question=anchor_question or latest_question or question, require_visual=visual_question)
        result.update(branch="full_evidence_loop",fallback_reason=reason,elapsed_seconds=round(monotonic()-start,3))
        save(out/"result.json",result)
        return result
    if visual_question:
        return fallback("题面明确要求辨认原画")
    index = Index(db_path,media_path,pg_store=pg_store)
    dialogue,references,coverage = collect_dialogue(index)
    record("dialogue",**coverage,characters=len(dialogue))
    if not coverage["subtitle_rows"] or len(dialogue)>MAX_DIALOGUE_CHARACTERS:
        return fallback("可用的全片字幕篇幅超出快路范围或缺少屏幕字幕")
    retrieval_start = monotonic()
    hits, _, _ = retrieve(index, question, provider.embed_query)
    # A few retrieved scene summaries can identify speakers. The original timed lines
    # remain available for checking every substantive claim.
    scenes = [(r,s) for r,s in hits if r.kind in {"scene","chapter"}]
    scenes.sort(key=lambda v:(-(v[1]["vector"]+v[1]["keyword"]),-v[1]["weighted_terms"],-v[1]["cosine"],v[0].start_ms))
    hints=[]
    for i,(row,_) in enumerate(scenes[:8],1):
        ref=f"S{i:02d}"
        references[ref]=[{"id":row.id,"start_ms":row.start_ms,"end_ms":row.end_ms,"source":row.source}]
        hints.append(f"{ref} {clock(row.start_ms)}–{clock(row.end_ms)} {row.body}")
    retrieval_seconds=monotonic()-retrieval_start
    record("initial_retrieval",hits=len(hits),scene_hints=len(hints),seconds=round(retrieval_seconds,3))
    save(out/"reference-map.json",references)
    prompt = (VIEWER_STYLE + "\n回答这道影片问题："+question+"\n下面是全片按时间排列的对白，以及通过本题检索命中的场景线索。"
              "用有出处的原话和实际行动解释原因。区分人物之间的解释、人物原本的想法、实际发生的后续行为，"
              "说明哪一处属于根据行为作出的推断。分清谁说、谁做、为谁、向谁。只在证据支持时认定人物身份。"
              "对照前后场景及相邻对白，核对事件发生顺序，区分先前行动和人物事后给出的解释。场景提要可能有误，具体原话优先。"
              "字幕与转写中的人称、动作对象或否定不同时，连读相邻字幕，对照已有复听。"
              "若影响答案的分歧仍未解开，写出具体缺口并请求核验。"
              "下列时间均为分:秒。返回单个 JSON 对象。先判断依据类型 basis。"
              "只凭对白可答时，basis=dialogue，status=answer，附 answer_parts。用 D 引用原话，场景线索可附 S。至少一项须有 D。"
              "辨认外观、位置、动作等必须看到画面的细节时，basis=visual，status=review，写明 gap；"
              "其余缺口也返回 status=review。"
              "\n全片字幕原句，括号说明补充音源。每一行句首为对应原片时码。\n"+dialogue+
              "\n与原题相关的生成式场景提要，供角色或地点定位。\n"+"\n".join(hints))
    (out/"model-input.txt").write_text(prompt,encoding="utf-8")
    prompt_hash=hashlib.sha256(prompt.encode()).hexdigest()
    call_start=monotonic()
    try:
        reply=provider.chat(model,prompt,stage="fast_final",low=False)
    except ArkError as exc:
        if exc.code != "Incomplete":
            raise
        record("incomplete_answer",request_id=exc.request_id)
        return fallback("首轮正文为空或未完整返回")
    response_seconds=monotonic()-call_start
    save(out/"raw-response.json",reply)
    try:
        decision=json_object(reply["text"])
        answer,requested_refs,links=read_answer(decision)
        if not isinstance(requested_refs, list):
            raise ValueError("Expected a list of references")
        valid_refs=[r for r in requested_refs if isinstance(r,str) and r in references]
        visual_question = visual_question or decision.get("basis") == "visual"
        direct=any(r.startswith("D") for r in valid_refs)
        supported=(decision.get("status")=="answer" and isinstance(answer,str) and answer.strip()
                   and decision.get("basis")=="dialogue" and not visual_question
                   and len(valid_refs)==len(requested_refs) and direct)
    except (ValueError,TypeError):
        decision={}; valid_refs=[]; supported=False
    record("joint_evidence_and_answer",request_id=reply["request_id"],seconds=round(response_seconds,3),
           model=reply["model"],input_sha256=prompt_hash,refs=valid_refs,status=decision.get("status"))
    if not supported:
        return fallback(decision.get("gap") or "没有取得可回查的原始依据")
    result={"question":question,"answer":answer,"model":reply["model"],"request_id":reply["request_id"],
            "source_sha256":index.sha,"final_effort":"provider_default","branch":"full_dialogue",
            "refs":valid_refs,"links":links,"coverage":coverage,"retrieval_backend":"PostgreSQL + pgvector",
            "elapsed_seconds":round(monotonic()-start,3),"timings":{"search_seconds":round(retrieval_seconds,3),
            "final_seconds":round(response_seconds,3)},"usage":reply.get("usage",{})}
    result["citation_ranges"] = [
        {"start_ms": min(line["start_ms"] for line in references[ref]),
         "end_ms": max(line["end_ms"] for line in references[ref]),
         "title": "剧情对白 " + ref if ref.startswith("D") else "查看相关场景", "ref": ref}
        for ref in valid_refs]
    save(out/"result.json",result)
    return result


