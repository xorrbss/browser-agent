import asyncio
import logging
import re

logger = logging.getLogger(__name__)


def truncate_selector(selector: str, max_length: int = 35) -> str:
	"""Truncate a CSS selector to a maximum length, adding ellipsis if truncated."""
	return selector if len(selector) <= max_length else f'{selector[:max_length]}...'


async def _is_element_visible(element) -> bool:
	"""True if the CDP element has a non-zero bounding box (rough visibility check)."""
	try:
		box = await element.get_bounding_box()
		return box is not None and box.get('width', 0) > 0 and box.get('height', 0) > 0
	except Exception:
		return False


async def _resolve_xpath_to_elements(page, xpath: str) -> list:
	"""Resolve an XPath to CDP Element handles via DOM.performSearch.

	The 0.9.5 CDP-based Page only exposes a CSS query (get_elements_by_css_selector),
	so this mirrors that helper for XPath. Used only as a last-resort fallback.
	"""
	from browser_use.actor.element import Element

	session_id = await page._ensure_session()
	client = page._client

	search = await client.send.DOM.performSearch({'query': xpath}, session_id=session_id)
	search_id = search['searchId']
	count = search.get('resultCount', 0)
	elements: list = []
	try:
		if not count:
			return elements
		results = await client.send.DOM.getSearchResults(
			{'searchId': search_id, 'fromIndex': 0, 'toIndex': count}, session_id=session_id
		)
		for node_id in results.get('nodeIds', []):
			describe = await client.send.DOM.describeNode({'nodeId': node_id}, session_id=session_id)
			backend_node_id = describe['node']['backendNodeId']
			elements.append(Element(page._browser_session, backend_node_id, session_id))
	finally:
		await client.send.DOM.discardSearchResults({'searchId': search_id}, session_id=session_id)
	return elements


async def get_best_element_handle(page, selector, params=None, timeout_ms=100):
	"""Find a visible element using stability-ranked CSS selectors, with XPath fallback.

	Returns (browser_use.actor.element.Element, selector_used). The returned element
	exposes click/fill/select_option/focus/evaluate used by the controller actions.
	Replaces the legacy Playwright Locator path (page.locator + locator.wait_for),
	which no longer exists on browser-use 0.9.5's CDP-based Page. Since CDP has no
	Locator.wait_for, we poll the DOM ourselves until timeout_ms elapses.
	"""
	original_selector = selector

	# Generate stability-ranked fallback selectors
	fallbacks = generate_stable_selectors(selector, params)
	selectors_to_try = [original_selector] + fallbacks

	deadline = asyncio.get_event_loop().time() + (timeout_ms / 1000)
	last_error: Exception | None = None
	while True:
		for try_selector in selectors_to_try:
			try:
				elements = await page.get_elements_by_css_selector(try_selector)
				for element in elements:
					if await _is_element_visible(element):
						logger.info(f'Found element with selector: {truncate_selector(try_selector)}')
						return element, try_selector
			except Exception as e:
				last_error = e
				logger.debug(f'Selector failed: {truncate_selector(try_selector)} with error: {e}')

		if asyncio.get_event_loop().time() >= deadline:
			break
		await asyncio.sleep(0.1)

	# Try XPath as last resort
	if params and getattr(params, 'xpath', None):
		xpath = params.xpath
		try:
			# Generate stable XPath alternatives
			xpath_alternatives = [xpath] + generate_stable_xpaths(xpath, params)
			for try_xpath in xpath_alternatives:
				try:
					elements = await _resolve_xpath_to_elements(page, try_xpath)
					for element in elements:
						if await _is_element_visible(element):
							logger.info(f'Found element with XPath: {truncate_selector(try_xpath)}')
							return element, f'xpath={try_xpath}'
				except Exception as e:
					logger.debug(f'XPath failed: {truncate_selector(try_xpath)} with error: {e}')
		except Exception as e:
			logger.error(f'All XPaths failed with error: {e}')

	raise Exception(f'Failed to find element. Original: {original_selector}. Last error: {last_error}')


