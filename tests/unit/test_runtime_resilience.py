import sys
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.browser.playwright_engine import PlaywrightBrowserEngine
from backend.config import settings
from backend.llm.provider import LLMProvider
import backend.main as main_module


@pytest.mark.asyncio
async def test_llm_provider_caches_client_and_falls_back_on_404(monkeypatch):
    LLMProvider._client_cache.clear()
    LLMProvider._resolved_model = None

    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-123")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")

    created_models = []

    class FakeChatGoogleGenerativeAI:
        def __init__(self, google_api_key, model, temperature=0, max_retries=1):
            self.model = model
            created_models.append(model)

        async def ainvoke(self, messages):
            if self.model == "gemini-2.5-flash":
                raise RuntimeError(
                    "404 NOT_FOUND. This model models/gemini-2.5-flash is no longer available. "
                    "Please update your code to use models/gemini-3.5-flash-lite."
                )
            return SimpleNamespace(content="fallback-ok")

    fake_mod = types.ModuleType("langchain_google_genai")
    fake_mod.ChatGoogleGenerativeAI = FakeChatGoogleGenerativeAI
    monkeypatch.setitem(sys.modules, "langchain_google_genai", fake_mod)

    provider_a = LLMProvider()
    provider_b = LLMProvider()
    # Second instantiation reuses cached client
    assert provider_a.client is provider_b.client
    assert created_models == ["gemini-2.5-flash"]

    result = await provider_a.generate_response("sys", "usr")
    assert result == "fallback-ok"
    assert LLMProvider.effective_model() == "gemini-3.5-flash-lite"

    # Subsequent providers immediately use the resolved fallback model
    provider_c = LLMProvider()
    assert provider_c.model_name == "gemini-3.5-flash-lite"
    assert created_models == ["gemini-2.5-flash", "gemini-3.5-flash-lite"]

    # Clean up class-level cache after test
    LLMProvider._client_cache.clear()
    LLMProvider._resolved_model = None


@pytest.mark.asyncio
async def test_playwright_get_page_state_retries_on_destroyed_context(monkeypatch):
    engine = PlaywrightBrowserEngine()

    async def noop_ensure():
        return None

    fake_page = SimpleNamespace(
        url="http://127.0.0.1:8080/demo-site/index.html",
        title=AsyncMock(return_value="Demo Form"),
        wait_for_selector=AsyncMock(return_value=None),
        wait_for_load_state=AsyncMock(return_value=None),
    )
    engine.page = fake_page
    monkeypatch.setattr(engine, "_ensure_browser", noop_ensure)

    attempts = {"count": 0}

    async def flaky_evaluate():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError(
                "Page.evaluate: Execution context was destroyed, most likely because of a navigation"
            )
        return {
            "pageTitle": "Demo Form",
            "headings": ["Application"],
            "formName": "Demo",
            "formDescription": "",
            "fields": [],
            "buttons": [],
            "bodyText": "Hello",
        }

    monkeypatch.setattr(engine, "_evaluate_page_dom", flaky_evaluate)

    state = await engine.get_page_state()
    assert attempts["count"] == 2
    assert state.title == "Demo Form"
    assert fake_page.wait_for_load_state.await_count == 1


def test_system_status_survives_transient_navigation_error(monkeypatch):
    class FlakyEngine:
        url = "http://127.0.0.1:8080/demo-site/index.html"

        async def get_page_state(self):
            raise RuntimeError(
                "Page.evaluate: Execution context was destroyed, most likely because of a navigation"
            )

    monkeypatch.setattr(main_module, "get_active_browser_engine", lambda: FlakyEngine())
    client = TestClient(main_module.app)
    resp = client.get("/api/status/system")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["system_online"] is True
    assert payload["browser"]["status"] == "NAVIGATING"
    assert payload["browser"]["url"] == "http://127.0.0.1:8080/demo-site/index.html"


def test_rag_store_survives_rust_panic_exception(monkeypatch):
    from backend.rag.store import RAGStore

    class FakeRustPanic(BaseException):
        pass

    fake_chromadb = types.ModuleType("chromadb")

    def boom_persistent(*args, **kwargs):
        raise FakeRustPanic("range start index 10 out of range for slice of length 9")

    fake_chromadb.PersistentClient = boom_persistent
    monkeypatch.setitem(sys.modules, "chromadb", fake_chromadb)

    store = RAGStore()
    assert store.chroma_collection is None
    results = store.search("form error prevention submit confirmation", k=3)
    assert len(results) > 0


@pytest.mark.asyncio
async def test_execution_node_reports_error_when_all_browser_updates_fail(monkeypatch):
    from backend.graph.nodes import execution_node
    from backend.models.schemas import AccessibilityProfile, FormActionProposal, FormField, WebPageState
    from backend.observability.tracer import Tracer

    async def always_fail(*args, **kwargs):
        return False

    async def fake_page():
        return {
            "url": "https://example.com/form",
            "title": "Contact",
            "fields": [
                {
                    "field_id": "accessbridge_field_1",
                    "label": "Your email address",
                    "type": "email",
                    "required": True,
                    "current_value": "",
                    "visible": True,
                }
            ],
        }

    monkeypatch.setattr("backend.graph.nodes.browser_type", always_fail)
    monkeypatch.setattr("backend.graph.nodes.browser_get_page", fake_page)

    class FakeQuestionProvider:
        async def generate_next_question(self, *args, **kwargs):
            return "What is your email address?"

    monkeypatch.setattr("backend.graph.nodes.LLMProvider", FakeQuestionProvider)

    page = WebPageState(
        url="https://example.com/form",
        title="Contact",
        fields=[
            FormField(
                field_id="accessbridge_field_1",
                label="Your email address",
                semantic_name="email",
                type="email",
                required=True,
                visible=True,
            )
        ],
    )
    proposal = FormActionProposal(
        intent="answer_question",
        target_field_id="accessbridge_field_1",
        proposed_value="priya@example.com",
        action_type="type",
        field_updates=[
            {
                "field_id": "accessbridge_field_1",
                "value": "priya@example.com",
                "action_type": "type",
                "confidence": 0.99,
            }
        ],
    )
    res = await execution_node(
        {
            "action_proposal": proposal,
            "page_state": page,
            "accessibility_profile": AccessibilityProfile(),
        },
        tracer=Tracer(session_id="test_fail_report"),
    )
    assert res["status"] == "error"
    assert res["action_result"]["success"] is False
    assert "0 pieces of information" not in res["assistant_message"]
