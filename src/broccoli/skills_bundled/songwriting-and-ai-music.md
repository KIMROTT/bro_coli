---
name: songwriting-and-ai-music
description: "작사 기법과 Suno AI 음악 프롬프트: 곡 구조, 라임, 패러디, 메타태그, 가수 표기."
triggers: ["songwriting", "music", "suno", "parody", "lyrics", "creative", "작사", "AI 음악"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 외부 CLI·패키지가 필요할 수 있어요 — 없으면 다른 방법으로 시도하고 무엇이 필요한지 알려 준다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.
- 작사와 프롬프트 작성에는 별도 도구가 필요 없다. Suno 같은 외부 음악 서비스는 사용자의 계정과 브라우저가 필요하다.
- 원문 10절의 로컬 생성 스킬 설치(원문 전용 설치 명령)는 브로콜리 전용이라 이 앱에서는 생략한다.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# 작사와 AI 음악 생성

여기의 모든 내용은 규칙이 아니라 **지침**이다. 예술은 일부러 규칙을 깬다. 곡에 도움이 되는 것을 쓰고 아닌 것은 버린다.

## 1. 곡 구조 (하나 고르거나 직접 만든다)

흔한 뼈대 — 섞고 고치고 버려도 된다:

```
ABABCB  Verse/Chorus/Verse/Chorus/Bridge/Chorus    (most pop/rock)
AABA    Verse/Verse/Bridge/Verse (refrain-based)    (jazz standards, ballads)
ABAB    Verse/Chorus alternating                    (simple, direct)
AAA     Verse/Verse/Verse (strophic, no chorus)     (folk, storytelling)
```

여섯 구성 요소:
- Intro — 분위기를 잡고 청자를 끌어들인다
- Verse — 이야기, 디테일, 세계 구축
- Pre-Chorus — 보상 전에 긴장을 쌓는 선택 구간
- Chorus — 감정의 핵심, 사람들이 기억하는 부분
- Bridge — 샛길, 시점이나 조성의 전환
- Outro — 작별, 나머지를 반향하거나 뒤집을 수 있다

전부 필요하지 않다. 한 구간이 변주되며 이어지는 좋은 곡도 있다. 구조는 감정을 섬긴다.

## 2. 라임, 박자, 소리

라임 유형(빡빡한 것에서 느슨한 것):
- 완전운: lean/mean
- 가족운: crate/braid
- 각운(모음 일치): had/glass
- 자운(어미 일치): scene/when
- 유사운·사선운: 연결을 암시하되 고정하지 않는다

섞는다. 완전운만 쓰면 동요 같고 사선운만 쓰면 게을러 보인다. 섞는 데서 살아난다. 내부 라임은 줄 안에서 라임을 만든다 — 예문 "We pruned the lies from bleeding trees / Distilled the storm from entropy"의 "lies/flies", "trees/entropy".

박자는 강세·약세 음절의 리듬이다. 병렬 줄의 음절 수를 맞추면 부르기 쉽고, 총 음절 수보다 강세 음절이 중요하다. 소리 내어 읽어 걸리면 박자를 고친다. 일부러 박자를 깨면 강조나 놀라움이 생긴다.

## 3. 감정 곡선과 다이내믹스

곡은 평평한 길이 아니라 여정이다. 대략적인 에너지 지도: Intro 2-3 | Verse 5-6 | Pre-Chorus 7 | Chorus 8-9 | Bridge 가변 | Final Chorus 9-10.

가장 강한 기법은 대비다. 속삭임 뒤의 고함이 더 세게 닿고, 성긴 것 뒤의 밀도, 느린 것 뒤의 빠름, 낮은 것 뒤의 높은 음이 그렇다. 드롭은 빌드업이 있어야 통하고 침묵도 악기다. "속삭임 → 포효 → 속삭임" — 친밀하게 시작해 최대로 쌓고 취약함으로 벗긴다. 발라드, 대서사, 앤섬에 통한다.

## 4. 통하는 가사 쓰기

- 보여 주고 말하지 않기(보통은): "I was sad"는 평평하고 "Your hoodie's still on the hook by the door"는 살아 있다. 다만 "I give my life"를 담백하게 말하는 것이 힘인 때도 있다.
- 훅: 사람들이 기억하고 흥얼거리는 줄. 보통 제목이나 핵심 구절이다. 멜로디·가사·감정이 정렬될 때 가장 좋고, 가장 세게 떨어지는 자리(보통 코러스 첫 줄이나 마지막 줄)에 둔다.
- 운율(프로소디): 가사와 음악이 서로 받쳐 준다. 안정된 감정(해소·평온)은 자리 잡은 멜로디, 완전운, 해결된 화음과, 불안정한 감정(그리움·의심)은 떠도는 멜로디, 유사운, 미해결 화음과 짝짓는다. Verse 멜로디는 보통 낮고 Chorus는 높다 — 곡에 도움이 되면 뒤집는다.
- 피한다(의도한 경우 말고): 얻지도 않은 "heart of gold" 같은 상투구, 라임을 맞추려는 억지 어순, 모든 구간이 같은 에너지, 첫 초안을 신성시하기(수정이 곧 창작이다).

## 5. 패러디와 각색

기존 곡을 새 가사로 바꿀 때:
- 뼈대: 원곡 구조를 먼저 그린다 — 줄마다 음절 수, 라임 체계(ABAB, AABB 등), 강세 음절 위치, 길게 끄는 음표의 위치를 표시한다.
- 새 말 맞추기: 강세 음절을 원곡과 같은 박에 맞춘다. 총 음절 수는 약세 음절 1~2개까지 늘거나 줄 수 있다. 긴 지속음에서는 원곡의 모음 소리를 맞춘다("LOOOVE"의 "oo"에는 "FOOOD"가 "LIFE"보다 맞는다). 핵심 자리의 단음절 교체는 리듬을 지킨다(Crime → Code, Snake → Noose). 원곡 위에 새 가사를 불러 보고 걸리면 고친다.
- 컨셉: 곡 전체를 지탱할 만큼 강한 컨셉을 고르고 제목·훅에서 밖으로 키운다. 말장난·구절·이미지를 먼저 많이 뽑은 뒤 구조에 맞추고, 특정 줄이 꼭 필요하면 라임 체계를 거꾸로 풀어 자리를 만든다.
- 일부는 원문 유지: 원래 줄이나 구조를 몇 개 남기면 알아보기 쉽고 청자가 연결을 느낀다.

## 6. Suno 프롬프트

### 스타일·장르 필드

공식(필요에 맞게 변형): 장르 + 분위기 + 시대 + 악기 + 보컬 스타일 + 프로덕션 + 다이내믹스

```
BAD:  "sad rock song"
GOOD: "Cinematic orchestral spy thriller, 1960s Cold War era, smoky
       sultry female vocalist, big band jazz, brass section with
       trumpets and french horns, sweeping strings, minor key,
       vintage analog warmth"
```

장르만 나열하지 말고 여정을 서술한다:

```
"Begins as a haunting whisper over sparse piano. Gradually layers
 in muted brass. Builds through the chorus with full orchestra.
 Second verse erupts with raw belting intensity. Outro strips back
 to a lone piano and a fragile whisper fading to silence."
```

요령:
- V4.5+는 Style 필드에 1,000자까지 쓸 수 있다.
- 아티스트 이름·상표는 쓰지 않는다. 소리를 설명한다 — "James Bond style" 대신 "1960s Cold War spy thriller brass", "Nirvana-style" 대신 "90s grunge".
- BPM과 조를 지정한다. 원하지 않는 것은 Exclude Styles 필드에 쓴다.
- "bossa nova trap", "Appalachian gothic", "chiptune jazz" 같은 의외의 조합이 때로 금이 된다.
- 성별이 아니라 보컬 페르소나를 만든다: "A weathered torch singer with a smoky alto, slight rasp, who starts vulnerable and builds to devastating power".

### 메타태그 (가사 필드 안에 [대괄호])

- 구조: [Intro] [Verse] [Verse 1] [Pre-Chorus] [Chorus] [Post-Chorus] [Hook] [Bridge] [Interlude] [Instrumental] [Instrumental Break] [Guitar Solo] [Breakdown] [Build-up] [Outro] [Silence] [End]
- 보컬: [Whispered] [Spoken Word] [Belted] [Falsetto] [Powerful] [Soulful] [Raspy] [Breathy] [Smooth] [Gritty] [Staccato] [Legato] [Vibrato] [Melismatic] [Harmonies] [Choir] [Harmonized Chorus]
- 다이내믹스: [High Energy] [Low Energy] [Building Energy] [Explosive] [Emotional Climax] [Gradual swell] [Orchestral swell] [Quiet arrangement] [Falling tension] [Slow Down]
- 성별·분위기·효과: [Female Vocals] [Male Vocals] / [Melancholic] [Euphoric] [Nostalgic] [Aggressive] [Dreamy] [Intimate] [Dark Atmosphere] / [Vinyl Crackle] [Rain] [Applause] [Static] [Thunder]

태그는 스타일 필드와 가사 양쪽에 둔다. 구간당 5~8개까지만 — 너무 많으면 AI가 혼란스러워한다. 같은 구간에 [Calm]과 [Aggressive]처럼 모순되는 태그를 넣지 않는다.

### Custom Mode

진지한 작업은 항상 Custom Mode(Style과 Lyrics 분리)를 쓴다. 가사 필드 한도는 약 3,000자(40~60줄)다. 구조 태그를 반드시 넣는다 — 없으면 Suno가 감정 곡선 없는 평평한 verse/chorus/verse로 간다.

## 7. AI 가수를 위한 표기

AI 보컬은 읽지 않고 발음한다. "through" → "thru"처럼 소리대로 적는다. 고유명사는 실패율이 가장 높으니 일찍 시험한다. "Nous" → "Noose"처럼 강제할 수 있고, "Re-search", "bio-engineering"처럼 하이픈으로 음절을 안내한다. ALL CAPS는 더 크고 강하게, "lo-o-o-ove"는 지속·멜리스마, "I... need... you"는 극적 쉼, "ne-e-ed"는 감정적 늘임이다. 숫자는 풀어 쓰고("24/7" → "twenty four seven"), 약어는 띄거나 하이픈으로 나눈다("AI" → "A I" 또는 "A-I"). 고유명사·낯선 단어는 30초 클립으로 먼저 시험한다 — 생성 후에는 발음이 굳으므로 가사에서 먼저 고친다.

## 8. 워크플로

1. 컨셉·훅을 먼저 쓴다 — 감정의 핵심은 무엇인가.
2. 각색이라면 원곡 구조(음절·라임·강세)를 매핑한다.
3. 구조를 잡기 전에 원재료를 자유롭게 브레인스토밍한다.
4. 가사를 구조에 맞춰 초안을 쓴다.
5. 소리 내어 읽거나 불러 걸리는 곳과 박자를 고친다.
6. Suno 스타일 설명을 다이내믹 여정으로 적는다.
7. 가사에 메타태그로 연기 지시를 넣는다.
8. 최소 3~5개 변주를 생성한다 — 녹음 테이크처럼 다룬다.
9. 가장 좋은 것을 고르고 Extend/Continue로 유망한 구간을 키운다.
10. 우연히 나온 좋은 것은 남긴다.

좋은 결과 하나에 3~5회 생성이 걸린다. 수정은 정상이다. 확장 시 스타일이 흐르면 장르·분위기를 다시 적는다.

## 9. 배운 점

- 스타일 필드에는 장르 목록보다 다이내믹 곡선이 중요하다. "속삭임에서 포효로 다시 속삭임"이 Suno에 연기 지도를 준다.
- 패러디에서 원래 줄 몇 개를 남기면 알아보기 쉬움과 정서적 무게가 더해진다.
- 브리지는 이미지를 바꿔 넣기 좋은 자리다. 원곡의 고유한 지시 대상을 주제의 은유로 바꾸되 감정 기능(성찰·전환·계시)은 유지한다.
- 훅·태그에서 단음절 교체가 리듬을 지키며 의미를 바꾸는 가장 깔끔한 방법이다.
- 스타일 필드의 강한 보컬 페르소나가 어떤 메타태그보다 큰 차이를 만든다.
- 규칙에 연연하지 않는다. 박자를 깨도 더 세게 닿으면 남긴다. 느낌이 중요하고 기법이 예술을 섬긴다.

## 10. 로컬·오픈소스 음악 생성

Suno 대신 로컬 GPU 생성은 원문에서 별도 스킬 두 개로 다룬다. 의존성이 무거워 기본 설치 대상이 아니다.

- **heartmula** — 가사+태그로 보컬 포함 곡 생성(오픈소스 Suno 대안, VRAM 8-16GB): 원문 전용 설치 명령 (이 앱에서는 생략)
- **audiocraft** — Meta의 MusicGen(기악 텍스트→음악)과 AudioGen(효과음): 원문 전용 설치 명령 (이 앱에서는 생략)

여기의 작사·프롬프트 기법은 heartmula에도 적용된다. 입력은 대괄호 구조 태그가 붙은 가사와 쉼표로 구분한 스타일 태그다.

원문이 길어 핵심 절차만 담았다.
