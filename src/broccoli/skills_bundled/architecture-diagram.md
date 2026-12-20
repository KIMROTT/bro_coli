---
name: architecture-diagram
description: 짙은 테마의 SVG 아키텍처·클라우드·인프라 다이어그램을 단일 HTML로 만든다.
triggers: ["architecture diagram", "architecture-diagram", "architecture", "diagrams", "SVG", "HTML", "아키텍처 다이어그램", "다이어그램"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 외부 CLI·패키지·API 키 불필요 — 인라인 SVG를 담은 단일 `.html`만 작성한다
- 동봉 템플릿: `skills/architecture-diagram/templates/template.html` — 전체 구조·CSS·SVG 부품 예제
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# 아키텍처 다이어그램

인라인 SVG로 짙은 테마의 기술 아키텍처 다이어그램을 단일 HTML 파일에 그린다. 외부 도구, API 키, 렌더링 라이브러리가 필요 없다 — HTML을 쓰고 브라우저로 열면 끝이다. [Cocoon AI의 architecture-diagram-generator](https://github.com/Cocoon-AI/architecture-diagram-generator)(MIT) 기반.

## 적용 범위

**적합한 주제:**
- 소프트웨어 시스템 아키텍처(프론트엔드 / 백엔드 / 데이터베이스 계층)
- 클라우드 인프라(VPC, 리전, 서브넷, 관리형 서비스)
- 마이크로서비스 / 서비스 메시 토폴로지
- 데이터베이스 + API 맵, 배포 다이어그램
- 짙은 그리드 미학에 맞는 기술 인프라 주제 전반

**다른 스킬을 먼저 고려할 주제:**
- 물리·화학·수학·생물 등 과학 주제
- 차량·하드웨어·해부학·단면 같은 실물
- 평면도, 서사 여정, 교과서풍 시각물
- 손그림 화이트보드 스케치(`excalidraw` 고려)
- 애니메이션 설명(애니메이션 스킬 고려)

주제에 더 특화된 스킬이 있으면 그쪽을 우선한다. 없으면 이 스킬을 범용 SVG 다이어그램 폴백으로 쓴다. 출력물에는 아래의 짙은 기술 미학이 따라붙는다.

## 워크플로

1. 사용자가 시스템 아키텍처(구성요소, 연결, 기술)를 설명한다.
2. 아래 디자인 시스템에 따라 HTML을 생성한다.
3. `fs_write`로 `.html` 파일에 저장한다(예: `~/architecture-diagram.html`). 원문의 `write_file` 대응 도구다.
4. 사용자가 아무 브라우저나 열면 된다 — 오프라인 동작, 의존성 없음.

### 출력 위치

사용자가 지정한 경로에 저장하고, 없으면 현재 작업 폴더에 저장한다.
```
./[project-name]-architecture.html
```

### 미리보기

저장 후 사용자에게 열어보라고 안내한다.
```bash
# macOS
open ./my-architecture.html
# Linux
xdg-open ./my-architecture.html
```

## 디자인 시스템과 시각 언어

### 색상 팔레트(의미 매핑)

컴포넌트 유형을 특정 `rgba` 채움과 헥스 테두리로 구분한다.

| 컴포넌트 유형 | 채움(rgba) | 테두리(헥스) |
| :--- | :--- | :--- |
| **프론트엔드** | `rgba(8, 51, 68, 0.4)` | `#22d3ee` (cyan-400) |
| **백엔드** | `rgba(6, 78, 59, 0.4)` | `#34d399` (emerald-400) |
| **데이터베이스** | `rgba(76, 29, 149, 0.4)` | `#a78bfa` (violet-400) |
| **AWS/클라우드** | `rgba(120, 53, 15, 0.3)` | `#fbbf24` (amber-400) |
| **보안** | `rgba(136, 19, 55, 0.4)` | `#fb7185` (rose-400) |
| **메시지 버스** | `rgba(251, 146, 60, 0.3)` | `#fb923c` (orange-400) |
| **외부** | `rgba(30, 41, 59, 0.5)` | `#94a3b8` (slate-400) |

### 활자와 배경
- **폰트:** JetBrains Mono(고정폭), Google Fonts에서 로드
- **크기:** 12px(이름), 9px(부제), 8px(주석), 7px(미세 라벨)
- **배경:** Slate-950(`#020617`)에 40px 미세 그리드 패턴

```svg
<!-- Background Grid Pattern -->
<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
  <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#1e293b" stroke-width="0.5"/>
</pattern>
```

## 기술 구현 세부

### 컴포넌트 렌더링
컴포넌트는 둥근 사각형(`rx="6"`)이고 테두리는 1.5px다. 화살표가 반투명 채움을 비쳐 보이지 않도록 **이중 사각 마스킹 기법**을 쓴다.
1. 불투명 배경 사각형(`#0f172a`)을 그린다.
2. 그 위에 반투명 스타일 사각형을 그린다.

### 연결 규칙
- **Z 순서:** 화살표는 그리드 직후, 이른 시점에 그려 컴포넌트 박스 뒤에 깔리게 한다.
- **화살촉:** SVG markers로 정의한다.
- **보안 흐름:** 장미색 점선(`#fb7185`)을 쓴다.
- **경계:**
  - *보안 그룹:* 점선(`4,4`), 장미색
  - *리전:* 큰 점선(`8,4`), 호박색, `rx="12"`

### 간격과 배치 논리
- **표준 높이:** 60px(서비스), 80–120px(대형 컴포넌트)
- **세로 간격:** 컴포넌트 사이 최소 40px
- **메시지 버스:** 서비스 사이 *간격 안에* 두고 겹치지 않게 한다.
- **범례 배치:** **중요.** 모든 경계 상자 바깥에 둔다. 모든 경계의 가장 낮은 Y 좌표를 계산해 범례를 그보다 최소 20px 아래에 배치한다.

## 문서 구조

생성한 HTML은 4단 레이아웃을 따른다.
1. **헤더:** 맥동 점 표시가 있는 제목과 부제
2. **메인 SVG:** 둥근 테두리 카드 안에 담긴 다이어그램
3. **요약 카드:** 다이어그램 아래 3개 카드 그리드(상위 수준 정보)
4. **푸터:** 최소 메타데이터

### 정보 카드 패턴
```html
<div class="card">
  <div class="card-header">
    <div class="card-dot cyan"></div>
    <h3>Title</h3>
  </div>
  <ul>
    <li>• Item one</li>
    <li>• Item two</li>
  </ul>
</div>
```

## 출력 요구사항
- **단일 파일:** 자체 포함 `.html` 파일 하나
- **외부 의존성 없음:** 모든 CSS와 SVG를 인라인으로(Google Fonts만 예외)
- **자바스크립트 없음:** 맥동 점 같은 애니메이션은 순수 CSS로 처리
- **호환성:** 최신 웹 브라우저에서 올바르게 렌더되어야 한다

## 템플릿 참조

정확한 구조, CSS, SVG 컴포넌트 예제는 동봉 템플릿 `skills/architecture-diagram/templates/template.html`을 `fs_read`로 읽어 확인한다. 템플릿에는 모든 컴포넌트 유형(프론트엔드, 백엔드, 데이터베이스, 클라우드, 보안), 화살표 스타일(표준, 점선, 곡선), 보안 그룹, 리전 경계, 범례의 동작 예제가 들어 있다. 다이어그램을 만들 때 구조 참고서로 사용한다.
