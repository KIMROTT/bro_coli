# 한글 문서 엔진 교체 계획: `python-hwpx-automation` → `kordoc`

작성 기준: `chrisryugj/kordoc` 저장소 실사(2026-12-16 커밋 `26eddef369898739cb93857780897bbfaed2d281`, npm `kordoc@4.25.93`)와 브로콜리 현재 `hwpx_*` 구현 조사 결과.
이 문서는 **구현 전 계획·결정 사항**이며, 승인 전에는 코드·의존성·라이선스 파일을 바꾸지 않는다.

---

## 0. 결정 요약

| ID | 결정 | 내용 |
|----|------|------|
| **D-K1** | **A안을 기본 권장안으로 채택** | Node 24 LTS `node.exe` + kordoc **HWP/HWPX 핵심만 남긴 커스텀 번들**. `.map`·수식 OCR(Pix2Text)·PDF/veraPDF·OCR·sharp 제외. `python-hwpx-automation`·`python-hwpx`·`lxml` 제거 |
| **D-K2** | **A+안은 선택 비교안** | A안 + `@rhwp/core`(MIT)로 `.hwp` 직접 저장까지 지원. 용량 +약 33.4 MiB, 고지만 추가하면 됨. 1차 출시에는 미포함, 후속 선택 |
| **D-K3** | **B안(스캔 OCR)은 보류** | A+안 + `onnxruntime-node`·`@hyzyla/pdfium`·`sharp` 등. `sharp`의 libvips가 **LGPL-3.0-or-later**라 독점 비공개 배포 전 법적 검토·컴플라이언스 설계가 필요. 법적 승인 전까지 빌드·배포하지 않음 |
| **D-K4** | **kordoc은 npm 배포 dist를 그대로 쓰지 않고 고정 소스에서 커스텀 엔트리로 빌드** | HWP/HWPX 리프 모듈만 직접 import하는 Broccoli 전용 엔트리(`broccoli_kordoc.mjs`)를 esbuild로 번들. PDF·수식·OCR·렌더·CLI·MCP 코드가 번들 그래프에서 빠짐(단순 옵션 비활성화가 아니라 **코드 제거**) |
| **D-K5** | **템플릿 4종은 "누름틀 전환 + 마커 어댑터 병행" 하이브리드** | 표준 템플릿 4종을 동일 필드 이름의 누름틀(HWPX form field)로 1회 변환해 정적 자산으로 커밋. 기존 `{{마커}}` 양식·하위 호환을 위해 kordoc 기반 마커 어댑터를 2차 경로로 유지 |
| **D-K6** | **기존 도구·정책 계약 유지** | 도구 이름 5종(`hwpx_read`·`hwpx_check`·`hwpx_fill`·`hwpx_create`·`hwpx_convert`), `hwpx_rules.py` 자체 검수 규칙, 승인 카드 1장, 원본 보존·원자적 저장·허용 폴더 정책은 그대로. `hwpx_engine.py` 공개 함수 시그니처 유지 |
| **D-K7** | **Node.js 미설치 PC 대응: 내장 런타임** | `Broccoli-Setup.exe`에 `node.exe`(Node 24 LTS 고정 버전·SHA-256 검증)와 커스텀 번들을 `_internal/kordoc/`로 번들. 시스템 Node/PATH/네트워크 불필요. `KORDOC_OFFLINE=1` 강제 |
| **D-K8** | **라이선스 고지·게이트 자동화** | `licenses/kordoc/`·`licenses/node/` 추가, `THIRD_PARTY_NOTICES.md` 갱신, 기존 `python-hwpx*`·`lxml` 고지 삭제. 빌드 시 라이선스 허용목록 + 금지 문자열/모듈 스캔 게이트 추가 |

---

## 1. 현재 구조와 교체 범위

### 현재 의존
- `pyproject.toml`: `python-hwpx-automation==8.3.1` (전이 의존: `python-hwpx`, `lxml`). `lxml`은 현재 저장소에서 이 엔진 외 직접 사용처 없음.
- `src/broccoli/core/hwpx_engine.py`: 지연 import 래퍼. `hwpx`, `hwpx_automation.api`, `.hwp_converter`, `.markdown.from_markdown`, `.office.authoring.create_document_from_plan`, `.office.compliance.official_lint` 사용.
- `src/broccoli/core/hwpx_rules.py`: 순수 파이썬 자체 검수 규칙 — **유지**.
- `src/broccoli/tools/hwpx.py`: 도구 5종 — **공개 동작 유지, 내부 어댑터만 교체**.
- `scripts/build_hwpx_templates.py`: 옛 엔진으로 템플릿 4종 생성 — 교체/폐기 대상.
- 패키징: `packaging/broccoli.spec`의 `for _pkg in ("hwpx_automation", "hwpx"): collect_all(...)`. 현재 dist 포함분 대략 `hwpx 6.3MB + hwpx_automation 4.5MB + lxml 6.9MB ≈ 17.7MB`(설치 폴더 기준). 현재 Setup 36.4MB.

