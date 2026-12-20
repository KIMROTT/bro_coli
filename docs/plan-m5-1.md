# M5-1 계획서 — 차별화 1단계: 윈도우 폴더 정리 비서 (안전한 이동 도구 · 승인 1장 · 실행 취소 · 기본 스킬)

- **상태**: 승인 완료 (2026-12-17, D1~D12 모두 A안) — 구현 진행 중
- **기준선**: 커밋 `a542b30` (M4-15) · 전체 테스트 **463 passed** · DB 스키마 **v10** · 사용자 설정 키 **119개** · 기본 스킬 **38개**(번들 v4) · 내장 도구 **13종**
- **요청 범위**:
  1. **안전한 폴더·이동 내장 도구** — `shell_exec`(PowerShell/cmd)를 부르지 않고 허용 폴더 안에서만 동작하는 `fs_mkdir` · `fs_move` · `fs_batch_move`(+ 계획용 읽기 전용 `fs_plan_organize`).
  2. **한 번에 승인 + 되돌리기 안전장치** — 파일 20개를 옮겨도 승인 카드는 **1장**(폴더별 개수·주요 파일 미리보기 포함). 이름 충돌 시 **덮어쓰기 금지**(번호 붙이기 또는 건너뛰기). 정리 후 **실행 취소(되돌리기)**.
  3. **삭제는 자동 정리에 포함하지 않음** — 이동·분류 중심. 정말 필요하면 기존 `fs_delete`의 별도 승인 카드.
  4. **기본 스킬 추가** — 다운로드·바탕화면·문서 폴더를 확장자·날짜별로 스캔 → 계획 보고 → 일괄 정리하는 한국어 기본 스킬(`folder-organizer`, 표시 이름 "폴더 정리 비서")을 번들에 추가.
- **이번 작업에서 하지 않는 것**: 파일 삭제 자동화·휴지통 비우기, 중복 파일 내용 비교, 예약(cron) 자동 정리, 클라우드 동기화 폴더 특수 처리, EXE 재포장·배포용 글꼴·설치 파일(계속 보류), 기존 119개 설정 키의 의미 변경.

---

## 0. 한눈에 보는 결론 (A안 권장)

- **도구 4종 추가(13 → 17종)**: `fs_mkdir` · `fs_move` · `fs_batch_move` · `fs_plan_organize`(읽기 전용). 모두 기존 `fs.resolve_path`를 써서 **허용 폴더 밖 경로는 `policy` 오류로 거부**하고, `shell_exec`을 전혀 쓰지 않는다.
- **승인 1장**: `fs_batch_move`는 호출 1번 = 도구 1개 = **승인 카드 1장**. 기존 `ToolSpec.preview(args, ctx)` 훅으로 "폴더별 개수 + 대표 파일 5개 + 충돌 N건 + 건너뜀 N개 + 용량 합계"를 카드에 그린다. **실행기(runner) 구조 변경 없음** — 승인 카드 루프는 이미 도구 호출 단위다.
- **충돌 시 절대 덮어쓰지 않음**: 기본 `rename`(`이름 (1).ext` 첫 빈 번호), 선택 `skip`, `fail`(충돌이 1건이라도 있으면 **아무것도 옮기지 않음**). `overwrite` 옵션은 만들지 않는다.
- **실행 취소**: 새 테이블 `move_batches` · `move_ops`(스키마 v10 → **v11**)에 "무엇을 어디로 옮겼는지"만 기록(파일 복사 없음 → 용량 0, 빠름). 채팅의 그 턴 아래에 **"정리한 파일 N개 되돌리기"** 버튼(`POST /api/runs/{id}/undo-moves`). 원래 자리에 같은 이름이 새로 생겼으면 덮어쓰지 않고 실패로 보고.
- **삭제 없음**: 새 도구 어디에도 삭제 옵션이 없고, `fs_plan_organize`는 삭제 후보를 제안하지 않는다. 정리가 필요하면 기존 `fs_delete` — 자율 모드에서도 항상 승인 카드가 뜨는 도구 그대로.
- **정책 등급**: `fs_mkdir`·`fs_move`·`fs_batch_move` = `WRITE_TOOLS`(승인 모드 카드 1장 / 자율 모드 자동 허용 / 읽기 전용 모드 거부). `fs_plan_organize` = `READ_TOOLS`(승인 없음). 보호 파일(`SOUL.md`·`MEMORY.md`·DB·`skills/*.md` 등)·허용 폴더 루트 자체·자기 하위로의 이동은 **모든 모드에서 하드 거부**.
- **설정 키 0개 추가**: 충돌 정책·분류 방식은 도구 인자로, 상한(이동 300개·스캔 5,000개)은 코드 상수. **119키 유지** → 키 파티션 테스트 변화 없음.
- **기본 스킬 1개 추가**: `folder-organizer` → 번들 **39개**, 매니페스트 **v5**(동봉 파일 82개는 그대로). 기존 사용자 데이터에도 다음 시작 때 자동 시드(무수정 기본 스킬만).

### 결정 요약 (D1~D12)

