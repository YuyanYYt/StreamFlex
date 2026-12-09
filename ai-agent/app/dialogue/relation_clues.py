"""Resolve viewer terminology as search hints within one published film."""
import re
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache

from pypinyin import Style, lazy_pinyin

from .evidence_context import normalized, terms


# The second tuple is the reciprocal relationship, not another name for the target.
KINSHIP = (
    (("外公", "姥爷", "外祖父"), ("外孙", "外孙女")),
    (("外婆", "姥姥", "外祖母"), ("外孙", "外孙女")),
    (("爷爷", "祖父"), ("孙子", "孙女")),
    (("奶奶", "祖母"), ("孙子", "孙女")),
    (("父亲", "爸爸", "老爸"), ("儿子", "女儿")),
    (("母亲", "妈妈", "老妈"), ("儿子", "女儿")),
)


@lru_cache(maxsize=4096)
def pronunciation(name):
    return tuple(lazy_pinyin(name, style=Style.TONE3, neutral_tone_with_five=True))


def normalize_kinship_query(question, graph):
    """Normalize only locally identified person-plus-relationship mentions."""
    entities = getattr(graph, "entities", None)
    if not isinstance(entities, dict) or not entities:
        return question
    people = [(key, alias) for key, person in entities.items()
              if not person.is_object for alias in person.aliases if len(alias) >= 2]
    for roles, _ in KINSHIP:
        for role in roles:
            for match in re.finditer(re.escape(role), question):
                prefix = question[:match.start()].rstrip().removesuffix("的").rstrip()
                matches = [(key, alias) for key, alias in people if prefix.endswith(alias)]
                if not matches:
                    for key, alias in people:
                        span = prefix[-len(alias):]
                        if (len(span) == len(alias) and span[0] == alias[0]
                                and re.fullmatch(r"[\u3400-\u9fff]{2,6}", span)
                                and sum(a != b for a, b in zip(span, alias)) == 1
                                and pronunciation(span) == pronunciation(alias)):
                            matches.append((key, alias))
                if not matches:
                    continue
                width = max(len(alias) for _, alias in matches)
                best = {(key, alias) for key, alias in matches if len(alias) == width}
                if len(best) != 1:
                    return question
                _, alias = best.pop()
                canonical = prefix[:-width] + alias + "的" + roles[0] + question[match.end():]
                return canonical.rstrip().rstrip("?？") + "？"
    return question


def kinship_sources(index, graph, question, vector, seeds, primary, *, allow_bridge=False):
    """Supplement the original event search, without displacing its events."""
    people = {key: entity for key, entity in getattr(graph, "entities", {}).items() if not entity.is_object}
    events, witnesses, names = {}, {}, set()
    relationships, bridges, mentioned_roles = set(), {}, set()
    for same, inverse in KINSHIP:
        prefixes = [question[:match.start()] for term in same for match in re.finditer(re.escape(term), question)]
        if prefixes:
            mentioned_roles.add(same)
        owners = [key for key, person in people.items()
                  if any(re.search(re.escape(a) + r"\s*的?\s*$", prefix)
                         for prefix in prefixes for a in person.aliases)]
        if not owners:
            continue
        relationships.update((owner, same) for owner in owners)
        relation_lines = []
        owners_names = {a for key in owners for a in people[key].aliases}
        # A reciprocal line can corroborate kinship; on its own it cannot identify the addressee.
        for row in index.raw:
            if any(a in row.body for a in inverse) and any(a in row.body for a in owners_names):
                witnesses.setdefault(row.id, row)
                relation_lines.append(row)
        related = {key: person for key, person in people.items() if key not in owners and set(same) & set(person.aliases)}
        if not related:
            continue
        # Multiple grandfathers remain candidates. A family title is never hard-bound to one character.
        for person in related.values():
            names.update(person.aliases)
        query = question + " " + " ".join(same)
        for row in graph.expand(index, query, "", vector, seeds):
            if row.id not in primary:
                events.setdefault(row.id, row)
        if allow_bridge and len(owners) == len(related) == 1 and relation_lines and CHANGE_QUERY.search(question):
            target = next(iter(related))
            shared = set(graph.entity_events.get(owners[0], ())) & set(graph.entity_events.get(target, ()))
            if any(event.id in shared for row in relation_lines
                   for event in index.overlapping("event", row.start_ms, row.end_ms)):
                bridges[(owners[0], same)] = adjacent_status_event(index, graph, target)
    bridged = bridges.get(next(iter(relationships))) if len(relationships) == len(mentioned_roles) == 1 else None
    selected = list(events.values())[:6]
    if bridged:
        event, _ = bridged
        if event.id not in primary and all(row.id != event.id for row in selected):
            selected.append(event)
    return selected, list(witnesses.values())[:4], tuple(sorted(names)), bridged


def alignment_score(words, target, idf):
    return sum(idf.get(w, 1.0) for w in sorted(words & target)) / max(1, len(words)) ** 0.35


def subject_starts(index, graph, names):
    ids = {ident for key, entity in getattr(graph, "entities", {}).items()
           if set(entity.aliases) & set(names) for ident in graph.entity_events.get(key, ())}
    return sorted(index.by_id[i].start_ms for i in ids if i in index.by_id)


def nearby_subject(starts, row):
    if not starts:
        return False
    # Include overlapping and immediately adjacent scene windows. These are
    # location hints only; a graph membership cannot establish the actor.
    i = bisect_left(starts, row.start_ms-54000)
    return i < len(starts) and starts[i] <= row.end_ms + 24000


