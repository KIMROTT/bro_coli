# 브로, 콜리 (Broccoli)

**내 PC에서 직접 일하는 한국형 데스크톱 AI 비서**

- **소개 페이지:** https://kimrott.github.io/bro_coli/
- **30초 소개 영상:** https://kimrott.github.io/bro_coli/#teaser (`assets/teaser.mp4` · 1920×1080 · 60fps · 30초)
- **최신 설치 파일:** [Releases에서 다운로드](https://github.com/KIMROTT/bro_coli/releases/latest)

![브로, 콜리 메인 화면](assets/shots/home-empty.png)

---

## 주요 기능

### 1. 한글(`.hwpx`) 공문서·양식 비서
한컴오피스가 설치되어 있지 않아도 `.hwpx` 문서를 읽고, 공문서·보고서·계획서·회의록 양식을 채우고, 잔존 문구나 날짜·요일 오류까지 자동으로 검수합니다.

![한글 문서 작업 완료](assets/shots/hwpx-done.png)

### 2. 윈도우 폴더 정리 & 원클릭 되돌리기
다운로드·문서 폴더를 규칙에 맞게 분류하고 정리합니다. 파일 이름 충돌을 자동으로 피하며, 원클릭 버튼으로 언제든 원래 위치로 되돌릴 수 있습니다.

### 3. 내 PC 브라우저(Edge · Chrome) 직접 연동
브라우저를 열어 웹 페이지를 읽고 정리합니다. 로그인이나 결제가 필요한 순간에만 실제 브라우저 창을 띄워 사용자가 직접 입력하도록 넘겨줍니다.

### 4. 40종 한국어 기본 스킬 & 자동 예약
일상·문서·웹·시스템 작업에 바로 쓰는 40종의 한국어 기본 스킬과 원하는 시간에 자동 실행되는 예약 기능을 지원합니다.

---

## 로컬 보안 설계

- **100% 내 PC 로컬 저장:** 대화 기록, 기억, 설정 DB는 외부 서버가 아닌 내 PC에만 저장됩니다.
- **API 키 암호화:** 입력한 API 키는 Windows DPAPI로 암호화되어 보관됩니다.
- **3단 스마트 승인 & 허용 폴더 제한:** 허용한 폴더 안에서만 파일에 접근하며, 파일 삭제나 외부 전송 같은 위험 작업은 실행 전 확인을 거칩니다.
- **분리된 브라우저 프로필:** 웹 로그인 정보나 비밀번호는 AI 기록·백업에 저장되지 않습니다.

---

## 설치 및 시작 방법

1. [Releases](https://github.com/KIMROTT/bro_coli/releases/latest)에서 최신 `Broccoli-Setup-*.exe` 설치 파일을 내려받아 실행합니다. *(Windows 10 / 11 지원)*
2. 첫 실행 후 사용 중인 AI API 키를 입력합니다. *(OpenGateway, Anthropic, OpenAI, Gemini, 로컬 LLM 등 지원)*
3. 작업에 사용할 허용 폴더를 지정하면 바로 사용할 수 있습니다.

> 앱 실행 후 새 버전이 올라오면 인앱 업데이트 알림을 통해 간편하게 최신 버전으로 갱신할 수 있습니다.

---

## 라이선스 및 오픈소스 고지

- 본 저장소는 **브로, 콜리(Broccoli)**의 공식 소개 페이지 및 설치 파일 배포 전용 저장소입니다.
- 주요 기반 오픈소스: [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent), [kordoc](https://github.com/chrisryugj/kordoc) 외 다수 (상세 내역은 설치 폴더 내 `THIRD_PARTY_NOTICES.md` 참고)
- 타이틀 폰트: `네모반듯체` (SIL Open Font License 1.1)
