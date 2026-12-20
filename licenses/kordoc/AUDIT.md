# kordoc A안 라이선스 감사

- kordoc 4.25.93 (고정 커밋 26eddef369898739cb93857780897bbfaed2d281) — MIT (Copyright 2026 chrisryugj)
  - 업스트림 저장소 docs/security-review.md 에 Apache-2.0 표기가 있으나 LICENSE·package.json·npm 메타데이터는 MIT 이므로 MIT 원문 기준 고지.
  - HWP/HWPX 핵심만 Broccoli 커스텀 엔트리로 esbuild 번들. `.map`·PDF/veraPDF·수식 OCR(Pix2Text)·OCR(onnxruntime-node 등)·sharp/@img(LGPL)·libheif·@rhwp/core·puppeteer-core·zxing·schift 제외.
  - 런타임 의존성: jszip(MIT 선택, MIT OR GPL-3.0-or-later), cfb(Apache-2.0), jszip 전이 의존성 (pako MIT AND Zlib, lie, readable-stream, etc.) — 모두 MIT/ISC/Apache-2.0/BSD/Zlib 계열, GPL/AGPL 0건.
- Node.js 24.24.0 win-x64 공식 바이너리(node.exe) — MIT 및 내장 V8/OpenSSL/ICU 등 고지 포함 (`licenses/node/LICENSE`).
- 한글과컴퓨터 공개 문서(.hwp) 참고 문구 유지(THIRD_PARTY_NOTICES.md).
