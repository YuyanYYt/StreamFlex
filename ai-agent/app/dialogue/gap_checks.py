"""Track the evidence gained by following up a particular part of one question."""
from dataclasses import dataclass, field

from .evidence_context import normalized


@dataclass
class Gap:
    question: str
    attempts: int = 0
    excerpts: dict[str, set[str]] = field(default_factory=dict)
    conclusions: set[str] = field(default_factory=set)


class GapChecks:
    def __init__(self):
        self.gaps = {}
        self.last_issue = None

    def history(self):
        return [{"issue": key, "question": gap.question, "checks": gap.attempts}
                for key, gap in self.gaps.items()]

    def check(self, decision, question, entries, excerpts, claims):
        if not self.gaps:
            issues = decision.get("issues")
            names = {}
            for s in issues if isinstance(issues, list) else ():
                if isinstance(s, str) and normalized(s):
                    names.setdefault(normalized(s), s.strip())
            for i, name in enumerate(names.values() or [question], start=1):
                self.gaps[f"G{i}"] = Gap(name)

        key = decision.get("issue")
        if not isinstance(key, str) or key not in self.gaps:
            # Rewording a query or inventing an ID cannot start a fresh allowance.
            key = self.last_issue or "G1"
        gap = self.gaps[key]
        self.last_issue = key
        reason, ref = "first_check", None
        if gap.attempts:
            ref, conclusion = self.changed_conclusion(key, gap, decision, entries, excerpts, claims)
            if not ref:
                return {"issue": key, "question": gap.question, "reason": "no_new_decisive_evidence"}
            gap.conclusions.add(conclusion)
            reason = "changed_conclusion"

        gap.attempts += 1
        for shown_ref, text in excerpts.items():
            gap.excerpts.setdefault(shown_ref, set()).add(text)
        gap.conclusions.update(normalized(c["item"]) for c in claims
                               if c["status"] in {"direct", "inferred"} and c.get("importance", "core") == "core"
                               and any(r in excerpts for r in c["refs"]))
        return {"issue": key, "question": gap.question, "reason": reason, "source": ref}

    @staticmethod
    def changed_conclusion(key, gap, decision, entries, excerpts, claims):
        change = decision.get("change")
        if not isinstance(change, dict) or change.get("issue") != key:
            return None, None
        ref = change.get("ref")
        if not isinstance(ref, str) or ref not in excerpts:
            return None, None
        before, after, quote = (normalized(v) if isinstance(v, str) else ""
                                for v in (change.get("before"), change.get("after"), change.get("quote")))
        source = entries[ref]
        if (not before or not after or before == after or after in gap.conclusions or not quote or
                quote not in excerpts[ref] or quote not in normalized(source.body)):
            return None, None
        if any(quote in prior for prior in gap.excerpts.get(ref, ())):
            return None, None
        grounded = any(c["status"] in {"direct", "inferred"} and c.get("importance", "core") == "core"
                       and ref in c["refs"] and normalized(c["item"]) not in gap.conclusions for c in claims)
        if not grounded:
            return None, None
        # Duplicate OCR, ASR and transcribed clip rows for the same utterance
        # are one source. A new observation from actual media is independent.
        if source.kind != "observation":
            body = normalized(source.body)
            for old, seen in gap.excerpts.items():
                prior = entries[old]
                if (old != ref and prior.kind != "observation" and prior.start_ms < source.end_ms and
                        source.start_ms < prior.end_ms and normalized(prior.body) == body and
                        any(quote in part for part in seen)):
                    return None, None
        return ref, after
