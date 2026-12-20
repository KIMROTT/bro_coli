# 제3자 고지 (Third-party notices)

이 앱은 아래 오픈소스·제3자 자료를 사용하거나 원본을 한국어로 번역·각색해 포함합니다.
각 라이선스 원문은 이 문서와 함께 배포되는 `licenses/` 폴더와 각 구성요소의 폴더에 있습니다.
이 앱 자체의 라이선스는 루트의 `LICENSE` 파일(MIT License)입니다.

## 기본 스킬 (기본 번들 43개)

- 원본: **Hermes Agent** (Nous Research) — https://github.com/NousResearch/hermes-agent — **MIT License**, Copyright (c) 2025 Nous Research
  - 사용 방식: 기본 스킬 38개의 한국어 번역·각색 및 일부 참고 문서·스크립트를 브로콜리 도구 이름·데이터 폴더 규칙에 맞게 수정해 포함합니다.
  - 라이선스 전문: `licenses/skills-upstream/hermes-agent-LICENSE.txt` (원 LICENSE 에 포함된 "Third-Party Credentials and Fork Notice" — Nous Research 의 Google OAuth 클라이언트 재사용 금지 — 가 함께 실려 있으며, 이 앱은 해당 자격증명을 포함하지 않습니다.)
- 외부 원저작물을 각색해 포함한 스킬 4종 (모두 MIT License, 원저작물 고지는 각 스킬 본문에도 있음):
  - `architecture-diagram` — Cocoon AI **architecture-diagram-generator** — MIT, Copyright (c) 2025 Cocoon AI — `licenses/skills-upstream/architecture-diagram-generator-LICENSE.txt`
  - `baoyu-infographic` — **baoyu-skills** (JimLiu) — MIT, Copyright (c) 2026 Jim Liu — `licenses/skills-upstream/baoyu-skills-LICENSE.txt`
  - `humanizer` — **blader/humanizer** 2.5.1 — MIT, Copyright (c) 2025 Siqi Chen — `licenses/skills-upstream/humanizer-LICENSE.txt` (Wikipedia "Signs of AI writing" 지침에 기반하며 출처 링크를 표기합니다)
  - `spike` — **get-shit-done** `/gsd-spike` — MIT, Copyright (c) 2025 Lex Christopherson — `licenses/skills-upstream/get-shit-done-LICENSE.txt`
- 자체 제작 스킬 5종: `folder-organizer`, `hwpx-docs`(hangeul-gosu 이식 포함), `expense-report`, `korean-site-auth`, `korean-business-tone` — 브로콜리 자체 제작물입니다.
- 기본 스킬의 동봉 파일 266개(참고 문서·스크립트·샘플·템플릿)에는 GPL·AGPL·비상업 조항이 있는 제3자 코드가 없습니다. 일부 스킬은 실행 시 외부 공개 API(arXiv, OpenStreetMap/Nominatim·Overpass·OSRM, TimeAPI.io, Wayback Machine, Jina Reader 등)를 호출하며, 그 데이터·서비스에는 각 제공자의 약관이 적용됩니다(OpenStreetMap 데이터 © OpenStreetMap contributors, ODbL).

## 글꼴 — 모두 SIL Open Font License 1.1 (원본 무수정)

- **NemoBandeut (네모반듯체)** Regular — Copyright (c) 2026 Lee Heebae (Pear Type Foundry) — `licenses/fonts/OFL-NemoBandeut.txt` (예약 글꼴 이름 `NemoBandeut` / `네모반듯체`, 웹 제공: `web/fonts/`)
- **Paperlogy** 4종(4 Regular·5 Medium·6 SemiBold·7 Bold) — Copyright 2024 The PAPERLOGY Authors — `licenses/fonts/OFL-Paperlogy.txt`
- **PixelKkwakchan13 (픽셀꽉찬체13)** — Copyright 2026 Hajin Yoon — `licenses/fonts/OFL-PixelKkwakchan13.txt`
- 위 라이선스 원문은 앱 배포 폴더의 `licenses/fonts/` 와 `web/fonts/` 양쪽에 있습니다.

## 화면 라이브러리

- **Phosphor Icons** 2.1.1 (subset) — MIT License, Copyright (c) 2023 Phosphor Icons — `licenses/web/phosphor-LICENSE.txt`
- **liquid-glass-js** — MIT License, Copyright (c) 2025 Armagan Amcalar — `licenses/web/liquid-glass-LICENSE.txt`
- **html2canvas** 1.4.1 — MIT License, Copyright (c) 2022 Niklas von Hertzen — `licenses/web/html2canvas-MIT.txt`