| 번호 | 결정 | A안 (권장) | B안 | 권장 |
|---|---|---|---|---|
| D1 | 도구 구성 | `fs_mkdir`·`fs_move`·`fs_batch_move`·`fs_plan_organize` 4종 (계획 도구 포함) | 이동 3종만, 계획은 모델이 `fs_list`로 직접 | **A** |
| D2 | 승인 단위 | `fs_batch_move` 1콜 = 승인 카드 1장(요약 미리보기) | 파일마다 `fs_move` 호출 → 카드 N장 | **A** |
| D3 | 이름 충돌 | 인자 `on_conflict` = `rename`(기본) / `skip` / `fail`. 덮어쓰기 없음 | `overwrite` 옵션도 제공 | **A** |
| D4 | 분류 규칙 | 기본 카테고리 7종(문서·이미지·영상·음악·압축·설치파일·코드) + `group_by` `type`/`date`/`type_date` + `categories` 확장자표 덮어쓰기 | 규칙을 스킬 본문에만 두고 도구는 이동만 | **A** |
| D5 | 실행 취소 저장 | 새 테이블 `move_batches`·`move_ops` (스키마 v11), 경로 기록만(복사 0) | 기존 `file_checkpoints`(내용 백업) 재사용 | **A** |
| D6 | 되돌리기 UI/API | 턴 아래 "되돌리기" 버튼 + `POST /api/runs/{id}/undo-moves` + `GET /api/runs/{id}`에 `move_restorable` | 별도 "정리 기록" 화면(`/api/move-batches`) | **A** |
| D7 | 정책 등급 | 이동 3종=`WRITE_TOOLS`(자율 모드 자동 허용), 계획 도구=`READ_TOOLS` | 이동은 삭제처럼 자율 모드에서도 항상 승인 | **A** |
| D8 | 새 설정 키 | **0개** (인자 + 코드 상수, 119키 유지) | `organize.*` 키 2~3개 추가(120~122키, 파티션·문서 갱신) | **A** |
| D9 | 삭제 처리 | 새 도구·계획에 삭제 없음, 스킬이 삭제 금지 명시. 필요 시 기존 `fs_delete` 별도 승인 | 계획에 "검토 필요(삭제 후보)" 목록 포함 | **A** |
| D10 | 건너뛸 파일 | 숨김·시스템·임시(`.tmp`/`.crdownload`/`~$*`)·심볼릭 링크·0바이트·분류 폴더 자신은 건너뜀. 하위 폴더는 기본 미포함 | 전부 포함(하위 폴더 항상 재귀) | **A** |
| D11 | 스킬 탑재 | 새 기본 스킬 `folder-organizer` 번들 추가(39개 · 매니페스트 v5) | 스킬 없이 `HARD_RULES` 한 줄 추가 | **A** |
| D12 | 진행 흐름 | 항상 **계획 먼저 보고** → 사용자 확인 → `fs_batch_move`(승인 카드) | 확인 없이 바로 이동 도구 호출 | **A** |

> 승인 문구 예: **"승인, D1~D12 모두 A로"** (개별 변경은 "D3만 B로" 처럼).

---

## 1. 내장 도구 설계 (D1 · D4 · D10)

### 1.1 공통 원칙

- **경로 검증은 기존 `tools/fs.py::resolve_path(ctx, raw, write=True)` 재사용**: 허용 폴더(비어 있으면 사용자 홈) 밖은 `ToolError(..., "policy")` → 모델에게 한국어 사유가 관찰로 돌아간다.
- **`shell_exec` 미사용**: 모든 동작은 `pathlib`·`shutil.move`·`os.scandir`만 사용. PowerShell/cmd/cmdlet 문자열이 코드·프롬프트·스킬 어디에도 없다.
- **허용 폴더 루트 자체는 옮기지 못함**(`fs_delete`와 같은 가드), **폴더를 자기 자신의 하위로 옮기지 못함**(`dst == src` 또는 `src in dst.parents` → 오류).
- **보호 파일**(`policy.is_protected`: SOUL/MEMORY/vault/DB/`skills/*.md` 및 그 상위 폴더)은 출발지·도착지 어느 쪽에든 걸리면 **거부**. `policy.check`의 보호 검사를 `fs_move`·`fs_batch_move`·`fs_mkdir`까지 확장(배치의 모든 항목 경로를 검사).
- 상한(코드 상수, 설정 키 아님): `MAX_BATCH_MOVES = 300`, `PLAN_MAX_FILES = 5_000`, 미리보기 대표 파일 `PREVIEW_SAMPLES = 5`.

### 1.2 `fs_mkdir` (write)

| 항목 | 내용 |
|---|---|
| 인자 | `path` (string, 필수, ≤500자) |
| 동작 | `parents=True`로 폴더 생성. 이미 폴더면 `created:false`(멱등 성공). 같은 이름의 **파일**이 있으면 오류 |
| 반환 | `{path, created, existed}` |
| 요약 | `"{path} 폴더 만들기"` |
| 미리보기 | `새 폴더: {path}` / `이미 있는 폴더: {path}` |
| 오류 문구 | `같은 이름의 파일이 이미 있어요: {path}` / `허용된 폴더 밖의 경로는 다룰 수 없어요…` |

### 1.3 `fs_move` (write)

