"""Derive a film's relation index from its timestamped event evidence."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
import hashlib
from itertools import accumulate
import json
import logging
import re
import sqlite3
import unicodedata

import numpy as np

from .provider import ArkError, EMBED_MODEL
from .route import json_object
from .story_relations import entity_idf, unit_vector

ENTITY_KINDS = {"person", "object"}
NAME_BATCH_SIZE = 48
EXTRACTION_BATCH_SIZE = 8
GENERIC = {
    "person": {"人物", "男子", "女子", "男人", "女人", "人们", "众人", "人群", "路人", "群众", "陌生人",
               "男生", "女生", "男孩", "女孩", "小孩", "看客", "工作人员", "男队员", "女队员", "队员",
               "man", "woman", "boy", "girl", "person", "crowd", "bystander"},
    "object": {"物品", "物体", "道具", "东西", "物件", "杂物", "物件道具", "某物", "object", "prop", "item"},
}
SINGLE_GENERIC = {"学生", "同学", "老师", "教师", "家长", "乘客", "士兵", "医生", "警察", "衣服", "车辆", "杯子"}
APPEARANCE = re.compile(r"^(?:(?:穿|戴|身穿|披着|留着|扎着|拎着|背着|手持|拿着|坐在).+的|[一几数][名个位]|某[位个]|"
                        r"不知名|身份不明|未知身份|不明身份)")
FIELDS = re.compile(r"(?:可核实|主要|核心|涉及|明确|出镜|可见|关键|互动)?"
                    r"(行动人|人物|说话人|角色|行动主体|执行者|发声者|对象|物品|道具|物件|物体)\d*")
PERSON_FIELDS = {"行动人", "人物", "说话人", "角色", "行动主体", "执行者", "发声者"}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EntityLayer:
    entities: tuple
    memberships: tuple
    receipt: dict


@dataclass(frozen=True)
class RelationRows:
    entities: tuple
    events: tuple
    memberships: tuple
    adjacent: tuple
    receipt: dict


def name_key(label):
    return unicodedata.normalize("NFKC", " ".join(label.split())).casefold()


def observed_name(label):
    return (isinstance(label, str) and 0 < len(label.strip()) <= 80
            and name_key(label) not in {"无", "未知", "无名", "不详", "未确认", "不明", "他", "她", "它"}
            and (not label.isascii() or any(char.isalnum() for char in label)))


def event_observation(reply):
    data = json_object(reply, reject_arrays=True)
    body, entities = data.get("description"), data.get("entities")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("事件记录缺少正文或人物、物品字段")
    return body.strip(), mention_fields(entities)


def mention_fields(entities):
    if not isinstance(entities, list):
        raise ValueError("事件的人物或物品字段缺失")
    rows = {}
    for entity in entities:
        if not isinstance(entity, dict) or not isinstance(entity.get("kind"), str):
            raise ValueError("事件的人物或物品记录格式无效")
        kind, name, role = entity["kind"], entity.get("name"), entity.get("role")
        if kind in ENTITY_KINDS and observed_name(name) and isinstance(role, str):
            rows[(kind, name.strip())] = role.strip()[:120]
    return rows


def legacy_mentions(body):
    """Read explicit fields from previously generated event prose."""
    for line in body.splitlines():
        line = re.sub(r"^\s*(?:#+\s*|[-*]\s*|\d+[.、)）]\s*)*", "", line.replace("**", "")).strip(" |")
        parts = re.split(r"[:：|]", line, maxsplit=1)
        field = FIELDS.fullmatch(parts[0].strip())
        if len(parts) != 2 or not field:
            continue
        kind = "person" if field[1] in PERSON_FIELDS else "object"
        for label in re.split(r"[、，,；;。|/｜]+", parts[1]):
            label = re.sub(r"（[^）]*）|\([^)]*\)", "", label).strip(" \t-*【】")
            if observed_name(label) and len(label) <= 24:
                yield kind, label, ""


def _batch_groups(groups, candidates):
    if not isinstance(groups, list):
        raise ValueError("实体归并没有返回分组")
    accepted = []
    for group in groups:
        if (not isinstance(group, dict) or not isinstance(group.get("kind"), str)
                or not observed_name(group.get("name")) or not isinstance(group.get("aliases"), list)):
            raise ValueError("无效的全片实体归并记录")
        kind = group["kind"]
        main = (kind, name_key(group["name"]))
        aliases = {main, *((kind, name_key(alias)) for alias in group["aliases"] if observed_name(alias))}
        if len(aliases) > 1 and aliases.issubset(candidates):
            accepted.append((main, aliases))
    return accepted


def _bridge_candidate(kind, label, degree):
    key = name_key(label)
    return (kind in ENTITY_KINDS and len(key) <= (40 if key.isascii() else 18)
            and len(key.split()) <= 5 and key not in GENERIC[kind] and not APPEARANCE.search(key)
            and (degree > 1 or key not in SINGLE_GENERIC))


def _batches(items, limit):
    return [items[i:i+limit] for i in range(0, len(items), limit)]


def _normalization_batches(names, candidates, degrees):
    for kind in sorted(ENTITY_KINDS):
        keys = sorted(key for key in names if key[0] == kind)
        anchors = []
        if len(keys) > NAME_BATCH_SIZE:
            anchors = sorted((key for key in keys if degrees[key] > 1),
                             key=lambda key: (-degrees[key], key))[:min(6, NAME_BATCH_SIZE // 4)]
            keys = [key for key in keys if key not in anchors]
        for part in _batches(keys, NAME_BATCH_SIZE - len(anchors)):
            if len(part + anchors) > 1:
                yield [{"kind": key[0], "name": names[key], "events": candidates[key]} for key in [*anchors, *part]]


def _model_batches(cache, provider, model, stage, prompt, batches, collection, validate, schedule):
    requests, saved, outcomes = [], {}, {}
    for batch in batches:
        text = json.dumps(batch, ensure_ascii=False, separators=(",", ":"))
        key = hashlib.sha256(f"{stage}-v2:{model}:{text}".encode()).hexdigest()
        requests.append((key, batch, text))
        stored = cache.execute("SELECT value FROM normalizations WHERE key=?", (key,)).fetchone()
        if stored:
            outcomes[key] = saved[key] = json.loads(stored[0])

    def run(item):
        key, batch, body = item
        try:
            reply = provider.chat(model, prompt + "\n资料：" + body, stage=stage, low=True)
            output = json_object(reply["text"], reject_arrays=True).get(collection)
            validate(output, batch)
            return key, output, {"status": "ok", "model": reply["model"], "request_id": reply["request_id"]}
        except (ArkError, LookupError, TypeError, ValueError) as exc:
            if isinstance(exc, ArkError) and (exc.status != 200 or exc.code not in {"Incomplete", "NonJSON"}):
                raise
            logger.warning("%s batch kept its available evidence after %s", stage, type(exc).__name__)
            return key, [], {"status": "fallback", "error": type(exc).__name__}

    for key, rows, receipt in schedule(run, [item for item in requests if item[0] not in saved]):
        outcomes[key] = (rows, receipt)
        if receipt["status"] == "ok":
            with cache:
                cache.execute("INSERT OR REPLACE INTO normalizations VALUES (?,?)", (key, json.dumps(outcomes[key])))
    return [(batch, *outcomes[key]) for key, batch, _ in requests]


def _extracted_rows(items, batch):
    if not isinstance(items, list):
        raise ValueError("旧事件补抽没有按事件返回实体")
    source = {item["event_id"]: re.sub(r"\s+", "", name_key(item["event"] + " " + item["dialogue"])) for item in batch}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("event_id"), str):
            raise ValueError("旧事件补抽缺少事件编号")
        ident = item["event_id"]
        if ident in source:
            for (kind, name), role in mention_fields(item.get("entities")).items():
                if re.sub(r"\s+", "", name_key(name)) in source[ident]:
                    yield ident, kind, name, role


def _recover_mentions(events, dialogue, cache, provider, model, schedule):
    starts = [start for start, _, _ in dialogue]
    ends = list(accumulate((end for _, end, _ in dialogue), max))
    material = []
    for ident, start, end, body, _ in events:
        lines = dialogue[bisect_right(ends, start):bisect_left(starts, end)]
        excerpts = "\n".join(dict.fromkeys(text for _, stop, text in lines if stop > start))
        material.append({"event_id": ident, "event": body[:660], "dialogue": excerpts[:960]})
    prompt = ("从旧版事件正文和同期字幕、原声转写补抽人、事、物关系。按 event_id 返回。"
              "只保留资料中实际出现的名称和关键物品，以及该事件中可核实的作用。"
              "身份不明及仅靠外貌分辨的人略过。每项保留当时原称。"
              '输出 JSON {"events":[{"event_id":"原编号","entities":[{"kind":"person 或 object",'
              '"name":"资料原称","role":"此事件中的作用"}]}]}。')
    batches = _model_batches(cache, provider, model, "index_relation_extract", prompt,
                             _batches(material, EXTRACTION_BATCH_SIZE), "events",
                             lambda rows, batch: tuple(_extracted_rows(rows, batch)), schedule)
    return [item for batch, rows, _ in batches for item in _extracted_rows(rows, batch)], [receipt for _, _, receipt in batches]


def _filtered_mentions(mentions):
    mentions = [(ident, kind, label, role) for ident, kind, label, role in mentions if observed_name(label)]
    degree = defaultdict(set)
    for ident, kind, label, _ in mentions:
        degree[(kind, name_key(label))].add(ident)
    return [(ident, kind, label, role) for ident, kind, label, role in mentions
            if _bridge_candidate(kind, label, len(degree[(kind, name_key(label))]))]


def prepare_entity_layer(events, observed, provider, model, checkpoint, schedule, *, dialogue=()):
    """Normalize recorded aliases in bounded batches and reuse finished embeddings on retry."""
    originals = [(ident, kind, label, role) for ident, mentions in observed.items() for kind, label, role in mentions]
    legacy = [event for event in events if event[0] not in observed]
    older_mentions = [(ident, kind, label, role) for ident, _, _, body, _ in legacy
                      for kind, label, role in legacy_mentions(body)]
    mentions = _filtered_mentions(originals + older_mentions)
    if not mentions and not legacy:
        return EntityLayer((), (), {})

    with closing(sqlite3.connect(checkpoint, timeout=30)) as cache:
        cache.executescript("""CREATE TABLE IF NOT EXISTS normalizations (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, value BLOB NOT NULL);""")
        extractions = []
        if legacy and not _filtered_mentions(older_mentions):
            recovered, extractions = _recover_mentions(legacy, dialogue, cache, provider, model, schedule)
            mentions = _filtered_mentions(originals + recovered)
        if not mentions:
            return EntityLayer((), (), {"extraction_batches": extractions})

        names, candidates, occurrences = {}, defaultdict(list), defaultdict(set)
        bodies = {ident: body for ident, _, _, body, _ in events}
        for event, kind, label, role in mentions:
            key = (kind, name_key(label))
            names.setdefault(key, label)
            if event not in occurrences[key] and len(candidates[key]) < 3:
                candidates[key].append((event, role[:60], bodies[event][:100]))
            occurrences[key].add(event)
        degrees = {key: len(refs) for key, refs in occurrences.items()}
        prompt = ("合并同一影片的人物和物品别名。仅在事件上下文足以确认是同一实体时合并。"
                  "相近字形或读音不构成证据。同一种类内归并，所有名称须从资料原称中选择。"
                  "只返回有把握的别名组。"
                  '输出 JSON {"groups":[{"kind":"person 或 object","name":"规范名","aliases":["原称"]}]}。')

        def proposals(rows, batch):
            return _batch_groups(rows, {(item["kind"], name_key(item["name"])) for item in batch})

        results = _model_batches(cache, provider, model, "index_relation_names", prompt,
                                 list(_normalization_batches(names, candidates, degrees)), "groups", proposals, schedule)
        canonical = {key: key for key in names}
        representatives = set()
        for batch, rows, _ in results:
            for main, aliases in proposals(rows, batch):
                # A repeated anchor can accumulate aliases. Conflicting groups keep the earlier mapping.
                if canonical[main] != main or (aliases - {main}) & representatives:
                    continue
                if all(canonical[alias] in (alias, main) for alias in aliases):
                    canonical.update(dict.fromkeys(aliases, main))
                    representatives.add(main)
        receipt = {"extraction_batches": extractions, "alias_batches": [record for _, _, record in results]}

        aliases, roles = defaultdict(set), defaultdict(set)
        for key, main in canonical.items():
            if key != main:
                aliases[main].add(names[key])
        for event, kind, label, role in mentions:
            roles[(event, canonical[kind, name_key(label)])].add(role)
        degrees = Counter(key for _, key in roles)
        descriptions, nodes, vectors = {}, {}, {}
        for main in sorted(degrees):
            kind = main[0]
            label = names[main]
            variants = (label, *sorted(aliases[main]))
            ident = hashlib.sha256(f"{kind}:{main[1]}".encode()).hexdigest()
            words = ("人物角色" if kind == "person" else "剧情物品") + "：" + "、".join(variants[:5])
            cache_key = hashlib.sha256(f"{EMBED_MODEL}:{words}".encode()).hexdigest()
            descriptions[cache_key] = words
            nodes[main] = (ident, kind, label, variants, degrees[main], entity_idf(len(events), degrees[main]), cache_key)
            stored = cache.execute("SELECT value FROM vectors WHERE key=?", (cache_key,)).fetchone()
            if stored:
                unit_vector(stored[0])
                vectors[cache_key] = stored[0]

        def embed(key):
            values = provider.embed([{"type": "text", "text": descriptions[key]}], stage="index_embed_entity")
            return key, unit_vector(np.asarray(values, dtype="<f4").tobytes()).astype("<f4").tobytes()

        for key, vector in schedule(embed, [key for key in descriptions if key not in vectors]):
            with cache:
                cache.execute("INSERT INTO vectors VALUES (?,?)", (key, vector))
            vectors[key] = vector

    entities = tuple((*node[:-1], vectors[node[-1]]) for node in nodes.values())
    memberships = tuple(sorted((event, nodes[key][0], " / ".join(sorted(filter(None, labels))))
                               for (event, key), labels in roles.items()))
    return EntityLayer(entities, memberships, receipt)


def assemble_relations(events, frames, layer):
    starts = [stamp for stamp, _ in frames]
    event_vectors = []
    for ident, start, end, _body, direct in events:
        if direct is None:
            local = frames[bisect_left(starts, start):bisect_left(starts, end)]
            if local:
                mean = np.mean([unit_vector(vector) for _, vector in local], axis=0)
                if mean.any():
                    direct = mean.astype("<f4").tobytes()
        vector = unit_vector(direct).astype("<f4").tobytes() if direct is not None else None
        event_vectors.append((ident, vector))
    adjacent = tuple((first[0], second[0]) for first, second in zip(events, events[1:]))
    return RelationRows(layer.entities, tuple(event_vectors), layer.memberships, adjacent, layer.receipt)
