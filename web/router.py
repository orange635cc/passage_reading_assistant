"""路由表与路径模板匹配。"""

import re

from infra.errors import AppError

_CONVERTERS = {
    "str": (r"[^/]+", str),
    "int": (r"\d+", int),
}
_PARAM_RE = re.compile(r"^\{([A-Za-z_][A-Za-z0-9_]*)(?::([a-z]+))?\}$")


class Route:
    def __init__(self, method, template, handler, name=None, internal=False):
        self.method = method.upper()
        self.template = template
        self.handler = handler
        self.name = name or template
        self.internal = internal
        self.regex, self.converters = _compile(template)

    def as_dict(self):
        return {
            "method": self.method,
            "path": self.template,
            "name": self.name,
            "internal": self.internal,
        }


def _compile(template):
    if not template.startswith("/"):
        raise ValueError("路由模板必须以 / 开头: " + template)
    parts = []
    converters = {}
    seen = set()
    for segment in template.strip("/").split("/") if template.strip("/") else []:
        match = _PARAM_RE.match(segment)
        if not match:
            parts.append(re.escape(segment))
            continue
        name, converter = match.group(1), match.group(2) or "str"
        if name in seen:
            raise ValueError("路由模板参数重复: " + name)
        seen.add(name)
        pattern, caster = _CONVERTERS[converter]
        converters[name] = caster
        parts.append("(?P<{}>{})".format(name, pattern))
    return re.compile("^/" + "/".join(parts) + "$"), converters


class Router:
    def __init__(self):
        self._routes = []
        self._keys = set()

    def add(self, method, template, handler, name=None, internal=False):
        route = Route(method, template, handler, name=name, internal=internal)
        key = (route.method, template)
        if key in self._keys:
            raise ValueError("重复注册路由: {} {}".format(route.method, template))
        self._keys.add(key)
        self._routes.append(route)
        return route

    def match(self, method, path):
        allowed = []
        for route in self._routes:
            found = route.regex.match(path)
            if not found:
                continue
            if route.method != method.upper():
                allowed.append(route.method)
                continue
            params = {}
            for name, raw in found.groupdict().items():
                params[name] = route.converters[name](raw)
            return route, params
        if allowed:
            raise AppError(
                "E_NOT_FOUND",
                message="请求方法不允许",
                detail={"allowed": sorted(set(allowed))},
                retryable=False,
                http_status=405,
            )
        raise AppError("E_NOT_FOUND", detail="接口不存在: " + path)

    def routes(self, include_internal=False):
        return [
            route.as_dict()
            for route in self._routes
            if include_internal or not route.internal
        ]

    def count(self, include_internal=False):
        return len(self.routes(include_internal=include_internal))