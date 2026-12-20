---
name: baoyu-infographic
description: 정보그래픽 생성 — 레이아웃 21종×스타일 21종을 조합해 시각 요약을 만든다.
triggers: ["baoyu infographic", "baoyu-infographic", "infographic", "visual-summary", "creative", "image-generation", "인포그래픽", "시각 요약"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 동봉 참고 문서: `skills/baoyu-infographic/references/` — `analysis-framework.md`, `base-prompt.md`, `structured-content-template.md`, `layouts/` 21개, `styles/` 21개
- 이미지 생성 도구 `image_generate` 는 이 앱에서 지원하지 않아요(이 앱에서는 생략) — 대신 완성 프롬프트를 `prompts/infographic.md` 에 저장하고 사용자가 외부 이미지 생성 도구로 실행한다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# 정보그래픽 생성기

[baoyu-infographic](https://github.com/JimLiu/baoyu-skills)을 브로콜리 도구 환경에 맞게 각색했다.

두 축: **레이아웃**(정보 구조) × **스타일**(시각 미학). 어떤 레이아웃과 어떤 스타일이든 자유롭게 조합한다.

## 사용 시점

인포그래픽·시각 요약·정보 그래픽을 요청하거나 "信息图", "可视化", "高密度信息大图" 표현을 쓸 때 발동한다. 사용자는 내용(텍스트, 파일 경로, URL, 주제)과 선택적 레이아웃·스타일·비율·언어를 준다.

## 옵션

| 옵션 | 값 |
|--------|--------|
| 레이아웃 | 21개(레이아웃 갤러리 참고), 기본: `bento-grid` |
| 스타일 | 21개(스타일 갤러리 참고), 기본: `craft-handmade` |
| 비율 | 명명: `landscape`(16:9), `portrait`(9:16), `square`(1:1). 사용자 지정: 임의 W:H(예: `3:4`, `4:3`, `2.35:1`) |
| 언어 | en, zh, ja 등 |

## 레이아웃 갤러리

- `linear-progression`(타임라인·과정·튜토리얼) · `binary-comparison`(A vs B·전후·장단점) · `comparison-matrix`(다요인 비교)
- `hierarchical-layers`(피라미드·우선순위) · `tree-branching`(분류·택소노미) · `hub-spoke`(중심 개념과 관련 항목)
- `structural-breakdown`(분해도·단면) · `bento-grid`(여러 주제·개요, 기본) · `iceberg`(표면 vs 숨은 면)
- `bridge`(문제-해결) · `funnel`(전환·필터링) · `isometric-map`(공간 관계) · `dashboard`(지표·KPI)
- `periodic-table`(범주별 모음) · `comic-strip`(서사·순서) · `story-mountain`(플롯 구조·긴장 곡선)
- `jigsaw`(상호 연결 부분) · `venn-diagram`(겹치는 개념) · `winding-roadmap`(여정·이정표)
- `circular-flow`(순환·반복 과정) · `dense-modules`(고밀도 모듈·데이터 풍부한 가이드)

## 스타일 갤러리

- `craft-handmade`(손그림·종이 공예, 기본) · `claymation`(3D 점토·스톱모션) · `kawaii`(일본풍 귀여움·파스텔)
- `storybook-watercolor`(부드러운 수채화·동화풍) · `chalkboard`(칠판 분필) · `cyberpunk-neon`(네온 글로우·미래적)
- `bold-graphic`(코믹·하프톤) · `aged-academia`(빈티지 과학·세피아) · `corporate-memphis`(플랫 벡터·선명)
- `technical-schematic`(청사진·공학) · `origami`(접은 종이·기하) · `pixel-art`(레트로 8비트)
- `ui-wireframe`(회색조 인터페이스 목업) · `subway-map`(교통 노선도) · `ikea-manual`(미니멀 라인 아트)
- `knolling`(정리된 플랫레이) · `lego-brick`(장난감 블록 조립) · `pop-laboratory`(청사진 그리드·좌표 마커·실험실 정밀)
- `morandi-journal`(손그림 낙서·따뜻한 모란디 톤) · `retro-pop-grid`(1970년대 팝아트·스위스 그리드·굵은 외곽선)
- `hand-drawn-edu`(마카롱 파스텔·손그림 흔들림·막대 인간)

## 추천 조합

- 타임라인/역사: `linear-progression` + `craft-handmade` · 단계별: `linear-progression` + `ikea-manual`
- A vs B: `binary-comparison` + `corporate-memphis` · 위계: `hierarchical-layers` + `craft-handmade`
- 겹침: `venn-diagram` + `craft-handmade` · 전환: `funnel` + `corporate-memphis`
- 순환: `circular-flow` + `craft-handmade` · 기술: `structural-breakdown` + `technical-schematic`
- 지표: `dashboard` + `corporate-memphis` · 교육: `bento-grid` + `chalkboard`
- 여정: `winding-roadmap` + `storybook-watercolor` · 분류: `periodic-table` + `bold-graphic`
- 제품 가이드: `dense-modules` + `morandi-journal` · 기술 가이드: `dense-modules` + `pop-laboratory`
- 트렌디 가이드: `dense-modules` + `retro-pop-grid` · 교육 다이어그램: `hub-spoke` + `hand-drawn-edu`
- 과정 튜토리얼: `linear-progression` + `hand-drawn-edu`

기본: `bento-grid` + `craft-handmade`

## 키워드 단축

사용자 입력에 아래 키워드가 있으면 연결 레이아웃을 **자동 선택**하고 연결 스타일을 3단계 상위 추천으로 올린다. 내용 기반 레이아웃 추론은 건너뛴다. 단축에 **Prompt Notes**가 있으면 5단계 프롬프트 끝에 추가 스타일 지시로 붙인다.

| 사용자 키워드 | 레이아웃 | 추천 스타일 | 기본 비율 | Prompt Notes |
|--------------|--------|--------------------|----------------|--------------|
| 高密度信息大图 / high-density-info | `dense-modules` | `morandi-journal`, `pop-laboratory`, `retro-pop-grid` | `portrait` | — |
| 信息图 / infographic | `bento-grid` | `craft-handmade` | `landscape` | 미니멀: 깨끗한 캔버스, 넉넉한 여백, 복잡한 배경 텍스처 금지. 단순 카툰 요소와 아이콘만. |

## 출력 구조

```
infographic/{topic-slug}/
├── source-{slug}.{ext}
├── analysis.md
├── structured-content.md
├── prompts/infographic.md
└── infographic.png
```

슬러그는 주제에서 뽑은 2-4단어 케밥 케이스. 충돌 시 `-YYYYMMDD-HHMMSS`를 붙인다.

## 핵심 원칙

- 원본 데이터를 충실히 보존한다 — 요약·바꿔쓰기 금지, 단 출력 전 자격증명·API 키·토큰·시크릿은 **제거**한다
- 구조화 전에 학습 목표를 정의하고, 시각 소통(헤드라인, 라벨, 시각 요소)에 맞게 구조화한다

## 워크플로

### 1단계: 내용 분석

**참고 로드:** `skills/baoyu-infographic/references/analysis-framework.md`를 읽는다.

1. 원문을 `fs_write`(`write_file` 대응)로 `source.md`에 저장한다(파일 경로 또는 붙여넣기). 있으면 `source-backup-YYYYMMDD-HHMMSS.md`로 이름 변경
2. 주제, 데이터 유형, 복잡도, 톤, 청중을 분석한다
3. 원문 언어와 사용자 언어를 감지하고, 사용자 입력에서 디자인 지시를 추출한다
4. 분석 결과를 `analysis.md`에 저장한다. 있으면 `analysis-backup-YYYYMMDD-HHMMSS.md`로 이름 변경

자세한 형식은 `skills/baoyu-infographic/references/analysis-framework.md` 참고.

### 2단계: 구조화 콘텐츠 생성 → `structured-content.md`

내용을 인포그래픽 구조로 변환한다.
1. 제목과 학습 목표
2. 섹션별: 핵심 개념, 내용(원문 그대로), 시각 요소, 텍스트 라벨
3. 데이터 포인트(모든 통계·인용은 정확히 복사)
4. 사용자 디자인 지시

**규칙:** 마크다운만 쓴다. 새 정보를 넣지 않는다. 데이터를 충실히 보존한다. 출력에서 자격증명·시크릿을 제거한다. 자세한 형식은 `skills/baoyu-infographic/references/structured-content-template.md` 참고.

### 3단계: 조합 추천

**3.1 키워드 단축 먼저 확인:** 입력이 키워드 표와 일치하면 연결 레이아웃을 자동 선택하고 연결 스타일을 상위 추천으로 올린다. 내용 기반 레이아웃 추론은 생략한다.

**3.2 아니면** 아래 기준으로 레이아웃×스타일 조합 3-5개를 추천한다.
- 데이터 구조 → 맞는 레이아웃
- 내용 톤 → 맞는 스타일
- 청중 기대
- 사용자 디자인 지시

### 4단계: 옵션 확정

원문의 `clarify` 대신 `ask_user`로 옵션을 확정한다. 독립 질문은 한 `questions` 배열(최대 5개)에 담고, 앞 답에 의존하는 질문은 따로 묻는다.

- **Q1 조합:** 근거와 함께 레이아웃×스타일 3개 이상 제시, 하나 선택.
- **Q2 비율:** landscape/portrait/square 또는 사용자 지정 W:H.
- **Q3 언어**(원문≠사용자 언어일 때만): 텍스트 언어.

### 5단계: 프롬프트 생성 → `prompts/infographic.md`

**백업 규칙:** `prompts/infographic.md`가 있으면 `prompts/infographic-backup-YYYYMMDD-HHMMSS.md`로 이름을 바꾼다.

**참고 로드:** 선택한 레이아웃 `skills/baoyu-infographic/references/layouts/<layout>.md`와 스타일 `skills/baoyu-infographic/references/styles/<style>.md`를 읽는다.

합칠 것:
1. 레이아웃 정의(`references/layouts/<layout>.md`)
2. 스타일 정의(`references/styles/<style>.md`)
3. 기본 템플릿 `skills/baoyu-infographic/references/base-prompt.md`
4. 2단계의 구조화 콘텐츠
5. 확정 언어로 쓴 모든 텍스트

`{{ASPECT_RATIO}}` 해석: 명명 프리셋은 landscape→`16:9`, portrait→`9:16`, square→`1:1`. 사용자 지정 W:H는 그대로 쓴다(예: `3:4`, `4:3`, `2.35:1`).

완성 프롬프트를 `fs_write`로 `prompts/infographic.md`에 저장한다.

### 6단계: 이미지 생성

원문은 `image_generate`로 5단계 프롬프트를 실행하지만, 이 앱에는 도구가 없어 **생략**한다 — 프롬프트 파일을 남기고 사용자가 외부 이미지 생성 도구로 실행하게 안내한다.

원문 매핑: `16:9` → `landscape`, `9:16` → `portrait`, `1:1` → `square`, 사용자 지정 비율은 가장 가까운 명명 비율. 실패 시 1회 자동 재시도, 결과 URL/경로는 출력 폴더에 저장.

### 7단계: 요약 보고

주제, 레이아웃, 스타일, 비율, 언어, 출력 경로, 생성한 파일을 보고한다.

## 참고 문서

- `skills/baoyu-infographic/references/analysis-framework.md`(분석), `structured-content-template.md`(콘텐츠 형식), `base-prompt.md`(기본 프롬프트)
- `skills/baoyu-infographic/references/layouts/<layout>.md`(레이아웃 21종), `styles/<style>.md`(스타일 21종)

## 함정

1. **데이터 무결성이 최우선** — 통계를 요약·변형하지 않는다. "73% increase"는 "significant increase"가 아니라 그대로 둔다.
2. **시크릿 제거** — 출력에 넣기 전 원문의 API 키·토큰·자격증명을 검사해 지운다.
3. **섹션당 메시지 하나** — 과적재는 가독성을 떨어뜨린다.
4. **스타일 일관성** — 참고 파일의 스타일 정의를 전체에 일관되게 적용하고 섞지 않는다.
5. **`image_generate` 비율 제한** — 원문 도구는 `landscape`, `portrait`, `square`만 지원한다. `3:4`는 portrait로 매핑한다. 이 앱에서는 이미지 생성을 생략하고 프롬프트만 남긴다.
