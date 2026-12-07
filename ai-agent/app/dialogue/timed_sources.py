"""Presentation-time grouping of consecutive readings of the same on-screen text."""
from collections import defaultdict
from dataclasses import replace
import re
import unicodedata
from .relation_clues import DISPLAY_STATUS


def _faces(text):
    text = unicodedata.normalize("NFKC", text).casefold().strip()
    # A device code may blink while its status stays on screen. Distinct codes
    # and distinct readings may never merge, even across touching frames.
    tag = re.match(r"^([a-z]{2,}-\d+)\s+(?=[a-z])", text)
    if tag:
        text = text[tag.end():]
    has_han = re.search(r"[\u3400-\u9fff]", text)
    parts = re.split(r"\s+(?=[a-z])", text, maxsplit=1) if has_han else ["", text]
    if len(parts) == 1:
        parts.append("")
    def compact(part):
        return re.sub(r"\s*([:%])\s*", r"\1", " ".join(part.split())).rstrip(".。 ")
    return compact(parts[0]), compact(parts[1]), tag[1] if tag else ""


def group_captions(entries, refs, index):
    """Return display rows and their actual source refs. Database rows stay immutable."""
    tracks = defaultdict(list)
    for ref in dict.fromkeys(refs):
        row = entries[ref]
        if row.kind == "ocr" or (row.kind == "subtitle" and (":ocr:" in row.id or "OCR" in row.source.upper())):
            tracks[row.kind, row.source].append(ref)
    display, members, aliases = {}, {}, {}
    for track in tracks.values():
        group = []
        faces = ("", "", "")
        end = -1
        shared_turns = set()
        is_display = False
        def finish():
            if len(group) < 2:
                return
            head = group[0]
            # The displayed text itself must have appeared in a real frame.
            best = max((entries[r] for r in group), key=lambda row: len(row.body))
            display[head] = replace(best, id=entries[head].id, start_ms=entries[head].start_ms, end_ms=end)
            members[head] = tuple(group)
            aliases.update((r, head) for r in group)
        for ref in sorted(track, key=lambda r: (entries[r].start_ms, entries[r].end_ms, r)):
            row = entries[ref]
            current = _faces(row.body)
            shared = any(a and a == b for a, b in zip(faces[:2], current[:2]))
            conflict = any(a and b and a != b for a, b in zip(faces, current))
            display_text = bool(DISPLAY_STATUS.search(row.body))
            overlaps = getattr(index, "overlapping", None)
            turns = {r.id for r in overlaps("asr",row.start_ms,row.end_ms)} if overlaps and not display_text else set()
            # Adjacent identical words can come from two different people.
            # For ordinary dialogue, require one ASR utterance covering both.
            if group and (row.start_ms > end or not shared or conflict or
                          not (is_display or display_text or shared_turns & turns)):
                finish()
                group = []
            if not group:
                faces, end = current, row.end_ms
                shared_turns, is_display = turns, display_text
            else:
                faces = tuple(a or b for a, b in zip(faces, current))
                end = max(end, row.end_ms)
                shared_turns.intersection_update(turns)
                is_display = is_display or display_text
            group.append(ref)
        finish()
    return display, members, aliases