STATE_READING = re.compile(
    r"[+-]?\d+(?:[.,]\d+)?\s*(?:[%％℃°]|(?:k?pa|bpm|m/s|km/h)\b)"
    r"|(?:状态|系统|设备|电源|信号|系统提示|警报|读数).{0,10}(?:关停|中断|停止|解除|失效|恢复|丢失|关闭|失联)"
    r"|\b(?:shut\s?down|system (?:offline|online)|signal lost|power failure)\b", re.I)
CHANGE_QUERY = re.compile(r"为什么|为何|怎么|如何|原因|结果|后来|起到|作用|能不能|能否|发生|结局|怎样|what happened|why|how", re.I)
DISPLAY_STATUS = re.compile(r"屏显|屏幕|读数|仪表|面板|监测|剩余|余量|状态|储备|超载|过载|系统|警报|警告"
                            r"|\b[a-z][a-z ]{1,24}:\s*[-+]?\d|shut\s?down|signal lost|power failure", re.I)


def status_reading(text):
    return STATE_READING.search(text) and DISPLAY_STATUS.search(text)


def adjacent_status_event(index, graph, entity_id):
    """Consider one display event bracketed by scenes tagged with the same person."""
    direct = set(graph.entity_events.get(entity_id, ()))
    neighbor_ids = {other for event in direct for other in graph.adjacent.get(event, ())} - direct
    candidates = []
    for event_id in sorted(neighbor_ids):
        event = index.by_id.get(event_id)
        if event is None:
            continue
        times = [index.by_id[n].start_ms for n in graph.adjacent.get(event_id, ()) if n in direct and n in index.by_id]
        if not times or not min(times) < event.start_ms < max(times):
            continue
        readings = [row for kind in ("subtitle", "ocr") for row in index.overlapping(kind, event.start_ms, event.end_ms)
                    if status_reading(row.body)]
        if readings:
            candidates.append((event, min(readings, key=lambda r: (r.start_ms, r.id))))
    return candidates[0] if len(candidates) == 1 else None


def state_pairs(evidence, refs, question, index):
    """Rank observed readings with nearby original evidence from the same retrieved event."""
    if not CHANGE_QUERY.search(question) or re.search(r"(?:什么样|怎么样|怎样)的?(?:一个)?人", question):
        return []
    groups = defaultdict(list)
    for ref in refs:
        for origin in evidence.display_origins(ref):
            anchor = origin.get("anchor")
            if anchor and evidence.entries[anchor].kind in {"scene", "event"}:
                groups[anchor].append(ref)
    task_terms = terms(question)
    candidates = []
    for anchor, group in groups.items():
        event = evidence.entries[anchor]
        originals = [(r, evidence.display(r)) for r in dict.fromkeys(group)]
        readings = [(r, row) for r, row in originals if status_reading(row.body)]
        for ref, row in readings:
            near = [(r, other) for r, other in originals
                    if r != ref and abs(other.mid - row.mid) <= 27000 and
                    other.kind in {"asr", "turn", "subtitle", "ocr"} and not STATE_READING.search(other.body)]
            if not near:
                continue
            if evidence.subject_times and not nearby_subject(evidence.subject_times, row):
                continue
            def support(pair):
                r, other = pair
                lexical = alignment_score(other.words, task_terms, index.idf)
                other_source = max((alignment_score(other.words, v.words, index.idf) for rr,v in near
                                    if v.kind != other.kind and abs(v.mid-other.mid)<1800), default=0)
                return (lexical, other_source, other.kind in {"asr", "turn"}, -abs(row.mid-other.mid), r)
            witness, other = max(near, key=support)
            local_words = event.words | row.words | other.words
            overlap = alignment_score(local_words, task_terms, index.idf)
            named = any(a in event.body or a in other.body for a in evidence.relative_aliases)
            # A repeated bilingual screen is one observation. It offers a precise
            # anchor independently of whether its units occur in the question.
            shared_subject = nearby_subject(evidence.subject_times, row)
            rank = (overlap > 0 or named or shared_subject, shared_subject, bool(evidence.members.get(ref)), overlap,
                    support((witness, other))[0])
            if rank[0]:
                candidates.append((rank, ref, witness))
    selected, seen_periods = [], set()
    for _, ref, witness in sorted(candidates, reverse=True):
        period = evidence.display(ref).mid // 24000
        if period not in seen_periods:
            selected.extend(sorted((ref, witness), key=lambda r: evidence.display(r).mid))
            if evidence.subject_times:
                current = evidence.display(ref)
                prior = [r for r in index.overlapping("asr", max(0, current.mid-54000), current.mid-12000)
                         if r.end_ms < current.start_ms-12000 and nearby_subject(evidence.subject_times, r)
                         and any(a in r.body for a in evidence.participant_aliases)
                         and len(normalized(r.body)) > 2 + max((len(a) for a in evidence.participant_aliases if a in r.body), default=0)]
                if prior:
                    best = max(prior, key=lambda r: (len(set(a for a in evidence.participant_aliases if a in r.body)),
                                                      alignment_score(r.words, task_terms,index.idf), r.end_ms))
                    selected.append(evidence.add(best, "prior_state", anchor=ref))
            seen_periods.add(period)
        if len(seen_periods) == 3:
            break
    return list(dict.fromkeys(selected))
