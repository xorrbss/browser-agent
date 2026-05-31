# Port Execution Layer CDP — Tasks

Last Updated: 2026-05-31 (Phase 1·2·3 완료)

## Phase 1 — deterministic 경로 (status: 완료 ✅)
- [x] utils.py: get_best_element_handle를 CDP(get_elements_by_css_selector + 가시성 폴링)로 포팅
- [x] utils.py: wait_for_page_load(readyState 폴링) 추가
- [x] utils.py: _resolve_xpath_to_elements(DOM.performSearch) XPath fallback 추가
- [x] service.py: click force=True 제거
- [x] service.py: input tagName 검사 CDP화(this 바인딩) + force=True 제거
- [x] service.py: select_change — 라이브러리 select_option 한계로 JS(text/value 매칭+이벤트) 구현
- [x] service.py: key_press focus()+page.press()
- [x] workflow/service.py: wait_for_load_state → wait_for_page_load
- [x] workflow/service.py: params 필터에서 cssSelector/xpath/elementTag 유지(선결 버그)
- [x] ruff check 전체 통과
- [x] 백엔드 실행 status=completed 확인 (example.workflow.yaml, 11/11 step)
- [x] 적대적 검증: click/input/key_press DOM readback PASS, select_change PASS(버그수정 후)

## Phase 2 — semantic/보조 경로 (status: 완료 ✅)
- [x] semantic_executor.py: _check_selector(page.check 대체) + _wait_for_selector_visible(page.wait_for_selector 대체) + _find_first_element_info(:has-text 변환 포함) 헬퍼 추가
- [x] semantic_executor.py: page.check ×9 → _check_selector, page.uncheck → element.click(토글)
- [x] semantic_executor.py: page.wait_for_selector ×4 (reachable) → _wait_for_selector_visible
- [x] semantic_executor.py: find_element_in_container(컨테이너 탐색) → 단일 page.evaluate JS
- [x] semantic_executor.py: select_calendar_date / select_dropdown_option query_selector → _find_first_element_info
- [x] semantic_executor.py: handle_dynamic_content_loading wait_for_selector → innerText 폴링
- [x] validation_utils.py: query_selector_all+is_visible+text_content → 단일 CDP Page.evaluate 스캔(_scan_validation_errors)
- [x] step_verifier.py: page.url → get_url(), page.title() → get_title()
- [x] step_verifier.py: page.evaluate 전부 arrow형 변환(CDP 필수), check_input_value query_selector/input_value → 단일 JS, check_option_selected JSON 디코드
- [x] 독립 재현 검증 9항목 전부 PASS (validation/wait/check/find_in_container/has-text/capture_state/input_value/option_selected/page_loaded)
- [x] example.workflow.yaml status=completed(11/11) 회귀 통과, ruff 전체 통과
- [-] element_finder.py: 재검토 결과 raw Playwright 없음(page.evaluate 기반) — 변경 불필요

## 비고: 데드코드 처리
- select_dropdown_option / select_calendar_date / find_element_in_container / handle_dynamic_content_loading /
  list_available_elements_with_context 는 현재 호출부 없음(public API)이나, 깨진 Playwright 호출을 남기지
  않기 위해(문제 은폐 금지) 함께 CDP로 포팅함.
- step_verifier 는 enable_step_verification=False 기본 비활성이나 동일 이유로 포팅.

## Phase 3 — semantic 경로 E2E 검증 + extract 버그 수정 (status: 완료 ✅)
pure_semantic.workflow.yaml(순수 target_text)을 run_with_no_ai로 E2E 실행 → **VERDICT=PASS, 8/8 step**.
- [x] 상호작용 7/7 step 성공: navigation, click 'Start Application'(target_text), input ×3(visible
      label text 매칭), radio 'Male'/'Single' — DOM readback 일치(Hong/Gildong/1234/male=true/single=true).
- [x] **선결 버그 2건 수정**(둘 다 포팅과 무관 — 원래 git diff에 dispatch/extractionGoal 변경 0건):
  1. **디스패치 누락(실제 블로커)**: execute_step이 `isinstance(step, ExtractStep)`만 처리해
     extract_page_content(=`PageExtractionStep`)가 'Unsupported step type'으로 raise됨.
     → `(ExtractStep, PageExtractionStep)` 둘 다 execute_extract_step으로 라우팅(import에 PageExtractionStep 추가).
  2. **필드 불일치**: execute_extract_step이 `step.extractionGoal`을 읽었으나 PageExtractionStep은
     필드가 `goal`. → 메서드 첫머리에서 `goal = getattr(step,'extractionGoal',None) or getattr(step,'goal',None)
     or 'Extract information from the page'`로 바인딩 후 내부 12곳 치환.
- [x] 검증: 빠른 격리(execute_step만, 40s 타임아웃)로 OUTCOME=RETURNED ok=True 확인 → full 8/8 E2E PASS.
- [x] compile + ruff 전체 통과.
- 주의(정직성): 이전 문서 초안에 Phase 3을 "8/8 완료(+innerText 수정)"로 적은 적 있으나 그건 실행 완료 전
  낙관적 오기였음. innerText는 원래 arrow형이라 변경 없음. 실제 블로커는 디스패치 누락이었고 위에서 수정함.