async def wait_for_page_load(page, timeout_ms: int = 10000) -> None:
	"""Wait until document.readyState == 'complete'.

	CDP replacement for Playwright's wait_for_load_state('networkidle'). Best-effort:
	returns on timeout instead of raising, matching the caller's non-fatal expectation.
	"""
	deadline = asyncio.get_event_loop().time() + (timeout_ms / 1000)
	while asyncio.get_event_loop().time() < deadline:
		try:
			state = await page.evaluate('() => document.readyState')
		except Exception:
			state = ''
		if state == 'complete':
			return
		await asyncio.sleep(0.1)


def generate_stable_selectors(selector, params=None):
	"""Generate selectors from most to least stable based on selector patterns."""
	fallbacks = []

	# 1. Extract attribute-based selectors (most stable)
	attributes_to_check = [
		'placeholder',
		'aria-label',
		'name',
		'title',
		'role',
		'data-testid',
	]
	for attr in attributes_to_check:
		attr_pattern = rf'\[{attr}\*?=[\'"]([^\'"]*)[\'"]'
		attr_match = re.search(attr_pattern, selector)
		if attr_match:
			attr_value = attr_match.group(1)
			element_tag = extract_element_tag(selector, params)
			if element_tag:
				fallbacks.append(f'{element_tag}[{attr}*="{attr_value}"]')

	# 2. Combine tag + class + one attribute (good stability)
	element_tag = extract_element_tag(selector, params)
	classes = extract_stable_classes(selector)
	for attr in attributes_to_check:
		attr_pattern = rf'\[{attr}\*?=[\'"]([^\'"]*)[\'"]'
		attr_match = re.search(attr_pattern, selector)
		if attr_match and classes and element_tag:
			attr_value = attr_match.group(1)
			class_selector = '.'.join(classes)
			fallbacks.append(f'{element_tag}.{class_selector}[{attr}*="{attr_value}"]')

	# 3. Tag + class combination (less stable but often works)
	if element_tag and classes:
		class_selector = '.'.join(classes)
		fallbacks.append(f'{element_tag}.{class_selector}')

	# 4. Remove dynamic parts (IDs, state classes)
	if '[id=' in selector:
		fallbacks.append(re.sub(r'\[id=[\'"].*?[\'"]\]', '', selector))

	for state in ['.focus-visible', '.hover', '.active', '.focus', ':focus']:
		if state in selector:
			fallbacks.append(selector.replace(state, ''))

	# 5. Use text-based selector if we have element tag and text
	if params and getattr(params, 'elementTag', None) and getattr(params, 'elementText', None) and params.elementText.strip():
		fallbacks.append(f"{params.elementTag}:has-text('{params.elementText}')")

	return list(dict.fromkeys(fallbacks))  # Remove duplicates while preserving order


def extract_element_tag(selector, params=None):
	"""Extract element tag from selector or params."""
	# Try to get from selector first
	tag_match = re.match(r'^([a-zA-Z][a-zA-Z0-9]*)', selector)
	if tag_match:
		return tag_match.group(1).lower()

	# Fall back to params
	if params and getattr(params, 'elementTag', None):
		return params.elementTag.lower()

	return ''


def extract_stable_classes(selector):
	"""Extract classes that appear to be stable (not state-related)."""
	class_pattern = r'\.([a-zA-Z0-9_-]+)'
	classes = re.findall(class_pattern, selector)

	# Filter out likely state classes
	stable_classes = [
		cls
		for cls in classes
		if not any(state in cls.lower() for state in ['focus', 'hover', 'active', 'selected', 'checked', 'disabled'])
	]

	return stable_classes


def generate_stable_xpaths(xpath, params=None):
	"""Generate stable XPath alternatives."""
	alternatives = []

	# Handle "id()" XPath pattern which is brittle
	if 'id(' in xpath:
		element_tag = getattr(params, 'elementTag', '').lower()
		if element_tag:
			# Create XPaths based on attributes from params
			if params and getattr(params, 'cssSelector', None):
				for attr in ['placeholder', 'aria-label', 'title', 'name']:
					attr_pattern = rf'\[{attr}\*?=[\'"]([^\'"]*)[\'"]'
					attr_match = re.search(attr_pattern, params.cssSelector)
					if attr_match:
						attr_value = attr_match.group(1)
						alternatives.append(f"//{element_tag}[contains(@{attr}, '{attr_value}')]")

	return alternatives
