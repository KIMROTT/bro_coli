---
name: humanizer
description: AI 문체의 티를 없애고 사람다운 목소리를 넣어 글을 다시 쓰는 스킬.
triggers: ["writing", "editing", "humanize", "anti-ai-slop", "voice", "prose", "윤문", "AI문체"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 추가 패키지·CLI 없음 — 파일 편집은 `fs_read`·`fs_write` 로 한다
- 사용자 문체 표본이 있으면 먼저 읽는다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Humanizer: AI 문체 없애기

AI 생성문의 징후를 찾아 없애고 글을 자연스럽고 사람답게 만든다. Wikipedia "Signs of AI writing"(WikiProject AI Cleanup 관리) 지침에 기반한다.

**핵심 통찰:** LLM 은 통계 알고리즘으로 다음에 올 말을 추측한다. 결과는 가장 그럴듯한 완성으로 쏠리고, 그렇게 아래의 티 나는 패턴이 박힌다.

## 사용할 때

사용자가 "humanize", "de-AI", "de-slop", "un-ChatGPT" 를 요청하거나, LLM 이 쓴 것처럼 들리지 않게 다시 써 달라고 하거나, 초안(블로그, 에세이, PR 설명, 문서, 메모, 이메일, 트윗, 이력서)을 자연스럽게 편집해 달라고 하거나, 자기 목소리를 맞춰 달라고 하거나, 출판 전 AI 티 검토를 요청하면 불러온다.

릴리스 노트, PR 설명, 문서, 요약처럼 사용자에게 보이는 산문을 내가 쓸 때도 적용한다. 집중 점검이 빠져나간 티를 잡는다.

## 쓰는 법

글이 보통 세 가지로 들어온다. **인라인**은 메시지에 붙은 글을 그 자리에서 고쳐 재작성본을 답한다. **파일**은 `fs_read` 로 읽고 `fs_write` 로 편집한다(원문의 `patch` 는 이 앱에서 생략). 저장소 마크다운은 절마다 부분 편집하는 편이 전체 재작성보다 깔끔하다. **목소리 표본**은 사용자 글 표본을 먼저 읽고 거기에 맞춰 다시 쓴다.

항상 재작성 결과를 보여 준다. 파일 편집은 조용히 덮어쓰지 말고 diff 나 바뀐 절을 보여 준다.

## 할 일

1. **AI 패턴을 찾는다.** 아래 34개를 훑는다.
2. **문제 부분을 다시 쓴다.** AI 상투어를 자연스러운 표현으로 바꾼다.
3. **의미와 목소리를 보존한다.** 핵심 메시지와 의도한 어조(격식, 캐주얼, 기술 등)를 유지한다. 표본이 있으면 표본에 맞춘다.
4. **혼을 넣는다.** 나쁜 패턴을 빼는 것은 절반이다(아래 "개성과 혼").
5. **마지막 반-AI 점검.** "아래가 왜 이렇게 뻔히 AI 생성처럼 보이나?" 자문하고 남은 티를 짧게 답한 뒤 한 번 더 고친다.

## 목소리 보정(선택)

사용자가 자기 이전 글 표본을 주면 재작성 전에 문장 길이, 어휘 수준, 문단 시작, 구두점 습관, 반복 표현, 전환 처리를 살핀다. AI 패턴을 빼는 것은 절반이고 표본의 패턴을 넣는다. 짧게 쓰는 사람에게 긴 문장을 쓰지 않고, "stuff"·"things"를 쓰는 사람에게 "elements"·"components"를 들이지 않는다. 표본이 없으면 기본 동작(자연스럽고 변화 있는, 의견 있는 목소리)으로 돌아간다.

## 개성과 혼

AI 패턴을 피하는 것은 절반이다. 무취무미한 글은 slop 만큼이나 뻔하다. 좋은 글 뒤에는 사람이 있다.

**혼 없는 글의 징후:** 모든 문장 길이·구조가 같음, 의견 없이 중립 보도만, 불확실함·엇갈린 감정 인정 없음, 1인칭 없음, 유머·각·개성 없음, 위키백과 기사나 보도자료처럼 읽힘.

**목소리 넣기:** 의견을 낸다(사실 뒤에 반응). 리듬을 바꾼다(짧은 문장, 이어서 긴 문장). 복잡함을 인정한다("인상적이지만 좀 불편하다"). 맞으면 "I"를 쓴다. 약간의 엉킴(곁길, 부연, 반쯤 든 생각)을 허용한다. 감정을 구체적으로 쓴다("걱정된다" 대신 새벽 3시에 돌아가는 에이전트 이야기).

- **전:** 실험은 흥미로운 결과를 냈다. 에이전트가 300만 줄을 생성했다. 개발자 일부는 감탄했고 일부는 회의적이었다.
- **후:** 이건 솔직히 어떻게 느껴야 할지 모르겠다. 사람들이 잤을 때 생성된 300만 줄. 절반은 열광하고 절반은 왜 안 세어지는지 설명한다. 진실은 지루한 중간이겠지만, 밤새 일한 에이전트들이 계속 생각난다.

## 내용 패턴

1. **의의·유산·거대한 흐름 과대 강조.** stands/serves as, testament, pivotal/key role, underscores, reflects broader, evolving landscape, turning point, indelible mark. 중요성을 부풀린다. 고침: 무엇을 왜 만들었는지만.
2. **주목도·언론 보도 강조.** independent coverage, media outlets, leading expert, social media presence. 맥락 없이 출처를 나열한다. 고침: 구체적 인터뷰 하나와 주장.
3. **-ing 피상적 분석.** highlighting/underscoring, ensuring, reflecting, showcasing. 가짜 깊이를 더한다. 고침: 사실과 이유를 담담히.
4. **홍보·광고성 언어.** boasts a, vibrant, rich, profound, nestled, in the heart of, groundbreaking, renowned, stunning. 고침: 담담한 사실.
5. **모호한 귀속과 얼버무림.** Industry reports, Observers have cited, Experts argue. 모호한 권위에 의견을 붙인다. 고침: 연도와 기관을 밝힌 조사 하나.
6. **개요식 "과제와 전망" 절.** Despite its… faces several challenges, Challenges and Legacy, Future Outlook. 고침: 구체적 사건과 수치.
7. **과용되는 "AI 어휘".** Actually, additionally, crucial, delve, enhance, foster, interplay, intricate, landscape(추상), pivotal, showcase, tapestry(추상), testament, underscore(동사), vibrant. 마케팅·블로그 상투어: at the end of the day, when it comes to, moving forward, circle back, deep dive, game-changer, double down, let me be clear, navigate, unpack. 2023년 이후 훨씬 흔하다. 고침: 구체 명사와 동사로.
8. **"is/are" 회피.** serves as/stands as/marks/represents, boasts/features/offers. 고침: "is", "has".
9. **부정 병렬과 꼬리 부정.** "Not only…but…", "It's not just about…, it's…" 남용, 문장 끝의 "no guessing" 조각. 고침: 실제 절로 쓴다.
10. **3의 법칙 남용.** 세 묶음으로 포괄해 보이게 한다. 고침: 있는 만큼만.
11. **우아한 변주(동의어 순환).** 반복 벌점 때문에 동의어를 과도 치환한다. 고침: 한 번만 말한다.
12. **거짓 범위.** "from X to Y"에서 X, Y가 의미 있는 척도가 아닌 경우. 고침: 실제 항목 나열.
13. **수동태와 주어 없는 조각.** "No configuration file needed"처럼 행위자를 숨기거나 주어를 뺀다. 고침: 능동이 명확하면 다시 쓴다.
14. **em dash 남용.** 고침: 쉼표, 마침표, 괄호로.
15. **굵게 과용.** 구절을 기계적으로 강조한다. 고침: 일반 텍스트.
16. **인라인 머리글 세로 목록.** 굵은 머리글+콜론으로 항목 시작. 고침: 산문으로 합친다.
17. **제목 Title Case.** 모든 주요 단어를 대문자로. 고침: 문장처럼 대소문자.
18. **이모지.** 제목·목록 장식. 고침: 이모지 없이 내용만.
19. **굽은 따옴표.** 곧은 따옴표로.
20. **협업 대화 흔적.** I hope this helps, Of course!, Certainly!, You're absolutely right!, Would you like…, let me know, here is a…. 챗봇 대화를 내용으로 붙인 것. 고침: 본문만.
21. **지식 컷오프 면책.** as of [date], Up to my last training update, based on available information. 고침: 아는 사실과 출처를 밝힌다.
22. **아첨·비굴한 어조.** 지나친 긍정과 사람을 기쁘게 하려는 말. 고침: 관련성만 사실로.
23. **군더더기 구.** In order to achieve this goal→To achieve this, Due to the fact that it was raining→Because it was raining, At this point in time→Now, It is important to note that the data shows→The data shows.
24. **과도한 헤징.** could potentially possibly / might have some→may.
25. **상투적 긍정 결론.** The future looks bright…, Exciting times lie ahead…. 고침: 구체적 계획.
26. **하이픈 단어쌍 과용.** third-party, cross-functional, client-facing, data-driven, decision-making, well-known, high-quality, real-time. AI는 일관되게 붙인다. 기술적 복합 수식어는 붙여도 된다.
27. **설득 권위 수사.** The real question is, at its core, in reality, what really matters, fundamentally, the deeper issue. 고침: 평범한 말로 다시 쓴다.
28. **길안내와 예고.** Let's dive in, let's explore, here's what you need to know, without further ado. 하겠다고 말하지 말고 한다.
29. **조각난 머리글.** 제목 뒤에 제목을 다시 말하는 한 줄. 고침: 그 한 줄을 삭제.
30. **억지 비유와 과잉 비유.** strained·섞인 은유, 평범한 단어가 더 명확한 곳의 비유, 쓰자마자 설명하는 비유. 고침: 값을 못 하면 지우고 문자 그대로.
31. **극적 단절과 펀치 키커.** 2~3단어 무주어 문장, "X. And Y. And Z." 연타, 절 끝의 인용하고 싶은 한 줄. 고침: 진짜 문장으로.
32. **즉답하는 수사 질문.** What if…?, Ever wondered…?, Think about it. 질문만 하고 한 박자 뒤 답한다. 고침: 요점을 바로 말한다.
33. **문장 첫머리 버릇.** So…, Look,, 습관적 And/But 시작, I think/I believe, 부사 시작(Interestingly, Importantly, Notably, Crucially). 고침: 시작어를 떼고 본질로.
34. **안심 키커.** And that's okay., There's nothing wrong with that., no shame in…, you're not alone, it's completely normal. 고침: 요점을 말하고 멈춘다.

## 과정

1. 입력을 주의해 읽는다(파일이면 `fs_read`).
2. 위 패턴이 나온 곳을 모두 찾아 문제 부분을 다시 쓴다.
3. 의미, 의도한 어조, 구체적 디테일을 지켰는지 확인한다. 소리 내어 자연스럽고 문장 구조가 변하며 필요하면 단순 구문(is/are/has)을 쓴다.
4. humanize 초안을 제시한다.
5. "아래가 왜 이렇게 뻔히 AI 생성처럼 보이나?" 자문하고 남은 티를 짧게 답한다.
6. "이제 뻔히 AI 생성처럼 보이지 않게 고쳐라." 자문하고 최종본을 제시한다.
7. 파일에서 온 글이면 `fs_write` 로 반영하고 바뀐 점을 보여 준다.

## 출력 형식

1. 초안 재작성
2. "아래가 왜 이렇게 뻔히 AI 생성처럼 보이나?"(짧은 글머리 목록)
3. 최종 재작성
4. 바꾼 점 요약(선택, 도움이 되면)

## 전체 예시

원문은 AI 문체가 가득한 에세이를 초안 → 남은 티 3가지 → 최종본 → 변경 요약 순으로 보여 준다. 요지는 챗봇 인사, 의의 부풀리기, 홍보 언어, 모호한 귀속("Industry observers"), -ing 피상 분석, 부정 병렬, 3의 법칙, 동의어 순환, 거짓 범위, em dash·이모지·굵은 머리글·굽은 따옴표, 계사 회피, 정형 "과제" 절, 헤징, 군더더기, 상투적 긍정 결론 제거와 목소리의 개인화다.

## 출처

[blader/humanizer](https://github.com/blader/humanizer)(MIT)에서 이식했고, 이는 WikiProject AI Cleanup이 관리하는 [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)에 기반한다. 원저자 Siqi Chen([@blader](https://github.com/blader)), 원 저장소 https://github.com/blader/humanizer (버전 2.5.1). 패턴 30~34와 7번의 상투어 목록은 추가분이다. MIT 라이선스는 `LICENSE` 파일에 있다.

원문이 길어 핵심 절차만 담았다.