| 항목 | 내용 |
|---|---|
| 인자 | `from` (필수) · `to` (필수) · `on_conflict` (`rename`\|`skip`\|`fail`, 기본 `rename`) |
| `to` 해석 | `to`가 이미 있는 **폴더**면 그 폴더 안에 원래 이름으로 옮김(`to/<원래 이름>`). 아니면 `to`를 최종 목적지 경로로 사용 |
| 충돌 | 최종 목적지가 이미 있으면: `rename` → `이름 (1).ext`(폴더는 `이름 (1)`) 첫 빈 번호 · `skip` → `{moved:false, skipped:true, reason:"같은 이름의 항목이 이미 있어요"}` · `fail` → `ToolError("같은 이름의 항목이 이미 있어요. 덮어쓰지 않았어요: …")` |
| 기록 | 성공 시 `move_batches` 1행 + `move_ops` 1행(되돌리기용) |
| 반환 | `{from, to, moved, skipped, renamed, conflict}` |
| 요약 | `"{from 이름} → {to} 옮기기"` |
| 미리보기 | `파일 옮기기: {from} → {to}` (+ 충돌 예상이면 `같은 이름이 있어 '이름 (1).ext'로 저장합니다`) |

### 1.4 `fs_batch_move` (write) — 한 번에 승인받는 핵심 도구

| 항목 | 내용 |
|---|---|
| 인자 | `moves` (배열, 필수, 1~300개). 각 항목 `{from, to}`(문자열, 필수) · `on_conflict` (`rename`\|`skip`\|`fail`, 기본 `rename`) |
| 인자 검증 | `validate_args`는 배열 항목 내부까지 보지 않으므로 핸들러에서 항목별로 검사: 비었음·300개 초과·문자열 아님 → 한국어 오류 |
| 1단계 — **전체 사전 검증** | 모든 항목의 출발지 존재·허용 폴더 안·루트 아님·자기 하위 아님·보호 경로 아님을 **먼저 전부** 확인. 하나라도 틀리면 **아무것도 옮기지 않고** 오류(예: `정리 계획에 잘못된 항목이 있어 아무것도 옮기지 않았어요: 2번째 — 경로를 찾을 수 없어요: …`). `fail` 정책은 이 단계에서 충돌 검사 |
| 2단계 — **순차 이동** | 항목 순서대로: 목적지 폴더 자동 생성(`mkdir parents`) → 최종 목적지 결정(디스크 존재 + **이번 배치에서 이미 계획한 목적지**(대소문자 무시) 모두 확인 → 같은 배치에 동명 파일이 둘이면 두 번째는 `이름 (1).ext`) → `shutil.move` |
| 부분 실패 | 항목 하나가 `OSError`(다른 프로그램이 사용 중 등)면 그 항목만 `failed`로 기록하고 **나머지는 계속**. 결과에 실패 목록을 남긴다 |
| 기록 | 실행 시작 시 `move_batches` 1행(run_id·tool_call_id). 항목마다 이동 **직전** `move_ops`를 `state='pending'`으로 넣고 이동 성공 후 `'moved'`(최종 dst 포함)·건너뜀이면 `'skipped'`·실패면 `'failed'`(+error)로 갱신. 앱이 중간에 꺼져 `pending`이 남으면 되돌리기가 디스크를 보고 복구(§3.4) |
| 반환 | `{batch_id, total, moved, renamed, skipped, failed:[{from,error}], folders:{목적지폴더: 개수}, samples:{목적지폴더:[이름 ≤5]}, bytes_moved}` |
| 요약 | `"파일 {N}개 정리(이동) — {폴더1} 등 {k}개 폴더"` |
| 미리보기 | 아래 §2.1 형식 |

### 1.5 `fs_plan_organize` (read) — 결정적 스캔·계획

| 항목 | 내용 |
|---|---|
| 인자 | `folder` (필수, 대상 폴더) · `group_by` (`type`\|`date`\|`type_date`, 기본 `type`) · `include_subfolders` (bool, 기본 false) · `include_other` (bool, 기본 false) · `categories` (object, 선택 — `{"pdf":"계약서"}` 처럼 확장자→폴더명 덮어쓰기) |
| 스캔 | `os.scandir` 재귀(옵션)·심볼릭 링크 미추적·최대 5,000파일(`truncated` 표시). **건너뜀**: 숨김(`.` 시작), 시스템(`desktop.ini`·`Thumbs.db`), 임시(`.tmp`·`.part`·`.crdownload`·`~$*`), 0바이트, 하위 폴더(기본), 분류 폴더 자신(`문서`·`이미지` 등 기본 카테고리와 같은 이름의 폴더) |
| 기본 카테고리(확장자) | **문서**: pdf doc docx hwp hwpx xls xlsx ppt pptx txt rtf odt csv md · **이미지**: jpg jpeg png gif bmp webp heic svg tif tiff · **영상**: mp4 mkv avi mov wmv webm m4v flv · **음악**: mp3 wav flac m4a ogg aac wma · **압축**: zip 7z rar tar gz bz2 xz · **설치파일**: exe msi msix · **코드**: py js ts json html css c cpp h java cs go rs sh ps1 sql yaml yml xml. **기타**는 `include_other=true`일 때만 포함 |
| `group_by` | `type` → `<folder>/문서/…` · `date` → `<folder>/2026-12/…`(파일 수정 시각 mtime) · `type_date` → `<folder>/문서/2026-12/…` |
| 충돌 예측 | 목적지에 같은 이름이 이미 있거나 배치 안에서 겹치면 `conflicts:{count, samples:[…], naming:"이름 (1).ext"}` — 실행은 하지 않음 |
| 반환 | `{folder, group_by, scan:{scanned, truncated}, total_candidates, groups:{분류:{count, bytes, target, samples:[≤5]}}, moves:[{from, to, category}], conflicts, skipped:{count, reasons:{hidden, system, temp, empty, folder, other}}}`, `note: "이 도구는 아무것도 옮기지 않아요. 이동은 fs_batch_move로 실행하세요."` |
| 요약 | `"{folder} 정리 계획 세우기(이동 후보 {N}개)"` |
| 미리보기 | 없음(읽기 전용 — 승인 카드 없음) |
| 중복 차단 | `runner.DEDUPE_TOOLS`에 추가(같은 실행에서 같은 인자 반복 스캔 방지) |

