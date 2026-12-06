"""Exclude document furniture while preserving original citation coordinates."""
import re

_NUMBER = r"(?:(?:\d+(?:\.\d+)*|[A-Z](?:\.\d+)*)[.)]?\s*)?"
_HEADING = re.compile(
    r"^" + _NUMBER + r"(abstract|introduction|background|related work|method(?:s|ology)?|"
    r"approach|experiments?|evaluation|results?|conclusions?|discussion|"
    r"limitations?(?: and future work)?|datasets?|references|bibliography|appendix|"
    r"supplementary(?: material)?|摘要|引言|方法|实验|结论|局限|参考文献)\s*[:：.]?$", re.I)
_REFERENCE = re.compile(r"^\s*\[\d+\]\s*\S")
_NUMBERED_HEADING = re.compile(r"^(?:\d{1,2}(?:\.\d+)*\.?|[A-Z](?:\.\d+)+)\s+\S")


def content_paragraphs(paragraphs):
    """Headings guide subsequent content; they are not themselves evidence."""
    result = []
    section = None
    references = False
    for paragraph in paragraphs:
        text = str(paragraph.get("text") or "").strip()
        heading = _HEADING.fullmatch(text)
        if heading:
            section = heading.group(1).lower()
            references = section in ("references", "bibliography", "参考文献")
            continue
        if (_NUMBERED_HEADING.match(text) and len(text) <= 100
                and len(text.split()) <= 10 and not re.search(r"[,;!?。；！？]", text)):
            section = text.lower()
            references = False
            continue
        if references and re.match(r"^(?:[A-Z](?:\.\d+)*[.\s]|Appendix\b|Supplementary\b)", text):
            references = False
        if not text or references or _REFERENCE.match(text):
            continue
        item = dict(paragraph)
        if section:
            item["section_hint"] = section
        result.append(item)
    return result
