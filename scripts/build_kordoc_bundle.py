"""브로콜리 내장 kordoc 번들 빌더 (A안: Node 24 LTS + HWP/HWPX 핵심만).

산출물: build/kordoc-bundle/
  - node.exe                (Node.js v24.24.0 win-x64, 공식 SHA-256 검증)
  - kordoc_broccoli.mjs     (Broccoli 전용 kordoc 엔트리 — PDF/수식/OCR/렌더/CLI/MCP 제외)
  - node_modules/           (런타임 JS 의존성: jszip, cfb 및 전이 의존성 — 모두 허용 라이선스)
  - manifest.json           (버전·커밋·해시 기록)

빌드 시에만 npm(Node)을 사용한다. 완성된 번들은 시스템 Node 없이 동작한다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / "build"
CACHE_DIR = BUILD_DIR / "cache" / "kordoc"
WORK_DIR = BUILD_DIR / "kordoc-work"
OUT_DIR = BUILD_DIR / "kordoc-bundle"
WORKER_SRC = ROOT / "packaging" / "kordoc" / "broccoli_worker.ts"

KORDOC_VERSION = "4.25.93"
KORDOC_COMMIT = "26eddef369898739cb93857780897bbfaed2d281"
KORDOC_TARBALL_URL = f"https://github.com/chrisryugj/kordoc/archive/{KORDOC_COMMIT}.tar.gz"
KORDOC_TARBALL_SHA256 = "c318707b7db3e8f7f166b36d8f50b53fde1e1ffeb574d00973ce9f4e8a78e838"

NODE_VERSION = "v24.24.0"
NODE_EXE_URL = f"https://nodejs.org/dist/{NODE_VERSION}/win-x64/node.exe"
NODE_EXE_SHA256 = "48d1892809ac34d21aed7b21b3fbf6d6a4273b34a6637215e02f2d8fcefcb38e"
NODE_LICENSE_URL = f"https://raw.githubusercontent.com/nodejs/node/{NODE_VERSION}/LICENSE"

ESBUILD_VERSION = "0.28.1"
RUNTIME_DEPS = {"jszip": "3.10.1", "cfb": "1.2.2"}

FORBIDDEN = [
    "pix2text", "formulaOcr", "formula-ocr", "onnxruntime", "@hyzyla", "pdfium",
    "libheif", "hayro", "verapdf", "rhwp_bridge", "@rhwp/core", "zxing-wasm",
    "sharp", "schift-ko-pii",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, expected_sha256: str | None = None, *, timeout: float = 120.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if expected_sha256 is None or sha256_file(dest) == expected_sha256:
            return dest
        dest.unlink()
    print(f"[kordoc] down  {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "broccoli-kordoc-builder"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as fh:
        shutil.copyfileobj(r, fh)
    if expected_sha256:
        got = sha256_file(dest)
        if got != expected_sha256:
            dest.unlink(missing_ok=True)
            raise SystemExit(f"SHA256 mismatch: {dest.name}: {got} != {expected_sha256}")
    return dest


def _find_tool(name: str) -> str:
    cand = shutil.which(name + ".cmd" if os.name == "nt" else name) or shutil.which(name)
    if cand:
        return cand
    fallback = Path("C:/Program Files/nodejs") / (name + ".cmd" if os.name == "nt" and name == "npm" else name + ".exe")
    if fallback.is_file():
        return str(fallback)
    raise SystemExit(f"빌드 도구를 찾을 수 없습니다: {name} (Node.js/npm 이 필요합니다)")


def _npm(*args: str, cwd: Path | None = None, timeout: float = 300.0) -> None:
    npm = _find_tool("npm")
    if os.name == "nt" and npm.lower().endswith((".cmd", ".bat")):
        run(["cmd", "/c", npm, *args], cwd=cwd, timeout=timeout)
    else:
        run([npm, *args], cwd=cwd, timeout=timeout)


def run(cmd: list[str], cwd: Path | None = None, *, timeout: float = 300.0) -> None:
    cp = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=timeout)
    if cp.returncode != 0:
        raise SystemExit(f"command failed ({cp.returncode}): {' '.join(cmd)}\n{cp.stdout[-2000:]}\n{cp.stderr[-2000:]}")


def ensure_kordoc_src(tarball: Path) -> Path:
    src_root = WORK_DIR / "kordoc-src"
    if (src_root / "src" / "hwpx" / "parser.ts").exists():
        return src_root
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR, ignore_errors=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    extract = WORK_DIR / "_extract"
    extract.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tarball, "r:gz") as tf:
        tf.extractall(extract, filter="data")
    dirs = [p for p in extract.iterdir() if p.is_dir()]
    if len(dirs) != 1:
        raise SystemExit("unexpected kordoc tarball layout")
    root = dirs[0]
    shutil.move(str(root / "src"), str(src_root / "src"))
    # 원본 라이선스/고지도 보관 (라이선스 복사에 사용)
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY", "package.json"):
        p = root / name
        if p.is_dir():
            shutil.copytree(p, src_root / name, dirs_exist_ok=True)
        elif p.is_file():
            shutil.copy2(p, src_root / name)
    shutil.rmtree(extract, ignore_errors=True)
    return src_root


def patch_source(src_root: Path) -> None:
    """HWP5→HWPX 변환에서 `../../index.js` 동적 import 를 제거해 PDF/OCR 그래프가 번들로 새는 것을 막는다."""
    target = src_root / "src" / "hwp5" / "to-hwpx" / "index.ts"
    text = target.read_text(encoding="utf-8")
    old = (
        '  const { parse } = await import("../../index.js")\n'
        '  const { markdownToHwpx } = await import("../../hwpx/generator.js")\n'
        '  const parsed = await parse(ab, { password: options?.password })\n'
        '  if (!parsed.success) throw new KordocError(parsed.error ?? "문서를 읽지 못했습니다")\n'
        '  return {\n'
        '    data: new Uint8Array(await markdownToHwpx(parsed.markdown)),\n'
        '    mode: "content",\n'
        '    engine: "kordoc",\n'
        '    warnings: [`${format === "hwp3" ? "HWP 3.x" : "HWPML"} 문서는 서식 그대로 옮기는 변환을 지원하지 않아 글·표만 kordoc 기본 서식으로 옮겼습니다`,\n'
        '      ...(parsed.warnings ?? []).map(w => w.message)],\n'
        '    // 그림은 이 경로가 원래 옮기지 않으므로 글이 빠진 경우(PARTIAL_PARSE)만 partial\n'
        '    partial: (parsed.warnings ?? []).some(w => w.code === "PARTIAL_PARSE"),\n'
        '  }\n'
    )
    if old not in text:
        if "Broccoli 번들에서 지원하지 않습니다" in text:
            return  # already patched
        raise SystemExit("kordoc hwp5 patch target not found (upstream changed?)")
    new = '  throw new KordocError(`${format === "hwp3" ? "HWP 3.x" : "HWPML"} 문서 변환은 Broccoli 번들에서 지원하지 않습니다`)\n'
    target.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def build() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[kordoc] kordoc@{KORDOC_VERSION} ({KORDOC_COMMIT[:10]}) A-bundle build")
    node_exe = download(NODE_EXE_URL, CACHE_DIR / f"node-{NODE_VERSION}-win-x64.exe", NODE_EXE_SHA256)
    node_license = download(NODE_LICENSE_URL, CACHE_DIR / f"node-{NODE_VERSION}-LICENSE")
    tarball = download(KORDOC_TARBALL_URL, CACHE_DIR / f"kordoc-{KORDOC_VERSION}-{KORDOC_COMMIT[:10]}.tar.gz",
                       KORDOC_TARBALL_SHA256)
    src_root = ensure_kordoc_src(tarball)
    patch_source(src_root)

    # 빌드 작업 폴더 구성 (kordoc src + 우리 엔트리 + esbuild)
    work = WORK_DIR
    for name in ("src",):
        dst = work / name
        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src_root / name, dst)
    shutil.copy2(WORKER_SRC, work / "broccoli_worker.ts")
    # 패치된 src 를 다시 덮어쓴다 (copytree 는 이미 패치된 src_root 를 복사하므로 별도 패치 불필요)
    pkg = {
        "name": "kordoc-broccoli-build", "private": True, "type": "module",
        "dependencies": {"esbuild": ESBUILD_VERSION, "jszip": RUNTIME_DEPS["jszip"], "cfb": RUNTIME_DEPS["cfb"]},
    }
    (work / "package.json").write_text(json.dumps(pkg, indent=2) + "\n", encoding="utf-8")
    if not (work / "node_modules" / "esbuild").exists():
        _npm("install", "--ignore-scripts", "--no-audit", "--no-fund", "--no-package-lock", cwd=work, timeout=180)

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR, ignore_errors=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # esbuild 번들 (jszip 은 런타임에 node_modules 에서 로드 — JSZip nodeStream 호환)
    node_rt = _find_tool("node")
    esbuild_js = work / "node_modules" / "esbuild" / "bin" / "esbuild"
    cmd = [node_rt, str(esbuild_js), "broccoli_worker.ts", "--bundle", "--platform=node", "--format=esm",
           "--target=node20", f"--outfile={OUT_DIR / 'kordoc_broccoli.mjs'}", "--external:jszip",
           "--log-level=warning"]
    run(cmd, cwd=work, timeout=180)

    # 런타임 의존성 (jszip + cfb, 소량)
    rt_pkg = {"name": "kordoc-broccoli-runtime", "private": True, "type": "module",
              "dependencies": RUNTIME_DEPS}
    (OUT_DIR / "package.json").write_text(json.dumps(rt_pkg, indent=2) + "\n", encoding="utf-8")
    _npm("install", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--no-package-lock",
         cwd=OUT_DIR, timeout=180)
    try:
        (OUT_DIR / "package.json").unlink()
    except OSError:
        pass

    shutil.copy2(node_exe, OUT_DIR / "node.exe")
    if node_license.resolve() != (CACHE_DIR / f"node-{NODE_VERSION}-LICENSE").resolve():
        shutil.copy2(node_license, CACHE_DIR / f"node-{NODE_VERSION}-LICENSE")

    # 금지 문자열·모듈 검사
    bundle_text = (OUT_DIR / "kordoc_broccoli.mjs").read_text(encoding="utf-8", errors="replace")
    low = bundle_text.lower()
    found = [s for s in FORBIDDEN if s.lower() in low]
    if found:
        raise SystemExit(f"forbidden strings in kordoc bundle: {found}")

    files = []
    total = 0
    for p in sorted(OUT_DIR.rglob("*")):
        if p.is_file():
            size = p.stat().st_size
            total += size
            files.append({"path": p.relative_to(OUT_DIR).as_posix(), "bytes": size, "sha256": sha256_file(p)})
    manifest = {
        "schema": "broccoli.kordoc_bundle.v1",
        "kordoc": {"version": KORDOC_VERSION, "commit": KORDOC_COMMIT,
                   "tarball_sha256": KORDOC_TARBALL_SHA256},
        "node": {"version": NODE_VERSION, "exe_sha256": NODE_EXE_SHA256},
        "bundle": {"entry": "kordoc_broccoli.mjs", "sha256": sha256_file(OUT_DIR / "kordoc_broccoli.mjs")},
        "runtime_deps": RUNTIME_DEPS,
        "files": files,
        "total_bytes": total,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    mib = total / (1024 * 1024)
    print(f"[kordoc] OK  {OUT_DIR}  ({mib:.1f} MiB, {len(files)} files, bundle {manifest['bundle']['sha256'][:12]}…)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-only", action="store_true", help="기존 번들 manifest/금지 문자열만 검사")
    args = ap.parse_args()
    if args.verify_only:
        mf = OUT_DIR / "manifest.json"
        if not mf.is_file():
            raise SystemExit("build/kordoc-bundle/manifest.json 없음 — 먼저 빌드하세요")
        m = json.loads(mf.read_text(encoding="utf-8"))
        for f in m["files"]:
            p = OUT_DIR / f["path"]
            if not p.is_file() or sha256_file(p) != f["sha256"]:
                raise SystemExit(f"bundle 파일 불일치: {f['path']}")
        print(f"[kordoc] verify OK ({m['total_bytes'] / (1024 * 1024):.1f} MiB)")
    else:
        build()