**읽기 전용 안내 문구(도구 description·스킬 공통)**: "다운로드·바탕화면·문서 폴더 정리는 `shell_exec` 없이 `fs_plan_organize` → `fs_batch_move`로 한다."

---

## 2. 승인 카드 1장 + 충돌 안전장치 (D2 · D3)

### 2.1 승인 카드 미리보기 형식 (`ToolSpec.preview`)

`_approval_preview`는 이미 `spec.preview(args, ctx)` 결과를 `redact` 후 최대 4,000자로 카드에 넣는다(기존 `fs_write` diff·`fs_delete` 설명과 같은 경로). 미리보기와 실제 실행은 **같은 헬퍼**(`_plan_batch(moves, ctx, on_conflict)`)를 써서 숫자가 어긋나지 않게 한다.

```
파일 20개 정리(이동) — 3개 폴더로
- 문서 → C:\Users\...\Downloads\문서 · 8개 (12.4 MB)
    보고서.hwp, 계약서.pdf, 회의록.docx, … 외 5개
- 이미지 → C:\Users\...\Downloads\이미지 · 9개 (48.1 MB)
    사진1.jpg, 사진2.png, … 외 7개
- 영상 → C:\Users\...\Downloads\영상 · 3개 (310.2 MB)
    clip.mp4, … 외 2개
이름 충돌 1건 → 번호를 붙여 저장합니다: 사진1.jpg → 사진1 (1).jpg
건너뜀 2개: ~$회의록.docx, .crdownload
삭제하는 파일은 없어요.
```

- "삭제하는 파일은 없어요." 한 줄을 고정으로 넣는다(사용자 불안 제거).
- 카드 하단 인자 JSON은 기존처럼 500자로 줄여 표시(미리보기가 본문 역할).
- 승인 후 실행 결과는 기존 `step` 이벤트 + 턴 요약에 `tool_batch_move` 대신 요약 문장으로 표시.

### 2.2 충돌 규칙 (절대 덮어쓰지 않음)

| 정책 | 동작 |
|---|---|
| `rename` (기본) | `보고서.pdf` → `보고서 (1).pdf`, 이미 있으면 `(2)`… 첫 빈 번호. 확장자 없는 폴더는 `이름 (1)`. 같은 배치 안의 중복 목적지도 같은 규칙(대소문자 무시, Windows 파일 시스템 기준) |
| `skip` | 목적지에 같은 이름이 있으면 그 항목을 옮기지 않고 `skipped`로 반환(`reason` 포함) |
| `fail` | 충돌이 1건이라도 있으면 **전체를 거부**(한 파일도 옮기지 않음) — 모델이 계획을 고쳐 다시 요청 |
| `overwrite` | **없음.** 어떤 인자로도 기존 파일을 덮어쓸 수 없다 |

- 실행 직전에 목적지를 다시 확인한다(미리보기 후 사용자가 승인할 때까지 사이에 파일이 생겼을 수 있음).
- `fs_move`·`fs_batch_move` 모두 같은 `on_conflict` 인자·같은 헬퍼를 쓴다.

### 2.3 승인 흐름 (변경 없음 확인)

기존 runner: 도구 1개 호출 → `policy.check` → `VERDICT_APPROVAL`이면 `approvals` 행 1개 + `approval` 이벤트 1개 → run `waiting_approval` → 승인 후 `(f)`에서 핸들러 실행. 즉 **`fs_batch_move` 1콜은 카드 1장**이 구조적으로 보장된다. runner·approvals 스키마 변경 없음.
- 보호 파일이 하나라도 섞이면 `policy.check`가 **DENY**(카드도 안 뜨고 실행 안 함).
- 예약(cron)·자율 목표 실행에서는 기존 규칙대로 승인이 필요한 도구가 거부된다(카드를 띄울 수 없으므로). 자율 모드(`approval_mode=autonomy`)는 `WRITE_TOOLS`라 자동 허용된다(D7 A).

---

## 3. 실행 취소(되돌리기) 구조 (D5 · D6)

### 3.1 DB — 스키마 v10 → v11

