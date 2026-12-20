---
name: p5js
description: "p5.js 스케치 제작: 제너레이티브 아트, 셰이더, 인터랙티브, 3D, 데이터 시각화와 내보내기."
triggers: ["p5js", "creative-coding", "generative-art", "canvas", "interactive", "visualization", "webgl", "p5.js 스케치"]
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
- 브라우저와 CDN이면 대부분 실행된다. 로컬 글꼴·이미지는 `python -m http.server 8080` 서버가 필요하고, 뷰어 템플릿은 `skills/p5js/templates/viewer.html`에 동봉되어 있다(시드 이동·슬라이더·PNG 저장).
- 원문 `references/*.md`와 `scripts/` 스크립트는 동봉되지 않았다. node·ffmpeg이 있으면 직접 구성하고, 없으면 `saveFrames()` 저장 후 ffmpeg 변환을 안내한다.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# p5.js 제작 파이프라인

## 언제 쓰나

p5.js 스케치, 크리에이티브 코딩, 제너레이티브 아트, 인터랙티브 시각화, 캔버스 애니메이션, 셰이더 효과 등 p5.js 프로젝트.

## 무엇을 만드나

브라우저에서 도는 인터랙티브·제너레이티브 시각 예술. HTML, PNG, GIF, MP4, SVG로 내보낸다. 2D/3D 렌더링, 노이즈·파티클, 플로 필드, GLSL 셰이더, 픽셀 조작, 키네틱 타이포, WebGL, 오디오 분석, 헤드리스 내보내기까지 다룬다.

## 창작 기준

- 캔버스가 매체, 알고리즘이 붓이다. 코드 전에 개념을 정리한다 — 무엇을 전달하고, 왜 멈춰 서며, 튜토리얼과 무엇이 다른가.
- 참고 어휘를 넘어선다. 노이즈·파티클·팔레트·셰이더는 출발점일 뿐이니 섞고 겹치고 새로 만든다.
- 먼저 창조한다. 파티클을 요청받으면 군집·잔상·거리 안개까지 얹는다.
- 밀도와 층, 통일된 미학. 평평한 흰 배경 금지, 위계·의도된 색·미세 디테일을 넣고 색온도·선 굵기·속도 어휘를 맞춘다.

## 모드

| 모드 | 입력 | 출력 |
|---|---|---|
| 제너레이티브 아트 | 시드·파라미터 | 절차적 시각 구성 |
| 데이터 시각화 | 데이터셋·API | 인터랙티브 차트 |
| 인터랙티브 체험 | 사용자 주도 | 마우스·키보드·터치 스케치 |
| 애니메이션·모션 | 타임라인·스토리보드 | 타이밍 시퀀스·키네틱 타이포 |
| 3D 장면 | 개념 설명 | WebGL 지오메트리·조명·카메라 |
| 이미지 처리 | 이미지 파일 | 픽셀 조작·필터·모자이크 |
| 오디오 반응형 | 오디오·마이크 | 소리 기반 영상 |

## 스택

자기완결 HTML 하나, 빌드 없음. 코어 p5.js 1.11.3(CDN), 3D WebGL 모드, 오디오 p5.sound.js(CDN), 내보내기 `saveCanvas()`/`saveGif()`/`saveFrames()`. 선택: CCapture.js, Puppeteer + Node.js(ffmpeg MP4), p5.js-svg 1.6.0, p5.brush(2.x + WEBGL), Google Fonts/`loadFont()`.

기본은 **p5.js 1.x**(1.11.3)다. **2.x**는 `async setup()`이 `preload()`를 대체하고 OKLCH·OKLAB 색, `splineVertex()`, `.modify()`, 가변 글꼴, `textToContours()`, 포인터 이벤트를 더한다(p5.brush 필수).

## 파이프라인

```
CONCEPT → DESIGN → CODE → PREVIEW → EXPORT → VERIFY
```