## 한글(.hwpx) 문서 처리 (M5-3 · v0.7.0)

- hangeul-gosu (https://github.com/yoorrard/hangeul-gosu) — MIT License, Copyright (c) 2026 유영재 (yoorrard)
  - 사용 방식: 기본 스킬 `hwpx-docs` 의 `gosu/` 폴더에 엔진(`engine/`), 도구(`tools/`), 프리셋(`presets/`), 견본(`samples/`), 규칙·참고 문서(`rules/`, `refs/`, `docs/`), HWPX 기본 서식(`template/`)을 이식해 포함합니다. 브로콜리 연결용 `tools/broccoli_create.py` 를 추가했습니다.
  - 이식 기준: 커밋 658db25, 원본 라이선스 전문은 `licenses/hangeul-gosu/LICENSE.txt` 와 `licenses/hangeul-gosu/README.md`, 번들 폴더의 `skills/hwpx-docs/gosu/LICENSE` 에 있습니다.
  - 라이선스 전문:

```
MIT License

Copyright (c) 2026 유영재 (yoorrard)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Python 패키지

런타임에 포함되는 패키지의 라이선스 원문은 `licenses/python/<패키지>/` 에 패키지 메타데이터의 원문 그대로 들어 있습니다.

- **Apache-2.0** (`licenses/Apache-2.0.txt`): python-multipart, tzdata, opentelemetry-api
- **Apache-2.0 또는 BSD-3-Clause (택일)**: cryptography — `licenses/python/cryptography/`
- **MIT**: FastAPI, pydantic, pydantic_core, annotated-doc, annotated-types, typing-inspection, croniter, MCP SDK(mcp, mcp-types), PyJWT, truststore, bottle, cffi(MIT-0), pythonnet, anyio, h11, attrs, jsonschema, jsonschema-specifications, referencing, rpds-py, setuptools
- **BSD-3-Clause**: Uvicorn, Starlette, sse-starlette, httpx2, httpcore2, pypdf, pywebview, click, idna, python-dateutil, pycparser, lxml
- **v0.7.0 추가 패키지** (hangeul-gosu 엔진·문서 생성용, 원문은 `licenses/python/<패키지>/`): Pillow(HPND), lxml(BSD-3-Clause), numpy(BSD-3-Clause), resvg-py(MIT), qrcode(BSD), olefile(BSD), xlrd(BSD), python-hwpx(Apache-2.0), python-hwpx-automation(Apache-2.0), openpyxl(MIT), xlsxwriter(BSD), et-xmlfile(MIT)
- **BSD (3-clause 계열)**: proxy_tools (2013 Armin Ronacher·2014 Jonathan Tushman — `licenses/python/proxy-tools/LICENSE`)
- **PSF-2.0**: typing_extensions, pywin32 (`licenses/python/pywin32/`, `licenses/python/typing-extensions/`)
- **런타임**: CPython 3.14 — Python Software Foundation License (`licenses/python-runtime/LICENSE-Python-3.14.txt`), OpenSSL 3(libcrypto/libssl) — Apache-2.0 (`licenses/Apache-2.0.txt`), Microsoft Visual C++ 런타임 DLL(VCRUNTIME140) — Microsoft 재배포 가능 목록에 따라 포함
- **빌드 도구(배포물 미포함)**: PyInstaller — 부트로더는 GPLv2+예외 조항이며, 그 예외가 번들 실행 파일을 GPL로 전염시키지 않습니다.


## 한글 문서 엔진 (kordoc 번들)

- **kordoc** 4.25.93 — **MIT**, Copyright 2026 chrisryugj — https://github.com/chrisryugj/kordoc
  - 라이선스·제3자 고지: `licenses/kordoc/LICENSE`, `licenses/kordoc/NOTICE`, `licenses/kordoc/THIRD_PARTY/`
  - 번들된 npm 의존성 라이선스: `licenses/kordoc/npm/`
  - A안에서 제외: PDF/veraPDF, 수식 OCR(Pix2Text/AGPL), OCR(onnxruntime-node 등), sharp/@img(LGPL), libheif-js(LGPL), @rhwp/core, puppeteer-core, zxing-wasm, schift 모델
  - 감사 기록: `licenses/kordoc/AUDIT.md`
- **Node.js** 24.24.0 (win-x64 `node.exe`, 공식 바이너리 무수정) — **MIT** 및 내장 V8/OpenSSL/ICU 고지 — `licenses/node/LICENSE`
- 본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.