### 유지하는 것 (바뀌지 않음)
- 표준 템플릿 4종(공문서·보고서·계획서·회의록)의 **필드 이름과 산출물 품질**
- `document_plan.v1` 입력 스키마와 도구 인자/출력 JSON 스키마(필요한 최소 호환 키 제외)
- `hwpx_rules.py`의 위계·날짜/요일·금액·잔존 마커·개인정보·빈칸 검수
- `hwpx_check`: `structure`·`official`·자체 규칙 결과 구조
- `HWPX_WRITE_TOOLS` 승인 카드 1장 정책(세션·영구 허용 없음), 허용 폴더 밖 쓰기 차단, 원본 덮어쓰기 금지·`이름 (1).hwpx` 비켜 저장, 채우지 못한 칸 있으면 저장 차단(엄격 모드), `.hwp`는 입력으로만 읽기(1차 A안), 파일 삭제 안 함.

---

## 2. 목표 아키텍처 (A안)

```
tools/hwpx.py
  └─ core/hwpx_engine.py   ← 기존 공개 함수 시그니처 유지, 순수 파이썬 검증·정책·원자적 저장 담당
       └─ core/kordoc_client.py  ← 지연 기동 상주 JSON-line 워커 클라이언트(타임아웃·재시작·종료 정리)
            └─ subprocess(create_no_window)
                 node.exe  _internal/kordoc/node.exe
                 kordoc_broccoli.mjs  ← Broccoli 전용 엔트리(허용 op만: parse/fill/lint/generate/convert/validate/patch)
                    └─ kordoc 내부 리프 모듈 + JSZip/cfb 등 번들된 JS (외부 node_modules 불필요)
```

### 결정 사항
- **D-K9. 상주 워커 프로토콜(JSON lines, stdin/stdout)**: 매 호출 `node` 콜드 스타트 비용을 없앤다. 앱 종료 시 `atexit`과 lifespan 종료에서 워커를 종료한다. 요청별 타임아웃, 비정상 종료 시 1회 재기동, `cwd`는 전용 임시 폴더, 환경변수 `KORDOC_OFFLINE=1`(모델 다운로드·외부 통신 차단), `shell=True` 금지.
- **D-K10. 커스텀 번들 엔트리는 `src/index.ts` 배럴을 쓰지 않는다.** 배럴은 `parse`를 통해 PDF·OCR·렌더까지 정적 import한다. 아래 리프 모듈만 직접 import한다(구현 시 정확한 심볼 재확인):
  - `hwpx/parser.ts`(HWPX 읽기), `hwp5/parser`·`hwp5/to-hwpx`(HWP 읽기·변환), `hwpml`(읽기), `form/filler-hwpx.ts`(`fillHwpx`), `form/recognize.ts`(`extractFormFields`), `hwpx/generator.ts`(`markdownToHwpx`), `validate.ts`(`validateHwpx`), `hwpx/lint-suite.ts`·`hwpx/gongmun-lint.ts`·`hwpx/munche-lint.ts` 등 검수, `roundtrip/patcher.ts`·`roundtrip/session.ts`(`patchHwpxBlocks`), `detect.ts`.
  - 제외: `pdf/**`(수식 OCR·PDF 파서·`line-detector`/`table-grid`/`cell-text` 포함), `ocr/**`, `image/**`, `render/**`, `print/**`, `qr.ts`, `redact*`, `mcp*`, `cli*`, `serve/**`, `watch.ts`, `hwpx/to-hwp.ts`(A+에서만 별도 추가).
- **D-K11. 선택 의존성 제거 확인을 빌드 게이트로 강제**: 최종 번들 문자열/모듈 스캔에서 `pix2text`, `formula-ocr`, `formulaOcr`, `onnxruntime`, `sharp`, `@hyzyla`, `pdfium`, `libheif`, `hayro`, `@rhwp`(A안), `zxing`, `schift` 등이 없어야 한다(주석·타입 선언 포함 잔재 제거). 테스트는 `--omit=optional` 환경과 동일하게 번들만으로 실행되어야 한다.

---

## 3. A안 / A+안 / B안 비교

### 실측 기준값 (이번 조사)
| 항목 | 실측값 |
|------|--------|
| `node.exe` Windows x64, Node 24 LTS `v24.24.0` | **91,081,032 bytes (86.9 MiB)** |
| `node.exe` Windows x64, Node 26 LTS `v26.15.0` | 99,895,112 bytes (95.3 MiB) |
| kordoc npm 설치본(필수 의존성 포함, optional 제외) | **58.6 MiB** (그중 kordoc `dist` 37.2 MiB, `.map` 21.1 MiB) |
| B안 풀옵션 설치본(optional 포함) | **421.2 MiB** (onnxruntime-node 294 MiB, @rhwp/core 33.4 MiB, @img/sharp-win32-x64 19.1 MiB, @hyzyla/pdfium 10.7 MiB 등) |
| B안 Windows x64만 남겼을 때 | onnx win32-x64 65.4 MiB, sharp-win32-x64 19.1 MiB, pdfium 10.7 MiB, zxing-wasm 3.4 MiB |
| 기존 엔진 제거분 | `hwpx` 6.3 MB + `hwpx_automation` 4.5 MB + `lxml` 6.9 MB ≈ **17.7 MB** |

