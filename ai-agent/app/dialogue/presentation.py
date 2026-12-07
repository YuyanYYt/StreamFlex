"""Keep viewer-facing prose separate from internal evidence references."""
import re
from collections import defaultdict
from difflib import SequenceMatcher


VIEWER_STYLE = (
    "你陪观众一起看过这部片，用自然、具体的语言回答他刚问的事。开头直接讲结论，"
    "把和问题最相关的台词、动作以及由它们推出的原因写进正文。"
    "几条线索能串出一个合理解释时，用‘从这几段来看’或‘看得出’说明推断。"
    "能回答一部分就把那部分讲完整，略过材料支撑不到的细节。正文省去缺失清单、查证过程和拒答套话。"
    "别把人物猜测写成定论。"
    "像平常聊电影一样，避免‘根据证据’‘检索显示’和逐条审计式表述。"
    "正文不出现内部编号、Markdown 链接或引用清单。"
    "先分清谁提出要求、谁回应、谁最终采取行动。只说能确认的部分，不替人物补上动机或立场。"
    "解释人物逐渐变化时，按原片发生顺序讲清原因与后果。引用后来回忆早期事件的台词时交代时间关系。"
    "用 answer_parts 数组从头到尾写这份回答，每项是一个含 text 的对象。"
    "按顺序拼接所有 text 就是观众读到的完整正文，标点、换行也放在 text 中。"
    "把引用绑定到一句原话或一个简短的动作短语，单独作为一项，ref 填一个字符串编号。"
    "其余解释和推断的 ref 填空字符串，避免整句长叙述或段落变成链接。"
    "不要另写一份正文或引用清单。"
)
HAN = re.compile(r"[\u3400-\u9fff]")
LATIN = re.compile(r"[A-Za-z]")
EVIDENCE_REF = re.compile(r"(?<![a-zA-Z0-9_])(?:D|E|S|C)\s*[-#]?\s*\d+(?![a-zA-Z0-9_])", re.I)
BRACKET_CITATION = re.compile(
    r"[（(\[【]\s*(?:(?:依据|证据|引用|参考|来源|见|编号)\s*[:：]?\s*)?"
    r"(?:[DESC]\s*[-#]?\s*\d+[\s、,，；;及和至–—-]*)+[）)\]】]", re.I)
SOURCE_PREFIX = re.compile(
    r"^(?:从|据|根据|结合)(?:之前的|此前的)?(E[1-9]\d*)(?:等|的)?"
    r"(?:核验记录|核验结果|原片记录|片段|记录|画面)(?:来看|可知|显示)?[，,:：]\s*")
QUOTED_TEXT = re.compile(r"“([^”\n]+)”|「([^」\n]+)」|『([^』\n]+)』")
OMISSION_SENTENCE = re.compile(
    r"^(?:(?:但|不过|至于|另外)[，、 ]*)?(?:现有|目前|当前|从现有)"
    r"[^。！？]{0,30}(?:证据不足|缺乏证据|没有直接证据|缺少直接证据|仅凭[^。！？]{0,12}无法)"
)


def clean_prose(text):
    text = re.sub(r"\[([^\]\n]*)\]\(#clip-C\d+\)", r"\1", text)
    text = BRACKET_CITATION.sub("", text)
    text = re.sub(r"\s*(?:as referenced in|as shown in|see)\s+"
                  r"(?:[DESC]\s*[-#]?\s*\d+)(?![a-zA-Z0-9_])", "", text, flags=re.I)
    text = re.sub(r"(?:依据|参见|详见|证据(?:编号)?|引用编号)\s*[:：]?\s*(?=[DESC]\d+)", "", text)
    return EVIDENCE_REF.sub("", text)


def viewer_language(question):
    if HAN.search(question):
        return "本轮问题使用中文。请用自然中文写答复的所有叙述，原片人名和外文原话可保留。"
    return "使用本轮问题的语言写答复，历史消息和证据只用于理解内容。"


def matches_viewer_language(question, answer):
    chinese = len(HAN.findall(answer))
    return not HAN.search(question) or (chinese > 0 and chinese * 4 >= len(LATIN.findall(answer)))


def short_anchor(text):
    label = clean_prose(text).strip()
    return 0 < len(label) <= 48 and not any(c in label for c in "\n\r")


def read_answer(data, *, direct_refs=()):
    """Build the prose and its anchors from the same ordered model output."""
    parts = data.get("answer_parts")
    if parts is None:
        return data.get("answer"), data.get("refs",[]), data.get("links",[])
    if not isinstance(parts,list) or not all(isinstance(p,dict) and isinstance(p.get("text"),str) for p in parts):
        raise ValueError("剧情回复结构无效")
    text, refs, links = [], [], []
    offset = 0
    for part in parts:
        phrase = "".join(sentence for sentence in re.findall(r"[^。！？]*[。！？]*", part["text"])
                         if not OMISSION_SENTENCE.match(sentence.strip()))
        ref = part.get("ref")
        if isinstance(ref, list):
            if not ref:
                ref = None
            elif len(ref) == 1 and isinstance(ref[0], str) and ref[0].strip():
                ref = ref[0]
            else:
                raise ValueError("一个短语只能绑定一个引用编号")
        if ref is not None and not isinstance(ref,str):
            raise ValueError("引用必须是字符串")
        if not ref and direct_refs:
            source = SOURCE_PREFIX.match(phrase)
            if (source and source[1] in direct_refs and phrase[source.end():].strip()
                    and set(EVIDENCE_REF.findall(phrase)) == {source[1]}):
                ref, phrase = source[1], phrase[source.end():]
        if ref and phrase.strip():
            quotes = list(QUOTED_TEXT.finditer(phrase))
            if len(quotes) == 1 and short_anchor(quotes[0][quotes[0].lastindex]):
                quote = quotes[0]
                group = quote.lastindex
                links.append({"phrase":quote[group],"ref":ref,"offset":offset + quote.start(group)})
            elif short_anchor(phrase):
                links.append({"phrase":phrase,"ref":ref,"offset":offset})
            refs.append(ref)
        text.append(phrase)
        offset += len(phrase)
    return "".join(text), list(dict.fromkeys(refs)), links


