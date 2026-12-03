import os
import pkgutil
import sys
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-jwt-secret-key-for-unit-tests-only")
os.environ.setdefault("WEBHOOK_SECRET", "test-webhook-secret-for-unit-tests-only")

import app as app_pkg
import app.main as main_module
from app.dependencies import AuthenticatedUser, get_current_user
from app.main import app

for _finder, _mod_name, _ispkg in pkgutil.walk_packages(app_pkg.__path__, prefix="app."):
    try:
        __import__(_mod_name)
    except Exception:
        pass

TEST_USER = AuthenticatedUser(
    id="00000000-0000-0000-0000-000000000001",
    email="agent@supportflow.local",
    role="authenticated",
    app_metadata={"role": "agent"},
    user_metadata={"full_name": "Test Agent"},
)


@pytest.fixture(autouse=True)
def mock_infra_and_auth(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    """Skip external PostgreSQL pool in all tests; mock auth everywhere except security pentests."""
    monkeypatch.setattr(main_module, "init_db_pool", AsyncMock(return_value=None))
    monkeypatch.setattr(main_module, "close_db_pool", AsyncMock(return_value=None))

    # Let test_security_pentest.py exercise real JWT signature/expiry/audience validation
    if "test_security_pentest" in request.node.nodeid:
        yield
        return

    fake_claims = {
        "sub": TEST_USER.id,
        "email": TEST_USER.email,
        "role": TEST_USER.role,
        "app_metadata": TEST_USER.app_metadata,
        "user_metadata": TEST_USER.user_metadata,
    }
    for mod_name, mod in list(sys.modules.items()):
        if mod is not None and mod_name.startswith("app.") and hasattr(mod, "decode_supabase_jwt"):
            monkeypatch.setattr(mod, "decode_supabase_jwt", lambda _token: fake_claims)

    app.dependency_overrides[get_current_user] = lambda: TEST_USER

    orig_tc_request = TestClient.request

    def _patched_tc_request(self, method, url, *args, **kwargs):
        headers = dict(kwargs.get("headers") or {})
        if not any(k.lower() == "authorization" for k in headers):
            headers["Authorization"] = "Bearer test-ci-jwt-token"
        kwargs["headers"] = headers
        return orig_tc_request(self, method, url, *args, **kwargs)

    orig_async_request = httpx.AsyncClient.request

    async def _patched_async_request(self, method, url, *args, **kwargs):
        headers = dict(kwargs.get("headers") or {})
        if not any(k.lower() == "authorization" for k in headers):
            headers["Authorization"] = "Bearer test-ci-jwt-token"
        kwargs["headers"] = headers
        return await orig_async_request(self, method, url, *args, **kwargs)

    monkeypatch.setattr(TestClient, "request", _patched_tc_request)
    monkeypatch.setattr(httpx.AsyncClient, "request", _patched_async_request)

    yield

    app.dependency_overrides.pop(get_current_user, None)