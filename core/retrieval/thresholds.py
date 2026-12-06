"""检索阈值与配额常量（单点可调）。"""

RELATIVE_THRESHOLD = 0.28
TOP_N_PER_PAPER = 3
MAX_QUOTES = 10
DEFAULT_QUOTES = 6
MAX_TOTAL_QUOTE_CHARS = 800
MAX_CITATIONS = 20
MAX_QUOTE_CHARS = 200

COLUMN_THRESHOLDS = {
    "research_question": 0.30,
    "method": 0.30,
    "data": 0.30,
    "conclusion": 0.30,
    "limitation": 0.35,
}

COLUMN_ORDER = ["research_question", "method", "data", "conclusion", "limitation"]


def is_hit(top_score, coverage, context=None):
    if not coverage:
        return False
    return float(top_score) >= RELATIVE_THRESHOLD