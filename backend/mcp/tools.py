"""
MCP Tools Implementation for AccessBridge
Implements the 13 required MCP tools for browser control, accessibility profile, RAG knowledge, and audit logging.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Dict, Any, List, Optional
try:
    from mcp.server.fastmcp import FastMCP
except (ImportError, ModuleNotFoundError):
    from mcp.server.mcpserver import MCPServer as FastMCP
from backend.models.schemas import AccessibilityProfile, FormField, RAGCitation, WebPageState
from backend.rag.store import RAGStore
from backend.safety.pii_guard import PIIGuard

# Initialize FastMCP Server
mcp_server = FastMCP(
    name="accessbridge-mcp",
    instructions="MCP tool server providing real browser accessibility automation and WCAG grounding."
)

# Active engine reference (swappable between Playwright and Simulated)
# _scoped_browser_engine provides per-request/per-task isolation for concurrent requests.
_active_browser_engine = None
_scoped_browser_engine: ContextVar[Any] = ContextVar("_scoped_browser_engine", default=None)
_active_profile: AccessibilityProfile = AccessibilityProfile()
_audit_trail: List[Dict[str, Any]] = []
_MAX_AUDIT_TRAIL = 1000


def set_active_browser_engine(engine):
    global _active_browser_engine
    _active_browser_engine = engine


@contextmanager
def scoped_browser_engine(engine):
    """Temporarily bind a browser engine to the current async task without mutating global state."""
    token = _scoped_browser_engine.set(engine)
    try:
        yield engine
    finally:
        _scoped_browser_engine.reset(token)


def get_active_browser_engine():
    scoped = _scoped_browser_engine.get()
    if scoped is not None:
        return scoped
    global _active_browser_engine
    if _active_browser_engine is None:
        from backend.browser.simulated_engine import SimulatedBrowserEngine
        _active_browser_engine = SimulatedBrowserEngine()
    return _active_browser_engine


def _is_field_filled(field: FormField) -> bool:
    val = field.current_value
    if val is None or val == "":
        return False
    if field.type in ("checkbox", "radio"):
        return str(val).strip().lower() not in ("", "false", "0", "off", "no")
    return True


# =========================================================================
# MCP Tools (Exposed via FastMCP and directly callable by LangGraph agents)
# =========================================================================

@mcp_server.tool()
async def browser_get_page(url: Optional[str] = None) -> Dict[str, Any]:
    """Fetches the current web page DOM state, title, active focus, and structured fields."""
    engine = get_active_browser_engine()
    if url:
        page_state = await engine.navigate(url)
    else:
        page_state = await engine.get_page_state()
    return page_state.model_dump()

@mcp_server.tool()
async def browser_get_accessibility_tree() -> Dict[str, Any]:
    """Retrieves the full accessibility tree (roles, accessible names, states) from the browser."""
    engine = get_active_browser_engine()
    return await engine.get_accessibility_tree()

@mcp_server.tool()
async def browser_get_form() -> List[Dict[str, Any]]:
    """Inspects and returns all interactive form controls, their labels, types, and constraints."""
    engine = get_active_browser_engine()
    state = await engine.get_page_state()
    return [f.model_dump() for f in state.fields]

@mcp_server.tool()
async def browser_focus_element(target_id: str) -> bool:
    """Sets visible and programmatic focus to the specified form control."""
    engine = get_active_browser_engine()
    return await engine.focus_element(target_id)

@mcp_server.tool()
async def browser_type(target_id: str, text: str) -> bool:
    """Inputs typed text into an input field or textarea and dispatches DOM change events."""
    engine = get_active_browser_engine()
    return await engine.type_text(target_id, text)

@mcp_server.tool()
async def browser_click(target_id: str) -> bool:
    """Performs a verified click action on a button, radio option, or checkbox."""
    engine = get_active_browser_engine()
    return await engine.click_element(target_id)

@mcp_server.tool()
async def browser_select(target_id: str, value: str) -> bool:
    """Selects an option inside a dropdown (<select>) element."""
    engine = get_active_browser_engine()
    return await engine.select_option(target_id, value)

@mcp_server.tool()
async def browser_get_value(target_id: str) -> Any:
    """Reads the current live DOM value from the target form control."""
    engine = get_active_browser_engine()
    return await engine.get_value(target_id)

@mcp_server.tool()
async def browser_validate_form() -> Dict[str, Any]:
    """Runs form validation and returns error status for each field."""
    engine = get_active_browser_engine()
    state = await engine.get_page_state()
    errors = {f.field_id: f.validation_error for f in state.fields if f.visible and f.validation_error}
    missing_required = [
        f.field_id for f in state.fields
        if f.visible and f.required and not _is_field_filled(f)
    ]
    return {
        "is_valid": len(errors) == 0 and len(missing_required) == 0,
        "errors": errors,
        "missing_required": missing_required
    }

@mcp_server.tool()
def user_get_preferences() -> Dict[str, Any]:
    """Returns the user's active accessibility preferences."""
    global _active_profile
    return _active_profile.model_dump()

@mcp_server.tool()
def user_update_preferences(preferences: Dict[str, Any]) -> Dict[str, Any]:
    """Updates user interaction preferences (e.g. plain language, step-by-step, high contrast)."""
    global _active_profile
    valid_fields = set(AccessibilityProfile.model_fields.keys())
    merged = _active_profile.model_dump()
    for k, v in preferences.items():
        if k in valid_fields:
            merged[k] = v
    _active_profile = AccessibilityProfile.model_validate(merged)
    return _active_profile.model_dump()

@mcp_server.tool()
def knowledge_search(query: str, k: int = 3) -> List[Dict[str, Any]]:
    """Performs vector similarity search against WCAG 2.2, WAI-ARIA, and COGA guidance."""
    rag_store = RAGStore.get_instance()
    citations = rag_store.search(query=query, k=k)
    return [c.model_dump() for c in citations]

@mcp_server.tool()
def audit_log(entry: Dict[str, Any]) -> bool:
    """Appends an immutable structured audit log entry."""
    global _audit_trail
    if len(_audit_trail) >= _MAX_AUDIT_TRAIL:
        _audit_trail.pop(0)
    _audit_trail.append(PIIGuard.redact_structure(entry))
    return True

@mcp_server.tool()
def request_user_confirmation(summary: str, risk_level: str = "HIGH") -> Dict[str, Any]:
    """Signals that a high-impact action requires explicit human approval before execution."""
    return {
        "status": "AWAITING_CONFIRMATION",
        "risk_level": risk_level,
        "summary": summary,
        "requires_modal": True
    }
