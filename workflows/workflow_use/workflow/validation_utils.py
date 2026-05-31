"""
Shared utilities for detecting validation errors on web pages.

This module provides common functionality for identifying form validation errors
and other error messages displayed on web pages.
"""

import json
from typing import List, Optional, Tuple

# Common CSS selectors for error messages across different frameworks and patterns
VALIDATION_ERROR_SELECTORS = [
	'.error',
	'.error-message',
	'.validation-error',
	'.field-error',
	'[role="alert"]',
	'.alert-danger',
	'.text-red',
	'.text-error',
	'.invalid-feedback',
	'.form-error',
	'.help-block.error',
]

# Single-pass DOM scan run in the page via CDP Page.evaluate. Doing the whole scan in
# one JS call (instead of per-element CDP round trips) is both simpler and faster on the
# CDP-based Page, which exposes .evaluate() but no Playwright Locator/ElementHandle API.
# Returns the visible, user-facing error texts (filtering out browser-internal code).
_SCAN_VALIDATION_ERRORS_JS = """(selectors) => {
	const skip = [
		'document.getElementById', 'function addPageBinding', 'serializeAsCallArgument',
		'__next_f', 'globalThis', 'self.__next_f',
	];
	const out = [];
	for (const sel of selectors) {
		let els;
		try { els = document.querySelectorAll(sel); } catch (e) { continue; }
		for (const el of els) {
			const r = el.getBoundingClientRect();
			const s = window.getComputedStyle(el);
			const visible = r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
			if (!visible) continue;
			const text = (el.textContent || '').trim();
			if (!text) continue;
			if (skip.some((p) => text.includes(p))) continue;
			if (text.length > 200) continue;
			out.push(text);
		}
	}
	return out;
}"""


async def _scan_validation_errors(page) -> List[str]:
	"""Return visible validation-error texts via a single CDP Page.evaluate.

	CDP Page.evaluate returns a JSON-stringified value for arrays; decode it back to a list.
	Best-effort: returns [] on any failure so error detection never blocks the workflow.
	"""
	try:
		raw = await page.evaluate(_SCAN_VALIDATION_ERRORS_JS, VALIDATION_ERROR_SELECTORS)
		if not raw:
			return []
		data = json.loads(raw) if isinstance(raw, str) else raw
		return [t for t in data if isinstance(t, str)] if isinstance(data, list) else []
	except Exception:
		return []


async def detect_validation_errors(page) -> Tuple[bool, Optional[str]]:
	"""
	Detect validation errors on the page using common error selectors.

	This function checks for visible error messages using standard CSS selectors
	that are commonly used across different web frameworks (Bootstrap, Tailwind, etc.).

	Args:
	    page: browser-use CDP Page object

	Returns:
	    Tuple of (has_errors: bool, error_message: Optional[str])
	    - has_errors: True if validation errors were found
	    - error_message: Text of the first error found, or None if no errors

	Example:
	    has_errors, error_text = await detect_validation_errors(page)
	    if has_errors:
	        print(f"Validation error: {error_text}")
	"""
	errors = await _scan_validation_errors(page)
	if errors:
		return True, errors[0]
	return False, None


async def get_all_validation_errors(page) -> List[str]:
	"""
	Get all validation error messages visible on the page.

	Args:
	    page: browser-use CDP Page object

	Returns:
	    List of error message strings (may be empty if no errors found)

	Example:
	    errors = await get_all_validation_errors(page)
	    for error in errors:
	        print(f"Error: {error}")
	"""
	# Deduplicate while preserving order
	seen: List[str] = []
	for text in await _scan_validation_errors(page):
		if text not in seen:
			seen.append(text)
	return seen
