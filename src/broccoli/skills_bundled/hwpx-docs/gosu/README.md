# hangeul-gosu (브로콜리 동봉본)

한컴오피스 없이 한글(.hwpx) 문서를 짓고 채우고 검수하는 조판 엔진·도구 묶음입니다.

- 원본: https://github.com/yoorrard/hangeul-gosu (commit 658db25)
- 라이선스: MIT License, Copyright (c) 2026 유영재 (yoorrard) — `LICENSE` 참고
- 브로콜리에서는 기본 스킬 `hwpx-docs` 의 `gosu/` 폴더에 동봉되며, `hwpx_create` 의 template·markdown·plan 모드와 `references/gosu.md` 의 절차에서 씁니다.

포함한 것: `engine/`, `tools/`(fill_form·check_all·check_*·lint_*·extract·like·dumptext·hwp2hwpx·render·utf8io·broccoli_create 등), `presets/`, `samples/`, `refs/`, `rules/`, `docs/engine.md`·`spec.md`·`parts.md`, `template/`, `templates/`, `UPSTREAM_SKILL.md`.

제외한 것: 업스트림 설치 스크립트(install.*), 쪽 렌더러 내려받기(setup_renderer.*), MCP 서버·자체 시험 스크립트, 문서 그림(docs/images), `.claude-plugin`·`.github` 등 저장소 운영 파일.

브로콜리 쪽에서 새로 추가한 파일: `tools/broccoli_create.py` (브로콜리 `hwpx_create` 호환 다리).
