"""
Integration Tests for AccessBridge Playwright Real Browser Engine
"""

import pytest
import os
from pathlib import Path
from backend.browser.playwright_engine import PlaywrightBrowserEngine

@pytest.mark.asyncio
async def test_playwright_inspect_and_interact():
    engine = PlaywrightBrowserEngine()
    demo_path = Path(__file__).resolve().parent.parent.parent / "demo_site" / "index.html"
    file_url = demo_path.as_uri()

    try:
        # Navigate to local file URL
        page_state = await engine.navigate(file_url)
        assert page_state.title == "AccessBridge Global Fellowship Application"
        assert len(page_state.fields) >= 5

        # Type text
        typed = await engine.type_text("full_name", "Alex Rivera")
        assert typed is True

        val = await engine.get_value("full_name")
        assert val == "Alex Rivera"

        # Select option
        selected = await engine.select_option("education_level", "masters")
        assert selected is True

        sel_val = await engine.get_value("education_level")
        assert sel_val == "masters"

        # Inspect accessibility tree snapshot
        snapshot = await engine.get_accessibility_tree()
        assert snapshot is not None
        assert "children" in snapshot or "role" in snapshot

    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_playwright_google_form_style_controls_without_id_or_name():
    """Inputs/textareas/ARIA controls lacking id/name (like Google Forms) must bind and fill reliably."""
    engine = PlaywrightBrowserEngine()
    html = """
    <!DOCTYPE html>
    <html lang="en">
    <body>
      <h1>Contact information</h1>
      <form id="gf_mock">
        <div role="listitem">
          <div id="lbl_email">Your email address</div>
          <input type="email" aria-label="Your email address" required />
        </div>
        <div role="listitem">
          <div id="lbl_name">Name <span>*</span></div>
          <input type="text" aria-labelledby="lbl_name" required />
        </div>
        <div role="listitem">
          <div id="lbl_addr">Address <span>*</span></div>
          <textarea aria-label="Your answer" aria-labelledby="lbl_addr" required></textarea>
        </div>
        <div role="listitem">
          <div id="lbl_mode">Contact preference</div>
          <div role="radiogroup" aria-labelledby="lbl_mode" aria-required="true">
            <div role="radio" tabindex="0" aria-checked="false" data-value="Email" onclick="this.parentElement.querySelectorAll('[role=radio]').forEach(r=>r.setAttribute('aria-checked','false'));this.setAttribute('aria-checked','true')">Email</div>
            <div role="radio" tabindex="0" aria-checked="false" data-value="Phone" onclick="this.parentElement.querySelectorAll('[role=radio]').forEach(r=>r.setAttribute('aria-checked','false'));this.setAttribute('aria-checked','true')">Phone</div>
          </div>
        </div>
        <div role="listitem">
          <div role="checkbox" tabindex="0" aria-checked="false" aria-label="Send me a copy" onclick="this.setAttribute('aria-checked', this.getAttribute('aria-checked')==='true'?'false':'true')">Send me a copy</div>
        </div>
        <div>
          <input type="checkbox" name="skills" value="tech" />
          <input type="checkbox" name="skills" value="policy" />
        </div>
        <div role="button" tabindex="0" aria-label="Submit" onclick="document.body.setAttribute('data-submitted', 'yes')">Submit</div>
      </form>
    </body>
    </html>
    """
    try:
        await engine._ensure_browser()
        await engine.page.set_content(html)
        state = await engine.get_page_state()

        assert len(state.fields) == 7
        email_f, name_f, addr_f, radio_f, aria_cb, skill1, skill2 = state.fields

        assert email_f.field_id.startswith("accessbridge_field_")
        assert name_f.label == "Name *"
        assert addr_f.label == "Address *"
        assert radio_f.type == "radio"
        assert [o.value for o in radio_f.options] == ["Email", "Phone"]
        assert skill1.field_id != skill2.field_id

        # Checkbox get_value must report false before checked, true after clicked (both ARIA and native)
        assert await engine.get_value(aria_cb.field_id) == "false"
        assert await engine.click_element(aria_cb.field_id) is True
        assert await engine.get_value(aria_cb.field_id) == "true"
        assert await engine.get_value(skill2.field_id) == "false"
        assert await engine.click_element(skill2.field_id) is True
        assert await engine.get_value(skill2.field_id) == "true"
        assert await engine.get_value(skill1.field_id) == "false"

        # Fill ID-less/name-less inputs and verify persistence
        assert await engine.type_text(email_f.field_id, "priya@example.com") is True
        assert await engine.type_text(name_f.field_id, "Priya Sharma") is True
        assert await engine.type_text(addr_f.field_id, "12 MG Road, Kochi") is True
        assert await engine.select_option(radio_f.field_id, "Phone") is True

        assert await engine.get_value(email_f.field_id) == "priya@example.com"
        assert await engine.get_value(name_f.field_id) == "Priya Sharma"
        assert await engine.get_value(addr_f.field_id) == "12 MG Road, Kochi"
        assert await engine.get_value(radio_f.field_id) == "Phone"

        updated = await engine.get_page_state()
        assert updated.is_form_valid is True
        assert updated.fields[0].current_value == "priya@example.com"
        assert updated.fields[1].current_value == "Priya Sharma"
        assert updated.fields[2].current_value == "12 MG Road, Kochi"
        assert updated.fields[3].current_value == "Phone"

        # Verify Google-Forms-style div[role="button"] submit works
        assert await engine.click_element("submit_btn") is True
        assert await engine.page.get_attribute("body", "data-submitted") == "yes"
    finally:
        await engine.close()
