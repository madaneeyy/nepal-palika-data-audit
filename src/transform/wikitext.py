"""Pure functions for reading the {{Infobox settlement}} of a Wikipedia article.

The infobox is parsed with a small depth-aware splitter instead of regexes, because
fields sometimes share a line and values contain nested {{templates}} and [[links|text]].
"""

import re

from src.transform.text import type_from_english

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
}


def extract_infobox(wikitext: str | None) -> str | None:
    """Return the body of the first {{Infobox ...}} template (without outer braces)."""
    if not wikitext:
        return None
    m = re.search(r"\{\{\s*Infobox", wikitext, re.I)
    if not m:
        return None
    depth, i = 0, m.start()
    while i < len(wikitext) - 1:
        pair = wikitext[i : i + 2]
        if pair == "{{":
            depth += 1
            i += 2
            continue
        if pair == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return wikitext[m.start() + 2 : i - 2]
            continue
        i += 1
    return None  # unbalanced


def strip_markup(value: str) -> str:
    value = re.sub(r"<!--.*?-->", "", value, flags=re.S)
    value = re.sub(r"<ref[^>]*/>", "", value, flags=re.S)
    value = re.sub(r"<ref[^>]*>.*?</ref>", "", value, flags=re.S)
    return value.strip()


def parse_fields(infobox: str) -> dict[str, str]:
    """Split an infobox body into {field: raw value}, respecting nested {{ }} and [[ ]]."""
    body = strip_markup(infobox)
    parts, buf, depth_t, depth_l, i = [], [], 0, 0, 0
    while i < len(body):
        two = body[i : i + 2]
        if two == "{{":
            depth_t += 1
        elif two == "}}":
            depth_t -= 1
        elif two == "[[":
            depth_l += 1
        elif two == "]]":
            depth_l -= 1
        if two in ("{{", "}}", "[[", "]]"):
            buf.append(two)
            i += 2
            continue
        if body[i] == "|" and depth_t == 0 and depth_l == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(body[i])
        i += 1
    parts.append("".join(buf))

    fields = {}
    for part in parts[1:]:  # parts[0] is the template name
        if "=" in part:
            k, v = part.split("=", 1)
            k = k.strip().lower()
            if k and k not in fields:
                fields[k] = v.strip()
    return fields


def link_target(value: str) -> str | None:
    """First wikilink target: '[[Gulmi District|Gulmi]]' -> 'Gulmi District'."""
    m = re.search(r"\[\[([^\]|#]+)", value or "")
    return m.group(1).strip() if m else None


def plain_text(value: str) -> str:
    """'[[Gulmi District|Gulmi]]' -> 'Gulmi'; drops templates."""
    v = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", value or "")
    # Keep the number inside {{formatnum:31024}} / {{nts|31024}}, drop other templates.
    v = re.sub(r"\{\{\s*(?:formatnum:|nts\||nowrap\|)([^{}|]*)\}\}", r"\1", v, flags=re.I)
    v = re.sub(r"\{\{[^{}]*\}\}", "", v)
    return re.sub(r"\s+", " ", v).strip()


def to_int(value: str | None) -> int | None:
    if not value:
        return None
    v = plain_text(value)
    m = re.search(r"\d[\d,]*", v)
    if m:
        return int(m.group(0).replace(",", ""))
    word = re.search(r"\b(" + "|".join(WORD_NUMBERS) + r")\b", v, re.I)
    return WORD_NUMBERS[word.group(1).lower()] if word else None


def to_year(value: str | None) -> int | None:
    m = re.search(r"\b(19[5-9]\d|20[0-4]\d)\b", value or "")
    return int(m.group(1)) if m else None


def subdivisions(fields: dict[str, str]) -> dict[str, str]:
    """Collect subdivision_typeN / subdivision_nameN pairs by meaning:
    returns raw values for keys 'district', 'province', 'wards' when present."""
    out = {}
    for n in ("", "1", "2", "3", "4", "5"):
        label = plain_text(fields.get(f"subdivision_type{n}", "")).lower()
        value = fields.get(f"subdivision_name{n}", "")
        if not label or not value:
            continue
        if "ward" in label:
            out.setdefault("wards", value)
        elif "district" in label:
            out.setdefault("district", value)
        elif "province" in label or "pradesh" in label or "federal state" in label:
            out.setdefault("province", value)
    return out


def lead_district(wikitext: str) -> str | None:
    """Fallback: district named in the lead sentence, e.g. '... in [[Kapilvastu District]] ...'."""
    for m in re.finditer(r"\[\[([^\]|]+? District)(?:\|[^\]]*)?\]\]", wikitext or ""):
        target = m.group(1).strip()
        if ":" not in target:  # skip Category:/File: links
            return target
    return None


def wards_from_text(wikitext: str) -> int | None:
    """Fallback: '... divided into 6 wards' / '... has seven wards'."""
    text = strip_markup(wikitext or "")
    m = re.search(
        r"(?:divided|rearranged|split|consists?|comprises?|has|have|of)\s+(?:in(?:to)?\s+)?"
        r"(\d{1,2}|" + "|".join(WORD_NUMBERS) + r")\s+wards?\b",
        text,
        re.I,
    )
    return to_int(m.group(1)) if m else None


def parse_article(wikitext: str | None) -> dict:
    """Extract the fields the audit needs from one article."""
    result = {
        "has_infobox": False, "district_link": None, "district_text": None, "district_from": None,
        "province_text": None, "wards": None, "wards_from": None, "population": None,
        "population_year": None, "type": None, "native_name": None,
    }
    infobox = extract_infobox(wikitext)
    fields = parse_fields(infobox) if infobox else {}
    result["has_infobox"] = bool(infobox)

    sub = subdivisions(fields)
    if "district" in sub:
        result["district_link"] = link_target(sub["district"])
        result["district_text"] = plain_text(sub["district"])
        result["district_from"] = "infobox"
    else:
        lead = lead_district(wikitext or "")
        if lead:
            result["district_link"] = result["district_text"] = lead
            result["district_from"] = "lead"
    if "province" in sub:
        result["province_text"] = plain_text(sub["province"])

    if "wards" in sub and to_int(sub["wards"]) is not None:
        result["wards"], result["wards_from"] = to_int(sub["wards"]), "infobox"
    else:
        w = wards_from_text(wikitext or "")
        if w is not None:
            result["wards"], result["wards_from"] = w, "text"

    result["population"] = to_int(fields.get("population_total"))
    result["population_year"] = to_year(fields.get("population_as_of"))
    result["type"] = type_from_english(plain_text(fields.get("type", "")))
    result["native_name"] = plain_text(fields.get("native_name", "")) or None
    return result
