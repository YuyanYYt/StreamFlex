import re
from collections import defaultdict
from .evidence_context import RAW_TEXT, SUMMARIES, term_weight, terms
from .relation_clues import nearby_subject, status_reading


_REVIEW_BOILERPLATE = terms("核验确认查看原片画面镜头视频音频片段时段人物角色是否具体情况观众问题")


def match_review_hint(index, evidence, supplied, hint, question, scope):
    """Compare the proposed anchor to film-local originals and scene cues before decoding."""
    wanted = terms(hint) - _REVIEW_BOILERPLATE
    if not wanted or not getattr(index, "postings", None):
        return supplied, "given" if supplied else "unlocated"
    question_words = terms(question) - _REVIEW_BOILERPLATE
    new_words = wanted - question_words
    named = terms(" ".join(evidence.relative_aliases))
    hint_names = {a for group in evidence.person_aliases if any(a in hint for a in group) for a in group}
    anchored_person = bool(evidence.subject_times) and (hint == question or not hint_names or
                      bool(hint_names & set(evidence.relative_aliases or evidence.participant_aliases)))
    by_id = index.by_id
    ids = {ident for w in wanted for ident in index.postings.get(w, ())}
    edges = index.edge_scenes(scope)
    def in_scope(row):
        return not edges or any(row.start_ms < e.end_ms and e.start_ms < row.end_ms for e in edges)

    def score(row):
        relevant = row.words & wanted
        if not relevant:
            return 0.0
        return (term_weight(relevant, wanted, index.idf) +
                0.6 * term_weight(relevant, new_words, index.idf) +
                0.2 * term_weight(row.words, named | question_words, index.idf))

    def local(row):
        if row is None:
            return 0.0
        if row.kind in {"chapter", "event", "scene"}:
            return score(row)
        around = [s for kind in ("scene", "event") for s in index.overlapping(kind, row.mid-1, row.mid+1)]
        return max(score(row), 0.78 * max((score(s) for s in around), default=0))

    choices = [by_id[i] for i in ids if by_id[i].kind in RAW_TEXT | {"scene", "event"} and in_scope(by_id[i])]
    if not choices:
        return supplied, "given" if supplied else "unlocated"
    original = evidence.entries.get(supplied)
    if anchored_person:
        nearby = [r for r in choices if nearby_subject(evidence.subject_times, r)]
        if nearby:
            choices = nearby
    best = max(choices, key=lambda r: (score(r), r.kind in RAW_TEXT, -r.start_ms, r.id))
    best_score = score(best)
    if original and in_scope(original) and (not anchored_person or nearby_subject(evidence.subject_times, original)) and local(original) >= 0.7 * best_score:
        return supplied, "confirmed"
    # A request for someone's condition has a finer anchor than a broad
    # disaster description if a retrieved event contains an actual status display.
    if anchored_person and re.search(r"状态|读数|屏显|临终|生命体征|剩余|指标|仪表|怎么死|如何死|死因|如何丧生|怎样去世", hint):
        readings = [evidence.display(r) for r in evidence.protected
                    if status_reading(evidence.display(r).body) and in_scope(evidence.display(r))
                    and nearby_subject(evidence.subject_times, evidence.display(r))]
        if readings:
            ranked = sorted(((score(r), r) for r in readings), key=lambda item: (-item[0], item[1].start_ms))
            if len(ranked)==1 or ranked[0][0] > ranked[1][0]:
                return evidence.refs[ranked[0][1].id], "status_source"
    # A lone generic match must not move a specific, otherwise valid original.
    shared = best.words & wanted
    if (len(shared) < 2 and not any(w in new_words and index.idf.get(w, 1) >= 4 for w in shared)):
        return supplied, "given" if supplied else "unlocated"
    return evidence.add(best, "review_hint"), "relocated"


# Time marks from scene descriptions are relative to their stored scene window.
# Numbers elsewhere in a chapter can be dialogue, quantities or absolute times.
RELATIVE = re.compile(r"(?<![\d.:：])(\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[-–—~至到]\s*(\d+(?:\.\d+)?)\s*(?:s\b|秒)", re.I)