### 비교표
| 구분 | **A안 (권장)** | **A+안 (선택)** | **B안 (보류)** |
|------|----------------|-----------------|----------------|
| 구성 | Node 24 LTS `node.exe` + HWP/HWPX 커스텀 kordoc 번들 | A + `@rhwp/core@0.9.2`(MIT) | A+ + 스캔 OCR(`onnxruntime-node`·`@hyzyla/pdfium`·`sharp`·모델 런타임 다운로드/오프라인 동봉) + 필요 시 PDF 표 감지 검토 |
| 법적 위험 | **0 목표**: Pix2Text/AGPL·veraPDF GPL·PDF/OCR·LGPL·비상업 모델 코드 전부 번들에서 제외. MIT/Apache/BSD/Unicode 계열만 | A와 동일 + `@rhwp/core` MIT(내부 notices 동봉) | **보류 사유**: `sharp` → libvips **LGPL-3.0-or-later**. 독점 배포 시 동적 DLL 분리·LGPL 고지·소스 제공/재링크 요건 설계 및 법률 검토 필요. PDFium BSD 고지, ONNX Runtime MIT 고지, PP-OCRv5 Apache-2.0 모델 고지 추가 |
| 기능 | HWPX 읽기·검수·양식 채우기·문서 생성·HWP 읽기/`hwpx` 변환, 누름틀·표·마커 채우기 | A + `.hwp` 직접 저장(`hwpxToHwp`, worker 스레드 타임아웃) | A+ + 이미지/스캔 PDF 로컬 OCR, (검토 시) PDF 표 감지·렌더 |
| 원시 용량 (추정) | `node.exe` 86.9 MiB + 커스텀 번들 **약 8~14 MiB**(PDF/OCR/CLI/MCP·`.map` 제거 후, 구현 시 실측) − 기존 17.7 MB → 순증 약 78~84 MiB | A + `@rhwp/core` **33.4 MiB**(wasm 27.9 MiB) → 순증 약 111~117 MiB | Windows x64 전용으로 줄여도 원시 약 270~290 MiB(의존성 약 190 + node 86.9), OCR 모델 별도(런타임 다운로드 또는 오프라인 동봉 시 수십 MB) |
| Setup 압축 후 | 압축률에 따라 대략 **+30~45 MB** (기존 36.4 MB → 대략 65~80 MB선, 빌드 실측 필요) | A 대비 대략 +15~20 MB 추가(대략 80~100 MB선, 빌드 실측) | 대략 +120~170 MB 이상(별도 실측 필요) |
| 장점 | 의존성·법적 검토·번들 크기 최소, 브로콜리 현재 기능(`.hwpx` 쓰기) 전부 커버, Node 미설치 PC 동작 | `.hwp` 저장 요구가 생길 때 MIT 의존성 하나만 추가. A안과 같은 파이프라인 | 오프라인 OCR로 스캔 문서 판독 가능 |
| 단점 | `.hwp` 직접 저장 불가(현재 스킬도 "하지 않는 것"으로 명시) | 번들·고지·테스트 +1, `.hwp` 변환 품질/손실 보고 검증 필요 | 용량·고지·LGPL 컴플라이언스·법률 검토·테스트 부담 큼. 현 브로콜리 도구 범위 밖 |
| 판단 | **채택** | 후속 선택(요청 시) | **보류**(법적 승인 전 미포함) |

> 정확한 Setup 크기는 실제 `build.ps1 -Installer` 후 측정해 보고한다. 위 압축 후 수치는 계획용 추정치다.

---

## 4. 법적·라이선스 전수 검토

### 4.1 kordoc 본체
- `LICENSE` = **MIT**, `package.json` `"license": "MIT"` (Copyright 2026 chrisryugj).
- ⚠ 저장소 내부 `docs/security-review.md`, `scripts/check-licenses.mjs` 주석에 "Apache-2.0"으로 적힌 자기모순이 있으나, 실제 라이선스 파일·npm 메타데이터·동봉 `sdk/python/LICENSE`는 모두 MIT. **MIT 원문을 기준으로 고지**하고, 업스트림 문서 오류는 우리 감사 문서에 기록.
- 고정: `kordoc@4.25.93`, git `26eddef369898739cb93857780897bbfaed2d281`, npm tarball integrity `sha512-kA2oJzpLqQQcntwakXSlbOEA6cdMCfXc2uID6mYaw5rFAcUhKXS8M8lZsxxcPG500aS2uo0yOhMQjQrTmU0kDg==`(manifest에 전체 기록).
- kordoc의 숨은 COM/한컴 자동화는 없음(한/글 COM 미사용). 런타임 네트워크는 `KORDOC_OFFLINE=1`로 차단.

