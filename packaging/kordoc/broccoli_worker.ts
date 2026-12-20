// Broccoli 전용 kordoc 워커 엔트리 (HWP/HWPX 핵심만 — PDF/수식/OCR/렌더/CLI/MCP 제외)
import { readFileSync, writeFileSync } from "node:fs";
import { parseHwpxDocument } from "./src/hwpx/parser.js";
import { hwpToHwpxWithWarnings } from "./src/hwp5/to-hwpx/index.js";
import { fillHwpx } from "./src/form/filler-hwpx.js";
import { extractClickHereFields } from "./src/form/click-here.js";
import { markdownToHwpx } from "./src/hwpx/generator.js";
import { validateHwpx } from "./src/validate.js";
import { patchHwpxBlocks } from "./src/roundtrip/session.js";
import { runLintSuite } from "./src/hwpx/lint-suite.js";
import { normalizeLabel } from "./src/form/match.js";

// stdout 는 JSON-line 프로토콜 전용 — 라이브러리의 콘솔 출력은 stderr 로 보낸다
for (const k of ["log", "warn", "info", "debug"] as const) {
  (console as unknown as Record<string, (...a: unknown[]) => void>)[k] = (...a: unknown[]) => {
    try { process.stderr.write(a.map(String).join(" ") + "\n"); } catch { /* ignore */ }
  };
}

const PARSE_OPTS = { layoutTables: "keep", keepTrailingEmptyCols: true, includeFieldPlaceholders: true } as const;
const MARKER_RE = /\{\{\s*([^{}\n]{1,40}?)\s*\}\}/g;

type AnyRec = Record<string, any>;

function ab(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
}

function cleanText(s: unknown): string {
  return String(s ?? "").replace(/\r\n/g, "\n").replace(/\r/g, "\n").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ue000-\uf8ff]/g, "").replace(/^\n+|\n+$/g, "");
}

function scanMarkersText(text: string): string[] {
  const out: string[] = [];
  let m: RegExpExecArray | null;
  MARKER_RE.lastIndex = 0;
  while ((m = MARKER_RE.exec(text)) !== null) {
    const k = m[1].trim();
    if (k && !out.includes(k)) out.push(k);
  }
  return out;
}

function replaceMarkers(text: string, vals: Record<string, string>): { text: string; used: string[] } {
  const used: string[] = [];
  const out = text.replace(MARKER_RE, (whole, rawKey) => {
    const key = String(rawKey).trim();
    if (Object.prototype.hasOwnProperty.call(vals, key)) {
      if (!used.includes(key)) used.push(key);
      return vals[key];
    }
    return whole;
  });
  return { text: out, used };
}

function simplifiedBlocks(blocks: any[]): { paragraphs: string[]; tables: string[][][][] } {
  const paragraphs: string[] = [];
  const tables: string[][][][] = [];
  for (const b of blocks || []) {
    if (b.type === "table" && b.table) {
      const t = b.table;
      const rows = Number(t.rows) || (Array.isArray(t.cells) ? t.cells.length : 0);
      const cols = Number(t.cols) || 0;
      const grid: string[][] = [];
      for (let r = 0; r < rows; r++) {
        const row: string[] = [];
        for (let c = 0; c < cols; c++) {
          const cell = t.cells?.[r]?.[c];
          row.push(cleanText(cell ? cell.text : ""));
        }
        grid.push(row);
      }
      tables.push(grid);
    } else if (typeof b.text === "string") {
      paragraphs.push(cleanText(b.text));
    } else {
      paragraphs.push("");
    }
  }
  return { paragraphs, tables };
}

function jsonSafeWarnings(warnings: any[]): string[] {
  return (warnings || []).map((w) => (typeof w === "string" ? w : String(w?.message ?? w)));
}

async function inspectDoc(path: string): Promise<AnyRec> {
  const bytes = new Uint8Array(readFileSync(path));
  const doc = await parseHwpxDocument(ab(bytes), PARSE_OPTS as any);
  const blocks = (doc as any).blocks || [];
  const { paragraphs, tables } = simplifiedBlocks(blocks);
  let clickhere: any[] = [];
  try {
    clickhere = await extractClickHereFields(ab(bytes));
  } catch { clickhere = []; }
  return {
    success: true,
    paragraphs,
    tables,
    clickhere: clickhere.map((f) => ({ name: f.name, placeholder: f.placeholder ?? "", value: f.value ?? "", section: f.section ?? 0 })),
    metadata: (doc as any).metadata ?? {},
    warnings: jsonSafeWarnings((doc as any).warnings || []),
  };
}

