"""Every change to an organization's data leaves an audit entry, or says why it does not.

The scan is static: for each write endpoint (POST, PUT, PATCH, DELETE) it follows the service
functions the endpoint calls, through any number of further service functions, looking for
`audit.record`. A new endpoint that changes data but never audits fails here, so the audit log
cannot quietly stop being complete.
"""

import ast
import importlib
import inspect
import pkgutil
import textwrap
import types
from functools import lru_cache

import pytest
from fastapi import APIRouter
from fastapi.routing import APIRoute

import app.api.v1 as api_v1

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# Endpoints that change data without an audit entry, and why. Keep this short and honest.
EXEMPT_ROUTES: dict[tuple[str, str], str] = {}

# Service functions that commit but do not audit directly or through another service function.
EXEMPT_FUNCTIONS = {
    ("app.services.auth", "get_or_provision_user"): (
        "creates the person's own account on first sign-in; there is no organization yet for "
        "an organization audit log to belong to"
    ),
    ("app.services.retention", "purge_expired"): (
        "removes records past their keeping time on a timer, which is not a person's action; "
        "what it removed is logged (retention.purged)"
    ),
    ("app.services.approval_alerts", "send"): (
        "only notes when the last alert was tried and why it failed, which is not a person's "
        "action; changing the settings and sending a test are audited in approval_settings"
    ),
}


@lru_cache
def _tree(module_name: str) -> tuple[types.ModuleType, ast.Module]:
    module = importlib.import_module(module_name)
    return module, ast.parse(inspect.getsource(module))


def _service_module(module: types.ModuleType, name: str) -> types.ModuleType | None:
    target = getattr(module, name, None)
    if isinstance(target, types.ModuleType) and target.__name__.startswith("app.services"):
        return target
    return None


def audits(
    module_name: str, function: str, _seen: frozenset[tuple[str, str]] = frozenset()
) -> bool:
    """Whether calling this service function records an audit entry (directly or further down)."""
    key = (module_name, function)
    if key in _seen:
        return False
    seen = _seen | {key}
    module, tree = _tree(module_name)
    definition = next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.AsyncFunctionDef | ast.FunctionDef) and n.name == function
        ),
        None,
    )
    if definition is None:
        return False
    for node in ast.walk(definition):
        if not isinstance(node, ast.Call):
            continue
        callee = node.func
        if isinstance(callee, ast.Attribute) and isinstance(callee.value, ast.Name):
            target = _service_module(module, callee.value.id)
            if target is None:
                continue
            if target.__name__ == "app.services.audit" and callee.attr == "record":
                return True
            if audits(target.__name__, callee.attr, seen):
                return True
        elif isinstance(callee, ast.Name) and audits(module_name, callee.id, seen):
            return True
    return False


def commits(module_name: str, function: str) -> bool:
    _, tree = _tree(module_name)
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and node.name == function:
            return any(
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr == "commit"
                for n in ast.walk(node)
            )
    return False


def write_routes() -> list[tuple[str, str, list[tuple[str, str]]]]:
    """(method, path, service functions it calls) for every write endpoint of the API."""
    found = []
    for info in pkgutil.iter_modules(api_v1.__path__):
        module = importlib.import_module(f"app.api.v1.{info.name}")
        router = getattr(module, "router", None)
        if not isinstance(router, APIRouter):
            continue
        for route in router.routes:
            if not isinstance(route, APIRoute):
                continue
            for method in sorted((route.methods or set()) & WRITE_METHODS):
                source = textwrap.dedent(inspect.getsource(route.endpoint))
                calls: set[tuple[str, str]] = set()
                for node in ast.walk(ast.parse(source)):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name)
                    ):
                        target = _service_module(module, node.func.value.id)
                        if target is not None:
                            calls.add((target.__name__, node.func.attr))
                found.append((method, route.path, sorted(calls)))
    return found


ROUTES = write_routes()


def test_the_scan_really_sees_the_api() -> None:
    """If this fails the scan has gone blind, and the real tests below would pass for nothing."""
    assert len(ROUTES) >= 20
    assert any(path.endswith("/limits") for _, path, _ in ROUTES)
    assert audits("app.services.quotas", "set_org_limits") is True
    assert audits("app.services.integrations", "set_credential") is True  # audited one hop down
    assert audits("app.services.auth", "get_or_provision_user") is False


@pytest.mark.parametrize(("method", "path", "calls"), ROUTES, ids=lambda v: str(v)[:60])
def test_every_write_endpoint_leaves_an_audit_entry(
    method: str, path: str, calls: list[tuple[str, str]]
) -> None:
    if (method, path) in EXEMPT_ROUTES:
        pytest.skip(EXEMPT_ROUTES[(method, path)])
    assert calls, f"{method} {path} calls no service function, so nothing can be audited"
    assert any(audits(module, function) for module, function in calls), (
        f"{method} {path} changes data but no service function it calls records an audit entry "
        "(services/audit.record). Add one, or list the endpoint in EXEMPT_ROUTES with the reason."
    )


def service_functions_that_commit() -> list[tuple[str, str]]:
    found = []
    for info in pkgutil.iter_modules(importlib.import_module("app.services").__path__):
        name = f"app.services.{info.name}"
        _, tree = _tree(name)
        for node in tree.body:
            if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and commits(
                name, node.name
            ):
                found.append((name, node.name))
    return found


@pytest.mark.parametrize(("module", "function"), service_functions_that_commit(), ids=str)
def test_every_service_function_that_commits_audits_or_says_why_not(
    module: str, function: str
) -> None:
    if (module, function) in EXEMPT_FUNCTIONS:
        return
    assert audits(module, function), (
        f"{module}.{function} commits a change but never records an audit entry. Add one, or list "
        "it in EXEMPT_FUNCTIONS with the reason."
    )


def test_exemptions_are_real_and_still_needed() -> None:
    """An exemption for something that no longer exists or is now audited is clutter."""
    for module, function in EXEMPT_FUNCTIONS:
        assert commits(module, function), f"{module}.{function} no longer commits"
        assert not audits(module, function), (
            f"{module}.{function} is audited now: drop the exemption"
        )
    paths = {(method, path) for method, path, _ in ROUTES}
    for key in EXEMPT_ROUTES:
        assert key in paths, f"{key} is no longer an endpoint"