### 4.2 A안에 실제로 포함되는 의존성 (전수 검사 결과)
- `package-lock.json` 기준 비개발·비선택 필수 의존성 **117개 전부** MIT·ISC·Apache-2.0·BSD·Zlib·Python-2.0 등 허용 계열, **GPL/AGPL 0건**.
- 주의 항목:
  - `jszip` — `MIT OR GPL-3.0-or-later` 듀얼 → **MIT 선택**을 고지·SBOM에 명시.
  - `pako` — `MIT AND Zlib` (둘 다 허용, 고지 포함).
  - `cfb`·`crc-32`·`adler-32` — Apache-2.0 (SheetJS), 고지 포함.
  - `markdown-it`·`linkify-it`·`uc.micro`·`entities` — MIT.
  - `@modelcontextprotocol/sdk`·`commander`·`zod` 등 CLI/MCP용 의존성 — A 커스텀 번들에서는 CLI/MCP 엔트리를 빌드하지 않아 그래프에서 제외(실제 최종 번들 기준 SBOM 재생성).
  - `src/xml/xml-flat-wasm.ts`에 base64로 실리는 `rust/xml-flat` — `quick-xml` MIT, `memchr` Unlicense OR MIT(MIT 선택). `THIRD_PARTY/quick-xml.LICENSE`, `memchr.LICENSE` 포함. Rust 표준 라이브러리 core/alloc(MIT OR Apache-2.0) 포함.
  - `rust/hayro-pdf` 및 `hayro-pdf.wasm` — PDF 전용이라 A안에서 **제외**. 참고로 크레이트 목록은 전부 Apache-2.0/MIT/BSD-3-Clause/Zlib/0BSD/Unicode-3.0 계열(GPL 없음)이지만 PDF 코드 자체를 안 싣는다.
- `NOTICE`의 제3자 저작물 중 A안 번들에 들어가는 것: `claw-hwp`(MIT), `korean-report-hwpx`(MIT), `hwp-auto-docfit`(MIT), `hml-equation-parser`(Apache-2.0), `quick-xml`/`memchr`, `OpenDataLoader`는 PDF 전용이라 제외, `kordoc` 자체. **수식(Pix2Text)·PDF.js·hayro·PDFium·PaddleOCR·libheif·zxing·Schift 관련 코드/파일은 번들에 넣지 않는다.**

### 4.3 반드시 제외·비활성화 (A안)
| 대상 | 라이선스/위험 | 조치 |
|------|---------------|------|
| Pix2Text MFD/MFR 수식 OCR (`src/pdf/formula/**`, `formula-ocr`, CLI `--formula-ocr`, 모델 `pix2text`) | MFD 기반 Ultralytics YOLOv8 **AGPL-3.0** 위험 | 코드·엔트리·CLI 옵션·모델 목록에서 **물리적 제거**. 런타임에도 해당 op 자체가 없음. 빌드 게이트로 문자열/모듈 부재 확인. Pix2Text 고지는 번들에 미포함 사실을 감사 문서에 기록 |
| PDF 계열 전체 (`src/pdf/**`, `hayro-pdf.wasm`, `@hyzyla/pdfium`, PDF.js/OpenDataLoader·`line-detector.ts`·`table-grid.ts`·`cell-text.ts`) | PDF 표 감지 코드 주석에 **veraPDF-wcag-algs (GPLv3+/MPLv2+)** 개념 참고 표기. clean-room 주장이지만 독점 배포 리스크 제거 | PDF 파서·표 감지·수식·PDF OCR를 커스텀 엔트리에서 전부 제외. PDF 기능이 필요해지면 별도 법적 검토 후 진행 |
| `sharp`, `@img/sharp-*` | Apache-2.0 + **LGPL-3.0-or-later** libvips 바이너리 | A/A+ 미포함 |
| `libheif-js` (libheif·libde265) | **LGPL-3.0** (optional peer, 설치 안 함) | 미포함 |
| `onnxruntime-node`·`@huggingface/tokenizers`·`zxing-wasm`·`puppeteer-core` | MIT/Apache지만 OCR·수식·렌더 전용 | A/A+ 미포함 |
| `schift-ko-pii-ax-v1` 모델(인명·주소) | **Schift License v2.0**: 연 매출 1천만 달러 초과 법인 영리 사용 제한(비상업 요소) | 번들·모델 다운로드 경로 모두 미포함 |

### 4.4 A+안 추가분
- `@rhwp/core@0.9.2` — **MIT**, Copyright 2025-2026 Edward Kim. `LICENSE` + `notices/THIRD_PARTY_LICENSES.md`(및 `notices/**` 자산) 동봉. wasm 27.9 MiB 포함 총 33.4 MiB. GPL/AGPL 없음.
- `.hwp` 저장 시 rhwp가 손실 보고(`contentLoss`)를 반환하므로 사용자에게 경고를 표시하고, 원본 보존·새 파일 저장 정책 유지.

