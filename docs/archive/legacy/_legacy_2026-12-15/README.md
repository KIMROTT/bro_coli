# _legacy_2026-12-15 — 폐기된 이전 설계 (참고 금지)

2026-12-15 1차 인터뷰·설계 라운드의 산출물이다. "PC 설치형 BYOK 앱 + 대화/링크 요약 + 아침 브리핑" 방향으로
작성됐고, 마스터 설계서(HERMES KR — PC 도구·승인·스킬·기억·SOUL 중심)가 채택되면서 폐기했다.

- **현행 기준 문서**: `docs/00-master-spec-v1.1.md`
- **원문 v1.0**: `docs/00-master-spec.md`

## 들어 있는 것

| 파일 | 내용 |
|---|---|
| `00-interview-decisions.md` | 1차 인터뷰 확정 사항 18개 |
| `01-architecture.md` | 서버 없는 PC 앱 아키텍처 초안 |
| `02-folder-structure.md` | 폴더 구조 초안 |
| `03-db-schema.md` | SQLite 스키마 해설 초안 |
| `04-api-contract.md` | 로컬 API 계약 초안 |
| `05-state-machine-and-policy.md` | 상태 머신·정책표 초안 |
| `migrations/0001_init.sql` | 위 초안의 초기 스키마 DDL(SQLite에서 실행 검증됨) |

> 이 폴더의 내용은 구현 판단의 근거로 쓰지 않는다. 참고용으로만 남겨 둔다.