1. **CONCEPT** — 분위기, 색 세계, 움직임 어휘, 특별한 점.
2. **DESIGN** — 모드, 캔버스, 상호작용, 색, 내보내기.
3. **CODE** — 인라인 HTML 하나. 전역 → `preload()` → `setup()` → `draw()` → 헬퍼 → 클래스 → 이벤트.
4. **PREVIEW** — 목표 해상도로 품질·성능 확인.
5. **EXPORT** — `saveCanvas()`, `saveGif()`, `saveFrames()`, Puppeteer.
6. **VERIFY** — 개념 일치와 존재감.

## 창작 방향

### 미학 축

색(`colorMode()`, `lerpColor()`, `paletteLerp()`), 노이즈(퍼린·영역 왜곡·컬), 파티클(군집·잔상·플로 필드), 형태(`beginShape()`/`vertex()`), 움직임(이징·`lerp()`·`map()`), 타이포(`text()`, `textToPoints()`), 셰이더(GLSL, `createFilterShader()`), 상호작용(`createSlider()`/`createButton()`, 마우스·키보드·마이크), 혼합(`BLEND`, `ADD`, `MULTIPLY`, `SCREEN`, `DIFFERENCE`, `EXCLUSION`, `OVERLAY`, `blendMode()`), 레이어(`createGraphics()`).

### 파라미터

양(=밀도), 스케일(=질감), 변화율(=에너지), 임계값(=드라마), 비율(=조화)처럼 알고리즘에서 나오는 값만 노출한다. `"color1"`, `"size"` 같은 이름은 나쁘다. `ellipse()` 반지름만 바꾸는 슬라이더는 얕고 옥타브를 바꾸는 "turbulence"는 좋다. `fill(255, 0, 0)` 대신 3~7색 팔레트, `background(0)`/`background(255)` 대신 텍스처·레이어를 쓰고 속도는 주 1x·보조 0.3x·주변 0.1x로 둔다.

## 절차

### 1. 창작 비전

분위기, 시간에 따른 이야기(쌓임·붕괴·변형), 색 세계, 형태 언어, 움직임, 이 스케치만의 특별한 점 하나. "편안한 생성 배경"과 "글리치 데이터 시각화"는 모든 선택이 다르다.

### 2. 기술 설계

모드, 캔버스(1920x1080, 1080x1920, 반응형 `windowWidth/windowHeight`), 렌더러(`P2D`/`WEBGL`), 프레임률(60fps, 정적이면 `noLoop()`), 내보내기 대상, 뷰어 UI(탐색형이면 템플릿).

### 3. 스케치 코딩과 확인

탐색형 아트는 `skills/p5js/templates/viewer.html`을 먼저 읽고 고정 구역(시드 이동·버튼)은 두고 알고리즘과 파라미터만 바꾼다. 그 밖에는 맨 HTML로 쓴다.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <script>p5.disableFriendlyErrors = true;</script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/p5.js/1.11.3/p5.min.js"></script>
  <!-- 선택: p5.sound.min.js / p5.js-svg@1.6.0 / CCapture.all.min.js -->
</head>
<body style="margin:0; overflow:hidden">
<script>
const CONFIG = { seed: 42 };
const PALETTE = { bg: '#0a0a0f', primary: '#e8d5b7' };
function setup() {
  createCanvas(1920, 1080);
  randomSeed(CONFIG.seed); noiseSeed(CONFIG.seed);
  colorMode(HSB, 360, 100, 100, 100);
}
function draw() {}
class Particle { update() {} display() {} }
</script>
</body>
</html>
```

- 시드 고정 `randomSeed()` + `noiseSeed()`. 파라미터 CONFIG, 색 PALETTE, 가변 상태는 전역. 레이어·잔상·마스크는 `createGraphics()`.
- 브라우저에서 바로 열고, 로컬 `loadImage()`/`loadFont()`는 `python -m http.server 8080` 후 `http://localhost:8080/sketch.html`로 연다. DevTools Performance 탭으로 60fps와 목표 해상도를 확인한다.
- 완성 전 비전 일치, 목표 크기 선명도, 60fps(최소 30fps), 리사이즈·장시간 실행 안정성을 확인한다.

### 4. 내보내기