### 4.5 B안(보류) 참고
- `sharp@0.35.x` — 래퍼 Apache-2.0, **Windows 바이너리 `@img/sharp-win32-x64` = Apache-2.0 AND LGPL-3.0-or-later**(libvips DLL). 독점 배포자가 LGPL을 준수하려면: 라이선스 고지, 소스 취득 방법 안내, 사용자가 libvips를 교체(재링크)할 수 있는 동적 DLL 구조 유지 등. 법률 검토 전 배포 금지.
- `onnxruntime-node` — MIT (1.31.1 기준), ONNX Runtime 제3자 고지 별도 확인·동봉 필요. 패키지가 전 OS 바이너리를 담아 294 MiB이므로 Windows x64만 남기는 패키징 필요(동작 검증 필수).
- `@hyzyla/pdfium` — MIT 패키지이나 내부 PDFium은 BSD-3-Clause 및 다수 제3자 고지 → 고지 동봉 필요.
- `zxing-wasm` — MIT + zxing-cpp Apache-2.0.
- OCR 모델 PP-OCRv5·필기 모델 — Apache-2.0 표기(모델 저장소 라이선스 재확인), 모델 파일은 런타임 다운로드/오프라인 동봉 별도.
- `schift` 모델은 B안에서도 제외.

### 4.6 고지·라이선스 산출물 변경
- **추가**: `licenses/kordoc/LICENSE`(MIT), `licenses/kordoc/NOTICE`(업스트림 원문 보존), `licenses/kordoc/THIRD_PARTY/`(A안에 해당하는 파일: `apache-2.0.LICENSE`, `claw-hwp.LICENSE`, `hml-equation-parser.LICENSE`, `korean-report-hwpx.LICENSE`, `quick-xml.LICENSE`, `memchr.LICENSE`, `hwp-auto-docfit.LICENSE`), `licenses/kordoc/AUDIT.md`(포함/제외 컴포넌트·버전·해시·제외 사유), `licenses/kordoc/npm/<pkg>/LICENSE`(실제 번들된 JS 의존성 원문), `licenses/node/LICENSE`(Node.js 공식 LICENSE — V8/OpenSSL/ICU 등 포함).
- **업스트림 누락 보완**: kordoc `NOTICE`가 `THIRD_PARTY/hwp-auto-docfit.LICENSE`를 참조하지만 저장소에 파일이 없음. 업스트림 원본 저장소에서 MIT 라이선스 원문을 확보해 `THIRD_PARTY/`에 포함하고, 불가능하면 해당 절이 참조하는 규칙(`gongmun-lint` 등)에 대한 저작권 고지를 MIT 원문 형식으로 복원. 업스트림에 환류(이슈) 제안.
- **한글과컴퓨터 공개 문서 문구**: 기존 `python-hwpx` NOTICE에 있던 “본 제품은 한글과컴퓨터의 ᄒᆞᆫ글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.” 문구를 새 `THIRD_PARTY_NOTICES.md` 한글 엔진 절에 유지(포맷 문서 참고 고지).
- **제거**: `licenses/python/python-hwpx/`, `licenses/python/python-hwpx-automation/`, `licenses/python/lxml/` 삭제. `THIRD_PARTY_NOTICES.md`의 옛 3절 교체, `licenses/README.md` 갱신. `pyproject.toml`·`uv.lock`·`packaging/broccoli.spec`·`tests/test_packaging.py`·`tests/test_audit_fixes.py`의 옛 참조 제거/갱신.
- **자동 게이트**: `scripts/audit_kordoc_bundle.py` — (1) npm/번들 라이선스 허용목록(MIT/ISC/Apache-2.0/BSD/0BSD/Zlib/Unicode-3.0/Unlicense/Python-2.0) 위반 시 실패, (2) 금지 식별자(`pix2text`, `formula`, `onnxruntime`, `sharp`, `pdfium`, `hayro`, `libheif`, `@rhwp`(A안), `zxing`, `schift`, `verapdf`) 스캔, (3) `node.exe` SHA-256·kordoc 버전·커밋 manifest 확인.

---

## 5. 템플릿 4종 호환 전략

### 현황 (실측)
- 우리 템플릿 4종은 kordoc으로 **정상 파싱·구조 검증 통과**(각 14~18 blocks, warnings 0; `validateHwpx` 통과).
- 그러나 `fillHwpx`는 `{{제목}}`·`{{수신}}` 같은 자체 마커를 인식하지 못함(`fill --dry-run` 결과 `targets: []`, `unmatched: ["제목","수신"]`). 누름틀/라벨/표 셀 중심 폼 필러이기 때문.