def fallback_target(entries, origins, claims, question, idf, *, audio=False):
    """Prefer the scene that supports the pending explanation over an incidental first citation."""
    referenced = defaultdict(list)
    for claim in claims:
        for ref in dict.fromkeys(claim["refs"]):
            if ref in entries:
                referenced[ref].append(claim)
    if not referenced:
        return None

    def rank(ref):
        row = entries[ref]
        facts = referenced[ref]
        core = [fact for fact in facts if fact.get("importance") != "context"]
        cosine = max((o.get("cosine", -1) for o in origins.get(ref, ())
                      if o.get("phase") == "frame_scene" or o.get("vector")), default=-1)
        preferred = row.kind in (RAW_TEXT if audio else SUMMARIES | {"frame", "clip"})
        return bool(core), preferred, len(core), cosine, term_weight(row.words, terms(question), idf), -row.start_ms

    ref = max(referenced, key=rank)
    row = entries[ref]
    facts = referenced[ref]
    # Where suggested by several findings, use the concrete event with the most
    # discriminating cues in its source description to locate the media window.
    def focus(fact):
        words = terms(fact["item"])
        return (fact.get("importance") != "context", fact["status"] == "direct",
                term_weight(words, row.words, idf) / max(1, len(words))**0.5)

    mode = "audio" if audio else "frames" if row.kind == "frame" else "video"
    return {"ref": ref, "mode": mode, "hint": max(facts, key=focus)["item"]}


def scene_cues(scene):
    lines = [p.strip() for p in re.split(r"\n+|(?<=[。！？，；])(?=\s*\d+[.)、])",scene.body) if p.strip()]
    if len(lines)<=1:
        lines = [p.strip() for p in re.split(r"(?<=[。！？；])",scene.body) if p.strip()]
    # Use numbered beats when present. Sub-headings and Markdown rules aren't events.
    beats, current = [], []
    for line in lines:
        if re.match(r"^(?:\*{1,2})?\s*\d+[.)、]\s*",line) and current:
            beats.append(" ".join(current))
            current=[]
        if line.strip(" -*#\t"):
            current.append(line)
    if current:
        beats.append(" ".join(current))
    if len(beats)<=1:
        beats=lines
    width=scene.end_ms-scene.start_ms
    for i,beat in enumerate(beats):
        mark=RELATIVE.search(beat)
        if mark and 0<=float(mark[1])<=float(mark[2])<=width/1000+1:
            time=scene.start_ms+round(500*(float(mark[1])+float(mark[2])))
        else:
            # A provisional position for finding frames; only the subsequent media inspection
            # can establish that the action occurred there.
            time=scene.start_ms+round(width*(i+0.5)/len(beats))
        yield time,beat


def locate_review(index, anchor, hint, mode, *, frame_scenes=(), question=""):
    wanted = terms(hint)
    start, end = anchor.start_ms, anchor.end_ms
    cues = []
    margin=6000
    scenes = index.overlapping("scene",start-margin,end+margin) + index.overlapping("event",start-margin,end+margin)
    for scene in scenes:
        if scene.end_ms-scene.start_ms > 60000:
            continue
        for time, passage in scene_cues(scene):
            matched = terms(passage) & wanted
            if matched:
                cues.append((time,matched,scene.start_ms))
    for kind in RAW_TEXT:
        for row in index.overlapping(kind,start,end):
            matched=row.words & wanted
            if matched:
                cues.append((row.mid,matched,None))

    kinds = ("asr","subtitle","clip","frame") if mode=="audio" else ("frame","clip")
    centers = sorted({r.mid for kind in kinds for r in index.overlapping(kind,start-margin,end+margin)
                      if start-margin<=r.mid<=end+margin})
    if not centers or not cues:
        return None
    # Narrow a broad lead to a retrieved frame scene only when its own description
    # independently matches the doubt. Keep candidate frames on both sides of the cut.
    corroborated = [s for s in frame_scenes if s.start_ms < end and s.end_ms > start
                    and len(s.words & wanted)>=2]
    if corroborated:
        locations = [c for c in centers if any(s.start_ms<=c<=s.end_ms for s in corroborated)]
        if locations:
            centers = locations
    # In a broad interval a recurring character name has little localizing power.
    # Each distinct cue word can vote once in an actual review window.
    counts = {}
    for _,words,_ in cues:
        for word in words:
            counts[word]=counts.get(word,0)+1
    query_words=terms(question)
    weights={word:index.idf.get(word,1)*(1+int(word in query_words))/(count**0.5) for word,count in counts.items()}
    best, pos=0.0,None
    for center in centers:
        nearest={}
        by_scene={}
        for time,words,scene_start in cues:
            distance=abs(time-center)
            if distance<=6000:
                closeness=1-distance/12000
                for word in words:
                    nearest[word]=max(nearest.get(word,0),closeness)
                    if scene_start is not None:
                        support=by_scene.setdefault(scene_start,{})
                        support[word]=max(support.get(word,0),closeness)
        local_support=sorted((sum(weights[w]*s[w] for w in sorted(s)) for s in by_scene.values()),reverse=True)
        score=sum(weights[w]*nearest[w] for w in sorted(nearest)) + sum(local_support[1:2])
        if score>best:
            best,pos=score,center
    return pos


