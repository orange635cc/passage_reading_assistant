"""数值字面值核验。"""

import re

_NUMBER = re.compile(r"\d+(?:\.\d+)?%?")


def verify_numbers(claim, paragraph_text):
    numbers = _NUMBER.findall(claim or "")
    text = paragraph_text or ""
    return [number for number in numbers if number not in text]


def strip_unverified_numbers(claim, paragraph_text):
    missing = set(verify_numbers(claim, paragraph_text))
    if not missing:
        return claim or ""
    return _NUMBER.sub(
        lambda match: match.group(0) if match.group(0) not in missing else "论文未明确说明",
        claim or "",
    )