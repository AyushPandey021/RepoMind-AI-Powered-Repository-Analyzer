"""Tests for Python AST extraction and JS/TS tree-sitter extraction."""
from app.parser import python_parser, tree_sitter_parser
from app.parser.tree_sitter_parser import ts_available

FASTAPI_SAMPLE = '''
from fastapi import FastAPI
from sqlalchemy import Column, Integer, String
from db import Base

app = FastAPI()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255))

@app.get("/users/{user_id}")
def get_user(user_id: int):
    """Fetch one user."""
    return {"id": user_id}

@app.post("/users")
async def create_user(payload: dict):
    return payload

class UserService:
    def find(self, email: str):
        return None

import os
from app.services import indexing_service
'''

REACT_SAMPLE = '''
import React from "react";
import { getUser } from "../api/users";

export default function UserProfile({ userId }) {
    const data = getUser(userId);
    return <div>{data.name}</div>;
}

const helper = () => 42;

class UserService extends Base {
    async load() { return 1; }
}

fetch("/api/users/1");
'''


class TestPythonParser:
    def setup_method(self):
        self.result = python_parser.parse_python(FASTAPI_SAMPLE)

    def test_functions_extracted(self):
        names = {s.name for s in self.result.symbols}
        assert {"get_user", "create_user", "UserService", "User"} <= names

    def test_kinds(self):
        kinds = {s.name: s.kind for s in self.result.symbols}
        assert kinds["get_user"] == "function"
        assert kinds["UserService"] == "class"
        assert kinds["find"] == "method"
        assert kinds["User"] == "class"

    def test_routes(self):
        paths = {(e.method, e.path) for e in self.result.endpoints}
        assert ("GET", "/users/{user_id}") in paths
        assert ("POST", "/users") in paths

    def test_sqla_model(self):
        models = {m.name: m for m in self.result.models}
        assert "User" in models
        cols = {c["name"] for c in models["User"].columns}
        assert {"id", "email"} <= cols
        assert models["User"].table_name == "users"

    def test_imports(self):
        targets = {d.target_path for d in self.result.dependencies}
        assert "app.services" in targets
        assert "os" in targets

    def test_docstring(self):
        get_user = next(s for s in self.result.symbols if s.name == "get_user")
        assert "Fetch one user" in get_user.docstring

    def test_invalid_syntax_yields_empty(self):
        result = python_parser.parse_python("def broken(:\n")
        assert result.symbols == []

    def test_line_numbers(self):
        get_user = next(s for s in self.result.symbols if s.name == "get_user")
        assert get_user.line_start > 0


class TestTreeSitterParser:
    def setup_method(self):
        if not ts_available():
            import pytest

            pytest.skip("tree-sitter language pack not available")
        self.result = tree_sitter_parser.parse_javascript(REACT_SAMPLE, "src/UserProfile.tsx", "typescript")

    def test_component_detected(self):
        kinds = {s.name: s.kind for s in self.result.symbols}
        assert kinds.get("UserProfile") == "component"

    def test_function_and_class(self):
        kinds = {s.name: s.kind for s in self.result.symbols}
        assert kinds.get("helper") == "function"
        assert kinds.get("UserService") == "class"
        assert kinds.get("load") == "method"

    def test_imports(self):
        targets = [d.target_path for d in self.result.dependencies]
        assert "react" in targets
        assert "../api/users" in targets

    def test_fetch_call_inferred(self):
        http = [d for d in self.result.dependencies if d.dep_kind == "http_call"]
        assert len(http) == 1
        assert http[0].target_path == "/api/users/1"
        assert http[0].evidence.value == "inferred"


EXPRESS_SAMPLE = '''
const express = require("express");
const app = express();

app.get("/api/auth/login", (req, res) => res.json({}));
app.post("/api/auth/register", (req, res) => res.json({}));

function handler(input) {
    const login = input.get("login");
    const email = formData.get("email");
    const id = params.get("id");
    return { login, email, id };
}
'''


class TestExpressEndpointExtraction:
    def setup_method(self):
        if not ts_available():
            import pytest

            pytest.skip("tree-sitter language pack not available")
        self.result = tree_sitter_parser.parse_javascript(EXPRESS_SAMPLE, "src/server.js", "javascript")

    def test_express_routes_detected(self):
        paths = {(e.method, e.path) for e in self.result.endpoints}
        assert ("GET", "/api/auth/login") in paths
        assert ("POST", "/api/auth/register") in paths

    def test_non_router_get_calls_are_not_endpoints(self):
        paths = {(e.method, e.path) for e in self.result.endpoints}
        assert ("GET", "login") not in paths
        assert ("GET", "email") not in paths
        assert ("GET", "id") not in paths
