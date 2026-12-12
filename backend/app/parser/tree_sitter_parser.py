"""JavaScript/TypeScript analysis using Tree-sitter.

Extracts functions, classes, arrow functions, components (.tsx JSX returns),
imports/exports, Express-style routes and React components. Deterministic.
"""
from __future__ import annotations

from app.parser.base import Evidence, ParsedDependency, ParsedEndpoint, ParsedSymbol, ParseResult

try:
    from tree_sitter import Parser
    from tree_sitter_language_pack import get_language
    _languages: dict[str, object] = {}
    _parsers: dict[str, object] = {}

    def _get_parser(lang: str):
        if lang not in _parsers:
            if lang not in _languages:
                _languages[lang] = get_language(lang)
            parser = Parser(_languages[lang])  # type: ignore[call-arg]
            _parsers[lang] = parser
        return _parsers[lang]

    _TS_AVAILABLE = True
except Exception:  # noqa: BLE001 - grammar pack optional at runtime
    _TS_AVAILABLE = False


def ts_available() -> bool:
    return _TS_AVAILABLE


NODE_KINDS_FN = {"function_declaration", "generator_function_declaration"}
NODE_KINDS_CLASS = {"class_declaration"}
ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "all"}
# Receiver objects that plausibly register HTTP routes. Prevents false positives
# like formData.get("email") or params.get("id") being recorded as endpoints.
ROUTE_OBJECTS = {"app", "router", "api", "server", "route", "routes"}


def _text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _is_capascal(name: str) -> bool:
    return bool(name) and name[0].isupper()


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def parse_javascript(source: str, path: str, language: str) -> ParseResult:
    result = ParseResult()
    if not _TS_AVAILABLE:
        return result
    lang = "typescript" if language == "typescript" else "javascript"
    try:
        parser = _get_parser(lang)
        tree = parser.parse(source.encode("utf-8"))
    except Exception:  # noqa: BLE001 - unsupported grammar must not break indexing
        return result
    src = source.encode("utf-8")
    root = tree.root_node
    is_tsx = path.endswith((".tsx", ".jsx"))

    def add_symbol(name: str, kind: str, node, parent: str = "", meta: dict | None = None) -> None:
        result.symbols.append(ParsedSymbol(
            name=name, kind=kind, line_start=node.start_point[0] + 1,
            line_end=node.end_point[0] + 1, parent_name=parent, meta=meta or {},
        ))

    for node in _walk(root):
        kind = node.type

        if kind in NODE_KINDS_FN:
            name_node = node.child_by_field_name("name")
            if name_node:
                name = _text(name_node, src)
                kind_out = "component" if (is_tsx and _is_capascal(name)) else "function"
                add_symbol(name, kind_out, node)

        elif kind == "lexical_declaration" or kind == "variable_declaration":
            # const foo = () => ... / const Foo = () => <jsx/>
            for child in node.children:
                if child.type != "variable_declarator":
                    continue
                name_node = child.child_by_field_name("name")
                value = child.child_by_field_name("value")
                if not name_node or value is None:
                    continue
                name = _text(name_node, src)
                if value.type in ("arrow_function", "function_expression", "function"):
                    if is_tsx and _is_capascal(name):
                        add_symbol(name, "component", node)
                    else:
                        add_symbol(name, "function", node)

        elif kind in NODE_KINDS_CLASS:
            name_node = node.child_by_field_name("name")
            if name_node:
                add_symbol(_text(name_node, src), "class", node)
            # methods
            body = node.child_by_field_name("body")
            if body:
                for member in body.children:
                    if member.type == "method_definition":
                        mname_node = member.child_by_field_name("name")
                        if mname_node:
                            parent = _text(name_node, src) if name_node else ""
                            add_symbol(_text(mname_node, src), "method", member, parent=parent)

        elif kind in ("export_statement",):
            # re-exports: export { a } from './b' or export * from './b'
            src_str = _text(node, src)
            if " from " in src_str:
                result.dependencies.append(ParsedDependency(
                    target_path=src_str.split(" from ")[-1].strip().strip(";").strip("'\""),
                    dep_kind="import"))

        elif kind == "call_expression":
            fn = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            # Express-style router: app.get("/path", handler)
            if fn is not None and fn.type == "member_expression" and args_node is not None \
                    and args_node.named_child_count > 0:
                prop = fn.child_by_field_name("property")
                if prop is not None and _text(prop, src) in ROUTE_METHODS:
                    receiver = fn.child_by_field_name("object")
                    if receiver is not None and _text(receiver, src).lower() in ROUTE_OBJECTS:
                        first = args_node.named_children[0]
                        if first.type == "string":
                            path_arg = _text(first, src).strip("'\"`")
                            result.endpoints.append(ParsedEndpoint(
                                method=_text(prop, src).upper(), path=path_arg,
                                framework="express",
                                line_start=node.start_point[0] + 1,
                            ))
            # fetch("/api/...") or axios calls -> inferred frontend->backend edges
            if fn is not None:
                fn_text = _text(fn, src)
                if fn_text in ("fetch", "axios", "axios.get", "axios.post", "axios.put",
                               "axios.delete", "axios.patch") and args_node is not None \
                        and args_node.named_child_count > 0:
                    first = args_node.named_children[0]
                    if first.type == "string":
                        url = _text(first, src).strip("'\"`")
                        if url.startswith("/"):
                            result.dependencies.append(ParsedDependency(
                                target_path=url, dep_kind="http_call",
                                evidence=Evidence.inferred,
                            ))

        elif kind in ("import_statement",):
            src_str = _text(node, src)
            if " from " in src_str:
                module = src_str.rsplit(" from ", 1)[-1].strip().rstrip(";").strip("'\"")
            elif src_str.startswith("import '") or src_str.startswith('import "'):
                module = src_str.split("'", 1)[-1].split("\"")[0].rstrip(";").strip("'\"")
            else:
                continue
            if module:
                result.dependencies.append(ParsedDependency(target_path=module, dep_kind="import"))

    return result
