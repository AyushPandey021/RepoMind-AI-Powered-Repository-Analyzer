"""Shared data structures produced by language extractors."""
from dataclasses import dataclass, field
from enum import Enum


class Evidence(str, Enum):
    static = "static"
    inferred = "inferred"


@dataclass
class ParsedSymbol:
    name: str
    kind: str  # function|class|method|component|route|model
    line_start: int = 0
    line_end: int = 0
    signature: str = ""
    docstring: str = ""
    parent_name: str = ""
    meta: dict = field(default_factory=dict)


@dataclass
class ParsedEndpoint:
    method: str
    path: str
    framework: str = ""
    line_start: int = 0


@dataclass
class ParsedModel:
    name: str
    table_name: str = ""
    orm: str = ""
    columns: list = field(default_factory=list)
    line_start: int = 0


@dataclass
class ParsedDependency:
    target_path: str
    dep_kind: str  # import|call|route_handler|model_usage|test_of
    evidence: Evidence = Evidence.static


@dataclass
class ParseResult:
    symbols: list[ParsedSymbol] = field(default_factory=list)
    endpoints: list[ParsedEndpoint] = field(default_factory=list)
    models: list[ParsedModel] = field(default_factory=list)
    dependencies: list[ParsedDependency] = field(default_factory=list)
