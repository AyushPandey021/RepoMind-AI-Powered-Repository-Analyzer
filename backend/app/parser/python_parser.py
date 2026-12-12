"""Python source analysis using the stdlib ast module.

Extracts functions, classes, methods, imports, calls, FastAPI/Flask routes
and SQLAlchemy models. Deterministic - no LLM involved.
"""
import ast
import re

from app.parser.base import ParsedDependency, ParsedEndpoint, ParsedModel, ParsedSymbol, ParseResult

HTTP_VERBS = {"get", "post", "put", "patch", "delete", "head", "options"}
SQLA_BASES = {"Base", "db.Model", "DeclarativeBase", "declarative_base()"}
COLUMN_NAMES = {"Column", "mapped_column", "Field", "relationship"}
_SNIPPED = re.compile(r"\s+")


def _first_line(node: ast.stmt) -> str:
    try:
        src = ast.unparse(node)
    except Exception:  # noqa: BLE001 - unparse can fail on exotic syntax
        return ""
    return _SNIPPED.sub(" ", src)[:300]


def _docstring(node: ast.AST) -> str:
    doc = ast.get_docstring(node)
    return doc.strip()[:1000] if doc else ""


class _PythonVisitor(ast.NodeVisitor):
    def __init__(self, result: ParseResult) -> None:
        self.result = result
        self._class_stack: list[str] = []

    # -- helpers ---------------------------------------------------------
    def _endpoint_from_decorator(self, decorators: list[ast.expr], is_method: bool) -> ParsedEndpoint | None:
        for dec in decorators:
            func: ast.AST = dec.func if isinstance(dec, ast.Call) else dec
            if not isinstance(func, ast.Attribute) or func.attr not in HTTP_VERBS:
                continue
            if isinstance(dec, ast.Call) and dec.args and isinstance(dec.args[0], ast.Constant):
                return ParsedEndpoint(
                    method=func.attr.upper(), path=str(dec.args[0].value),
                    framework="fastapi/flask",
                    line_start=getattr(dec, "lineno", 0),
                )
            if isinstance(dec, ast.Call) and dec.keywords:
                for kw in dec.keywords:
                    if kw.arg == "path" and isinstance(kw.value, ast.Constant):
                        return ParsedEndpoint(
                            method=func.attr.upper(), path=str(kw.value.value),
                            framework="fastapi/flask",
                            line_start=getattr(dec, "lineno", 0),
                        )
        return None

    def _sqla_model(self, node: ast.ClassDef) -> ParsedModel | None:
        base_names = {ast.unparse(b) for b in node.bases}
        # SQLAlchemy models inherit Base/DeclarativeBase or (legacy) db.Model
        if not (base_names & {"Base", "db.Model", "BaseModel"}) and not any(
            "Base" in b for b in base_names
        ):
            return None
        columns: list[dict] = []
        table_name = ""
        for item in node.body:
            if isinstance(item, ast.Assign) and len(item.targets) == 1 \
                    and isinstance(item.targets[0], ast.Name) and item.targets[0].id == "__tablename__":
                if isinstance(item.value, ast.Constant):
                    table_name = str(item.value.value)
            targets = []
            if isinstance(item, ast.Assign):
                targets = item.targets
            elif isinstance(item, ast.AnnAssign) and item.target:
                targets = [item.target]
            for t in targets:
                if not isinstance(t, ast.Name):
                    continue
                call = item.value if isinstance(item, ast.Assign | ast.AnnAssign) else None
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) \
                        and call.func.id in COLUMN_NAMES:
                    col_type = ast.unparse(call.args[0]) if call.args else ""
                    columns.append({"name": t.id, "type": col_type})
                elif isinstance(item, ast.AnnAssign):
                    columns.append({"name": t.id, "type": _first_line(item.annotation)})
        return ParsedModel(name=node.name, table_name=table_name, orm="sqlalchemy",
                           columns=columns, line_start=node.lineno)

    # -- visitors --------------------------------------------------------
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._class_stack.append(node.name)
        self.result.symbols.append(ParsedSymbol(
            name=node.name, kind="class", line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            signature=f"class {node.name}({', '.join(ast.unparse(b) for b in node.bases)})",
            docstring=_docstring(node),
        ))
        model = self._sqla_model(node)
        if model:
            self.result.models.append(model)
        self.generic_visit(node)
        self._class_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        kind = "method" if self._class_stack else "function"
        parent = self._class_stack[-1] if self._class_stack else ""
        self.result.symbols.append(ParsedSymbol(
            name=node.name, kind=kind, line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            signature=f"def {node.name}({', '.join(a.arg for a in node.args.args)})",
            docstring=_docstring(node), parent_name=parent,
        ))
        ep = self._endpoint_from_decorator(node.decorator_list, is_method=bool(parent))
        if ep:
            # route info is stored on the symbol's meta (no duplicate symbol rows)
            self.result.endpoints.append(ep)
            self.result.symbols[-1].meta = {"method": ep.method, "path": ep.path}
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.result.dependencies.append(
                ParsedDependency(target_path=alias.name, dep_kind="import"))
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            self.result.dependencies.append(
                ParsedDependency(target_path=node.module, dep_kind="import"))
        self.generic_visit(node)


def parse_python(source: str) -> ParseResult:
    """Parse Python source; syntactically invalid files yield an empty result."""
    result = ParseResult()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return result
    _PythonVisitor(result).visit(tree)
    return result
