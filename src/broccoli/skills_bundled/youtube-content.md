---
name: youtube-content
description: YouTube 자막을 받아 요약·스레드·블로그·챕터로 변환한다.
triggers: ["youtube content", "youtube-content", "YouTube", "Video", "Transcripts", "Media", "유튜브", "자막"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 자막 추출은 `shell_exec`의 `youtube_transcript_api` 또는 `fetch_url` 대체 경로 — 형식 예시는 `skills/youtube-content/references/output-formats.md`
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# YouTube 콘텐츠 도구

## 사용 시점

사용자가 YouTube URL이나 영상 링크를 공유하거나 영상 요약, 자막 추출, 영상 내용의 추출·재구성을 요청할 때 쓴다. 자막을 구조화된 콘텐츠(챕터, 요약, 스레드, 블로그 글)로 바꾼다.

## 설정

`shell_exec`에서 `youtube_transcript_api`가 설치된 Python을 쓴다. 원문의 `terminal` 대신 이 앱에서는 `shell_exec`를 쓴다. 먼저 설치 여부를 확인한다.

```bash
python -c "import youtube_transcript_api; print(youtube_transcript_api.__file__)"
```

브로콜리 소스 체크아웃에서 헬퍼용 환경을 준비하는 경우에는 아래 절차를 따른다. `youtube` extra가 헬퍼 의존성을 선언하므로, 일반 pip나 프로젝트를 탐색하는 `uv run`으로 브로콜리 환경을 건드리지 않는다.

```bash
source ./activate
python -c "import pm; pm.sync_venv(['youtube'], explicit=True)"
source ./activate
python -c "import youtube_transcript_api; print(youtube_transcript_api.__file__)"
```

Windows에서는 `source ./activate` 대신 `. .\activate.ps1`을 쓴다. `shell_exec`가 다른 호스트나 샌드박스에서 돌면 에이전트 운영 환경이 아닌 별도 격리 환경을 쓴다. 아래 명령은 import 확인이 통과한 인터프리터로 실행한다.

패키지를 설치할 수 없으면 `fetch_url`로 영상 페이지(`https://youtube.com/watch?v=VIDEO_ID`)를 읽어 자막·설명에서 내용을 얻는다. 이 대체 경로는 타임스탬프가 부정확할 수 있음을 사용자에게 알린다.

## 자막 가져오기

`youtube_transcript_api`가 있으면 `shell_exec`에서 Python으로 자막을 가져온다. 표준 URL, 단축 링크(youtu.be), shorts, embed, live 링크, 11자리 영상 ID를 모두 받는다. 타임스탬프 포함 텍스트는 `--text-only --timestamps`, 언어 지정과 폴백은 `--language tr,en` 형태의 옵션으로 다룬다(헬퍼 CLI나 래퍼를 쓸 때).

## 출력 형식

자막을 가져온 뒤 사용자 요청에 맞춰 변환한다. 형식별 예시는 `skills/youtube-content/references/output-formats.md`에 있다.

- **챕터**: 주제가 바뀌는 지점으로 묶어 타임스탬프 챕터 목록을 출력한다.
- **요약**: 영상 전체를 5~10문장으로 간결하게 정리한다.
- **챕터별 요약**: 각 챕터에 짧은 문단 요약을 붙인다.
- **스레드**: Twitter/X 스레드 형식 — 번호를 붙인 각 글은 280자 미만.
- **블로그 글**: 제목, 섹션, 핵심 요약이 있는 완성된 글.
- **인용**: 타임스탬프가 붙은 주목할 만한 인용.

### 예시 — 챕터 출력

```
00:00 Introduction — host opens with the problem statement
03:45 Background — prior work and why existing solutions fall short
12:20 Core method — walkthrough of the proposed approach
24:10 Results — benchmark comparisons and key takeaways
31:55 Q&A — audience questions on scalability and next steps
```

## 워크플로

1. **가져오기**: `shell_exec`과 준비된 Python으로 자막을 가져온다. 타임스탬프가 필요하면 `--text-only --timestamps`를 쓴다.
2. **검증**: 출력이 비어 있지 않고 기대한 언어인지 확인한다. 비어 있으면 `--language` 없이 다시 시도해 사용 가능한 자막을 받는다. 그래도 비면 영상에 자막이 비활성화된 것 같다고 사용자에게 알린다.
3. **분할**: 자막이 약 50K자를 넘으면 겹치는 청크(약 40K, 2K 겹침)로 나눠 각각 요약한 뒤 합친다.
4. **변환**: 요청한 출력 형식으로 바꾼다. 형식을 지정하지 않으면 요약을 기본으로 한다.
5. **확인**: 변환 결과를 다시 읽어 일관성, 타임스탬프 정확성, 완결성을 점검한 뒤 제시한다.

## 오류 처리

- **자막 비활성화**: 사용자에게 알리고 영상 페이지에서 자막 제공 여부를 확인하라고 제안한다.
- **비공개·사용 불가 영상**: 오류를 그대로 전하고 URL 확인을 요청한다.
- **일치하는 언어 없음**: `--language` 없이 재시도해 사용 가능한 자막을 받고, 실제 언어를 사용자에게 알린다.
- **의존성 누락**: 위 설정 절차로 환경을 준비하고 헬퍼가 그 Python을 쓰는지 확인한다. pip로 실행 환경을 강제로 고치지 않는다.