async function generateDoc(markdown: string, style: string, outputPath?: string): Promise<AnyRec> {
  const warnings: string[] = [];
  const opts: AnyRec = { warnings };
  if (style === "report") opts.gongmun = { preset: "report", cover: false, toc: false };
  else if (style === "plan") opts.gongmun = { preset: "plan", cover: false, toc: false };
  else if (style === "official") {
    opts.gongmun = { preset: "official" };
  } else if (style === "press") opts.gongmun = { preset: "press", cover: false };
  else if (style === "minutes") opts.gongmun = { preset: "minutes" };
  const out = await markdownToHwpx(markdown, opts);
  const bytes = new Uint8Array(out);
  if (outputPath) writeFileSync(outputPath, bytes);
  return { wrote: !!outputPath, bytes: bytes.length, warnings };
}

async function convertHwp(path: string, outputPath: string): Promise<AnyRec> {
  const bytes = new Uint8Array(readFileSync(path));
  const res = await hwpToHwpxWithWarnings(bytes);
  writeFileSync(outputPath, Buffer.from(res.data));
  return { wrote: true, bytes: res.data.length, warnings: jsonSafeWarnings(res.warnings || []) };
}

async function validate(path: string): Promise<AnyRec> {
  const bytes = new Uint8Array(readFileSync(path));
  const res = await validateHwpx(ab(bytes));
  return { ok: !!res.ok, entryCount: res.entryCount ?? 0, issues: (res.issues || []).map((x: any) => String(x?.message ?? x)) };
}

async function lintText(markdown: string, preset?: string): Promise<AnyRec> {
  const opts: AnyRec = { parsed: true };
  if (preset === "official" || preset === "report" || preset === "plan") opts.preset = preset;
  const res: AnyRec = runLintSuite(markdown, opts);
  const findings: any[] = [];
  for (const key of ["findings", "munche", "slop", "logic", "budget", "writing"]) {
    const arr = res[key];
    if (Array.isArray(arr)) {
      for (const f of arr) findings.push({ ...f, source: key });
    }
  }
  return { findings, summary: res.summary || { total: findings.length, errors: 0, ok: true } };
}

