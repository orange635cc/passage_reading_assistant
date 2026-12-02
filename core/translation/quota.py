"""翻译槽位、外发预算与展示配额。"""

from . import LIMITS

KINDS = ("card", "qa", "table", "citation")


def build_slot_id(kind, owner, field, index=None):
    if kind not in KINDS:
        raise ValueError("unknown kind: " + str(kind))
    if kind == "citation":
        return "citation:" + str(owner)
    if kind == "qa" and field == "result":
        return "qa:result"
    if index is None:
        index = 0
    if kind == "card":
        return "card:{}:{}".format(owner, int(index))
    if kind == "qa":
        return "qa:{}:{}".format(owner, int(index))
    return "table:{}:{}".format(owner, field)


def parse_slot_id(slot_id):
    parts = str(slot_id or "").split(":")
    if len(parts) < 2 or parts[0] not in KINDS:
        raise ValueError("invalid slot_id: " + str(slot_id))
    kind = parts[0]
    if kind == "citation":
        return {"kind": kind, "owner": parts[1], "field": "quote", "index": None}
    if kind == "qa" and parts[1] == "result":
        return {"kind": kind, "owner": "result", "field": "result", "index": None}
    if len(parts) != 3:
        raise ValueError("invalid slot_id: " + str(slot_id))
    field = parts[2] if kind == "table" else "text"
    return {
        "kind": kind,
        "owner": parts[1],
        "field": field,
        "index": int(parts[2]) if parts[2].isdigit() else None,
    }


def plan_order(slots):
    orders = [int(slot.get("order", 0)) for slot in slots]
    if len(orders) != len(set(orders)):
        raise ValueError("duplicate order in slots")
    return sorted(slots, key=lambda slot: int(slot.get("order", 0)))


class TranslationBudget:
    def __init__(self, max_chars=None, max_calls=None):
        self.max_chars = int(max_chars if max_chars is not None else LIMITS["task_chars"])
        self.max_calls = int(max_calls if max_calls is not None else LIMITS["task_calls"])
        self.used_chars = 0
        self.used_calls = 0

    def can_spend(self, chars):
        return (
            self.used_calls < self.max_calls
            and self.used_chars + int(chars) <= self.max_chars
        )

    def spend(self, chars):
        if not self.can_spend(chars):
            return False
        self.used_calls += 1
        self.used_chars += int(chars)
        return True

    def snapshot(self):
        return {
            "used_calls": self.used_calls,
            "used_chars": self.used_chars,
            "max_calls": self.max_calls,
            "max_chars": self.max_chars,
        }


class DisplayQuota:
    def __init__(self):
        self.item_max = LIMITS["item"]
        self.answer_max = LIMITS["answer"]
        self.citation_max = LIMITS["citation"]
        self.card_max = LIMITS["card"]
        self.table_max = LIMITS["table"]
        self.answer_used = 0
        self.citation_used = 0
        self.card_used = 0
        self.table_used = 0

    def consume(self, kind, chars):
        size = min(int(chars), self.item_max)
        if kind == "citation":
            if self.citation_used + size > self.citation_max:
                return {"allowed": False, "hit": "citation", "chars": size}
            if self.answer_used + size > self.answer_max:
                return {"allowed": False, "hit": "answer", "chars": size}
            self.citation_used += size
            self.answer_used += size
            return {"allowed": True, "hit": None, "chars": size}
        if kind == "qa":
            if self.answer_used + size > self.answer_max:
                return {"allowed": False, "hit": "answer", "chars": size}
            self.answer_used += size
            return {"allowed": True, "hit": None, "chars": size}
        if kind == "card":
            if self.card_used + size > self.card_max:
                return {"allowed": False, "hit": "card", "chars": size}
            self.card_used += size
            return {"allowed": True, "hit": None, "chars": size}
        if kind == "table":
            if self.table_used + size > self.table_max:
                return {"allowed": False, "hit": "table", "chars": size}
            self.table_used += size
            return {"allowed": True, "hit": None, "chars": size}
        return {"allowed": False, "hit": "item", "chars": size}

    def summary(self):
        return {
            "answer_used": self.answer_used,
            "citation_used": self.citation_used,
            "card_used": self.card_used,
            "table_used": self.table_used,
        }