### 선택지 비교
| 방식 | 장점 | 단점 |
|------|------|------|
| **① 누름틀(HWPX form field)로 변환** | kordoc `fillHwpx`가 네이티브로 처리(분리 run·자리표시 제거·서식 보존 검증됨). 한컴 표준 양식과 동일 구조라 임의의 받은 양식 채우기 품질도 올라감. 마커 텍스트 잔존/검수 문제 감소 | 템플릿 4종 재작성/변환 필요(필드 이름 유지). kordoc 자체는 누름틀 "생성" API를 제공하지 않으므로 1회 변환 스크립트(순수 Python zip/XML 또는 기존 엔진을 빌드 타임에만 사용 후 제거) 필요. 기존 `{{마커}}` 양식 호환은 별도 유지 필요 |
| **② `{{마커}}` 유지 + kordoc 어댑터** | 템플릿 바이너리·문서·테스트 계약 그대로. 변환 리스크 없음 | `{{마커}}` 스캔·치환을 직접 구현해야 함. 문단 `patchHwpxBlocks` 평문 치환은 인라인 서식(굵게 등) 보존 확인 필요, 셀·표는 셀 편집으로 처리 가능. run이 쪼개진 마커·중첩표·문단 전체 교체 엣지케이스 직접 검증 부담. 받은 양식의 누름틀 자동 인식 장점은 별도로 살려야 함 |

### 권장안: **하이브리드(① + ②)**
1. **표준 템플릿 4종은 누름틀로 1회 변환**해 `skills_bundled/hwpx-docs/templates/*.hwpx` 정적 자산으로 커밋한다. 필드 이름은 기존 마커와 동일(`제목`, `수신`, `대항목1` …). 변환 결과는 kordoc `extractFormFields`/`fillHwpx`로 4종 모두 채움·검수 통과를 테스트로 고정한다. `scripts/build_hwpx_templates.py`는 옛 엔진 의존을 제거하고 “템플릿 검증/필드 목록 덤프” 스크립트로 대체하거나, 1회 변환 스크립트로 대체한다.
2. **`hwpx_read`는 `extractFormFields`(누름틀·라벨·표 빈칸) + `{{마커}}` 스캔을 모두 반환**하고, 기존 `markers` 키에는 두 출처의 필드 이름을 합쳐 하위 호환한다.
3. **`hwpx_fill` 우선순위**: (1) kordoc 누름틀/폼 필드 `fillHwpx` → (2) `{{마커}}` 어댑터(kordoc 파싱 블록/셀 매핑 + `patchHwpxBlocks` 또는 안전한 XML 텍스트 스플라이스; 굵게 등 run 서식 보존 회귀 테스트 필수) → (3) 기존 표 라벨/좌표(`cells`) 채우기. 채우지 못한 항목이 있으면 기존처럼 `blocked=true`·미해결 목록 반환(엄격 모드), `allow_partial`만 예외.
4. 스킬 문서 `hwpx-docs.md`의 필드 이름 목록은 유지하되 “표준 템플릿은 누름틀 기반, 받은 양식은 누름틀·표 빈칸·`{{마커}}` 모두 인식”으로 문구만 갱신.

---

## 6. 엔진 어댑터 매핑 (기존 함수 → kordoc)

| 기존 `hwpx_engine.py` 기능 | kordoc 대응 | 비고 |
|----------------------------|-------------|------|
| 구조 읽기·마커·표 추출 (`read_structure` 등) | `parseHwpx`/HWP5 parser 리프 모듈 + `extractFormFields` + 자체 `{{마커}}` 스캐너 | 출력 JSON 스키마 유지. 빈 칸/마커/표 좌표 동일 의미 |
| 양식 채우기·미리보기 (`fill`, `preview_fill`) | `fillHwpx` (누름틀·라벨·표) + 마커 어댑터 | 엄격 모드·partial·원본 보존 유지 |
| Markdown/문서계획 생성 (`create_from_markdown`, `document_plan.v1`, 템플릿 생성) | `markdownToHwpx`(테마·공문 프리셋) + 템플릿 채우기 | `document_plan.v1` → Markdown/프리셋 변환 어댑터. 기존 테스트 픽스처로 결과 구조 검증 |
| 구조 검증 (`validate_package`, `HwpxDocument.validate`) | `validateHwpx` + ZIP/필수 파트 자체 점검 | `HwpxError(kind=...)` 매핑 유지 |
| 공문 공식 검수 (`official_lint`) | `runLintSuite`·`lintGongmunText`·`lintMuncheText` + 기존 `hwpx_rules.py` | 기존 check 항목 id/결과 형식 유지. kordoc 검수 항목 매핑표 작성, 누락 항목은 자체 규칙으로 보완 |
| `.hwp` 읽기/`hwpx` 변환 (`convert_hwp_to_hwpx`) | `hwpToHwpx` (HWP5→HWPX) | 원본 불변·임시 폴더·새 파일만 저장. 기존 “실험적” 안내는 결과 품질 테스트 후 조정 |
| `.hwp` 직접 저장 | A안: 미지원. A+안: `hwpxToHwp`(`@rhwp/core`, worker 옵션 + timeout) | A안 스킬 문구 유지: `.hwp` 쓰기는 하지 않음 |
| 채우기 입력 `.hwp` 거부 | 동일 | 정책·스킬 유지 |

