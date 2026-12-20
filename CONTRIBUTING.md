# 브로콜리에 기여하기

브로콜리는 Windows에서 내 PC의 파일·브라우저·문서를 다루는 한국어 AI 에이전트 데스크톱 앱입니다. 버그 제보, 기능 제안, 새 스킬 제안, 코드·문서 수정 모두 환영합니다.

## 먼저 확인해 주세요

- 오픈소스 라이선스는 [MIT](LICENSE)입니다. 기여한 코드도 같은 라이선스로 공개됩니다.
- 보안 문제는 공개 이슈에 적지 말고 [SECURITY.md](SECURITY.md)의 방법으로 알려 주세요.
- API 키·비밀번호·개인 폴더 경로·대화 DB 파일은 이슈·PR·스크린샷에 올리지 마세요. 화면을 가릴 때는 불투명한 검은 박스만 사용해 주세요.
- 큰 변경은 먼저 이슈로 목적과 범위를 나눠 주세요. 작은 오타·문서 수정은 바로 PR을 보내도 됩니다.

## 개발 환경

Windows 10/11, Python 3.12 이상과 [uv](https://docs.astral.sh/uv/)가 필요합니다.

```powershell
uv venv
uv pip install -e ".[dev]"
uv run python -m broccoli --no-browser
```

테스트는 네트워크 없이 돌아갑니다.

```powershell
uv run pytest -p no:warnings -o addopts="" -q
```

설치 파일을 만들 때는 Inno Setup 6가 필요합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Installer
```

## 작업 규칙

- 한 PR에는 한 가지 목적만 담아 주세요. UI 변경과 패키징 변경을 섞지 않는 편이 검토하기 쉽습니다.
- 버그 수정에는 같은 문제가 다시 생기지 않도록 회귀 테스트를 함께 넣어 주세요.
- 테스트·문서·화면 예시의 경로는 개인 폴더 대신 `C:\Users\...\Documents`처럼 중립적으로 적어 주세요.
- 사용자에게 보이는 문구는 개발자 용어 대신 쉬운 한국어로 적어 주세요. 내부 도구·스킬의 영문 이름은 화면에 노출하지 않습니다.
- 제3자 라이브러리나 글꼴을 새로 넣으면 `THIRD_PARTY_NOTICES.md`와 `licenses/`에 라이선스 원문을 함께 추가해 주세요.

## 커밋과 PR

- 커밋 메시지는 `fix:`, `feat:`, `docs:`, `test:`, `chore:` 같은 접두사를 붙여 한 줄로 요약해 주세요.
- PR 본문에는 무엇을 바꿨는지, 왜 필요한지, 어떻게 확인했는지(실행한 테스트·실제 화면 확인 결과)를 적어 주세요.
- UI 변경은 스크린샷을 첨부하되 개인정보가 남지 않게 가려 주세요.

## 새 스킬 제안

스킬은 브로콜리가 반복 작업을 안정적으로 처리하도록 돕는 한국어 절차 문서입니다. `.github/ISSUE_TEMPLATE/skill_request.yml`로 아래 내용을 알려 주세요.

- 어떤 상황에서 쓰는 스킬인지
- 필요한 도구와 결과물 형태
- 실제로 겪은 예시와 주의할 점(개인정보 제외)
