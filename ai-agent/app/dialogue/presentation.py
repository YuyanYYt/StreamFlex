"""Keep viewer-facing prose separate from internal evidence references."""
import re


VIEWER_STYLE = (
    "你陪观众一起看过这部片，用自然、具体的中文回答他刚问的事。开头就回答，"
    "挑一两处能解释它的台词或动作，把前因后果讲清楚。可以说“我觉得”或“从这里看”来标明推断；"
    "看不清就直说哪件事看不清。别把人物猜测写成定论。"
    "像平常聊电影一样，避免‘根据证据’‘检索显示’和逐条审计式表述。"
    "正文不出现内部编号、Markdown 链接或引用清单。"
    "先分清谁提出要求、谁回应、谁最终采取行动。只说能确认的部分，不替人物补上动机或立场。"
    "用 answer_parts 数组从头到尾写这份回答，每项是一个含 text 的对象。"
    "按顺序拼接所有 text 就是观众读到的完整正文，标点、换行也放在 text 中。"
    "有出处的短语单独作为一项，把编号写进该项的 ref。连接词和普通叙述只填 text。"
    "不要另写一份正文或引用清单。"
)
EVIDENCE_REF = re.compile(r"(?<![a-zA-Z0-9_])(?:D|E|S|C)\s*[-#]?\s*\d+(?![a-zA-Z0-9_])", re.I)
BRACKET_CITATION = re.compile(
    r"[（(\[【]\s*(?:(?:依据|证据|引用|参考|来源|见|编号)\s*[:：]?\s*)?"
    r"(?:[DESC]\s*[-#]?\s*\d+[\s、,，；;及和至–—-]*)+[）)\]】]", re.I)


def clean_prose(text):
    text = re.sub(r"\[([^\]\n]*)\]\(#clip-C\d+\)", r"\1", text)
    text = BRACKET_CITATION.sub("", text)
    text = re.sub(r"(?:依据|参见|详见|证据(?:编号)?|引用编号)\s*[:：]?\s*(?=[DESC]\d+)", "", text)
    return EVIDENCE_REF.sub("", text)


def read_answer(data):
    """Build the prose and its anchors from the same ordered model output."""
    parts = data.get("answer_parts")
    if parts is None:
        return data.get("answer"), data.get("refs",[]), data.get("links",[])
    if not isinstance(parts,list) or not all(isinstance(p,dict) and isinstance(p.get("text"),str) for p in parts):
        raise ValueError("剧情回复结构无效")
    text, refs, links = [], [], []
    offset = 0
    for part in parts:
        phrase = part["text"]
        ref = part.get("ref")
        if ref is not None and not isinstance(ref,str):
            raise ValueError("引用必须是字符串")
        if ref:
            links.append({"phrase":phrase,"ref":ref,"offset":offset})
            refs.append(ref)
        text.append(phrase)
        offset += len(phrase)
    return "".join(text), list(dict.fromkeys(refs)), links


def bind_phrases(answer, links, cards):
    """Only the server can turn an exact phrase into a playable clip."""
    targets = {ref: card["id"] for card in cards for ref in card["refs"]}
    # Segment offsets preserve separate evidence for repeated wording.
    positioned = [link for link in links if isinstance(link,dict) and isinstance(link.get("offset"),int)] if isinstance(links,list) else []
    if positioned:
        chunks, pos = [], 0
        for link in positioned:
            start, phrase, ref = link["offset"], link["phrase"], link["ref"]
            if ref not in targets or start < pos or not answer.startswith(phrase,start):
                continue
            label = clean_prose(phrase).replace("[","［").replace("]","］")
            if not label:
                continue
            chunks.extend([clean_prose(answer[pos:start]), f"[{label}](#clip-{targets[ref]})"])
            pos = start + len(phrase)
        chunks.append(clean_prose(answer[pos:]))
        return "".join(chunks).strip()
    answer = clean_prose(answer)
    phrases = {}
    for link in links if isinstance(links, list) else []:
        if not isinstance(link, dict):
            continue
        phrase, ref = link.get("phrase"), link.get("ref")
        if (isinstance(phrase, str) and isinstance(ref, str) and ref in targets
                and phrase.strip() and phrase in answer and not any(c in phrase for c in "[]\n\\")):
            phrases.setdefault(phrase, targets[ref])
    if not phrases:
        return answer
    pattern = "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))
    return re.sub(pattern, lambda m: f"[{m[0]}](#clip-{phrases[m[0]]})", answer)