- **문서계획·검수 결과 호환**: 기존 `test_m5_3_hwpx.py`(40여 건)를 기준선으로 두고, 엔진 교체 후 기대값이 달라지는 부분은 “kordoc이 더 정확/새 규칙”인지 근거를 확인한 뒤 테스트를 갱신한다. 단순 회귀(원본 덮어쓰기, 승인, 허용 폴더, 채운 칸 수, 미해결 차단)는 **반드시 그대로 통과**해야 한다.

---

## 7. 패키징·런타임 내장 (Node 미설치 PC)

### 빌드 파이프라인
1. `scripts/build_kordoc_bundle.py` (또는 ps1):
   - Node 24 LTS Windows x64 `node.exe`를 고정 버전·공식 SHA-256로 내려받아 캐시(예: `v24.24.0`, 91,081,032 bytes). 빌드 산출물에 `node.exe`만 포함(공식 라이선스 파일 동봉).
   - `kordoc@4.25.93` 소스를 고정 커밋/무결성으로 준비 → Broccoli 패치 적용(PDF/수식/OCR 제외 엔트리, 불필요 공지 정리) → `esbuild`로 `kordoc_broccoli.mjs` 생성(단일 파일, `.map` 없음, minify 옵션은 스택트레이스 가독성 고려).
   - 결과 폴더 `build/kordoc-bundle/`: `node.exe`, `kordoc_broccoli.mjs`, `kordoc_worker.mjs`, `manifest.json`(kordoc 버전/커밋/무결성, node 버전·SHA-256, 번들 SHA-256, 포함 의존성 목록). 라이선스 파일은 `licenses/`로 복사.
   - `scripts/audit_kordoc_bundle.py` 통과 시에만 빌드 진행.
2. `packaging/broccoli.spec`:
   - `hwpx_automation`·`hwpx` `collect_all` 제거, `lxml` 관련 데이터/숨은 모듈 잔재 제거(다른 패키지가 요구하지 않는지 확인).
   - `kordoc-bundle/`을 `_internal/kordoc/`로 데이터/바이너리 추가. PyInstaller가 `node.exe`를 분석/변형하지 않도록 `datas`(또는 binaries 적절히)로 배치.
   - `packaging/installer.iss`는 기존 dist 폴더 압축 방식을 그대로 사용(별도 설치 스크립트 불필요).
3. 앱 런타임:
   - `kordoc_client.py`: 실행 경로 `sys._MEIPASS`/`__file__` 기준 `_internal/kordoc/node.exe` 탐색, 개발 모드에서는 `build/kordoc-bundle` 또는 `KORDOC_NODE`/`KORDOC_BUNDLE` 환경변수 허용.
   - 워커는 `CREATE_NO_WINDOW`로 기동(콘솔 창 없음), `KORDOC_OFFLINE=1`, 작업별 임시 폴더 사용, 요청 타임아웃(예: 읽기 30초, 변환 120초 — 대형 문서 테스트로 조정), 종료 시 프로세스 정리. `doctor`/상태 API에 kordoc 버전·노드 버전·번들 해시 표시 추가.
   - 오류 처리: node/번들 누락·손상 시 기존 `HwpxError`의 permanent로 한국어 안내, 앱 전체는 계속 동작.
   - Windows 코드 서명/백신 오탐: 내장 `node.exe`는 공식 바이너리 그대로 사용(변형·UPX 금지), 해시 manifest 기록.

### 예상 설치 용량 (A안)
- 기존 구성에서 약 17.7 MB 제거 + `node.exe` 86.9 MiB + 커스텀 번들(예상 8~14 MiB) 추가.
- Setup.exe는 Inno Setup LZMA2 압축으로 기존 36.4 MB에서 대략 65~80 MB선으로 예상(빌드 후 실측 보고). A+안은 추가 33.4 MiB 원시 + 고지 자산으로 대략 80~100 MB선 예상.

---

## 8. 구현 단계 (kordoc 단독)

| 단계 | 내용 | 완료 기준 |
|------|------|-----------|
| **K0. 스파이크** | 고정 소스에서 커스텀 엔트리 빌드 성공 여부, 번들 크기 실측, 금지 문자열 0건 확인. 템플릿 4종 누름틀 변환·`fillHwpx` 채움 PoC, `patchHwpxBlocks` 마커 치환 서식 보존 확인 | 빌드·채움·검증 로그와 실측 크기 확보, Go/No-Go |
| **K1. 번들·게이트** | `build_kordoc_bundle.py`, `audit_kordoc_bundle.py`, manifest, node.exe SHA 검증, licenses/ 산출물 생성 기능 | 깨끗한 폴더에서 번들 재현 빌드 + 감사 통과 |
| **K2. 워커·어댑터** | `kordoc_worker.mjs`, `kordoc_client.py`, `hwpx_engine.py` 재작성(기존 함수 시그니처), 검수 매핑. `hwpx_rules.py` 유지 | 기존 `test_m5_3_hwpx.py` 호환 테스트 통과(갱신 사유 문서화) |
| **K3. 템플릿·스킬** | 템플릿 4종 누름틀 전환, 마커 어댑터, `hwpx-docs` 스킬 문구 갱신, `build_hwpx_templates.py` 정리 | 4종 생성·채움·검수·마커 양식 회귀 통과 |
| **K4. 의존성·고지 제거/추가** | `pyproject.toml`·`uv.lock`에서 `python-hwpx-automation`·`python-hwpx`·`lxml` 제거, 옛 licenses 삭제, `THIRD_PARTY_NOTICES.md`·`licenses/README.md` 갱신, packaging 테스트 갱신 | `uv sync` 청정, 라이선스 파일 존재·내용 테스트 통과 |
| **K5. 패키징·검증** | `broccoli.spec`·`installer.iss`, 빌드 후 Node 미설치 환경(PATH에서 node 제거) 실사용 5종 도구·Setup 설치 검증, 크기 측정 | 빌드된 Broccoli.exe/Setup.exe로 5개 도구 스모크 통과 + 최종 보고 |
| **K6. (선택) A+** | `@rhwp/core` 추가, `.hwp` 저장 도구/정책 검토, notices | 별도 승인 후 |

