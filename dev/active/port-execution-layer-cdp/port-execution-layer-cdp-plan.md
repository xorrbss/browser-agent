# Port Execution Layer → browser-use 0.9.5 CDP API — Plan

Last Updated: 2026-05-31 (Phase 1·2·3 완료)

## 요약
workflow-use 실행 계층이 구버전 Playwright `Page`/`Locator` API에 의존하는데, 락/설치된
browser-use는 0.9.5(CDP 기반, playwright 미설치)라 해당 API가 없어 모든 상호작용 단계가
실패한다. deterministic 실행 경로를 CDP 기반으로 포팅해 워크플로우가 다시 동작하게 한다.

## 현재 상태 분석
- browser-use 0.9.5 확정 (dist-info / uv.lock / pyproject 모두 `>=0.9.4`, 설치본 0.9.5).
- `get_current_page()` → `browser_use.actor.page.Page` (CDP). 보유: `.evaluate()`(문자열 반환,
  JS는 `(...args) =>` 화살표 형식), `.goto()`, `.press(key)`,
  `.get_elements_by_css_selector() → list[Element]`. 미보유: `.locator()`,
  `.wait_for_load_state()`, `.query_selector_all()`.
- `actor.element.Element` 보유: `.click()`(좌표+JS fallback, `force=` 인자 없음),
  `.fill(value, clear=True)`(문자 단위 CDP 타이핑), `.select_option(str|list)`(value/text 매칭),
  `.focus()`, `.evaluate('() => this....')`(this 바인딩, 문자열 반환), `.get_bounding_box()`.
  미보유: `.press()`, `.wait_for()`, `.select_option(label=...)`(키워드 인자 아님).
- 깨진 지점:
  - `controller/utils.py:get_best_element_handle` → `page.locator` + `locator.wait_for`.
  - `controller/service.py` click(`force=True`)/input(`el)=>el.tagName`,`force=True`)/
    select_change(`select_option(label=...)`)/key_press(`locator.press`).
  - `workflow/service.py:254` → `page.wait_for_load_state('networkidle')`.
- 정상 동작 중(참고): navigation(`page.goto`), scroll(`page.evaluate`),
  extract_page_content(`page.evaluate`). semantic_executor는 이미 대부분 CDP 포팅됨.

## 목표 상태
- deterministic 경로(click/input/select_change/key_press + 다음 단계 element 대기)가 CDP로 동작.
- `tmp/example.workflow.yaml`(CSS 셀렉터 폼 채우기)이 백엔드 실행으로 status=completed.

## Phase 실행 지도
- Phase 1 (✅ 완료·검증): controller/utils.py + controller/service.py + workflow/service.py 포팅.
  - 검증 결과: example.workflow.yaml status=completed(11/11), click/input/key_press/select_change
    실제 DOM readback PASS. select_change는 browser-use select_option의 visible-text 미지원
    버그를 JS evaluate(text/value 매칭+input/change 이벤트)로 우회 구현.
  - 추가 수정: _run_deterministic_step params 필터가 cssSelector를 제거하던 선결 버그 수정.
- Phase 2 (✅ 완료·검증): semantic_executor / validation_utils / step_verifier 잔존 Playwright
  API(`page.query_selector*`, `page.check`, `page.uncheck`, `page.wait_for_selector`,
  `page.url/title()`, bare `page.evaluate`, `element.text_content/input_value/is_visible`) 포팅.
  - 검증 결과: 독립 재현 9항목 전부 PASS + example.workflow.yaml status=completed(11/11) 회귀.
  - element_finder.py는 page.evaluate 기반이라 raw Playwright 없음 → 변경 불필요.
  - 핵심: CDP evaluate는 arrow형 필수 + 문자열 반환, 요소단위 조회는 page.evaluate JS로 통합.

## Acceptance Criteria
1. `tmp/example.workflow.yaml` 백엔드 실행 → status=completed, 폼 실제 입력 반영.
2. click/input/select_change/key_press 단계가 CDP로 실제 동작(로그 확인).
3. `uv run ruff check` 통과.

## 검증 게이트
- 실제 백엔드 실행 (POST /execute → poll status=completed).
- 적대적 멀티에이전트 재현/반증 (ultracode, 표준 깊이).
- `uv run ruff check`.

## 리스크와 완화
- CDP `Element.evaluate`는 `this` 바인딩 + 문자열 반환 → tagName 비교 시 `.upper()` 후 비교.
- `Element` 재타이핑이 기존 값에 append될 수 있음 → `fill(clear=True)` 기본값 활용.
- XPath fallback은 CSS query만 있는 Page에 없음 → `DOM.performSearch`로 별도 헬퍼 구현.
- 라디오버튼(button[role=radio])은 `select_option` 아닌 `click` 경로(워크플로우상 click step).