```sql
CREATE TABLE IF NOT EXISTS move_batches (
  id           TEXT PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  tool_call_id TEXT,
  created_at   TEXT NOT NULL,
  undone_at    TEXT
);
CREATE TABLE IF NOT EXISTS move_ops (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id    TEXT NOT NULL REFERENCES move_batches(id) ON DELETE CASCADE,
  seq         INTEGER NOT NULL,
  src         TEXT NOT NULL,
  dst         TEXT NOT NULL,
  state       TEXT NOT NULL CHECK (state IN ('pending','moved','skipped','failed')),
  error       TEXT,
  restored_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_move_ops_batch ON move_ops(batch_id);
```

- `db/migrate.py`: `SCHEMA_VERSION = 11`, v10→v11 업그레이드(기존 데이터 무변경, 새 테이블만 생성). `schema.sql`의 `CREATE TABLE IF NOT EXISTS` 그대로.
- `db/repo.py` 헬퍼: `create_move_batch` · `add_move_op` · `update_move_op` · `list_move_batches_for_run` · `move_restorable_count(conn, run_id)` (state='moved' AND restored_at IS NULL, DISTINCT) · `mark_move_batch_undone`.
- 삭제한 대화는 `runs` cascade로 기록도 함께 사라짐. 전체 백업 zip에는 DB와 함께 자동 포함.

### 3.2 되돌리기 동작 (`core/checkpoints.py` 확장 — `undo_moves(settings, conn, run_id)`)

1. 그 run의 `move_batches`(아직 `undone_at` 없음)의 `moved` op을 **역순(seq DESC)** 으로 처리.
2. op마다:
   - `dst`가 없으면 실패: `"옮긴 파일을 찾을 수 없어요(그 사이 다른 곳으로 옮겨졌을 수 있어요)."`
   - `src`가 이미 있으면 실패: `"원래 자리에 같은 이름이 새로 생겨 덮어쓰지 않았어요: {src}"` (절대 덮어쓰지 않음)
   - 아니면 `src.parent` 생성 후 `shutil.move(dst, src)` → `restored_at` 기록, `restored` 목록에 추가.
3. `pending` op(앱이 이동 직후 꺼진 경우): `dst`가 있고 `src`가 없으면 `moved`로 승격해 되돌리고, 둘 다 있으면 실패, 둘 다 없으면 실패로 표시(§3.4).
4. 남은 미복원 이동이 없으면 `move_batches.undone_at` 기록. 빈 분류 폴더는 남겨 둔다(지우지 않음 — 삭제 금지 원칙과 일관, 다음 정리 때 재사용).
5. 반환: `{restored:[{from,to}], failed:[{path,error}], skipped}` — 기존 `restore_run`과 같은 모양.
- 실행 중인 run은 되돌리기 불가(기존 `/rollback`과 동일: 종료 상태에서만, 아니면 409 `"실행이 끝난 뒤에만 되돌릴 수 있어요."`).

### 3.3 API · UI

- `GET /api/runs/{run_id}` 응답에 **`move_restorable`** (미복원 이동 개수) 추가 — 기존 `restorable`(체크포인트) 옆.
- `POST /api/runs/{run_id}/undo-moves` → `{ok, restored, failed}`. 성공/부분 성공 시 기존 rollback처럼 `notice` 이벤트 추가: `"정리한 파일을 되돌렸어요: 원위치 {N}개" (+ 실패 M개)`.
- `chat.js showRollbackNote`와 같은 패턴으로 **`showUndoMovesNote(runId, count)`**: 턴 아래 노트 `↩ 정리한 파일 N개를 원래대로 되돌릴 수 있어요 [정리 되돌리기]` → 클릭 → `POST …/undo-moves` → 결과 노트 + 버튼 "되돌림". run 종료(`finishRun`)와 대화 다시 열기(`GET /api/runs/{id}`) 양쪽에서 표시(기존 rollback 노트와 같은 위치·같은 `rollbackShown` 방식의 중복 방지 맵 `undoShown`).
- 정적 가드: `tests/test_web.py`의 뷰 JS 가드 목록에 새 문구/함수 검사 추가(기존 문자열 `glass`·`viewBox`·`rgba(` 금지 규칙 유지).

### 3.4 안전장치

- 이동 기록은 **성공한 항목만** 되돌린다. 실패·건너뜀 항목은 기록만 남는다.
- 앱이 이동 도중 꺼져 `pending`이 남아도 디스크 상태로 판별(§3.2-3)해 가능한 만큼 복원.
- 되돌리기는 기존 체크포인트 롤백(`POST /api/runs/{id}/rollback`, 파일 내용 복원)과 **별개 버튼·별개 API** — 서로 섞이지 않는다. `restorable`(내용 백업 개수)과 `move_restorable`(이동 개수)을 각각 판단해 노트를 띄운다.

---

## 4. 안전 규칙 · 정책 등급 (D7 · D9)

