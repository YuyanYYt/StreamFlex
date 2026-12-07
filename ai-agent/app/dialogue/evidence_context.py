"""Select source-backed material for the existing evidence judgment and synthesis nodes."""

from collections import defaultdict
from itertools import zip_longest
import re



RAW_TEXT = {"asr", "subtitle", "turn", "ocr"}
OVERVIEW = {"chapter", "scene"}
SUMMARIES = OVERVIEW | {"event"}
DIRECT = RAW_TEXT | {"observation"}


def normalized(text):
    return "".join(re.findall(r"[\w\u3400-\u9fff]+", str(text).casefold()))


def terms(text):
    result = set()
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", str(text).casefold()):
        if part.isascii():
            if len(part) >= 3:
                result.add(part)
        else:
            result.update(part[i:i + 2] for i in range(max(1, len(part) - 1)))
    return result


def focused_text(text, query, limit):
    if len(text) <= limit:
        return text
    pieces = [m.group(0) for m in re.finditer(r"[^。！？\n；]{1,220}[。！？；]?", text)]
    wanted = terms(query)
    ranked = sorted(range(len(pieces)), key=lambda i: -len(wanted & terms(pieces[i])))
    selected = []
    used = 0
    for i in ranked:
        if used + len(pieces[i]) + 3 <= limit:
            selected.append(i)
            used += len(pieces[i]) + 3
    return " … ".join(pieces[i] for i in sorted(selected)) or text[:limit]


def interleave(groups):
    """Take the best available item from each group before a second from any one group."""
    return [item for band in zip_longest(*groups) for item in band if item is not None]


def term_weight(words, wanted, idf):
    return sum(idf.get(word, 1) for word in sorted(words & wanted))


def original_line(row):
    return (row.kind in DIRECT or row.kind == "clip") and bool(row.body.strip())


def unsupported_findings(claims, entries, gap_priority):
    def supported(claim):
        return claim["status"] in {"direct", "inferred"} and any(
            original_line(entries[r]) for r in claim["refs"] if r in entries)

    has_core = any(claim.get("importance", "core") == "core" and supported(claim) for claim in claims)
    return [claim for claim in claims if not supported(claim) and
            (claim.get("importance") != "context" or not has_core or gap_priority == "critical")]


def evidence_line(ref, row, focus, limit, *, excerpt=None):
    body = (focused_text(row.body, focus, limit) if excerpt is None else excerpt).strip()
    source = "复听" if "复听" in row.source else ""
    if len(row.body) > limit:
        source += "〔摘录，可按编号展开〕"
    if not body and row.kind in {"frame", "clip"}:
        body = "可回看原片"
    return f"{ref} [{row.start_ms},{row.end_ms}] {row.kind} {source}{body}"