| 형식 | 방법 | 키 |
|---|---|---|
| PNG | `saveCanvas('output', 'png')` | 's' |
| GIF | `saveGif('output', 5)` — 5초 캡처 | 'g' |
| 프레임 | `saveFrames('frame', 'png', 10, 30)` → `ffmpeg -i frame-%04d.png -c:v libx264 output.mp4` | - |
| SVG | p5.js-svg로 `createCanvas(w, h, SVG)` 후 `save('output.svg')` | - |

MP4는 Puppeteer 프레임 캡처 + ffmpeg: `bash scripts/render.sh sketch.html output.mp4 --duration 30 --fps 30`. `scripts/` 스크립트들은 동봉되지 않았다 — node·ffmpeg이 있으면 직접 작성하고, 없으면 `saveFrames()` 저장 후 위 ffmpeg 변환을 안내한다.

## 구현 핵심

### 성능 — FES부터 끈다

Friendly Error System(FES)은 최대 10배 오버헤드를 만든다. `setup()` 전에 `p5.disableFriendlyErrors = true`로 끄고 `pixelDensity()`를 1로 두어 레티나 과다 묘사를 막는다. `draw()` 안에서 `console.log()`와 DOM 조작을 하지 않고, 핫 루프에서는 `Math.sin`, `Math.sqrt`, `Math.min` 같은 `Math.*`를 쓴다.

### 시드와 색

`setup()`에서 `randomSeed(CONFIG.seed)`와 `noiseSeed(CONFIG.seed)`. 시각 요소에는 `random()`, 성능 임계 코드에만 `Math.random()`. 새 시드는 `CONFIG.seed = floor(random(99999))`. 색은 HSB 회전(`(baseHue + offset) % 360`), 채도(`sat * 0.3`), 명도(`bri * 0.5`)로 변주하고 RGB를 하드코딩하지 않는다.

### 노이즈

`noise(x, y)`는 덩어리처럼 보인다. 옥타브를 겹친다.

```javascript
function fbm(x, y, octaves = 4) {
  let val = 0, amp = 1, freq = 1, sum = 0;
  for (let i = 0; i < octaves; i++) {
    val += noise(x * freq, y * freq) * amp;
    sum += amp;
    amp *= 0.5;
    freq *= 2;
  }
  return val / sum;
}
```

### 레이어와 WebGL

배경·잔상(서서히 감쇠)·전경(매 프레임 지움)을 `createGraphics()` 버퍼로 나눠 `image()`로 합성한다. 파티클이 수천 개면 `beginShape(POINTS)` + `vertex()` + `endShape()`, 수만 개면 `loadPixels()`/`updatePixels()` 픽셀 버퍼를 쓰고 위치는 `p5.Vector`로 둔다.

`createCanvas(w, h, WEBGL)`은 원점이 중앙이고 Y축이 반전되니 `translate(-width/2, -height/2)`로 맞추고, 변형마다 `push()`/`pop()`으로 감싸며 `texture()`는 `rect()`/`plane()`보다 먼저 부른다. 셰이더는 `createShader()`(`createShader(vert, frag)`)로 만들고, 스케치가 여러 개면 인스턴스 모드(`new p5(sketch, 'canvas-container')`)를 쓴다.

### 내보내기 키와 헤드리스

`keyPressed()`에 `s` → `saveCanvas('output', 'png')`, `g` → `saveGif('output', 5)`, `r` → `randomSeed(millis()); noiseSeed(millis());`, 스페이스 → 일시정지를 건다.

헤드리스 캡처에서는 `setup()`에 `noLoop()`를 반드시 넣는다 — 없으면 draw 루프가 앞질러 프레임이 건너뛰거나 중복된다. `window._p5Ready = true`를 세우면 캡처 스크립트가 프레임마다 `redraw()`를 부른다. 다중 장면은 장면당 HTML 하나를 `ffmpeg -f concat`으로 잇는다. 열기: `open sketch.html`, `xdg-open sketch.html`.

## 원문 참고 문서

원문 `references/` 문서와 `scripts/` 스크립트는 동봉되지 않았다. 동봉 파일은 `skills/p5js/templates/viewer.html`뿐이며 나머지는 p5.js 공식 레퍼런스에서 확인한다.

원문이 길어 핵심 절차만 담았다.