| 도구 | 등급 | 승인 모드 | 자율 모드 | 읽기 전용 모드 | 보호 경로·루트·자기 하위 |
|---|---|---|---|---|---|
| `fs_mkdir` | `WRITE_TOOLS` | 카드 1장 | 자동 허용 | 거부 | 하드 거부 |
| `fs_move` | `WRITE_TOOLS` | 카드 1장 | 자동 허용 | 거부 | 하드 거부 |
| `fs_batch_move` | `WRITE_TOOLS` | **카드 1장(요약)** | 자동 허용 | 거부 | 항목 1개라도 걸리면 호출 전체 거부 |
| `fs_plan_organize` | `READ_TOOLS` | 자동 허용 | 자동 허용 | 자동 허용 | 허용 폴더 밖 스캔 거부 |

- `policy.py` 변경: `WRITE_TOOLS = {"fs_write", "fs_mkdir", "fs_move", "fs_batch_move"}` · `READ_TOOLS`에 `fs_plan_organize` 추가 · `check()`의 보호 경로 검사를 `_protected_paths(tool, args)` 헬퍼로 확장(단일 `path`/`from`/`to`, 배치의 모든 `from`·`to`).
- `persistent_scope`·`session_scope`: 이동 도구에는 "이번 대화 동안 허용"·"앞으로 항상 허용" 옵션을 주지 않는다(항상 카드 1장 — 실수로 폴더 전체가 영구 허용되는 일 방지). `PERSISTENT_SCOPE_TOOLS` 변경 없음.
- **삭제 없음**: 새 도구에 delete/trash 옵션 없음. `fs_plan_organize`는 `skipped` 목록에 "옮기지 않은 파일"만 보여 주고 삭제 후보로 제안하지 않는다. 스킬 본문·`HARD_RULES`에 "정리 중 파일 삭제 금지 — 삭제는 사용자가 따로 요청할 때만 기존 `fs_delete`(별도 승인 카드)" 명시.
- 기존 `fs_delete`는 그대로(휴지통 이동 기본, 자율 모드에서도 항상 승인).

---

## 5. 기본 스킬 `folder-organizer` (D11 · D12)

- **파일**: `src/broccoli/skills_bundled/folder-organizer.md` (동봉 지원 파일 없음 — 파일 수 82 유지)
- **frontmatter**:
  ```yaml
  name: folder-organizer
  description: 다운로드·바탕화면·문서 폴더를 확장자·날짜별로 정리 계획을 세우고, 승인 한 번으로 일괄 이동하며 되돌리기까지 안내한다.
  triggers: ["폴더 정리", "다운로드 정리", "바탕화면 정리", "문서 정리", "파일 분류", "파일 정리해 줘", "organize downloads", "folder-organizer"]
  source: builtin
  ```
- **본문 구성(한국어 「~한다」체, 7,000자 이하, 24KB 이하)**:
  1. **언제 쓰는가** — "다운로드 폴더 좀 정리해 줘", "바탕화면에 파일이 너무 많아", "확장자별로 정리해 줘", "날짜별로 폴더 정리".
  2. **안전 원칙** — ① `shell_exec`(PowerShell/cmd) 금지 ② 삭제 금지(삭제 요청은 따로 확인 후 `fs_delete` 승인 카드) ③ 덮어쓰기 금지(`on_conflict: "rename"` 기본) ④ 허용 폴더 밖 금지 ⑤ **항상 계획 먼저 보고 → 사용자 확인 → 이동**.
  3. **절차**:
     1. 대상 폴더 확인 — 사용자가 말한 폴더(다운로드·바탕화면·문서). 경로를 모르면 `fs_list`로 허용 폴더를 훑어 사용자 홈 아래 해당 폴더를 찾고, 허용 폴더 밖이면 "설정 › 허용 폴더에 추가해 주세요"라고 안내하고 멈춘다.
     2. 계획 — `fs_plan_organize(folder, group_by="type")`. 날짜별 요청이면 `date`, 둘 다면 `type_date`. 용도별(예: 계약서·영수증)은 `categories`로 확장자→폴더명을 넘긴다.
     3. **계획 보고(표)** — 폴더별 개수·용량·대표 파일(도구의 `samples`)·충돌 수(번호 붙여 저장)·건너뜀(임시/숨김)·"삭제하는 파일은 없음"을 표로 보여 주고 "이대로 정리할까요?" 묻는다. 총 이동 후보가 0이면 "정리할 파일이 없어요"라고 끝낸다.
     4. 실행 — 사용자가 확인하면 `moves`를 그대로 `fs_batch_move(on_conflict="rename")`로 1번 호출(승인 카드 1장). 계획이 300개를 넘으면 폴더별로 나눠 여러 번 호출.
     5. 결과 보고 — 이동 N개·이름 바꿔 저장 M개·실패 목록. "마음에 안 들면 채팅 아래 [정리 되돌리기] 버튼으로 전부 원래대로 돌릴 수 있어요." 안내. 실패 항목은 이유를 설명.
     6. 다음에 또 쓰게 하고 싶으면 빠른 실행(단축어) 예약 제안 문구.
  4. **예시 대화 1개**(짧게) + **하지 않는 것** 목록.
