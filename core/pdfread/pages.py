"""页面树遍历与页数校验。"""

from .errors import PdfError, PAGE_LIMIT, PARSE_FAILED, STAGE_PAGES

MAX_PAGES = 300


def _walk(document, node_ref, inherited):
    node = document.resolve(node_ref)
    if not isinstance(node, dict):
        return
    resources = node.get("Resources")
    if resources is None:
        resources = inherited
    kids = document.resolve(node.get("Kids"))
    if isinstance(kids, list) and kids:
        for kid in kids:
            yield from _walk(document, kid, resources)
    else:
        yield node, resources


def iter_pages(document):
    root = document.resolve(document.trailer.get("Root"))
    if not isinstance(root, dict):
        raise PdfError(PARSE_FAILED, STAGE_PAGES, "missing catalog")
    pages_ref = root.get("Pages")
    if pages_ref is None:
        raise PdfError(PARSE_FAILED, STAGE_PAGES, "missing pages tree")
    index = 0
    for page, resources in _walk(document, pages_ref, None):
        index += 1
        yield index, page, resources


def page_count(document):
    count = 0
    for _index, _page, _resources in iter_pages(document):
        count += 1
        if count > MAX_PAGES:
            raise PdfError(PAGE_LIMIT, STAGE_PAGES, "page count exceeds " + str(MAX_PAGES))
    if count == 0:
        raise PdfError(PAGE_LIMIT, STAGE_PAGES, "empty document")
    return count


def resolve_resources(document, resources):
    resolved = document.resolve(resources)
    if isinstance(resolved, dict):
        return resolved
    return {}