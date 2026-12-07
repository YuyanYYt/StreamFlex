"""Collect timed originals and their scene context for the three-valve answer path."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
import re

from .evidence_context import RAW_TEXT, SUMMARIES, evidence_line, interleave, normalized, pack_evidence, term_weight, terms
from .route import context_sources
from .relation_clues import alignment_score, state_pairs
from .timed_sources import group_captions

BASE_CHARACTERS = 18500
ORIGINAL_PAGE_CHARACTERS = 22000
EVIDENCE_CHARACTERS = 30400
GRAPH_CHARACTERS = 2400
HEADER_CHARACTERS = 8000
LINKED_TURN_CHARACTERS = 500
NUMBER = "一二三四五六七八九"
ENUMERATION = r"阶段|步骤|部分|方面"
TOTAL = re.compile(rf"(?:分为|分成|划分为|包括)\s*([二三四五六七八九2-9])\s*个?\s*({ENUMERATION})")
ORDINAL = re.compile(rf"第\s*([一二三四五六七八九1-9])\s*({ENUMERATION})")
STAMP = r"(?:\d{1,2}:){0,2}\d{1,5}(?:\.\d+)?"
CHAPTER_RANGE = re.compile(rf"(?<![\d.])({STAMP})\s*(?:秒\s*)?[-–—~～至]\s*({STAMP})(?:\s*秒|\s*[:：]|\s+)")


@dataclass
class Evidence:
    entries: dict = field(default_factory=dict)
    refs: dict = field(default_factory=dict)
    origins: dict = field(default_factory=lambda: defaultdict(list))
    person_aliases: tuple[tuple[str, ...], ...] = ()
    relative_aliases: tuple[str, ...] = ()
    participant_aliases: tuple[str, ...] = ()
    subject_times: tuple[int, ...] = ()
    display_rows: dict = field(default_factory=dict)
    members: dict = field(default_factory=dict)
    protected: list = field(default_factory=list)
    status_review: tuple[str, int] | None = None

    def display(self, ref):
        return self.display_rows.get(ref) or self.entries[ref]

    def display_origins(self, ref):
        return [origin for member in self.members.get(ref, (ref,)) for origin in self.origins[member]]

    def describe(self, ref):
        row = self.display(ref)
        result = {"id": row.id, "kind": row.kind, "start_ms": row.start_ms, "end_ms": row.end_ms}
        if ref in self.members:
            result["sources"] = [{"id": self.entries[r].id, "start_ms": self.entries[r].start_ms,
                                  "end_ms": self.entries[r].end_ms} for r in self.members[ref]]
        return result

    def add(self, row, phase, **details):
        ref = self.refs.get(row.id)
        if ref is None:
            ref = f"E{len(self.entries) + 1}"
            self.refs[row.id] = ref
            self.entries[ref] = row
        origin = {"phase": phase, **details}
        if origin not in self.origins[ref]:
            self.origins[ref].append(origin)
        return ref


def read_initial(index, hits, question, user_times, scope, evidence):
    seeds, visual = set(), []
    edge = index.edge_scenes(scope)
    for row in edge:
        evidence.add(row, "requested_scene")
    for row, score in hits:
        evidence.add(row, "initial", **score)
        if row.kind == "event":
            seeds.add(row.id)
        if row.kind == "frame":
            scene = index.scene_for_frame(row)
            if scene is not None:
                visual.append(scene)
                evidence.add(scene, "frame_scene", anchor=evidence.refs[row.id], cosine=score["cosine"])
            seeds.update(event.id for event in index.overlapping("event", row.start_ms, row.end_ms))

    parents = list({row.id: row for row in [*edge, *(r for r, _ in hits), *context_sources(hits, index), *visual]}.values())
    links = index.source_links(parents)
    for parent in parents:
        ref = evidence.refs.get(parent.id) or evidence.add(parent, "scene_context")
        for row in index.related_evidence(parent, links):
            evidence.add(row, "retrieved_interval", anchor=ref)
            if row.kind == "event":
                seeds.add(row.id)
    supporting = index.linked_dialogue([r for r in parents if r.kind in SUMMARIES], question, links=links)
    for parent, rows in supporting.items():
        for row in rows:
            evidence.add(row, "linked_dialogue", anchor=evidence.refs[parent])

    for row, score in hits:
        if (score["keyword"] and row.kind in RAW_TEXT | {"clip"}) or (score["vector"] and row.kind == "frame"):
            for original in index.near(row.mid):
                evidence.add(original, "hit_turn", anchor=evidence.refs[row.id])

    centers = list(user_times)
    anchors = sorted(((row, score) for row, score in hits if row.kind not in {"chapter", "scene"}),
                     key=lambda item: (item[0].kind == "frame",
                                       -item[1]["weighted_terms"], -item[1]["cosine"],
                                       item[0].start_ms, item[0].id))
    for row, _ in anchors:
        if len(centers) >= 3:
            break
        if all(abs(row.mid - prior) >= 12000 for prior in centers):
            centers.append(row.mid)
    for center in centers:
        for row in index.near(center):
            evidence.add(row, "timeline", center_ms=center)
    return seeds, centers


def numbered_narration(index, evidence):
    def number(value):
        return int(value) if value.isascii() else NUMBER.index(value) + 1

    seeds = [(row, TOTAL.search(row.body)) for row in evidence.entries.values() if row.kind in {"asr", "subtitle"}]
    seeds = [(row, match) for row, match in seeds if match]
    for seed, match in seeds[:2]:
        count, label = number(match[1]), match[2]
        end = min(index.duration, seed.start_ms + 180000)
        for kind in ("asr", "subtitle"):
            ordered = index.overlapping(kind, seed.end_ms, end)
            groups = []
            for pos, row in enumerate(ordered):
                ordinal = ORDINAL.search(row.body)
                if not ordinal or ordinal[2] != label or number(ordinal[1]) != len(groups) + 1:
                    continue
                group = [row]
                for extra in ordered[pos + 1:]:
                    if extra.start_ms - group[-1].end_ms > 2400 or ORDINAL.search(extra.body):
                        break
                    group.append(extra)
                groups.append(group)
                if len(groups) == count:
                    anchor = evidence.refs[seed.id]
                    refs = [evidence.add(row, "linked_dialogue", anchor=anchor) for group in groups for row in group]
                    return count, list(dict.fromkeys([anchor, *refs]))
    return 0, []


def anchor_context(index, hits, evidence):
    frames = sorted(((row, score["cosine"]) for row, score in hits if row.kind == "frame" and score["vector"]),
                    key=lambda item: (-item[1], item[0].start_ms))[:2]
    requested = []
    for frame, _ in frames:
        left, end = frame.mid - 14000, frame.mid + 6000
        screens = [row for row in index.overlapping("ocr", left, end) +
                   index.overlapping("subtitle", left, end) if
                   len(row.body.strip()) >= 12 and (row.kind == "ocr" or ":ocr:" in row.id)]
        screen = sorted(screens, key=lambda row: ("-" in row.body, abs(row.mid - frame.mid), -len(row.body)))[:1]
        sources = screen + [row for row in index.overlapping("asr", frame.mid, frame.mid + 26000) if row.body.strip()][:4]
        for row in sources:
            requested.append(evidence.add(row, "hit_turn", anchor=evidence.refs[frame.id]))
    return requested


def read_related_originals(index, expanded, evidence, base_refs, centers):
    graph_refs = []
    for pos, event in enumerate(expanded):
        anchor = evidence.add(event, "graph_location")
        for kind in sorted(RAW_TEXT):
            for row in index.overlapping(kind, event.start_ms - 3000,
                                         event.end_ms + (12000 if pos < 4 else 0)):
                if not row.body.strip() or evidence.refs.get(row.id) in base_refs:
                    continue
                if any(abs(row.mid - center) < 10000 for center in centers):
                    continue
                graph_refs.append(evidence.add(row, "linked_dialogue", anchor=anchor))
    return list(dict.fromkeys(graph_refs))


def _original_lines(index, evidence, question, base_refs, graph_refs, required, limit):
    """Protect primary dialogue and give graph evidence an independent allowance."""
    evidence.display_rows, evidence.members, aliases = group_captions(evidence.entries, [*base_refs, *graph_refs, *required], index)
    def representatives(refs):
        return list(dict.fromkeys(aliases.get(ref, ref) for ref in refs))

    required = representatives(required)
    base_refs = representatives(base_refs)
    graph_refs = representatives(graph_refs)
    def is_original(ref):
        row = evidence.entries[ref]
        return row.kind in RAW_TEXT | {"observation"} and bool(row.body.strip())

    def fit(refs, budget, width):
        selected = {}
        for ref in dict.fromkeys(refs):
            row = evidence.display(ref)
            line = evidence_line(ref, row, question, width if ref not in required else max(width, len(row.body)))
            size = len(line) + 1
            if size <= budget:
                selected[ref] = line
                budget -= size
        return selected

    def ranked(refs, budget):
        rows = {ref: evidence.display(ref) for ref in refs if is_original(ref)}
        origins = {ref: evidence.display_origins(ref) for ref in rows}
        return pack_evidence(rows, origins, question, [], budget, idf=index.idf,
                             text_only=True, requested=[ref for ref in required if ref in rows])[1]

    base_budget = min(BASE_CHARACTERS, limit)
    base = fit([*required, *ranked(base_refs, base_budget)], base_budget, 700)
    remaining = limit - sum(len(line) + 1 for line in base.values())

    # The former four excerpts consumed a variable number of characters. Reproduce
    # that cost only: changing the remaining budget changes which originals pack_evidence returns.
    previous_headers = [ref for ref in base_refs if evidence.entries[ref].kind in {"scene", "event"}
                    and any(origin["phase"] in {"initial", "frame_scene", "requested_scene"}
                            for origin in evidence.origins[ref])]
    previous_cost = fit(previous_headers[:4], min(800, remaining), 180)
    remaining -= sum(len(line) + 1 for line in previous_cost.values())
    graph_budget = min(GRAPH_CHARACTERS, remaining)
    # A reading may already have a base-slot reference and still be independently
    # grounded in a graph event. Do not charge the same source twice.
    protected = state_pairs(evidence, graph_refs, question, index)
    ranked_graph = dict.fromkeys([*protected, *ranked(graph_refs, graph_budget)])
    graph = fit((r for r in ranked_graph if r not in base), graph_budget, 700)
    evidence.protected = [r for r in dict.fromkeys([*required, *protected]) if r in base or r in graph]
    remaining -= sum(len(line) + 1 for line in graph.values())
    extra = fit((ref for ref in ranked(base_refs, base_budget + remaining) if ref not in base), remaining, 700)
    return {**base, **graph, **extra}


def _chapter_excerpt(body, width):
    """Represent distinct timed events even when only one repeats the question's wording."""
    offsets = [m.start() for m in CHAPTER_RANGE.finditer(body)]
    if len(body) <= width or len(offsets) < 2:
        return None
    parts = [body[start:end].strip() for start, end in zip(offsets, [*offsets[1:], len(body)])]
    if body[:offsets[0]].strip():
        parts.insert(0, body[:offsets[0]].strip())
    # Include a useful clause at each selected time rather than just its timestamp.
    count = min(len(parts), max(2, width // 32))
    parts = [parts[round(i * (len(parts) - 1) / (count - 1))] for i in range(count)]
    remaining = width - (count - 1) * len(" … ")
    excerpts = []
    for pos, part in enumerate(parts):
        share = remaining // (count - pos)
        excerpt = part[:share]
        if len(part) > share:
            boundary = max(excerpt.rfind(mark) for mark in "，。；！？")
            if boundary >= share // 2:
                excerpt = excerpt[:boundary + 1]
        excerpts.append(excerpt)
        remaining -= len(excerpt)
    return " … ".join(excerpts)


def _link_chapter_turns(headers, originals, evidence, idf, budget):
    """Point from a chapter's timed events to nearby *already submitted* dialogue."""
    def milliseconds(stamp):
        seconds = 0
        for field in stamp.split(":"):
            seconds = seconds * 60 + float(field)
        return round(seconds * 1000)

    raw = sorted(((ref, evidence.display(ref)) for ref in originals if evidence.entries[ref].kind in RAW_TEXT),
                 key=lambda pair: (pair[1].start_ms, pair[1].end_ms, pair[0]))
    candidates = []
    for ref in headers:
        chapter = evidence.entries[ref]
        if chapter.kind != "chapter":
            continue
        # Link to the event words the reader actually sees. A detail omitted from
        # the excerpt must not pull the reference to a different conversation.
        shown = headers[ref].partition("] chapter ")[2]
        stamps = list(CHAPTER_RANGE.finditer(shown))
        for i, stamp in enumerate(stamps):
            left, right = (milliseconds(value) for value in stamp.groups())
            left, right = max(left, chapter.start_ms), min(right, chapter.end_ms)
            local = [(r, v) for r, v in raw if left <= v.mid < right]
            captions = [(r, v) for r, v in local if v.kind in {"ocr", "subtitle"}]
            local = captions or local
            if not local:
                continue
            end = stamps[i + 1].start() if i + 1 < len(stamps) else len(shown)
            words = terms(shown[stamp.end():end])
            scores = [term_weight(v.words, words, idf) / max(1, len(v.words)) ** 0.5 for _, v in local]
            best = max(range(len(scores)), key=scores.__getitem__)
            if not scores[best]:
                continue
            first = last = best
            if first and local[best][1].start_ms - local[first - 1][1].end_ms <= 1800:
                first -= 1
            if last + 1 < len(local) and local[last + 1][1].start_ms - local[best][1].end_ms <= 1800:
                last += 1
            group = "、".join(f"{r}「{v.body.strip()}」" for r, v in local[first:last+1])
            at = local[best][1].start_ms
            candidates.append((scores[best], ref, at, f"〔{at}ms 同期原话 {group}〕"))
    selected = defaultdict(list)
    for _, ref, at, hint in sorted(candidates, reverse=True):
        if len(hint) <= budget:
            selected[ref].append((at, hint))
            budget -= len(hint)
    for ref, turns in selected.items():
        headers[ref] += "".join(hint for _, hint in sorted(turns))


def _scene_excerpt(text, question, turns, idf, width):
    if len(text) <= width:
        return text.strip()
    # Repeated quotations in a trailing uncertainty section must not outscore
    # the actual action description. Preserve the qualification for the reader.
    body, *notes = re.split(r"\n\s*(?:[#*【\s]*)(?:存疑|不确定.{0,8}说话人|说话人存疑)", text, maxsplit=1)
    clauses = [line.strip() for line in re.split(r"\n+|(?<=[。！？；])\s*(?=\d+[.、])", body)
               if line.strip() and not line.lstrip().startswith(("#", "---")) and not line.rstrip().endswith(("如下：","如下:"))]
    if len(clauses) < 2:
        clauses = [s for s in re.split(r"(?<=[。！？；])", body) if s.strip()]
    if not clauses:
        return None
    words = [terms(c) for c in clauses]
    matches = {}
    for target in [*(r.words for r in turns), terms(question)]:
        scores = [alignment_score(w, target, idf) for w in words]
        pos = max(range(len(scores)), key=scores.__getitem__)
        if scores[pos] > 0:
            matches[pos] = max(matches.get(pos, 0), scores[pos])
    note = "〔原场景另有说话人存疑的记录〕" if notes else ""
    if not matches:
        return body.strip()[:width-len(note)] + note
    picked = sorted(sorted(matches, key=lambda i: (-matches[i], i))[:4])
    remaining = width - len(note) - 3 * (len(picked)-1)
    excerpts = []
    for ordinal, pos in enumerate(picked):
        share = remaining // (len(picked)-ordinal)
        excerpt = clauses[pos][:share]
        if len(clauses[pos]) > share:
            boundary = max(excerpt.rfind(mark) for mark in "，。；！？")
            if boundary >= share * 2 // 3:
                excerpt = excerpt[:boundary+1]
        if len(clauses[pos]) > len(excerpt) and re.search(r"未能确认|无法确认|不确定|存疑|无法判定", clauses[pos][len(excerpt):]):
            warning = "〔归属存疑〕"
            excerpt = excerpt[:max(0,len(excerpt)-len(warning))] + warning
        remaining -= len(excerpt)
        excerpts.append(excerpt)
    return " … ".join(excerpts) + note


def _context_headers(index, evidence, question, originals, user_times, budget):
    """Pair submitted dialogue with relevant, time-local context from the same film."""
    if not originals or budget <= 0:
        return {}
    rows = sorted((evidence.display(ref) for ref in originals if evidence.entries[ref].kind in RAW_TEXT),
                  key=lambda row: (row.start_ms, row.end_ms, row.id))
    starts = sorted(r.start_ms for r in rows)
    ends = sorted(r.end_ms for r in rows)
    # A sentence that started in the previous window may still be speaking.
    latest_ends = []
    for row in rows:
        latest_ends.append(max(row.end_ms, latest_ends[-1] if latest_ends else 0))
    spoken = {normalized(r.body) for r in rows if r.kind in RAW_TEXT}
    # Names actually spoken or shown are useful leads to a scene that introduces
    # a character. The graph's aliases are never presented as proof of identity.
    named_people = []
    for aliases in evidence.person_aliases:
        heard = {normalized(alias) for alias in aliases if len(alias) >= 2} & spoken
        if heard:
            named_people.append(heard)
    wanted = terms(question)
    by_kind = getattr(index, "by_kind", {})
    chapters = by_kind.get("chapter", ())
    chapter_starts = [r.start_ms for r in chapters]
    sources = [*by_kind.get("scene", ()), *chapters]
    pinned, retrieved, identity, dense, contextual, overviews = [], [], [], [], [], []
    ranks, speakers = {}, {}
    for row in sources:
        density = bisect_left(starts, row.end_ms) - bisect_right(ends, row.start_ms)
        timed = any(row.start_ms <= t < row.end_ms for t in user_times)
        if not (density or timed) or not row.body.strip():
            continue
        history = evidence.origins.get(evidence.refs.get(row.id), ())
        scoped = any(o["phase"] == "requested_scene" for o in history)
        hit = any(o.get("keyword") or o["phase"] == "frame_scene" for o in history)
        relevance = term_weight(row.words, wanted, index.idf)
        ranks[row.id] = (timed, scoped, relevance, hit, density, -row.start_ms, row.id)
        if timed or scoped:
            pinned.append(row)
        if row.kind == "chapter":
            if hit or timed or relevance:
                overviews.append(row)
            continue
        if hit or scoped:
            retrieved.append(row)
        body = normalized(row.body)
        speakers[row.id] = sum(any(name in body for name in aliases) for aliases in named_people)
        if speakers[row.id]:
            identity.append(row)
        if density >= 8:
            dense.append((density, row))
        contextual.append(row)

    def across_periods(candidates, priority=None):
        periods = defaultdict(list)
        for row in sorted(candidates, key=lambda r: ((priority or {}).get(r.id, 0), ranks[r.id]), reverse=True):
            period = bisect_right(chapter_starts, row.start_ms) if chapters else row.start_ms // 120000
            periods[period].append(row)
        return interleave(periods.values())

    # A conversation can cross the overlap between scene windows. Keep its continuation
    # when the overlapping interval contains a submitted line and both accounts share context.
    continuations = {}
    for row in contextual:
        if row in retrieved:
            continue
        for anchor in retrieved:
            left, right = max(anchor.start_ms, row.start_ms), min(anchor.end_ms, row.end_ms)
            if left < right and bisect_left(starts, right) > bisect_right(ends, left):
                shared = term_weight(row.words, anchor.words, index.idf)
                if shared:
                    score = shared / max(1, len(row.words) * len(anchor.words)) ** 0.5
                    continuations[row.id] = max(continuations.get(row.id, 0), score)
    adjacent = [row for row in contextual if row.id in continuations]
    dense.sort(key=lambda item: (item[0], ranks[item[1].id]), reverse=True)
    leads = interleave([across_periods(retrieved), [row for _,row in dense], across_periods(identity, speakers),
                        across_periods(overviews)])
    other = interleave([across_periods(adjacent, continuations), across_periods(contextual)])
    ordered = {r.id: r for r in [*across_periods(pinned), *leads, *other]}
    headers = {}
    for row in ordered.values():
        ref = evidence.refs.get(row.id) or f"E{len(evidence.entries) + 1}"
        if row.kind == "chapter":
            width = 160
            excerpt = _chapter_excerpt(row.body, width)
        else:
            width = 260
            start, end = bisect_right(latest_ends, row.start_ms), bisect_left(starts, row.end_ms)
            turns = [r for r in rows[start:end] if r.end_ms > row.start_ms]
            excerpt = _scene_excerpt(row.body, question, turns, index.idf, width)
        line = evidence_line(ref, row, question, width, excerpt=excerpt)
        if len(line) + 1 <= budget:
            evidence.add(row, "dialogue_context")
            headers[ref] = line
            budget -= len(line) + 1
    return headers


def assemble(index, evidence, question, base_refs, graph_refs, required=(), limit=EVIDENCE_CHARACTERS,
             *, user_times=(), observations=()):
    lines = _original_lines(index, evidence, question, base_refs, graph_refs, required,
                            min(limit, ORIGINAL_PAGE_CHARACTERS))
    remaining = limit - sum(len(line) + 1 for line in lines.values())
    # Carry the same original page across a review. Its observations take precedence
    # over optional scene context and share the remaining space if they are verbose.
    fresh = [r for r in dict.fromkeys(observations) if r not in lines]
    for i, ref in enumerate(fresh):
        row = evidence.entries[ref]
        share = remaining // (len(fresh) - i)
        line = evidence_line(ref, row, question, len(row.body))
        if len(line) + 1 > share:
            width = share - len(evidence_line(ref, row, question, 0)) - 1
            if width <= 0:
                continue
            line = evidence_line(ref, row, question, width)
        if len(line) + 1 <= share:
            lines[ref] = line
            remaining -= len(line) + 1
    headers = _context_headers(index, evidence, question, lines, user_times, min(HEADER_CHARACTERS, remaining))
    available = remaining - sum(len(line) + 1 for line in headers.values())
    if headers and available > 0:
        _link_chapter_turns(headers, lines, evidence, index.idf, min(available, LINKED_TURN_CHARACTERS))
    lines.update(headers)

    def order(ref):
        row = evidence.entries[ref]
        return row.start_ms, row.kind != "chapter", row.kind != "scene", row.end_ms, ref

    submitted = sorted(lines, key=order)
    return "\n".join(lines[ref] for ref in submitted), submitted