- **HARD_RULES 보강 1줄**(`core/prompts.py`): "폴더 정리·파일 분류는 `shell_exec` 대신 `fs_plan_organize`로 계획하고 `fs_batch_move`로 승인 한 번에 옮긴다. 정리 과정에서 파일을 삭제하지 않는다."
- **번들 갱신**: `scripts/build_skills_bundle.py` → 매니페스트 **v5**(`count: 39`), `scripts/check_skills_bundle.py`의 `EXPECTED_COUNT = 39`(동봉 파일 82·스크립트 4 그대로), `sdlc-review` 같은 신규 슬러그가 아닌지 확인. 기존 데이터에는 다음 시작 때 3분기 시드로 자동 추가(무수정 기본만 교체/추가, 사용자 편집 보존).
- **번들 테스트 갱신**(같은 커밋): `tests/test_m4_1_bundle.py`·`tests/test_m4_3_bundle.py`의 38→39·`bundle_version` 4→5·매니페스트 count·`EXPECTED_SLUGS`·동봉 파일 수(82 유지)·byte 합계(새 본문만큼 증가), `tests/test_m4_12_rename.py` 가드 확인.

---

## 6. 화면(UI) 변경 요약

| 곳 | 변경 |
|---|---|
| 승인 카드 | 기존 카드 그대로, `fs_batch_move`는 `preview`(§2.1 요약 표)가 본문으로 표시 — `chat.js` 변경 거의 없음 |
| 채팅 턴 아래 | `↩ 정리한 파일 N개를 원래대로 되돌릴 수 있어요 [정리 되돌리기]` 노트(신규 `showUndoMovesNote`, 기존 rollback 노트와 같은 스타일·같은 API 패턴) |
| 도구 이름표 | `chat.js TOOL_LABELS`에 `fs_mkdir: 폴더 만들기`, `fs_move: 파일 옮기기`, `fs_batch_move: 파일 정리(이동)`, `fs_plan_organize: 정리 계획` 추가 |
| 설정 | 변경 없음(새 설정 키 0개). `설정 › 지금 이 앱`의 스키마 표기 `v10` → `v11` |
| 정적 자원 버전 | `index.html`의 `?v=` 쿼리 한 번 갱신(예: `20261217-m51`, 구현 시점 날짜) |

---

## 7. 테스트 계획

### 7.1 신규 `tests/test_m5_1_organize.py` (약 24개)

- **fs_mkdir (3)**: 새 폴더 생성·중첩 parents / 이미 폴더면 `created:false` / 같은 이름 파일·허용 폴더 밖 거부.
- **fs_move (5)**: 기본 이동 / 이미 있는 폴더로 이름 유지 이동 / 충돌 `rename` 번호(`(1)`→`(2)`) / `skip`·`fail` / 루트·자기 하위·src==dst 거부.
- **fs_batch_move (7)**: 20개 파일→3폴더 이동 후 디스크 확인 · **승인 카드 1장**(fake LLM `tool` 계획 → `approval` 이벤트 1개·`tool == "fs_batch_move"`·`preview`에 폴더별 개수·대표 파일·"삭제하는 파일은 없어요" → 승인 → 완료, 카드 2장 없음 확인) · 같은 배치 동명 목적지 2개 → `(1)` · 잘못된 항목 1개면 전체 미실행 · `on_conflict:"fail"` 충돌 시 전체 거부 · 300개 초과 거부 · 부분 OSError 1건은 `failed` 기록·나머지 성공.
- **fs_plan_organize (5)**: 확장자 분류(문서/이미지/영상/설치파일/코드) / `date`(mtime 연-월)·`type_date` / 건너뜀(숨김·임시·0바이트·분류 폴더 자신)·`include_other` / `categories` 덮어쓰기·충돌 예측·목적지 폴더 자신 제외 / 상한 `truncated`·`moves`가 그대로 `fs_batch_move`에 들어가 실행되는 라운드트립.
- **되돌리기 (4)**: 이동 20개 되돌리기(원위치·역순·`move_restorable` 0) / 원래 자리에 같은 이름이 새로 생기면 덮어쓰지 않고 실패 목록 / 옮긴 파일이 사라진 경우 실패 / 이미 되돌린 뒤 다시 호출해도 안전(멱등) + 실행 중 409·없는 run 404·`notice` 이벤트.
- **정책 (3)**: 3종 `WRITE_TOOLS`(approve→needs_approval, autonomy→allow, readonly→denied) · `fs_plan_organize` 자동 허용 · 보호 파일 포함 배치 DENY(디스크 무변경).
- **DB 마이그레이션 (1)**: v10 DB에 새 테이블 2개 생성·기존 데이터 보존·`SCHEMA_VERSION == 11`.
- **스킬 번들 (3)**: 39개·매니페스트 v5·`folder-organizer` 한국어(한글 비율)·≤7,000자·≤24KB·트리거·삭제 금지/`fs_batch_move` 문구 · `check_skills_bundle.py` 오류 0 · 기존 데이터 시드 시 자동 추가·편집 보존.
- **정적 UI (1)**: `undo-moves` 엔드포인트·`showUndoMovesNote`·`TOOL_LABELS` 4종·`스키마 v11`.

### 7.2 기존 테스트 갱신 (같은 커밋)