def pack_evidence(entries, origins, focus, claims, limit, *, idf, visual=False, text_only=False, requested=(),
                  original_excerpts=None):
    """Build a compact reading page, protecting explicitly requested and grounded sources."""
    wanted = terms(focus)
    claim_refs = [[ref for ref in claim.get("refs", []) if ref in entries] for claim in claims]
    cited = dict.fromkeys(interleave(claim_refs))
    phases = {ref:{origin["phase"] for origin in history} for ref,history in origins.items()}
    direct_hits = {ref for ref,history in origins.items() if any(o.get("keyword") or o.get("vector") for o in history)}
    selected = {}
    used = 0

    def lines_for(refs, width):
        return {r: evidence_line(r, entries[r], focus, width) for r in refs if r not in selected}

    def include(lines, ceiling):
        nonlocal used
        size = sum(len(line) + 1 for line in lines.values())
        if lines and used + size <= ceiling:
            used += size
            selected.update(lines)
            return True
        return False

    eligible = {ref:row for ref,row in entries.items() if not text_only or
                row.kind in RAW_TEXT or (row.kind == "clip" and row.body)}
    required = dict.fromkeys([ref for ref,row in eligible.items() if row.kind == "observation"] +
                             [ref for ref in cited if ref in eligible and original_line(eligible[ref])] +
                             [ref for ref in requested if ref in eligible] +
                             [r for r in eligible if r in direct_hits and original_line(eligible[r])])
    for ref in required:
        include(lines_for([ref], max(700, len(entries[ref].body))), float("inf"))
    if visual and not text_only:
        frames = [(max((o.get("cosine",-1) for o in origins[ref] if o.get("vector")),default=-1),ref)
                  for ref,row in eligible.items() if row.kind=="frame" and ref in direct_hits]
        for _,ref in sorted(frames,reverse=True)[:5]:
            include(lines_for([ref],120),limit)

    summaries = {ref:row for ref,row in eligible.items() if row.kind in SUMMARIES}
    def lead_rank(ref):
        row = entries[ref]
        frame_strength = max((o.get("cosine",0) for o in origins[ref] if o["phase"]=="frame_scene"),default=0)
        return (ref in cited, "requested_scene" in phases[ref], frame_strength>0,
                frame_strength, ref in direct_hits, "scene_context" in phases[ref],
                term_weight(row.words,wanted,idf), -row.start_ms)

    # Keep useful leads of each kind and from different periods. Leave most space for the originals.
    leads = []
    for kind in ("chapter","scene","event"):
        periods = defaultdict(list)
        for ref in sorted((r for r,row in summaries.items() if row.kind==kind),key=lead_rank,reverse=True):
            periods[summaries[ref].start_ms//24000].append(ref)
        leads.append(interleave(periods.values()))
    # Every directly retrieved summary gets an address and a readable excerpt. The
    # page size controls optional material; it cannot silently discard a required source.
    root_summaries = [r for r in interleave(leads) if r in direct_hits or r in cited or
                      phases[r] & {"requested_scene", "frame_scene"}]
    for ref in root_summaries:
        include(lines_for([ref], 240), float("inf"))
    overview_ceiling = max(used, limit // 5)
    for ref in interleave(leads):
        include(lines_for([ref], 240), overview_ceiling)

    primary = {ref:row for ref,row in eligible.items() if row.kind in RAW_TEXT and row.body.strip()}
    # Co-located identical OCR/ASR copies take one slot. Different speakers, negations,
    # longer utterances and independent re-listening records remain available.
    last_copy = {}
    groups = []
    group = []
    end = 0
    timed = sorted(primary, key=lambda ref:(primary[ref].start_ms,primary[ref].end_ms,
                                             primary[ref].kind=="asr",ref))
    for ref in timed:
        row = primary[ref]
        key = row.body.strip().casefold()
        duplicate = key in last_copy and last_copy[key]+650 > row.start_ms
        last_copy[key] = max(row.end_ms,last_copy.get(key,0))
        if ref not in required and duplicate and "复听" not in row.source:
            continue
        if group and (row.start_ms-end>1800 or row.start_ms-primary[group[0]].start_ms>=8000):
            groups.append(group)
            group = []
        group.append(ref)
        end = max(end,row.end_ms) if len(group)>1 else row.end_ms
    if group:
        groups.append(group)
    # Pair each directly retrieved overview with supporting original material.
    # The ranking considers any source words and their temporal provenance.
    parent_words = {r: entries[r].words for r in root_summaries}
    parent_best = {}
    for group in groups:
        for ref in group:
            raw = primary[ref]
            parents = {o.get("anchor") for o in origins.get(ref, ())} & parent_words.keys()
            for parent in parents:
                overlap = term_weight(raw.words, parent_words[parent], idf) / max(1, len(raw.words))**0.5
                rank = (overlap, term_weight(raw.words, wanted, idf), -raw.start_ms, ref)
                if parent not in parent_best or rank > parent_best[parent]:
                    parent_best[parent] = rank
    for parent in root_summaries:
        if parent in parent_best:
            include(lines_for([parent_best[parent][-1]], 700), float("inf"))
    def turn_rank(group):
        signals = set().union(*(phases[ref] for ref in group))
        lexical = max(term_weight(entries[ref].words,wanted,idf) for ref in group)
        support = {o.get("anchor") for ref in group for o in origins[ref]
                   if o["phase"] in {"linked_dialogue","hit_turn"}}
        return (bool(required.keys() & group), "local_focus" in signals, bool(direct_hits & set(group)),
                "hit_turn" in signals, bool(support), "local" in signals,
                lexical, len(support), -entries[group[0]].start_ms)

    periods = defaultdict(list)
    for group in sorted(groups,key=turn_rank,reverse=True):
        periods[entries[group[0]].start_ms//24000].append(group)
    turns = interleave(periods.values())
    # First cover complete utterances across the retrieved timeline. Align the
    # closest caption as a second transcription, preserving both original IDs.
    # Cutaways with no speech still receive a caption. Lower-ranked variants
    # remain available through the cache directory.
    pairs = []
    for group in turns:
        captions = [r for r in group if primary[r].kind in {"subtitle", "ocr"}]
        speech = [r for r in group if primary[r].kind in {"asr", "turn"}]
        bundles = []
        for ref in speech:
            spoken = primary[ref]
            overlapping = [r for r in captions if primary[r].start_ms < spoken.end_ms
                           and spoken.start_ms < primary[r].end_ms]
            if overlapping:
                def agreement(r):
                    caption = primary[r]
                    common = term_weight(caption.words, spoken.words, idf)
                    return common, -abs(caption.mid-spoken.mid), r
                bundles.append((ref, max(overlapping, key=agreement)))
            else:
                bundles.append((ref,))
        if not bundles and captions:
            best = max(captions, key=lambda r: (term_weight(primary[r].words, wanted, idf),
                                                 len(primary[r].words), -primary[r].start_ms))
            bundles.append((best,))
        pairs.append(bundles)
    first_page = max(limit, used + limit // 2)
    for bundle in interleave(pairs):
        include(lines_for(bundle, 700), first_page)
    for group in turns:
        include(lines_for(group, 700), first_page)

    # Leave conflicting original speech intact. A transcribed clip is useful when
    # the same words haven't already been submitted from the same instant.
    for ref in sorted(eligible,key=lead_rank,reverse=True):
        row = eligible[ref]
        if ref in selected or row.kind in RAW_TEXT:
            continue
        if row.kind in {"frame","clip"} and ref not in direct_hits and ref not in cited:
            continue
        if row.kind=="clip" and row.body and any(
            entries[r].start_ms<row.end_ms and entries[r].end_ms>row.start_ms
            and normalized(row.body)==normalized(entries[r].body) for r in selected if r in primary
        ):
            continue
        include(lines_for([ref],320), first_page)
    # Chronological order keeps the subject, its verb and its object adjacent even when
    # a previous judgment selected just one of several subtitle fragments.
    ordered = sorted(selected,key=lambda ref:(entries[ref].start_ms,entries[ref].end_ms,entries[ref].kind,ref))
    if original_excerpts is not None:
        for ref in ordered:
            row = entries[ref]
            if original_line(row):
                original_excerpts[ref] = normalized(selected[ref].partition(f"] {row.kind} ")[2])
    return "\n".join(selected[ref] for ref in ordered), ordered


def unread_directory(entries, seen, focus, idf, page_chars):
    """Give every unread time span an address. A pointer can request material but cannot support a claim."""
    remaining = {r: e for r, e in entries.items() if r not in seen}
    if not remaining:
        return {}, ""
    end = max(e.end_ms for e in remaining.values())
    max_headings = max(1, page_chars // 450)
    chapter_ms = 120000
    width = max(1, (end + max_headings * chapter_ms - 1) // (max_headings * chapter_ms)) * chapter_ms
    by_time = defaultdict(list)
    for ref, row in remaining.items():
        by_time[row.start_ms // width].append(ref)
    wanted = terms(focus)
    pages, descriptions = {}, []
    for period, refs in sorted(by_time.items()):
        key = f"P{period * width}"
        pages[key] = refs
        representative = max(refs, key=lambda r: (bool(entries[r].body), entries[r].kind in SUMMARIES,
                             term_weight(entries[r].words, wanted, idf), -entries[r].start_ms))
        cue = focused_text(entries[representative].body, focus, 72).replace("\n", " ")
        kinds = "/".join(sorted({entries[r].kind for r in refs}))
        descriptions.append(f"{key} [{period*width},{min(end,(period+1)*width)}] {len(refs)} 条 {kinds} {cue}")
    return pages, "\n".join(descriptions)


def cached_read_target(entries, refs, hint, at_ms, idf):
    wanted = terms(hint)
    def relevance(ref):
        row = entries[ref]
        score = term_weight(row.words, wanted, idf) / max(1, len(row.words))**0.5
        return score, original_line(row), bool(row.body), -row.start_ms
    if isinstance(at_ms, (int, float)) and not isinstance(at_ms, bool):
        containing = [r for r in refs if entries[r].start_ms <= at_ms <= entries[r].end_ms]
        if containing:
            return max(containing, key=relevance), round(at_ms)
    ref = max(refs, key=relevance)
    return ref, entries[ref].mid


def merge_findings(previous, incoming, entries):
    """Keep supported findings until a judgment explicitly revises them with original evidence."""
    known = {claim["key"]:dict(claim) for claim in previous if claim["status"] in {"direct","inferred"}
             and any(original_line(entries[r]) for r in claim["refs"])}
    next_id = 1 + max((int(c["key"][1:]) for c in previous),default=0)
    pending = []
    for claim in incoming:
        key = claim.get("key")
        refs = claim["refs"]
        grounded = claim["status"] in {"direct","inferred"} and any(original_line(entries[r]) for r in refs)
        same = next((k for k,c in known.items() if normalized(c["item"])==normalized(claim["item"])),None)
        if key not in known:
            key = same
        if not key:
            key = f"K{next_id}"
            next_id += 1
        prior = known.get(key)
        new_refs = set(refs) - set(prior["refs"] if prior else ())
        # A correction has to identify what the new source actually says. An unrelated
        # extra citation cannot be used to reverse a previously grounded conclusion.
        reason = claim.get("correction", "").strip()
        new_words = terms(claim["item"] + " " + reason)
        supersedes = grounded and bool(reason) and any(
            original_line(entries[r]) and terms(entries[r].body) & new_words for r in new_refs)
        if prior and not grounded:
            continue
        if prior and not supersedes:
            if same == key:
                prior["refs"] = list(dict.fromkeys(prior["refs"]+refs))
            continue
        finding = {"key":key,"item":claim["item"],"status":claim["status"],"refs":refs,
                   "importance":claim.get("importance", "core")}
        if grounded:
            known[key] = finding
        else:
            pending.append(finding)
    return [*known.values(), *pending]

