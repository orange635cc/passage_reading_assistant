"""段落级倒排索引与 IDF 表、LRU 缓存。"""

from collections import Counter, OrderedDict

from .tokenize import terms as split_terms

MAX_INDEX_BYTES = 20 * 1024 * 1024
MAX_CACHE_BYTES = 128 * 1024 * 1024
MAX_CACHE_ITEMS = 6


class Index:
    def __init__(self, paper_id="", version=1, page_count=0, paragraphs=None):
        self.paper_id = paper_id
        self.version = version
        self.page_count = page_count
        self.paragraphs = paragraphs or []
        self.postings = {}
        self.lengths = []
        self._build()

    def _build(self):
        for index, paragraph in enumerate(self.paragraphs):
            tokens = split_terms(paragraph.get("text", ""))
            self.lengths.append(len(tokens))
            counter = Counter(tokens)
            for term, count in counter.items():
                self.postings.setdefault(term, []).append((index, count))

    def search(self, query_terms):
        candidates = set()
        for term in query_terms:
            for index, _tf in self.postings.get(term, ()):
                candidates.add(index)
        return sorted(candidates)

    def to_dict(self):
        return {
            "paper_id": self.paper_id,
            "version": self.version,
            "page_count": self.page_count,
            "postings": {term: list(items) for term, items in self.postings.items()},
            "lengths": list(self.lengths),
        }

    @classmethod
    def from_dict(cls, data):
        instance = cls.__new__(cls)
        instance.paper_id = data.get("paper_id", "")
        instance.version = data.get("version", 1)
        instance.page_count = data.get("page_count", 0)
        instance.paragraphs = []
        instance.postings = {
            term: [(int(index), int(tf)) for index, tf in items]
            for term, items in data.get("postings", {}).items()
        }
        instance.lengths = data.get("lengths", [])
        return instance


class IndexCache:
    def __init__(self, max_items=MAX_CACHE_ITEMS):
        self._data = OrderedDict()
        self.max_items = max_items

    def get(self, key):
        if key in self._data:
            self._data.move_to_end(key)
            return self._data[key]
        return None

    def put(self, key, index):
        self._data[key] = index
        self._data.move_to_end(key)
        while len(self._data) > self.max_items:
            self._data.popitem(last=False)

    def clear(self):
        self._data.clear()


_GLOBAL_CACHE = IndexCache()


def build_index(paragraphs, paper_id="", version=1, page_count=0):
    return Index(paper_id, version, page_count, paragraphs)


def search(index, query_terms):
    return index.search(query_terms)