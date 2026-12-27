"""Retrieve metric cards, then translate intent into a closed query language."""
from dataclasses import dataclass
import http.client
import re

from model import complete


class Clarify(ValueError):
    pass


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def includes(phrase, question):
    return f" {phrase} " in f" {question} "


def retrieve(question, catalog):
    query = normalize(question)
    terms = set(query.split())
    hits = []
    for item in catalog:
        aliases = item["aliases"]
        match = max((a for a in aliases if includes(a, query)), key=len, default="")
        overlap = max(len(set(a.split()) & terms) / len(set(a.split())) for a in aliases)
        body = set(normalize(item["definition"]).split())
        score = (3 if match else 0) + overlap + len(terms & body) / (1 + len(body))
        hits.append({"id": item["id"], "match": match, "score": round(score, 4)})
    return sorted(hits, key=lambda h: -h["score"])[:3]


@dataclass(frozen=True)
class Plan:
    metric: str
    group: str
    month: str | None
    region: str | None
    channel: str | None


MONTHS = {"january": "2026-01", "february": "2026-02", "march": "2026-03"}
REGIONS = ("North", "South", "West")
CHANNELS = ("Web", "App")
GROUPS = ("total", "month", "region", "channel")


def unique(items):
    values = set(items)
    if len(values) > 1:
        raise Clarify("Choose one value per filter or group by that dimension.")
    return next(iter(values), None)


def scope(question):
    text = normalize(question)
    if re.search(r"\b(except|excluding|exclude|without|not|last|next|today|yesterday|east|"
                 r"april|may|june|july|august|september|october|november|december|"
                 r"daily|weekly|yearly|top|bottom|cancelled|canceled|increase|growth|median)\b", text):
        raise Clarify("Use the demo dimensions and an explicit month in January–March 2026.")
    periods = re.findall(r"\b\d{4}-\d{2}\b", question)
    stripped = re.sub(r"\b(?:\d{4}-\d{2}|2026)\b", "", question)
    if re.search(r"\d", stripped):
        raise Clarify("Use a month name or YYYY-MM. Other numeric conditions are unsupported.")
    periods.extend(v for k, v in MONTHS.items() if includes(k, text))
    month = unique(periods)
    groups = re.findall(r"\b(?:by|per|each|across|breakdown by)\s+(\w+)", text)
    groups = [g.rstrip("s") for g in groups if g != "order"]
    if includes("monthly", text):
        groups.append("month")
    return {"group": unique(groups) or "total", "month": month,
            "region": unique(r for r in REGIONS if includes(r.lower(), text)),
            "channel": unique(c for c in CHANNELS if includes(c.lower(), text))}


def validate(raw, candidates, filters):
    if not isinstance(raw, dict) or set(raw) != {"metric", *filters}:
        raise Clarify("Invalid plan shape.")
    if not all(v is None or type(v) is str for v in raw.values()):
        raise Clarify("Invalid field type.")
    if (raw["metric"] not in candidates or raw["group"] not in GROUPS
            or raw["month"] not in (None, *MONTHS.values())
            or raw["channel"] not in (None, *CHANNELS)
            or raw["region"] not in (None, *REGIONS)
            or any(raw[k] != v for k, v in filters.items())):
        raise Clarify("Unsupported metric, grouping or filter. Try region, channel or month.")
    return Plan(**raw)


def plan(question, cards, hits, planner=None):
    filters = scope(question)
    exact = [h["id"] for h in hits if h["match"]]
    if len(exact) > 1:
        raise Clarify("Ask for one metric at a time.")
    if exact:
        # Reject unparsed qualifiers instead of silently broadening the population.
        vocabulary = set(("show me find please calculate give compare report list total overall "
                          "in for the all a an our were are what was is how much many we did make "
                          "from of across by per each and on monthly month months channel channels "
                          "region regions breakdown north south west web app january february march "
                          "2026 01 02 03").split())
        vocabulary.update(w for alias in cards[exact[0]]["aliases"] for w in alias.split())
        if set(normalize(question).split()) - vocabulary:
            raise Clarify("Some terms are outside the supported metric and dimensions.")
        return validate({"metric": exact[0], **filters}, exact, filters), "alias"
    if planner and hits[0]["score"] > 0:
        candidates = [h["id"] for h in hits if h["score"] > 0]
        prompt = (
            "Choose one metric ID from the retrieved cards if unambiguous. Return a JSON object "
            "with metric, group, month, region, channel. Copy the supplied scope without changes. "
            "Return {} for ambiguity, missing data or unsupported conditions. Never output SQL."
        )
        try:
            raw = complete(planner, prompt, {"question": question, "scope": filters,
                           "cards": [cards[k] for k in candidates]})
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError,
                IndexError, RecursionError, OverflowError) as error:
            raise Clarify("Local planning failed. Specify a catalog metric.") from error
        return validate(raw, candidates, filters), "model"
    raise Clarify("Choose net sales, gross sales, refund rate, average order value, completed orders or unique buyers.")