def retain_verified_findings(response, answer, refs, links, claims, entries, question):
    """Deliver a grounded core point omitted from structured prose without another model call."""
    parts = response.get("answer_parts")
    if not isinstance(parts, list) or not any(isinstance(p.get("findings"), list) for p in parts):
        return answer, refs, links
    covered = {key for part in parts if part.get("text", "").strip() and isinstance(part.get("findings"), list)
               for key in part["findings"] if isinstance(key, str)}
    for claim in claims:
        if claim.get("importance") == "context" or claim["key"] in covered or not claim["refs"]:
            continue
        point = clean_prose(claim["item"]).strip().rstrip("。.!！")
        if not point or point in answer or not matches_viewer_language(question, point):
            continue
        if answer.strip() and answer[-1] not in "。！？.!?\n":
            answer += "。"
        if answer.strip():
            answer += "\n"
        if claim["status"] == "inferred" and HAN.search(question) and not re.search(r"推断|看得出|可见|可能|看来|推测", point):
            answer += "从这些情节来看，"
        start = len(answer)
        answer += point + ("。" if HAN.search(question) else ".")
        matches = [(SequenceMatcher(None, point, entries[r].body, autojunk=False).find_longest_match(), r)
                   for r in claim["refs"]]
        match, ref = max(matches, key=lambda pair: pair[0].size)
        phrase = point[match.a:match.a + match.size].strip()
        if match.size >= 3 and short_anchor(phrase):
            links.append({"ref": ref, "phrase": phrase, "offset": start + point.index(phrase)})
            if ref not in refs:
                refs.append(ref)
    return answer, refs, links


def phrase_ranges(answer, links, ranges):
    """Preserve each clickable occurrence even when two phrases cite the same evidence."""
    by_ref = {item["ref"]: item for item in ranges if item.get("ref")}
    anchored, used = [], set()
    for link in links if isinstance(links, list) else ():
        if not isinstance(link, dict):
            continue
        ref, offset, phrase = link.get("ref"), link.get("offset"), link.get("phrase")
        if (not isinstance(ref, str) or ref not in by_ref or not isinstance(offset, int)
                or offset < 0 or not isinstance(phrase, str) or not short_anchor(phrase)
                or not answer.startswith(phrase, offset)):
            continue
        anchored.append({**by_ref[ref], "offset": offset, "title": phrase})
        used.add(ref)
    return anchored + [item for item in ranges if item.get("ref") not in used]


def dialogue_phrase_span(phrase, rows, group_span):
    """Use adjacent lines from one subtitle or transcript source within the cited group."""
    def words(text):
        return "".join(re.findall(r"\w+", text.casefold()))

    target = words(phrase)
    if not target:
        return group_span
    lanes = defaultdict(list)
    for source, start, end, body in rows:
        if line := words(body):
            lanes[source].append((start, end, line))
    best_score = 0
    spans = set()
    for lines in lanes.values():
        for first in range(len(lines)):
            candidate = ""
            for _, end, line in lines[first:]:
                candidate += line
                if len(candidate) > len(target) * 1.3:
                    break
                score = SequenceMatcher(None, target, candidate, autojunk=False).ratio()
                if score < best_score or (score != 1 and (len(target) < 6 or score < 0.88)):
                    continue
                if score > best_score:
                    best_score, spans = score, set()
                spans.add((lines[first][0], end))
    if spans:
        starts, ends = zip(*spans)
        # Subtitle and ASR can time the same words a few frames apart.
        # Distinct, non-overlapping repetitions cannot be disambiguated here.
        if max(starts) < min(ends):
            return min(starts), max(ends)
    return group_span


def bind_phrases(answer, links, cards):
    """Only the server can turn an exact phrase into a playable clip."""
    targets = {ref: card["id"] for card in cards for ref in card["refs"]}
    occurrences = {(ref, card["offset"]): card["id"] for card in cards if "offset" in card for ref in card["refs"]}
    # Segment offsets preserve separate evidence for repeated wording.
    positioned = [link for link in links if isinstance(link,dict) and isinstance(link.get("offset"),int)] if isinstance(links,list) else []
    if positioned:
        chunks, pos = [], 0
        for link in positioned:
            start, phrase, ref = link["offset"], link["phrase"], link["ref"]
            if ref not in targets or start < pos or not answer.startswith(phrase,start) or not short_anchor(phrase):
                continue
            label = clean_prose(phrase).replace("[","［").replace("]","］")
            if not label:
                continue
            target = occurrences.get((ref, start), targets[ref])
            chunks.extend([clean_prose(answer[pos:start]), f"[{label}](#clip-{target})"])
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
                and short_anchor(phrase) and phrase in answer and not any(c in phrase for c in "[]\n\\")):
            phrases.setdefault(phrase, targets[ref])
    if not phrases:
        return answer
    pattern = "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))
    return re.sub(pattern, lambda m: f"[{m[0]}](#clip-{phrases[m[0]]})", answer)
