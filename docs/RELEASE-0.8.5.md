# 브로콜리 v0.8.5 릴리스 노트

v0.8.4.1 핫픽스와 같은 내용을 3자리 버전 **v0.8.5**로 정식 릴리스했습니다.
기존 v0.8.4 앱의 업데이트 확인은 3자리 버전(`X.Y.Z`)만 해석하므로 4자리 `v0.8.4.1`은 새 버전으로 잡히지 않았습니다. 같은 수정 내용을 3자리 버전으로 다시 올려 v0.8.4 사용자도 인앱 업데이트 알림으로 v0.8.5를 받을 수 있게 했습니다.
Drive 화면 조작이 모두 끝난 뒤 모델이 빈 응답을 보내면 실패 배너로 끝나던 문제를 고쳤습니다.
이제 마지막 응답이 비어도 이미 완료한 도구 단계를 바탕으로 짧은 완료 요약을 보여 주고 정상 종료합니다.

## 수정 내용

### Drive 마지막 빈 응답 실패 수정

- 0.8.4에서는 `drive_screenshot → Ctrl+L → drive_type → Enter → drive_screenshot`처럼 화면 조작을 모두 마친 뒤에도, 마지막 빈 응답 복구 조건이 이미지·Drive 실행을 제외하고 있어 `empty_response_guard` 실패("모델이 빈 응답을 3번 보내서 멈췄어요")로 끝났습니다.
- 빈 응답 재시도(이미지 변환·복구 힌트)가 3회 소진되면 Drive·스크린샷 직후라도 `recover_empty_final_summary()`를 호출해 정상 완료합니다.
- 최종 요약 요청은 이미지 파트를 전혀 넣지 않는 텍스트 전용 요청으로 보내 멀티모달 빈 응답이 반복되지 않게 했습니다.
- 최종 요약 요청도 비어 있으면 완료된 도구 목록과 원래 요청을 바탕으로 만든 텍스트 안내로 마무리해, 빈 말풍선이나 실패 배너 없이 실행이 끝납니다.

### 빈 응답 원인 진단 기록

- 빈 응답을 받을 때마다 `finish_reason`, `response_chars`, `http_status`, `model`, `completion_tokens`, 단계·시도 횟수를 `empty_response` 실행 이벤트로 저장합니다.
- 재시도 소진 뒤 완료 요약으로 전환할 때도 `empty_response_recovery` 이벤트와 warning 로그를 남깁니다.
- 최종 요약 응답까지 비어 있으면 그 진단값도 warning 로그에 남습니다.
- 0.8.4 일반 창 모드에서는 warning 로그가 파일로 저장되지 않아(`BROCCOLI_WINDOW_DEBUG`를 켜야 `logs/window.log` 생성) 이전 실패 실행의 `finish_reason`·`http_status`는 DB에 남지 않았습니다. 0.8.4.1부터는 일반 창 모드에서도 실행 이벤트에 값이 보존됩니다.

### 4단계 버전 업데이트 확인 수정

- `0.8.4.1`처럼 숫자가 4개인 핫픽스 버전도 업데이트 확인이 정상 비교되도록 `parse_version`과 `is_newer`를 고쳤습니다. 이전에는 3단계 버전만 해석해서 0.8.4.1 설치본이 새 버전을 놓칠 수 있었습니다.
- `v0.8.4.1`이 `v0.8.4`보다 새 버전으로, `v0.8.4.2`가 `v0.8.4.1`보다 새 버전으로 비교되는지 테스트에 추가했습니다.
- 다만 아직 4단계 버전을 모르는 기존 v0.8.4 앱도 업데이트 알림을 받도록, 같은 내용을 3자리 버전 **v0.8.5**로 다시 릴리스했습니다. 두 릴리스의 기능 코드는 같습니다.

## 검증

- 전체 pytest: **1472 passed, 1 skipped** (2026-12-25, 337.52초, 네트워크 없이 — v0.8.4.1과 같은 결과)
- 신규 `tests/test_v0841_drive_summary.py` 2개
  - Drive 7단계(`drive_screenshot → drive_keys ctrl+l → drive_screenshot → drive_type → drive_screenshot → drive_keys enter → drive_screenshot`) 뒤 빈 응답 3회 연속: 실패 배너 없이 완료 요약으로 정상 종료, 도구 7건 모두 성공 기록, 진단 이벤트 3건 확인.
  - 최종 요약 요청까지 빈 응답이어도 이미지 없는 완료 도구 텍스트로 정상 종료.
- 최종 요약 요청의 `image_url` 파트가 0개인지, warning 로그와 실행 이벤트에 `finish_reason`·`http_status`·`model`·`response_chars`가 남는지 확인했습니다.
- 기존 Drive 빈 응답 3회 테스트를 새 동작에 맞게 갱신했고, 가짜 LLM 공급자에 `finish_reason` 응답 필드를 추가했습니다.

## 실제 실패 기록 확인

로컬 앱 DB의 실제 실패 실행 2건을 확인했습니다.

- `r_673decb8dc2b` (`원데이키즈 검색해줘.`): 도구 7건(`drive_screenshot`, `drive_keys`, `drive_screenshot`, `drive_type`, `drive_screenshot`, `drive_keys`, `drive_screenshot`) 모두 성공 뒤 `empty_response_guard`로 실패.
- `r_14e64b9c2ab6` (`새 브라우저 열어서 유튜브 실행해줘.`): 도구 3건(`drive_screenshot`, `drive_keys`, `drive_screenshot`) 성공 뒤 같은 실패.

두 실행 모두 provider는 `opengateway`, model은 `deepseek/deepseek-v4.1-flash-ultrafast`였고, 마지막 빈 응답 3회는 `completion_tokens`가 43 / 87 / 241(두 번째 실행 38 / 35 / 267)로 기록됐지만 사용자에게 보여 줄 텍스트는 0자였습니다.

## 참고

- 0.8.4의 로컬 Whisper Small/Large(GPU) 선택·GPU 스캔·백그라운드 워밍업, 한·영 혼합 프롬프트, Drive WebP·좌표 보정, 음성·화면 전용 빠른 모델, 테마 원형 전환, 단축키 모달 수정은 그대로 들어 있습니다.
- 이번 버전은 0.8.4 설치본 위에 덮어 설치하면 되고, 사용자 데이터와 설정은 유지됩니다.
- v0.8.4.1 릴리스는 그대로 남아 있습니다.