- `tests/test_tools.py` `ALL_NAMES` 13→17, 도구 카탈로그 문구.
- `tests/test_db.py`·`tests/test_kb.py` 스키마 버전 11·테이블 집합.
- `스키마 v10` 리터럴: `web/settings.js`, `tests/test_web.py`, `tests/test_m3_7_ui.py`, `tests/test_m4_2.py`, `tests/test_m4_3_bundle.py`.
- 번들 수: `tests/test_m4_1_bundle.py`·`tests/test_m4_3_bundle.py`(38→39, v4→v5, 파일·바이트).
- 문서 가드: `docs/PROGRESS.md` 머리 표(최신 테스트 수·도구 17종·스킬 39개 v5·스키마 v11) + **`## 재현 방법` 블록의 낡은 숫자·패키지 이름 정리**(현재 `425 passed`·`39개`·`hermes_kr`로 남아 있음 → `uv run python -m broccoli`, `BROCCOLI_DATA_DIR`).
- `src/broccoli/tools/__init__.py` 첫 줄 도구 17종으로 갱신.

### 7.3 예상

- 신규 약 +24~28 → **약 487~491 passed**. `compileall`·`node --check`·`check_skills_bundle.py` 통과.
- 브라우저 실측(가짜 공급자·가짜 OpenAI 호환 서버): "이 폴더 정리해 줘" → 계획 표 → `fs_batch_move` 승인 카드 1장(미리보기 문구 확인) → 승인 → 파일 이동 확인 → 턴 아래 [정리 되돌리기] 클릭 → 원위치 복원 + 노트 확인. 스크린샷 `docs/screenshots/m5-1-*.png`.

### 7.4 구현 순서(승인 후, 커밋 단위)

1. `docs/00-master-spec-v1.5.md`(v1.4 복사 + §20 M5-1 추가) · 이 계획서 커밋 정리 — docs-only
2. 스키마 v11 + `move_batches`/`move_ops` + repo 헬퍼 + 마이그레이션 테스트
3. 도구 4종 + `policy` 등급·보호 검사 + `prompts` HARD_RULES + 단위·루프·승인 1장 테스트
4. 되돌리기 `checkpoints.undo_moves` + API 2개 + `chat.js` 노트·라벨 + 정적 가드 테스트
5. `folder-organizer.md` 스킬 + 매니페스트 v5 + 체커·번들 테스트 갱신
6. `PROGRESS.md` 머리/재현 방법/새 절 + README 상태 + 브라우저 실측 스크린샷
7. (작업 트리에 남은 문서 정리 후) 전체 스위트 1회

---

## 8. 위험·완화

| 위험 | 완화 |
|---|---|
| 대량 이동 중 앱 강제 종료 | op를 `pending`으로 먼저 기록 → `moved`로 갱신. 되돌리기가 디스크 상태로 `pending`을 판별해 가능한 만큼 복원 |
| 승인 뒤 실행 사이에 목적지에 파일이 새로 생김 | 실행 직전 목적지 재확인 + `rename` 번호 재계산(덮어쓰기 절대 없음) |
| Windows 대소문자 무시 파일 시스템 | 목적지 충돌 검사를 `casefold()` 기준 + 배치 내 계획 목적지 집합으로 함께 확인 |
| 다른 프로그램이 파일을 잠금 | `OSError` 난 항목만 `failed`로 기록하고 나머지 계속, 결과에 이유 표시 |
| 다운로드 폴더가 허용 폴더 밖 | 친절한 한국어 안내("설정 › 허용 폴더에 추가해 주세요") 후 중단, 자동으로 허용 폴더를 바꾸지 않음 |
| 번들 카운트 가드 여러 곳이 한 번에 깨짐 | §7.2 목록을 같은 커밋에서 갱신, `check_skills_bundle.py` 선실행 |
| 모델이 계획 없이 바로 `fs_batch_move` 호출 | 도구 description·HARD_RULES·스킬 3중 지시 + 승인 카드 미리보기(§2.1)가 사실상 최종 확인 역할 |
| 되돌리기 기록이 쌓임 | 경로 문자열만 저장(용량 무시 가능), 대화 삭제 시 cascade, 백업 zip에 함께 보관 |

---

## 9. 범위 밖 (이번에 하지 않음)

- 파일 **삭제 자동화**·휴지통 비우기·"정리 후 빈 폴더 삭제"(삭제는 사용자 요청 시 기존 `fs_delete` 별도 승인 카드만).
- 파일 **내용을 읽어** 용도 분류(LLM이 PDF·문서 내용으로 카테고리 추정) — 추후 후보.
- 중복 파일 찾기·해시 비교, 사진 EXIF 날짜 분류.
- **예약(자동 정리)** — cron은 승인 카드를 띄울 수 없어 `fs_batch_move`가 거부된다(현재 정책 그대로).
- 클라우드 동기화 폴더(OneDrive 자리 표시자) 특수 처리, 네트워크 드라이브.
- 새 설정 키·설정 화면 추가.
- EXE 재포장 · 배포용 제목 글꼴 OFL 교체 · Inno Setup 설치 파일(계속 보류).

---

## 10. 승인 요청

D1~D12 모두 A안으로 진행해도 될까요?

- **"승인, D1~D12 모두 A로"** → 위 §7.4 순서대로 구현 시작
- 바꾸고 싶은 항목이 있으면 **"D3만 B로, 나머지 A로"** 처럼 알려 주세요.