async function fillDocument(payload: AnyRec): Promise<AnyRec> {
  const path = String(payload.path);
  const outputPath = payload.output_path ? String(payload.output_path) : "";
  let bytes = new Uint8Array(readFileSync(path));
  const rawValues: AnyRec = payload.values && typeof payload.values === "object" ? payload.values : {};
  const values: Record<string, string> = {};
  const keyOrder: string[] = [];
  for (const [k, v] of Object.entries(rawValues)) {
    const key = String(k).trim();
    if (!key) continue;
    keyOrder.push(key);
    values[key] = String(v ?? "");
  }
  const cells: AnyRec[] = Array.isArray(payload.cells) ? payload.cells : [];
  const appliedByKey = new Map<string, AnyRec>();
  const unresolvedByKey = new Map<string, AnyRec>();
  const warnings: string[] = [];
  const markerKeySet = new Set<string>();

  // ── 1) {{마커}} 스캔 (문단·표 셀) ─────────────────────────────
  let blocks: any[] = ((await parseHwpxDocument(ab(bytes), PARSE_OPTS as any)) as any).blocks || [];
  const markerKeysAll = new Set<string>();
  for (const b of blocks) {
    if (b.type === "table" && b.table?.cells) {
      for (const row of b.table.cells) for (const cell of row || []) for (const k of scanMarkersText(String(cell?.text ?? ""))) markerKeysAll.add(k);
    } else if (typeof b.text === "string") {
      for (const k of scanMarkersText(b.text)) markerKeysAll.add(k);
    }
  }
  const markerValues: Record<string, string> = {};
  for (const k of keyOrder) if (markerKeysAll.has(k)) { markerValues[k] = values[k]; markerKeySet.add(k); }
  if (Object.keys(markerValues).length > 0) {
    // 표 셀 마커 편집 + 문단 마커 편집을 한 번의 patchBlocks 로
    const editsByBlock = new Map<number, AnyRec>();
    for (let bi = 0; bi < blocks.length; bi++) {
      const b = blocks[bi];
      if (b.type === "table" && b.table?.cells) {
        const rows = Number(b.table.rows) || b.table.cells.length;
        const cols = Number(b.table.cols) || 0;
        const cellEdits: AnyRec[] = [];
        const cellUsedKeys: { row: number; col: number; keys: string[] }[] = [];
        for (let r = 0; r < rows; r++) {
          for (let c = 0; c < cols; c++) {
            const cell = b.table.cells?.[r]?.[c];
            const orig = String(cell?.text ?? "");
            if (!orig.includes("{{")) continue;
            const rep = replaceMarkers(orig, markerValues);
            if (rep.used.length > 0 && rep.text !== orig) {
              cellEdits.push({ row: r, col: c, text: rep.text });
              cellUsedKeys.push({ row: r, col: c, keys: rep.used });
            }
          }
        }
        if (cellEdits.length) {
          editsByBlock.set(bi, { blockIndex: bi, cells: cellEdits });
          for (const u of cellUsedKeys) {
            for (const k of u.keys) appliedByKey.set(k, { key: k, kind: "cell", label: k, method: "placeholder", table_index: 0, row: u.row, col: u.col });
          }
        }
      } else if (typeof b.text === "string" && b.text.includes("{{")) {
        const rep = replaceMarkers(b.text, markerValues);
        if (rep.used.length > 0 && rep.text !== b.text) {
          editsByBlock.set(bi, { blockIndex: bi, newText: rep.text });
          for (const k of rep.used) appliedByKey.set(k, { key: k, kind: "placeholder", label: k, method: "placeholder" });
        }
      }
    }
    if (editsByBlock.size > 0) {
      const pr: AnyRec = await patchHwpxBlocks(bytes, Array.from(editsByBlock.values()));
      if (!pr.success || !pr.data) throw new Error(pr.error || "마커 치환에 실패했습니다");
      bytes = new Uint8Array(pr.data);
      if (Array.isArray(pr.warnings)) warnings.push(...pr.warnings.map(String));
      if (Array.isArray(pr.skipped) && pr.skipped.length) warnings.push(`마커 치환 일부 건너뜀: ${pr.skipped.length}`);
    }
  }
  // 마커로 처리한 키는 라벨 매칭 대상에서 제외
  const labelValues: Record<string, string> = {};
  for (const k of keyOrder) if (!markerKeySet.has(k)) labelValues[k] = values[k];

  // ── 2) 누름틀·라벨·빈칸 채우기 (kordoc fillHwpx) ──────────────
  if (Object.keys(labelValues).length > 0) {
    const fres: AnyRec = await fillHwpx(ab(bytes), labelValues);
    bytes = new Uint8Array(fres.buffer);
    const filled: any[] = fres.filled || [];
    if (Array.isArray(fres.warnings)) warnings.push(...fres.warnings.map(String));
    const matchedNorm = new Set<string>();
    for (const f of filled) {
      const keyNorm = normalizeLabel(String(f.key ?? f.label ?? ""));
      if (keyNorm) matchedNorm.add(keyNorm);
    }
    // 입력 키 순서대로 결과 만들기
    for (const k of keyOrder) {
      if (markerKeySet.has(k)) continue;
      const nk = normalizeLabel(k);
      // 같은 정규화 키를 가진 filled 항목 찾기 (value 문자열이 일치하는 것 우선)
      let rec = filled.find((f) => normalizeLabel(String(f.key ?? f.label ?? "")) === nk && String(f.value ?? "") === labelValues[k]);
      if (!rec) rec = filled.find((f) => normalizeLabel(String(f.key ?? f.label ?? "")) === nk);
      if (rec) {
        const target = rec.target && typeof rec.target === "object" ? rec.target : null;
        const row = target ? target.row : (typeof rec.row === "number" ? rec.row : -1);
        const col = target ? target.col : (typeof rec.col === "number" ? rec.col : -1);
        const item: AnyRec = {
          key: k, kind: "label", label: String(rec.label ?? k), method: rec.source === "clickhere" ? "clickhere" : "label",
          value_len: String(rec.value ?? labelValues[k]).length,
        };
        if (rec.source === "clickhere") item.confidence = "exact";
        if (target) item.cell = [target.table, target.row, target.col];
        else if (row >= 0 && col >= 0) item.cell = [0, row, col];
        appliedByKey.set(k, item);
      } else {
        unresolvedByKey.set(k, { key: k, kind: "label", label: k, reason: "양식에서 라벨을 찾지 못했어요" });
      }
    }
    const unmatched: string[] = Array.isArray(fres.unmatched) ? fres.unmatched.map(String) : [];
    for (const u of unmatched) {
      const nk = normalizeLabel(u);
      for (const k of keyOrder) {
        if (markerKeySet.has(k) || appliedByKey.has(k) || unresolvedByKey.has(k)) continue;
        if (normalizeLabel(k) === nk) unresolvedByKey.set(k, { key: k, kind: "label", label: k, reason: "양식에서 라벨을 찾지 못했어요" });
      }
    }
  }

  // ── 3) cells — 좌표 명시 채우기 (kordoc patchBlocks) ──────────
  const cellResults: AnyRec[] = [];
  if (cells.length > 0) {
    blocks = ((await parseHwpxDocument(ab(bytes), PARSE_OPTS as any)) as any).blocks || [];
    const tableBlockIdx: number[] = [];
    for (let bi = 0; bi < blocks.length; bi++) if (blocks[bi].type === "table") tableBlockIdx.push(bi);
    const editsByBlock = new Map<number, { blockIndex: number; cells: AnyRec[] }>();
    for (let i = 0; i < cells.length; i++) {
      const c = cells[i] || {};
      const key = String(c.key || `cell:${c.table}:${c.row}:${c.col}`);
      const ti = Number(c.table), r = Number(c.row), col = Number(c.col);
      const bi = tableBlockIdx[ti];
      if (bi === undefined) {
        cellResults.push({ ok: false, key, kind: "cell", label: key, reason: "표 번호를 찾지 못했어요", table_index: ti, row: r, col });
        continue;
      }
      const entry = editsByBlock.get(bi) || { blockIndex: bi, cells: [] };
      entry.cells.push({ row: r, col, text: String(c.value ?? "") });
      editsByBlock.set(bi, entry);
      cellResults.push({ ok: true, key, table_index: ti, row: r, col });
    }
    if (editsByBlock.size > 0) {
      const pr: AnyRec = await patchHwpxBlocks(bytes, Array.from(editsByBlock.values()));
      if (!pr.success || !pr.data) throw new Error(pr.error || "셀 채우기에 실패했습니다");
      bytes = new Uint8Array(pr.data);
      if (Array.isArray(pr.warnings)) warnings.push(...pr.warnings.map(String));
      if (Array.isArray(pr.skipped) && pr.skipped.length) warnings.push(`셀 채우기 일부 건너뜀: ${pr.skipped.length}`);
    }
    for (const cr of cellResults) {
      if (!cr.ok) {
        unresolvedByKey.set(cr.key, { key: cr.key, kind: "cell", label: cr.key, reason: cr.reason });
      } else {
        appliedByKey.set(cr.key, {
          key: cr.key, kind: "cell", label: cr.key, method: "explicit-coordinate",
          cell: [cr.table_index, cr.row, cr.col],
        });
      }
    }
  }

  // 순서: 입력 values 순서 → cells 순서
  const orderedKeys: string[] = [];
  for (const k of keyOrder) orderedKeys.push(k);
  for (const c of cells) {
    const key = String((c || {}).key || `cell:${(c || {}).table}:${(c || {}).row}:${(c || {}).col}`);
    if (!orderedKeys.includes(key)) orderedKeys.push(key);
  }
  const applied: AnyRec[] = [];
  const unresolved: AnyRec[] = [];
  for (const k of orderedKeys) {
    if (appliedByKey.has(k)) applied.push(appliedByKey.get(k));
    else if (unresolvedByKey.has(k)) unresolved.push(unresolvedByKey.get(k));
  }
  if (outputPath) writeFileSync(outputPath, bytes);
  return { wrote: !!outputPath, applied, unresolved, warnings };
}

