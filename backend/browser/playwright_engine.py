"""Playwright browser engine used for real website discovery and interaction."""

import asyncio
import base64
from typing import Any, Dict, Optional

try:
    from playwright.async_api import Browser, Page, Playwright, async_playwright
except ImportError:
    Browser = Page = Playwright = Any
    async_playwright = None

from backend.browser.engine_base import BaseBrowserEngine
from backend.config import BASE_DIR, settings
from backend.models.schemas import FormField, FormOption, WebPageState
from backend.safety.injection_defense import InjectionDefense


class PlaywrightBrowserEngine(BaseBrowserEngine):
    def __init__(self):
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.url = f"http://{settings.HOST}:{settings.DEMO_PORT}/index.html"
        self._lock = asyncio.Lock()

    async def _ensure_browser(self) -> None:
        if async_playwright is None:
            raise RuntimeError("Playwright is not installed. Install with 'pip install playwright && playwright install chromium'.")
        async with self._lock:
            if not self.playwright:
                self.playwright = await async_playwright().start()
            if not self.browser or not self.browser.is_connected():
                self.browser = await self.playwright.chromium.launch(
                    headless=settings.HEADLESS_BROWSER,
                    args=["--no-sandbox"],
                )
            if not self.page or self.page.is_closed():
                self.page = await self.browser.new_page()
                await self._open_initial_page()

    async def _open_initial_page(self) -> None:
        targets = [
            self.url,
            f"http://{settings.HOST}:{settings.PORT}/demo/index.html",
            f"file:///{BASE_DIR.as_posix()}/demo_site/index.html",
        ]
        for target in targets:
            try:
                await self.page.goto(target, wait_until="domcontentloaded", timeout=8000)
                self.url = self.page.url
                return
            except Exception:
                continue

    async def navigate(self, url: str) -> WebPageState:
        await self._ensure_browser()
        if not url.startswith(("http://", "https://", "file://")):
            raise ValueError("Only http://, https://, and local file:// URLs are supported by the browser engine.")

        try:
            response = await self.page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=20000,
            )
            self.url = self.page.url
            try:
                await self.page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:
                pass
            try:
                await self.page.wait_for_selector(
                    "form, input, select, textarea, button, body",
                    timeout=5000,
                )
            except Exception:
                pass

            if response and response.status >= 400:
                raise RuntimeError(f"Website returned HTTP {response.status}.")
        except Exception:
            # Keep the actual browser page available for diagnostics while
            # reporting the navigation failure to the API caller.
            self.url = self.page.url if self.page else url
            raise

        return await self.get_page_state()

    async def _evaluate_page_dom(self) -> Dict[str, Any]:
        return await self.page.evaluate(
            """
            () => {
              const visible = (el) => {
                if (!el || !el.isConnected) return false;
                const style = window.getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                return style.display !== 'none' &&
                       style.visibility !== 'hidden' &&
                       rect.width > 0 && rect.height > 0;
              };

              const text = (el) => (el?.innerText || el?.textContent || '').replace(/\\s+/g, ' ').trim();

              const labelledBy = (el) => {
                const ids = (el.getAttribute('aria-labelledby') || '').split(/\\s+/).filter(Boolean);
                return ids.map(id => document.getElementById(id)).filter(Boolean).map(text).join(' ').trim();
              };

              const describedBy = (el) => {
                const ids = (el.getAttribute('aria-describedby') || '').split(/\\s+/).filter(Boolean);
                return ids.map(id => document.getElementById(id)).filter(Boolean).map(text).join(' ').trim();
              };

              const containerHeadingLabel = (el) => {
                const container = el.closest('[role="listitem"], fieldset, .form-group, .field');
                if (!container) return '';
                const heading = container.querySelector('legend, [role="heading"], .M7eMe');
                return heading ? text(heading) : '';
              };

              const getLabel = (el) => {
                if (el.labels && el.labels.length) return text(el.labels[0]);
                const byAria = labelledBy(el);
                if (byAria) return byAria;
                const aria = el.getAttribute('aria-label');
                if (aria && aria.trim() && aria.trim().toLowerCase() !== 'your answer') return aria.trim();
                const parent = el.closest('label');
                if (parent) return text(parent);
                const fromHeading = containerHeadingLabel(el);
                if (fromHeading) return fromHeading;
                if (aria) return aria.trim();
                return '';
              };

              const allVisibleNative = Array.from(document.querySelectorAll('input, select, textarea'))
                .filter(el => visible(el))
                .filter(el => {
                  const type = (el.getAttribute('type') || '').toLowerCase();
                  return !['hidden', 'submit', 'button', 'reset', 'image'].includes(type);
                });

              // Count occurrences of `name` so duplicate names (e.g. radio/checkbox groups)
              // never collide onto the same field_id.
              const nameCounts = {};
              for (const el of allVisibleNative) {
                const n = el.getAttribute('name');
                if (n) nameCounts[n] = (nameCounts[n] || 0) + 1;
              }

              // Track monotonic ID sequence across re-inspections so IDs stay stable
              // even if conditional fields appear or disappear.
              let maxSeq = window.__accessBridgeFieldSeq || 0;
              document.querySelectorAll('[data-accessbridge-id]').forEach(node => {
                const val = node.getAttribute('data-accessbridge-id') || '';
                const m = /^accessbridge_field_(\\d+)$/.exec(val);
                if (m) maxSeq = Math.max(maxSeq, Number(m[1]));
              });
              const claimedIds = new Set();
              const assignFieldId = (el, allowName = true) => {
                if (el.id && !claimedIds.has(el.id)) {
                  claimedIds.add(el.id);
                  el.setAttribute('data-accessbridge-id', el.id);
                  return el.id;
                }
                const nameAttr = el.getAttribute('name');
                if (allowName && nameAttr && nameCounts[nameAttr] === 1 && !claimedIds.has(nameAttr)) {
                  claimedIds.add(nameAttr);
                  el.setAttribute('data-accessbridge-id', nameAttr);
                  return nameAttr;
                }
                const existing = el.getAttribute('data-accessbridge-id');
                if (existing && !claimedIds.has(existing)) {
                  claimedIds.add(existing);
                  return existing;
                }
                maxSeq += 1;
                window.__accessBridgeFieldSeq = maxSeq;
                const generated = `accessbridge_field_${maxSeq}`;
                claimedIds.add(generated);
                el.setAttribute('data-accessbridge-id', generated);
                return generated;
              };

              const fields = [];
              const processedRadios = new Set();

              for (const el of allVisibleNative) {
                if (processedRadios.has(el)) continue;

                const tag = el.tagName.toLowerCase();
                let type = tag === 'select' ? 'select' : (el.getAttribute('type') || 'text').toLowerCase();
                if (tag === 'textarea') type = 'textarea';

                // Group native radio inputs sharing a `name` into a single radio FormField
                // with options, matching schemas & VerificationAgent expectations.
                if (type === 'radio' && el.getAttribute('name')) {
                  const groupName = el.getAttribute('name');
                  const groupEls = allVisibleNative.filter(
                    other => (other.getAttribute('type') || '').toLowerCase() === 'radio'
                      && other.getAttribute('name') === groupName
                  );
                  groupEls.forEach(r => processedRadios.add(r));

                  const fieldId = !claimedIds.has(groupName)
                    ? (claimedIds.add(groupName), groupName)
                    : assignFieldId(el, false);
                  groupEls.forEach(r => r.setAttribute('data-accessbridge-radio-group', fieldId));

                  const fieldset = el.closest('fieldset');
                  const legend = fieldset?.querySelector('legend');
                  const groupLabel = (legend ? text(legend) : '')
                    || containerHeadingLabel(el)
                    || groupName.replace(/[_-]+/g, ' ');

                  const options = groupEls.map((r, idx) => {
                    const optVal = r.getAttribute('value') || getLabel(r) || `option_${idx + 1}`;
                    const optLabel = getLabel(r) || optVal;
                    r.setAttribute('data-accessbridge-option-value', optVal);
                    return { value: optVal, label: optLabel, selected: Boolean(r.checked) };
                  });

                  const checkedRadio = groupEls.find(r => r.checked);
                  const currentValue = checkedRadio
                    ? (checkedRadio.getAttribute('data-accessbridge-option-value') || checkedRadio.value || '')
                    : '';
                  const isRequired = groupEls.some(r => Boolean(
                    r.required || r.getAttribute('aria-required') === 'true' || r.closest('[aria-required="true"]')
                  ));
                  const help = describedBy(el) || '';

                  fields.push({
                    _node: groupEls[0],
                    id: fieldId,
                    name: groupName,
                    type: 'radio',
                    label: groupLabel,
                    required: isRequired,
                    value: currentValue,
                    placeholder: '',
                    autocomplete: '',
                    aria_label: groupLabel,
                    aria_describedby: el.getAttribute('aria-describedby') || '',
                    accessible_name: groupLabel,
                    help_text: help,
                    fieldset_label: legend ? text(legend) : '',
                    options,
                    is_focused: groupEls.some(r => document.activeElement === r),
                    validation_error: null
                  });
                  continue;
                }

                const fieldId = assignFieldId(el, true);
                const fieldset = el.closest('fieldset');
                const legend = fieldset?.querySelector('legend');
                const help = describedBy(el) || el.getAttribute('placeholder') || '';
                const label = getLabel(el) || el.getAttribute('name') || el.id || fieldId;
                const options = tag === 'select'
                  ? Array.from(el.options)
                      .filter(o => o.value !== '' || text(o) !== '')
                      .map(o => ({ value: o.value, label: text(o), selected: o.selected }))
                      .filter(o => o.value !== '')
                  : [];

                let value = '';
                if (type === 'checkbox' || type === 'radio') value = el.checked ? 'true' : 'false';
                else value = el.value ?? '';

                const isRequired = Boolean(
                  el.required ||
                  el.getAttribute('aria-required') === 'true' ||
                  el.closest('[aria-required="true"]')
                );
                const isInvalid = el.getAttribute('aria-invalid') === 'true';
                const validationError = isInvalid ? (el.validationMessage || describedBy(el) || 'Invalid value') : null;

                fields.push({
                  _node: el,
                  id: fieldId,
                  name: el.getAttribute('name') || el.id || '',
                  type,
                  label,
                  required: isRequired,
                  value,
                  placeholder: el.getAttribute('placeholder') || '',
                  autocomplete: el.getAttribute('autocomplete') || '',
                  aria_label: el.getAttribute('aria-label') || '',
                  aria_describedby: el.getAttribute('aria-describedby') || '',
                  accessible_name: labelledBy(el) || el.getAttribute('aria-label') || label,
                  help_text: help,
                  fieldset_label: legend ? text(legend) : '',
                  options,
                  is_focused: document.activeElement === el,
                  validation_error: validationError
                });
              }

              // Discover custom ARIA widgets (used by Google Forms & modern web apps)
              // that are not backed by visible native inputs.
              const hasVisibleNativeInside = (container) =>
                Array.from(container.querySelectorAll('input, select, textarea')).some(visible);

              // 1. Custom ARIA radio groups (Google Forms Multiple Choice)
              document.querySelectorAll('[role="radiogroup"]').forEach(group => {
                if (!visible(group) || hasVisibleNativeInside(group)) return;
                const radios = Array.from(group.querySelectorAll('[role="radio"]')).filter(visible);
                if (!radios.length) return;

                const fieldId = assignFieldId(group, false);
                const label = labelledBy(group) || group.getAttribute('aria-label') || containerHeadingLabel(group) || fieldId;
                const options = radios.map((r, idx) => {
                  const val = r.getAttribute('data-value') || r.getAttribute('aria-label') || text(r) || `option_${idx + 1}`;
                  const optLabel = r.getAttribute('aria-label') || text(r) || val;
                  r.setAttribute('data-accessbridge-option-value', val);
                  return {
                    value: val,
                    label: optLabel,
                    selected: r.getAttribute('aria-checked') === 'true'
                  };
                });
                const selected = options.find(o => o.selected);
                const isRequired = group.getAttribute('aria-required') === 'true' || Boolean(group.closest('[aria-required="true"]'));

                fields.push({
                  _node: group,
                  id: fieldId,
                  name: '',
                  type: 'radio',
                  label,
                  required: isRequired,
                  value: selected ? selected.value : '',
                  placeholder: '',
                  autocomplete: '',
                  aria_label: group.getAttribute('aria-label') || label,
                  aria_describedby: group.getAttribute('aria-describedby') || '',
                  accessible_name: label,
                  help_text: describedBy(group) || '',
                  fieldset_label: '',
                  options,
                  is_focused: group.contains(document.activeElement),
                  validation_error: null
                });
              });

              // 2. Custom ARIA checkboxes (Google Forms Checkboxes)
              document.querySelectorAll('[role="checkbox"]').forEach(cb => {
                if (!visible(cb) || cb.closest('[role="radiogroup"]') || hasVisibleNativeInside(cb)) return;
                const fieldId = assignFieldId(cb, false);
                const optLabel = cb.getAttribute('aria-label') || labelledBy(cb) || text(cb) || fieldId;
                const heading = containerHeadingLabel(cb);
                const fullLabel = heading && !optLabel.toLowerCase().includes(heading.toLowerCase())
                  ? `${heading}: ${optLabel}`
                  : optLabel;
                const isChecked = cb.getAttribute('aria-checked') === 'true';
                const isRequired = cb.getAttribute('aria-required') === 'true' || Boolean(cb.closest('[aria-required="true"]'));

                fields.push({
                  _node: cb,
                  id: fieldId,
                  name: '',
                  type: 'checkbox',
                  label: fullLabel,
                  required: isRequired,
                  value: isChecked ? 'true' : 'false',
                  placeholder: '',
                  autocomplete: '',
                  aria_label: cb.getAttribute('aria-label') || optLabel,
                  aria_describedby: cb.getAttribute('aria-describedby') || '',
                  accessible_name: fullLabel,
                  help_text: describedBy(cb) || '',
                  fieldset_label: heading || '',
                  options: [],
                  is_focused: document.activeElement === cb || cb.contains(document.activeElement),
                  validation_error: null
                });
              });

              // 3. Custom ARIA listboxes (Google Forms Dropdowns)
              document.querySelectorAll('[role="listbox"]').forEach(lb => {
                if (!visible(lb) || hasVisibleNativeInside(lb)) return;
                const fieldId = assignFieldId(lb, false);
                const label = labelledBy(lb) || lb.getAttribute('aria-label') || containerHeadingLabel(lb) || fieldId;
                const options = Array.from(lb.querySelectorAll('[role="option"]'))
                  .map(opt => {
                    const val = opt.getAttribute('data-value') || text(opt);
                    const optLabel = text(opt) || val;
                    return {
                      value: val,
                      label: optLabel,
                      selected: opt.getAttribute('aria-selected') === 'true'
                    };
                  })
                  .filter(o => o.value && !/^choose$/i.test(o.label));
                const selected = options.find(o => o.selected);
                const isRequired = lb.getAttribute('aria-required') === 'true' || Boolean(lb.closest('[aria-required="true"]'));

                fields.push({
                  _node: lb,
                  id: fieldId,
                  name: '',
                  type: 'select',
                  label,
                  required: isRequired,
                  value: selected ? selected.value : '',
                  placeholder: '',
                  autocomplete: '',
                  aria_label: lb.getAttribute('aria-label') || label,
                  aria_describedby: lb.getAttribute('aria-describedby') || '',
                  accessible_name: label,
                  help_text: describedBy(lb) || '',
                  fieldset_label: '',
                  options,
                  is_focused: document.activeElement === lb || lb.contains(document.activeElement),
                  validation_error: null
                });
              });

              fields.sort((a, b) => {
                if (a._node === b._node) return 0;
                const pos = a._node.compareDocumentPosition(b._node);
                if (pos & Node.DOCUMENT_POSITION_FOLLOWING) return -1;
                if (pos & Node.DOCUMENT_POSITION_PRECEDING) return 1;
                return 0;
              });
              const cleanFields = fields.map(({ _node, ...rest }) => rest);

              const buttons = Array.from(document.querySelectorAll('button, input[type="submit"], input[type="button"], [role="button"]'))
                .filter(visible)
                .map((button, index) => {
                  const lbl = text(button) || button.getAttribute('aria-label') || button.value || 'Button';
                  const rawType = (button.getAttribute('type') || '').toLowerCase();
                  const isSubmit = rawType === 'submit' || (/\\bsubmit\\b/i.test(lbl) && !/clear|reset|cancel|help/i.test(lbl));
                  return {
                    id: button.id || button.getAttribute('name') || `button_${index + 1}`,
                    label: lbl,
                    type: isSubmit ? 'submit' : (rawType || 'button')
                  };
                });

              const headings = Array.from(document.querySelectorAll('h1,h2,h3'))
                .filter(visible)
                .map(text)
                .filter(Boolean)
                .slice(0, 20);

              const form = document.querySelector('form');
              const formLegend = form?.querySelector('legend');

              return {
                pageTitle: document.title || '',
                headings,
                formName: form?.getAttribute('aria-label') || formLegend?.innerText?.trim() || '',
                formDescription: form?.getAttribute('aria-describedby') || '',
                fields: cleanFields,
                buttons,
                bodyText: (document.body?.innerText || '').slice(0, 12000)
              };
            }
            """
        )

    async def get_page_state(self) -> WebPageState:
        await self._ensure_browser()

        if self.page.url == "about:blank":
            await self._open_initial_page()

        try:
            await self.page.wait_for_selector(
                "form, input, select, textarea, button, body",
                timeout=3000,
            )
        except Exception:
            pass

        raw = None
        title = ""
        for attempt in range(2):
            try:
                self.url = self.page.url
                title = await self.page.title()
                raw = await self._evaluate_page_dom()
                break
            except Exception as exc:
                msg = str(exc).lower()
                is_nav_race = (
                    "execution context was destroyed" in msg
                    or "cannot find context" in msg
                    or "most likely because of a navigation" in msg
                )
                if attempt == 0 and is_nav_race:
                    try:
                        await self.page.wait_for_load_state("domcontentloaded", timeout=3000)
                    except Exception:
                        pass
                    continue
                raise

        fields = []
        untrusted_snippets = []
        has_injection = False

        for item in raw.get("fields", []):
            field_id = item.get("id") or item.get("name") or "unnamed_field"
            label = str(item.get("label", "")).strip()
            help_text = str(item.get("help_text", "")).strip()

            is_malicious, matches = InjectionDefense.inspect_text(
                f"{label} {help_text} {item.get('fieldset_label', '')}"
            )
            if is_malicious:
                has_injection = True
                untrusted_snippets.extend(matches)

            options = [FormOption(**option) for option in item.get("options", [])]
            normalized_type = item.get("type", "text")
            allowed_types = {
                "text", "email", "number", "date", "select", "radio",
                "checkbox", "textarea", "file", "password", "tel", "url"
            }
            if normalized_type not in allowed_types:
                normalized_type = "text"

            fields.append(
                FormField(
                    field_id=field_id,
                    name=item.get("name", ""),
                    label=label,
                    type=normalized_type,
                    required=bool(item.get("required", False)),
                    current_value=item.get("value", ""),
                    placeholder=item.get("placeholder", ""),
                    autocomplete=item.get("autocomplete", ""),
                    aria_label=item.get("aria_label", ""),
                    aria_describedby=item.get("aria_describedby", ""),
                    accessible_name=item.get("accessible_name", label),
                    help_text=help_text,
                    fieldset_label=item.get("fieldset_label", ""),
                    options=options,
                    is_focused=bool(item.get("is_focused", False)),
                    aria_required=bool(item.get("required", False)),
                    validation_error=item.get("validation_error") or None,
                    visible=True,
                )
            )

        buttons = raw.get("buttons", [])
        submit_button = next(
            (button for button in buttons if str(button.get("type", "")).lower() == "submit"),
            None,
        )
        if submit_button:
            buttons = buttons + [
                {
                    "id": "submit_btn",
                    "label": submit_button.get("label", "Submit"),
                    "type": "submit",
                    "dom_id": submit_button.get("id"),
                }
            ]
        elif fields:
            # The executor knows that this logical target means "the page's
            # submit control" and resolves it dynamically.
            buttons = buttons + [{"id": "submit_btn", "label": "Submit", "type": "submit"}]

        required_fields = [field for field in fields if field.required]

        def answered(field: FormField) -> bool:
            if field.type == "checkbox":
                return str(field.current_value).lower() in {"true", "yes", "checked", "1"}
            if field.type == "radio":
                return str(field.current_value).lower() not in {"", "false", "none", "null"}
            return field.current_value not in {"", None}

        is_valid = all(answered(field) for field in required_fields) and not any(
            field.validation_error for field in fields
        )

        return WebPageState(
            url=self.url,
            title=title or raw.get("pageTitle", ""),
            form_name=str(raw.get("formName", "")),
            form_description=str(raw.get("formDescription", "")),
            fields=fields,
            buttons=buttons,
            headings=raw.get("headings", []),
            current_focus=next(
                (field.field_id for field in fields if field.is_focused),
                None,
            ),
            form_accessible_summary=(
                f"Page '{title or raw.get('pageTitle', '')}' contains "
                f"{len(fields)} visible form controls and "
                f"{len(required_fields)} required controls."
            ),
            untrusted_content_detected=has_injection,
            untrusted_snippets=untrusted_snippets,
            is_form_valid=is_valid,
        )

    async def get_accessibility_tree(self) -> Dict[str, Any]:
        await self._ensure_browser()
        try:
            cdp = await self.page.context.new_cdp_session(self.page)
            try:
                ax = await cdp.send("Accessibility.getFullAXTree")
            finally:
                await cdp.detach()
            if ax and "nodes" in ax:
                return {
                    "role": "WebArea",
                    "name": self.url,
                    "title": await self.page.title(),
                    "nodes_count": len(ax["nodes"]),
                    "nodes": ax["nodes"][:200],
                }
        except Exception:
            pass

        try:
            return {
                "role": "WebArea",
                "name": self.url,
                "title": await self.page.title(),
                "aria_yaml": await self.page.aria_snapshot(),
            }
        except Exception:
            state = await self.get_page_state()
            return {
                "role": "WebArea",
                "name": state.url,
                "title": state.title,
                "children": [
                    {
                        "role": field.type,
                        "name": field.accessible_name or field.label,
                        "required": field.required,
                    }
                    for field in state.fields
                ],
            }

    async def _locator(self, target_id: str):
        if not target_id:
            return None

        safe_attr = target_id.replace("\\", "\\\\").replace('"', '\\"')

        # 1. Exact synthetic/stamped DOM binding from _evaluate_page_dom()
        ab_locator = self.page.locator(f'[data-accessbridge-id="{safe_attr}"]')
        if await ab_locator.count():
            return ab_locator.first

        # 2. Match by DOM id (escaped safely for arbitrary site IDs)
        escaped = await self.page.evaluate(
            "id => CSS.escape(id)",
            target_id,
        )
        id_locator = self.page.locator(f"#{escaped}")
        if await id_locator.count():
            return id_locator.first

        # 3. Match by radio group marker or name attribute
        group_locator = self.page.locator(f'[data-accessbridge-radio-group="{safe_attr}"]')
        if await group_locator.count():
            return group_locator.first

        name_locator = self.page.locator(f'[name="{safe_attr}"]')
        if await name_locator.count():
            return name_locator.first
        return None

    async def type_text(self, target_id: str, text: str) -> bool:
        await self._ensure_browser()
        try:
            locator = await self._locator(target_id)
            if locator is None:
                return False
            await locator.scroll_into_view_if_needed()
            await locator.fill(str(text))
            await locator.dispatch_event("input")
            await locator.dispatch_event("change")
            await locator.dispatch_event("blur")
            return True
        except Exception:
            return False

    async def click_element(self, target_id: str) -> bool:
        await self._ensure_browser()
        try:
            if target_id == "submit_btn":
                return await self._click_submit()
            locator = await self._locator(target_id)
            if locator is None:
                return False
            await locator.scroll_into_view_if_needed()
            await locator.click()
            return True
        except Exception:
            return False

    async def _click_submit(self) -> bool:
        selectors = [
            'button[type="submit"], input[type="submit"]',
            '[role="button"][aria-label="Submit" i], button:has-text("Submit"), [role="button"]:has-text("Submit")',
            '[role="button"][aria-label*="Submit" i], button:has-text("Review & Submit"), button:has-text("Submit Application")',
            'button:has-text("Send"), [role="button"]:has-text("Send"), button:has-text("Apply")',
        ]
        for sel in selectors:
            candidates = self.page.locator(sel)
            count = await candidates.count()
            for idx in range(count):
                loc = candidates.nth(idx)
                try:
                    if not await loc.is_visible():
                        continue
                    txt = ((await loc.inner_text()) or (await loc.get_attribute("aria-label")) or "").strip().lower()
                    if any(bad in txt for bad in ("clear", "reset", "cancel", "help", "learn more")):
                        continue
                    await loc.scroll_into_view_if_needed()
                    await loc.click()
                    return True
                except Exception:
                    continue
        return False

    async def select_option(self, target_id: str, value: str) -> bool:
        await self._ensure_browser()
        try:
            safe_attr = target_id.replace("\\", "\\\\").replace('"', '\\"')
            target_val = str(value)

            # 1. Grouped native <input type="radio">
            group_locator = self.page.locator(f'[data-accessbridge-radio-group="{safe_attr}"]')
            if await group_locator.count():
                count = await group_locator.count()
                for idx in range(count):
                    r = group_locator.nth(idx)
                    opt_val = await r.get_attribute("data-accessbridge-option-value")
                    raw_val = await r.get_attribute("value")
                    if target_val in {opt_val, raw_val} or (
                        opt_val and opt_val.strip().lower() == target_val.strip().lower()
                    ):
                        await r.scroll_into_view_if_needed()
                        await r.click()
                        return True
                return False

            locator = await self._locator(target_id)
            if locator is None:
                return False

            tag = await locator.evaluate("el => el.tagName.toLowerCase()")
            role = (await locator.get_attribute("role") or "").lower()

            # 2. Native <select>
            if tag == "select":
                try:
                    await locator.select_option(value=target_val)
                except Exception:
                    await locator.select_option(label=target_val)
                await locator.dispatch_event("change")
                return True

            # 3. ARIA radiogroup (e.g. Google Forms Multiple Choice)
            if role == "radiogroup":
                radios = locator.locator('[role="radio"]')
                count = await radios.count()
                for idx in range(count):
                    r = radios.nth(idx)
                    candidates = [
                        await r.get_attribute("data-accessbridge-option-value"),
                        await r.get_attribute("data-value"),
                        await r.get_attribute("aria-label"),
                        await r.inner_text(),
                    ]
                    if any(c and c.strip().lower() == target_val.strip().lower() for c in candidates):
                        await r.scroll_into_view_if_needed()
                        await r.click()
                        return True
                return False

            # 4. ARIA listbox (e.g. Google Forms Dropdown)
            if role == "listbox":
                await locator.scroll_into_view_if_needed()
                await locator.click()
                await asyncio.sleep(0.2)
                options = self.page.locator('[role="option"]')
                count = await options.count()
                for idx in range(count):
                    opt = options.nth(idx)
                    if not await opt.is_visible():
                        continue
                    candidates = [
                        await opt.get_attribute("data-value"),
                        await opt.get_attribute("aria-label"),
                        await opt.inner_text(),
                    ]
                    if any(c and c.strip().lower() == target_val.strip().lower() for c in candidates):
                        await opt.click()
                        return True
                return False

            await locator.select_option(value=target_val)
            return True
        except Exception:
            return False

    async def get_value(self, target_id: str) -> Any:
        await self._ensure_browser()
        try:
            safe_attr = target_id.replace("\\", "\\\\").replace('"', '\\"')
            group_locator = self.page.locator(f'[data-accessbridge-radio-group="{safe_attr}"]')
            if await group_locator.count():
                return await self.page.evaluate(
                    """sel => {
                      const radios = Array.from(document.querySelectorAll(sel));
                      const checked = radios.find(r => r.checked);
                      return checked ? (checked.getAttribute('data-accessbridge-option-value') || checked.value || '') : '';
                    }""",
                    f'[data-accessbridge-radio-group="{safe_attr}"]',
                )

            locator = await self._locator(target_id)
            if locator is None:
                return None

            meta = await locator.evaluate(
                """el => {
                  const tag = el.tagName.toLowerCase();
                  const type = (el.getAttribute('type') || '').toLowerCase();
                  const role = (el.getAttribute('role') || '').toLowerCase();
                  if (tag === 'input' && (type === 'checkbox' || type === 'radio')) {
                    return { kind: 'bool', value: el.checked ? 'true' : 'false' };
                  }
                  if (role === 'checkbox' || role === 'radio') {
                    return { kind: 'bool', value: el.getAttribute('aria-checked') === 'true' ? 'true' : 'false' };
                  }
                  if (role === 'radiogroup') {
                    const checked = el.querySelector('[role="radio"][aria-checked="true"]');
                    const val = checked
                      ? (checked.getAttribute('data-accessbridge-option-value') || checked.getAttribute('data-value') || checked.getAttribute('aria-label') || (checked.innerText || '').trim())
                      : '';
                    return { kind: 'direct', value: val };
                  }
                  if (role === 'listbox') {
                    const selected = el.querySelector('[role="option"][aria-selected="true"]');
                    const val = selected
                      ? (selected.getAttribute('data-value') || (selected.innerText || '').trim())
                      : '';
                    return { kind: 'direct', value: val && !/^choose$/i.test(val) ? val : '' };
                  }
                  return { kind: 'input' };
                }"""
            )
            if meta["kind"] in ("bool", "direct"):
                return meta["value"]
            return await locator.input_value()
        except Exception:
            return None

    async def focus_element(self, target_id: str) -> bool:
        await self._ensure_browser()
        try:
            locator = await self._locator(target_id)
            if locator is None:
                return False
            await locator.scroll_into_view_if_needed()
            await locator.focus()
            return True
        except Exception:
            return False

    async def submit_form(self) -> Dict[str, Any]:
        await self._ensure_browser()
        try:
            if not await self._click_submit():
                return {
                    "success": False,
                    "status": "ERROR",
                    "message": "No submit control was found on the page.",
                }
            await asyncio.sleep(0.5)
            content = await self.page.content()
            lowered = content.lower()
            success = (
                "success" in lowered
                or "submitted" in lowered
                or "thank you" in lowered
                or "recorded" in lowered
            )
            return {
                "success": success,
                "status": "SUBMITTED" if success else "SUBMIT_CLICKED",
                "message": "Submission action executed on the live browser.",
            }
        except Exception as exc:
            return {"success": False, "status": "ERROR", "message": str(exc)}

    async def get_screenshot_base64(self) -> Optional[str]:
        await self._ensure_browser()
        try:
            image = await self.page.screenshot(type="png", full_page=False)
            return base64.b64encode(image).decode("utf-8")
        except Exception:
            return None

    async def close(self):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
