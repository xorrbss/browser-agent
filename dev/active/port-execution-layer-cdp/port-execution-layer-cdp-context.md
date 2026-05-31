# Port Execution Layer CDP — Context

Last Updated: 2026-05-31 (Phase 1·2·3 완료)

## SESSION PROGRESS
- **Phase 1 (deterministic 경로) 완료 + 검증.**
  - tmp/example.workflow.yaml 백엔드 실행 → status=completed (11/11 step), error=null.
  - 독립 재현으로 click/input/key_press 실제 DOM 값 변경 readback 검증.
  - select_change는 적대적 검증에서 버그 발견 후 JS evaluate로 수정 → PASS.
- **Phase 2 (semantic/보조 경로) 완료 + 검증.**
  - semantic_executor.py / validation_utils.py / step_verifier.py 의 잔존 Playwright API 전부 CDP화.
  - 독립 재현 9항목 전부 PASS (validation 스캔, _wait_for_selector_visible, _check_selector,
    find_element_in_container, :has-text 변환, capture_page_state, check_input_value,
    check_option_selected, check_page_loaded).
  - example.workflow.yaml status=completed(11/11) 회귀 통과, ruff 전체 통과.
- element_finder.py 는 raw Playwright 없음(page.evaluate 기반) → 변경 불필요로 확인.
- **Phase 3 (semantic 경로 E2E 검증) 완료 ✅.**
  - pure_semantic.workflow.yaml(순수 target_text)을 run_with_no_ai로 E2E 실행 → **VERDICT=PASS, 8/8 step**.
    DOM readback로 폼 실제 채움 확인(firstName=Hong, lastName=Gildong, ssn=1234, male/single=true),
    Step8 extract도 content 반환(extract_ok=True).
  - **선결 버그 2건 수정**(둘 다 포팅과 무관, git diff에 원래 dispatch/extractionGoal 변경 0건이었음):
    1. **디스패치 누락(실제 블로커)**: execute_step이 `isinstance(step, ExtractStep)`만 처리해
       extract_page_content(=`PageExtractionStep`)가 'Unsupported step type'으로 raise됨 →
       `(ExtractStep, PageExtractionStep)` 둘 다 execute_extract_step으로 라우팅하도록 수정.
    2. **필드 불일치**: execute_extract_step이 `step.extractionGoal`을 읽었으나 PageExtractionStep의
       필드는 `goal` → `goal = getattr(step,'extractionGoal',None) or getattr(step,'goal',None) or ...`.
  - 검증: 빠른 격리(execute_step만, 40s)로 RETURNED ok=True 확인 후 full 8/8 E2E PASS.

## Current Execution Contract
- 작업 완료. backend/* 인프라 변경은 이전 세션 소유 → 불변(확인함).
- 검증은 반드시 실제 실행으로. ruff 전체 통과 유지.
- KISS/YAGNI/변경 최소화. 기존 CDP Page/Element 사용(Locator 재발명 금지).

## 현재 active task
없음 (Phase 1·2·3 모두 완료·검증). 실행 계층 포팅 + semantic E2E + extract 버그까지 종료.
변경은 워킹트리에 미커밋 상태(사용자 요청 시 커밋).

## 다음 세션 읽기 순서
1. plan.md (범위 / 0.9.5 API 매핑)
2. tasks.md (체크박스 / Phase 1·2 완료 목록)
3. context.md (이 파일)
4. workflow_use/controller/utils.py — get_best_element_handle, wait_for_page_load, _resolve_xpath_to_elements
5. workflow_use/controller/service.py — click/input/select_change/key_press
6. workflow_use/workflow/semantic_executor.py — _check_selector, _wait_for_selector_visible,
   _find_first_element_info, find_element_in_container
7. workflow_use/workflow/validation_utils.py / step_verifier.py

## 핵심 파일과 역할
- controller/utils.py: 셀렉터→CDP Element 해석 + 가시성 폴링 + readyState 대기 + XPath 헬퍼.
- controller/service.py: deterministic 액션 5종 (CDP Element 사용).
- workflow/service.py: 단계 오케스트레이션 + 다음 단계 element 대기 + 액션 후 page load 대기.
- workflow/semantic_executor.py: semantic(target_text) 실행 경로. CDP 헬퍼(_check_selector,
  _wait_for_selector_visible, _find_first_element_info, _element_*) 보유.
- workflow/validation_utils.py: 폼 검증오류 스캔(단일 CDP Page.evaluate).
- workflow/step_verifier.py: 단계 검증(기본 비활성). 전부 CDP get_url/get_title + arrow evaluate.

## 중요한 의사결정 (복구 비용 큰 정보)
- `get_best_element_handle`는 (Element, selector) 반환 유지(호출부 시그니처 불변).
- Locator.wait_for 부재 → 자체 폴링 루프(deadline 기반).
- key_press: Element.press 부재 → element.focus() 후 page.press(key).
- select_change: browser-use 0.9.5 Element.select_option은 **value만 매칭**(visible text 불가)
  → Element.evaluate JS로 text/value 매칭 + input·change 이벤트 디스패치.
- **CDP Page.evaluate / Element.evaluate 는 반드시 `(...) =>` arrow 형식**이어야 하고 결과를
  문자열로 반환. step_verifier의 bare-expression evaluate를 전부 arrow로 변환하고, 배열/객체
  반환은 json.loads로 디코드함.
- CDP Page에는 query_selector/ElementHandle.input_value/text_content/is_visible 없음 →
  요소 단위 조회·텍스트·값 추출은 page.evaluate JS 한 번으로 처리(_scan_validation_errors,
  _find_first_element_info, find_element_in_container, check_input_value).
- `:has-text("…")` 는 CDP querySelector 비표준 → _find_first_element_info에서 textContent
  필터로 변환 처리.
- page.check 대체(_check_selector): 이미 checked면 skip, 아니면 click(중복 토글 방지).
  page.uncheck 대체: checked 상태에서 click으로 토글 off.
- 데드코드(select_dropdown_option 등, step_verifier)도 깨진 Playwright 호출을 남기지 않으려
  함께 포팅(문제 은폐 금지). YAGNI상 신규 기능은 추가하지 않고 API만 등가 치환.

## 운영 함정
- 실패한 실행이 Chrome 프로세스/프로필 락을 남기면 다음 BrowserStartEvent가 30s 타임아웃으로
  실패. 재실행/재현 전 chrome 정리 필요:
  `Get-Process chrome,chrome-headless-shell,chromium | Stop-Process -Force` (taskkill는 exit128로
  툴 배치를 취소시키니 Stop-Process 사용).
- 백엔드는 --reload 미사용 → 코드 변경 후 수동 재시작 필수. 포트 점유 시 8000 LISTEN PID kill.

## 빠른 재개 안내
- 백엔드: `cd workflows && PYTHONUNBUFFERED=1 uv run uvicorn backend.api:app --host 127.0.0.1 --port 8000`
- 실행: POST /api/workflows/execute name=example.workflow.yaml,
  inputs={first_name,last_name,social_security_last4}.
- 검증 하니스는 tmp(gitignore)에 일회성으로 작성 후 삭제하는 방식 사용(현재 정리됨).