---

## 9. 테스트 계획
- 기존 `tests/test_m5_3_hwpx.py` 전체(템플릿 4종, 엄격 채우기, `blocked`, `allow_partial`, 원본 보존, 문서계획, 구조/공문 검수, `.hwp` 변환 등)를 새 엔진 기준으로 통과·갱신.
- 추가: 누름틀 채우기, `{{마커}}` 하이브리드 채우기(문단·표 셀·분리 run), 손상 HWPX 오류 매핑, 대용량 문서 타임아웃, 워커 비정상 종료 후 1회 재기동.
- 정책 회귀: `HWPX_WRITE_TOOLS` 승인 카드 1장·허용 폴더 밖 차단·원본 덮어쓰기 금지·`allow_partial` 규칙 불변.
- 라이선스/번들 게이트: 금지 문자열·모듈 0건, 라이선스 허용목록, manifest 해시, 패키징 테스트가 새 경로(`_internal/kordoc/node.exe`, `licenses/kordoc/...`) 확인.
- 오프라인: `KORDOC_OFFLINE=1`에서 모든 도구 실행, 네트워크 호출 없음.
- Node 미설치 검증: PATH에서 Node 제거한 계정/VM 또는 `PATH`에서 node 디렉터리 제외 후 설치형 앱으로 5개 도구 실행.
- 최종: 전체 pytest → `build.ps1 -Installer` → 빌드 EXE 스모크 테스트 → Setup/EXE/portable 크기·시각 보고.

---

## 10. `plan-ux-5.md`와의 통합 진행 순서

권장 순서:

| 순서 | 작업 | 이유 |
|------|------|------|
| 0 | **kordoc 스파이크(K0) 병렬 착수** | 법적/빌드 리스크가 가장 큰 작업이라 조기 Go/No-Go 필요. 코드 병합은 뒤에 |
| 1 | **UX 1**: 업데이트 주소 `KIMROTT/bro_coli`·앱 정보 화면 정리 | 작고 독립적, 체감 효과 큼 |
| 2 | **UX 3**: 승인 UX 개선 — 버튼 재구성 + **승인 배지 칩 병합** + **세션 자동 허용 광범위화**(읽기 전용 셸 전체·허용 폴더 파일 수정 전체) | 정책·테스트 민감. 먼저 안정화 |
| 3 | **UX 4**: 살아 있는 로딩 모션·경과 표시 | runner 이벤트(`step_start`) 추가, 독립적 |
| 4 | **UX 5**: 대기열(Queue) | 입력·run 수명주기 변경, UX 마지막 기능 |
| 5 | **kordoc A안 교체(K1~K5)** | 큰 변경이므로 UX 변경과 분리된 단계·브랜치에서 진행. A+는 후속 |
| 6 | **UX 2**: 타이틀바 DWM 정리 | Windows 실물 창 수동 검증이 필요해 마지막 |
| 7 | 전체 테스트 + 최종 재빌드(EXE·Setup) + 실사용 체크리스트 | 한 번에 통합 검증 |

- 1~4(UX)만 먼저 완료해 재빌드할지, 5(kordoc)까지 묶어 한 번에 재빌드할지는 승인 시 선택한다. 권장은 **UX 단계 완료 시 중간 빌드 1회**, kordoc 반영 후 최종 빌드 1회(타이틀바 포함).

---

## 11. 승인 시 확인할 결정
1. **A안 채택 + A+안 후속 선택 + B안 보류**로 진행해도 되는지 (권장: 예).
2. **템플릿 4종 하이브리드 전환**(누름틀 정적 자산 + 마커 어댑터 유지)으로 진행해도 되는지 (권장: 예).
3. **법적 보수적 범위**: PDF/수식/OCR 코드를 아예 번들에서 제외하고, PDF 표 감지(veraPDF 개념 표기)도 1차에서 제외해도 되는지 (권장: 예 — PDF 기능은 필요 시 별도 검토).
4. `hwp-auto-docfit.LICENSE` 업스트림 누락은 원본 저장소 MIT 원문을 받아 보완하는 것으로 진행.