async function handle(req: AnyRec): Promise<AnyRec> {
  const op = String(req.op || "");
  const p: AnyRec = req.payload || {};
  switch (op) {
    case "inspect":
      return await inspectDoc(String(p.path));
    case "fill":
      return await fillDocument(p);
    case "generate":
      return await generateDoc(String(p.markdown ?? ""), String(p.style ?? "plain"), p.output_path ? String(p.output_path) : "");
    case "convert_hwp":
      return await convertHwp(String(p.path), String(p.output_path));
    case "validate":
      return await validate(String(p.path));
    case "lint":
      return await lintText(String(p.markdown ?? ""), p.preset ? String(p.preset) : undefined);
    case "ping":
      return { pong: true, version: "kordoc-broccoli", node: process.version };
    default:
      throw new Error(`지원하지 않는 작업: ${op}`);
  }
}

let buf = "";
let chain: Promise<void> = Promise.resolve();
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk: string) => {
  buf += chunk;
  let idx: number;
  while ((idx = buf.indexOf("\n")) >= 0) {
    const line = buf.slice(0, idx).trim();
    buf = buf.slice(idx + 1);
    if (!line) continue;
    chain = chain.then(async () => {
      let req: AnyRec;
      let id: any = null;
      try {
        req = JSON.parse(line);
        id = req.id ?? null;
      } catch {
        process.stdout.write(JSON.stringify({ id: null, ok: false, error: "JSON 요청을 읽지 못했습니다" }) + "\n");
        return;
      }
      try {
        const result = await handle(req);
        process.stdout.write(JSON.stringify({ id, ok: true, result }) + "\n");
      } catch (err: any) {
        process.stdout.write(JSON.stringify({ id, ok: false, error: String((err && err.message) || err), code: err?.code || "" }) + "\n");
      }
    });
  }
});
process.stdin.on("end", () => { chain.finally(() => process.exit(0)); });
process.stdout.on("error", () => process.exit(0));
