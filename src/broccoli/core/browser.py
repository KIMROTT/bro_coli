"""브로콜리 전용 브라우저 관리자 (M5-2).

- PC에 이미 설치된 Microsoft Edge(없으면 Chrome)를 **브로콜리 전용 프로필**
  (`<데이터 폴더>/browser/profile`)로 실행한다. 개인 브라우저 프로필과 완전히 분리된다.
- 제어는 CDP(`core/cdp.py`)로 `127.0.0.1` 임시 포트에 붙는다(`--remote-debugging-port=0` →
  `<프로필>/DevToolsActivePort`).
- 기본은 헤드리스(`--headless=new`). `ensure(headless=False)` 로 부르면 같은 프로필의 **헤드풀 창**으로
  다시 띄운다(마지막 URL 복원 → 로그인 세션 유지). 앱이 유휴 10분/종료되면 프로세스를 닫는다.
- 페이지 안에서 실행하는 스크립트는 고정 주입 스크립트(스냅샷·요소 위치·값 입력)뿐이다(임의 JS 실행 도구 없음).
- 문서 이동(`Page.frameNavigated`·`Network.requestWillBeSent` Document)마다 `set_guard` 로 넘긴 URL 검사기를
  다시 적용한다 — 위반이면 `Page.stopLoading` 후 `BrowserPolicyError`.
"""

from __future__ import annotations

import atexit
import base64
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from urllib.parse import urlparse
from dataclasses import dataclass
from pathlib import Path

from . import browser_session
from .cdp import CDPClient, CDPError

# v0.8.6 M-5: CDP 포트 노출 시간을 줄인다(유휴 10분 → 2분). 브라우저는 다음 요청 때 다시 띄운다.
IDLE_SECONDS = 120
GRACEFUL_CLOSE_S = 5.0  # Browser.close 후 쿠키·프로필 flush를 기다리는 시간
LAUNCH_TIMEOUT_S = 10.0
LOAD_TIMEOUT_S = 15.0
ACTION_WAIT_S = 8.0
SETTLE_QUIET_S = 0.4
DEVTOOLS_FILE = "DevToolsActivePort"
ENV_BROWSER_PATH = "BROCCOLI_BROWSER_PATH"
# v0.5.2 P0: Edge 검증 실측으로 확정한 값들
PROFILE_IN_USE_EXIT = 21        # 같은 프로필을 다른 Edge 가 잡고 있으면 두 번째 인스턴스가 즉시 이 코드로 끝난다
CRASHPAD_VERSION = 7            # Edge 159 Crashpad settings.dat 기대 버전(매직 sdPC)
CRASHPAD_MAGIC = b"sdPC"
PROFILE_LOCK_RETRY_S = 0.25     # 프로필 잠금 해제 뒤 재시도 전 여유
PROFILE_UNLOCK_WAIT_S = 2.5     # 잠금 해제를 기다리는 최대 시간
# v0.5.4: 백엔드 자가 정리 — 잔존 잠금 파일 제거 · 핸드오프(종료 코드 0) 새 임시 프로필 재시도 · Chrome 자동 폴백
PROFILE_LOCK_FILES = ("SingletonLock", "SingletonSocket", "SingletonCookie", "lockfile")
FRESH_PROFILE_PREFIX = "profile-fresh-"
HANDOFF_ERROR = "브라우저가 기존 인스턴스로 넘겨져(종료 코드 0) CDP 연결에 실패했어요"
# v0.5.4 근본 원인(실측): 부모 프로세스의 __COMPAT_LAYER=DetectorsAppHealth 를 물려받은 msedge.exe 는
# 0.2초 만에 exit 0 으로 끝나고 CDP 포트를 열지 않는다(Default·Crashpad 만 갱신). 브라우저 자식에게는
# 이 호환성 계층과 Chromium 내부 파이프 변수를 넘기지 않는다.
BROWSER_ENV_STRIP = ("__COMPAT_LAYER", "CHROME_CRASHPAD_PIPE_NAME", "CHROME_HEADLESS", "CHROME_DESKTOP",
                     "CHROME_RESTART")
DEFAULT_BROWSER_CHOICES = ("edge", "chrome")


class BrowserError(Exception):
    """브라우저 도구 오류. kind: permanent | transient | policy | sensitive | no_browser"""

    def __init__(self, message: str, kind: str = "permanent"):
        super().__init__(message)
        self.message = message
        self.kind = kind


class BrowserPolicyError(BrowserError):
    """페이지 이동이 URL 안전 검사에서 막혔을 때."""

    def __init__(self, message: str):
        super().__init__(message, "policy")


# ── 고정 주입 스크립트(페이지에서만 실행) ───────────────────────────────
SNAPSHOT_SCRIPT = r"""(function(){/*BROCCOLI_SNAPSHOT*/
  try {
    var fieldSel = 'input,textarea,select,[contenteditable],[role="textbox"],[role="combobox"],[role="searchbox"]';
    var sel = 'a[href],button,[role="button"],[role="link"],[role="checkbox"],[role="tab"],[role="menuitem"],[role="option"],[onclick],summary';
    function styleOk(el) {
      var cs = window.getComputedStyle(el);
      if (!cs || cs.visibility === 'hidden' || cs.display === 'none' || cs.opacity === '0') return false;
      return true;
    }
    /* v0.7.4: Gmail 버튼의 aria-label·data-tooltip·innerText 에 섞인 양방향 제어 문자를 지운다. */
    function clean(value) {
      return String(value || '').replace(/[\u200e\u200f\u202a-\u202e]/g, '').replace(/\s+/g, ' ').trim();
    }
    function isVisible(el) {
      var r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return false;
      return styleOk(el);
    }
    function isEditable(el) {
      var tag = el.tagName.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return false;
      var ce = el.getAttribute('contenteditable');
      if (ce !== null && String(ce).toLowerCase() !== 'false') return true;
      return (el.getAttribute('role') || '').toLowerCase() === 'textbox';
    }
    function isField(el) {
      var tag = el.tagName.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return true;
      if (isEditable(el)) return true;
      var role = (el.getAttribute('role') || '').toLowerCase();
      return role === 'combobox' || role === 'searchbox';
    }
    /* v0.7.1: 입력칸은 폭이 아주 좁게(1px) 숨겨진 경우도 있다(예: Gmail 받는사람).
       라벨·역할이 있으면 높이만 보고 포함한다(모달·작성창 입력칸이 목록 상한에 밀리지 않게 입력칸을 먼저 모은다). */
    function isUsableField(el) {
      if (!styleOk(el) || el.disabled || el.readOnly) return false;
      var r = el.getBoundingClientRect();
      if (r.height < 2) return false;
      if (r.width >= 2) return true;
      var hint = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('placeholder') || '') + ' ' + (el.getAttribute('role') || '');
      return !!hint.trim();
    }
    var vis = [];
    function push(el) { if (vis.length < 80 && vis.indexOf(el) === -1) vis.push(el); }
    // 1) 입력칸 먼저 — Gmail 작성창처럼 DOM 뒤쪽에 붙는 입력칸도 항상 포함한다
    var fields = Array.prototype.slice.call(document.querySelectorAll(fieldSel));
    for (var f = 0; f < fields.length; f++) {
      if (!isField(fields[f]) || !isUsableField(fields[f])) continue;
      push(fields[f]);
      if (vis.length >= 80) break;
    }
    /* v0.7.3: Gmail '보내기'처럼 aria-label·data-tooltip·글자가 보내기/Send 인 버튼은
       DOM 뒤쪽·상한(80) 밖에 밀리지 않도록 일반 클릭 요소보다 먼저 모은다. */
    var sendSel = '[role="button"],button,div[data-tooltip]';
    var sendCands = Array.prototype.slice.call(document.querySelectorAll(sendSel));
    for (var s = 0; s < sendCands.length && vis.length < 80; s++) {
      var se = sendCands[s];
      var st = clean((se.getAttribute('aria-label') || '') + ' ' + (se.getAttribute('data-tooltip') || '') + ' ' +
                     (se.innerText || se.textContent || ''));
      if (!/(보내기|(^|[^a-z])send([^a-z]|$))/i.test(st)) continue;
      if (!isVisible(se)) continue;
      push(se);
    }
    // 2) 그다음 클릭·선택할 수 있는 요소
    var all = Array.prototype.slice.call(document.querySelectorAll(sel));
    for (var k = 0; k < all.length && vis.length < 80; k++) {
      if (isVisible(all[k])) push(all[k]);
    }
    window.__broccoliEls = vis;
    var els = vis.map(function (el, i) {
      var tag = el.tagName.toLowerCase();
      var role = el.getAttribute('role') || '';
      var type = (el.getAttribute('type') || '').toLowerCase();
      if (tag === 'input' && !type) type = 'text';
      var editable = isEditable(el);
      var ce = el.getAttribute('contenteditable');
      var ac = (el.getAttribute('autocomplete') || '').toLowerCase();
      var hint = ((el.getAttribute('name') || '') + ' ' + (el.getAttribute('id') || '') + ' ' +
                  (el.getAttribute('placeholder') || '') + ' ' + (el.getAttribute('aria-label') || '')).toLowerCase();
      var sens = el.getAttribute('data-broc-secret') === '1' || (tag === 'input' && type === 'password') ||
                 /^cc-|one-time-code/.test(ac) ||
                 ((tag === 'input' || editable) &&
                  /password|passwd|비밀번호|카드|card|cvc|cvv|주민|계좌|인증번호|otp/.test(hint));
      var text = '';
      if (!sens) {
        text = clean(el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('data-tooltip') ||
                     el.getAttribute('title') || el.getAttribute('placeholder') || '').slice(0, 80);
      }
      var href = '';
      if (tag === 'a' && el.href) {
        try { var u = new URL(el.href, location.href);
              href = (u.origin === location.origin) ? (u.pathname + u.search) : u.hostname; } catch (e) { href = ''; }
      }
      var label = sens ? '' : clean(el.getAttribute('aria-label') || el.getAttribute('data-tooltip') ||
                                    el.getAttribute('placeholder') || '').slice(0, 80);
      /* v0.7.1: 입력칸의 바깥 상자 라벨을 별칭으로 붙인다.
         예: Gmail 받는사람 칸은 input aria-label 이 '수신자', 바깥 div aria-label 이 '받는사람' 이라
         모델이 '받는사람'으로 찾아도 잡히게 label 에 '수신자 (받는사람)'처럼 적는다. */
      var alias = '';
      if (!sens && (tag === 'input' || tag === 'textarea' || editable || role === 'combobox' || role === 'textbox')) {
        var p = el.parentElement, hop = 0;
        while (p && hop < 12) {
          var pn = String(p.getAttribute('name') || '').toLowerCase();
          if (pn === 'to') { alias = '받는사람'; break; }
          if (pn === 'cc') { alias = '참조'; break; }
          if (pn === 'bcc') { alias = '숨은참조'; break; }
          var pa = clean(p.getAttribute('aria-label') || '');
          if (/^(받는사람|참조|숨은참조|제목|메일 본문|본문|메시지 본문)$/.test(pa)) { alias = pa; break; }
          p = p.parentElement; hop += 1;
        }
        if (alias && label && alias !== label && label.indexOf(alias) === -1) {
          label = (label + ' (' + alias + ')').slice(0, 80);
        } else if (alias && !label) {
          label = alias.slice(0, 80);
        }
      }
      var cls = String(el.getAttribute('class') || '').slice(0, 60);
      /* v0.7.5: 지금 화면에서 다른 요소에 가려진 버튼은 후보에서 먼저 제외한다. */
      var covered = false;
      try {
        var er = el.getBoundingClientRect();
        if (er.width >= 2 && er.height >= 2) {
          var ex = er.left + er.width / 2, ey = er.top + er.height / 2;
          if (ex >= 0 && ey >= 0 && ex < window.innerWidth && ey < window.innerHeight) {
            var topEl = document.elementFromPoint(ex, ey);
            if (topEl && topEl !== el && !el.contains(topEl) && !topEl.contains(el)) covered = true;
          }
        }
      } catch (e) {}
      return {ref: 'e' + (i + 1), tag: tag, role: role, type: type,
              text: sens ? '(민감 입력칸)' : text,
              placeholder: sens ? '' : clean(el.getAttribute('placeholder') || '').slice(0, 80),
              href: href, disabled: !!(el.disabled || el.getAttribute('aria-disabled') === 'true'),
              covered: covered, sensitive: sens,
              editable: !!editable, contenteditable: (editable && ce !== null) ? String(ce) : '',
              label: label, alias: alias, cls: cls};
    });
    return JSON.stringify({ok: true, url: location.href, title: document.title,
                           text: document.body ? (document.body.innerText || '') : '', els: els});
  } catch (e) { return JSON.stringify({ok: false, err: String(e)}); }
})()"""


def rect_script(index: int) -> str:
    return ("(function(){/*BROCCOLI_RECT:%d*/"
            "try{var el=window.__broccoliEls&&window.__broccoliEls[%d];"
            "if(!el)return JSON.stringify({ok:false,err:'no_el'});"
            "el.scrollIntoView({block:'center',inline:'center'});"
            "var r=el.getBoundingClientRect();"
            "var x=Math.round(r.left+r.width/2),y=Math.round(r.top+r.height/2);"
            "var hit=document.elementFromPoint(x,y);"
            "var ok=!!hit&&(hit===el||el.contains(hit));"
            "return JSON.stringify({ok:true,x:x,y:y,w:Math.round(r.width),h:Math.round(r.height),hit:ok});"
            "}catch(e){return JSON.stringify({ok:false,err:String(e)});}})()") % (index, index)


def fill_script(index: int, value: str, clear: bool) -> str:
    val = json.dumps(str(value), ensure_ascii=True)
    prev = "''" if clear else "(el.value||'')"
    return ("(function(v){/*BROCCOLI_FILL*/"
            "try{var el=window.__broccoliEls&&window.__broccoliEls[%d];"
            "if(!el)return JSON.stringify({ok:false,err:'no_el'});"
            "el.scrollIntoView({block:'center'});try{el.focus();}catch(e){}"
            "var tag=el.tagName.toLowerCase();var type=(el.getAttribute('type')||'').toLowerCase();"
            "if(tag==='input'&&type==='password')return JSON.stringify({ok:false,err:'sensitive'});"
            "var proto=(tag==='textarea')?HTMLTextAreaElement.prototype:(tag==='select'?HTMLSelectElement.prototype:HTMLInputElement.prototype);"
            "var d=Object.getOwnPropertyDescriptor(proto,'value');"
            "var next=%s+v;"
            "if(d&&d.set){d.set.call(el,next);}else{el.value=next;}"
            "el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));"
            "return JSON.stringify({ok:true,tag:tag,type:type});"
            "}catch(e){return JSON.stringify({ok:false,err:String(e)});}})(%s)") % (index, prev, val)


def rich_focus_script(index: int) -> str:
    """리치 에디터(contenteditable·role=textbox) 포함 요소의 위치·포커스·입력 전 길이를 읽는다."""
    return ("(function(){/*BROCCOLI_RICHFOCUS:%d*/"
            "try{var el=window.__broccoliEls&&window.__broccoliEls[%d];"
            "if(!el)return JSON.stringify({ok:false,err:'no_el'});"
            "var tag=el.tagName.toLowerCase();var role=(el.getAttribute('role')||'').toLowerCase();"
            "var type=(el.getAttribute('type')||'').toLowerCase();"
            "var ce=el.getAttribute('contenteditable');"
            "var rich=(tag!=='input'&&tag!=='textarea'&&tag!=='select')&&"
            "(el.isContentEditable||role==='textbox'||(ce!==null&&String(ce).toLowerCase()!=='false'));"
            "if(tag==='input'&&type==='password')return JSON.stringify({ok:false,err:'sensitive'});"
            "if(rich){var hint=((el.getAttribute('name')||'')+' '+(el.getAttribute('id')||'')+' '+(el.getAttribute('placeholder')||'')+' '+(el.getAttribute('aria-label')||'')).toLowerCase();"
            "if(el.getAttribute('data-broc-secret')==='1'||/password|passwd|비밀번호|카드|card|cvc|cvv|주민|계좌|인증번호|otp/.test(hint))"
            "return JSON.stringify({ok:false,err:'sensitive'});}"
            "el.scrollIntoView({block:'center',inline:'center'});"
            "var r=el.getBoundingClientRect();"
            "var x=Math.round(r.left+r.width/2),y=Math.round(r.top+r.height/2);"
            "var hit=document.elementFromPoint(x,y);var hitOk=!!hit&&(hit===el||el.contains(hit));"
            "if(!hitOk){try{el.focus();}catch(e){}}"
            "if(!el.__brocHooked){el.__brocInput=0;try{el.addEventListener('input',function(){el.__brocInput=(el.__brocInput||0)+1;});el.__brocHooked=true;}catch(e){}}"
            "else{el.__brocInput=0;}"
            "var before=String(el.innerText||el.value||el.textContent||'').length;"
            "return JSON.stringify({ok:true,rich:rich,tag:tag,role:role,x:x,y:y,w:Math.round(r.width),h:Math.round(r.height),"
            "hit:hitOk,before:before});"
            "}catch(e){return JSON.stringify({ok:false,err:String(e)});}})()") % (index, index)


def rich_readback_script(index: int) -> str:
    """리치 에디터 입력 뒤 반영 여부(텍스트 길이·input 이벤트 횟수)를 읽는다."""
    return ("(function(){/*BROCCOLI_RICHREAD:%d*/"
            "try{var el=window.__broccoliEls&&window.__broccoliEls[%d];"
            "if(!el)return JSON.stringify({ok:false,err:'no_el'});"
            "var txt=String(el.innerText||el.value||el.textContent||'');"
            "return JSON.stringify({ok:true,len:txt.length,inputs:(el.__brocInput||0)});"
            "}catch(e){return JSON.stringify({ok:false,err:String(e)});}})()") % (index, index)


# ── 보안 로그인: 금고 값 입력용 고정 스크립트 (v0.5.2 P1) ─────────────
# 값(비밀번호)은 이 스크립트에 절대 넣지 않는다 — 입력칸을 찾아 포커스만 잡고, 값은 CDP Input.insertText 로 보낸다.
SECRET_FOCUS_SCRIPT = r"""(function(kind){/*BROCCOLI_SECRET_FOCUS*/
  try {
    function vis(el){ if(!el) return false; var r=el.getBoundingClientRect();
      if(r.width<2||r.height<2) return false; var cs=getComputedStyle(el);
      if(!cs||cs.visibility==='hidden'||cs.display==='none'||cs.opacity==='0') return false;
      if(el.disabled||el.readOnly) return false; return true; }
    function typeOf(el){ var t=(el.getAttribute('type')||'text').toLowerCase(); return t||'text'; }
    var all=Array.prototype.slice.call(document.querySelectorAll('input'));
    var pw=null;
    for(var i=0;i<all.length;i++){ if(typeOf(all[i])==='password' && vis(all[i])){ pw=all[i]; break; } }
    var el=null;
    if(kind==='password'){ el=pw; }
    else {
      var scope=(pw&&pw.form)?Array.prototype.slice.call(pw.form.querySelectorAll('input')):all;
      var cands=scope.filter(function(x){ if(!vis(x)) return false; var t=typeOf(x);
        return t==='text'||t==='email'||t==='tel'||t==='number'; });
      var pref=null;
      for(var j=0;j<cands.length;j++){
        var ac=(cands[j].getAttribute('autocomplete')||'').toLowerCase();
        var hint=((cands[j].getAttribute('name')||'')+' '+(cands[j].getAttribute('id')||'')+' '+
                  (cands[j].getAttribute('placeholder')||'')+' '+(cands[j].getAttribute('aria-label')||'')).toLowerCase();
        if(/username|email|user|login|(^|[^a-z])id([^a-z]|$)|아이디|이메일/.test(ac+' '+hint)){ pref=cands[j]; break; }
      }
      if(!pref && pw && pw.form){
        for(var k=0;k<cands.length;k++){
          try{ if(cands[k].compareDocumentPosition(pw) & Node.DOCUMENT_POSITION_FOLLOWING) pref=cands[k]; }catch(e){}
        }
      }
      if(!pref && cands.length) pref=cands[0];
      el=pref;
    }
    if(!el) return JSON.stringify({ok:false, err:'no_field'});
    if(kind==='password'){ try{ el.setAttribute('data-broc-secret','1'); }catch(e){} }
    try{ el.scrollIntoView({block:'center'}); }catch(e){}
    try{ el.focus(); }catch(e){}
    try{ if(el.setSelectionRange){ el.setSelectionRange(0, String(el.value||'').length); } else if(el.select){ el.select(); } }catch(e){}
    return JSON.stringify({ok:true, tag:el.tagName.toLowerCase(), type:typeOf(el)});
  } catch(e){ return JSON.stringify({ok:false, err:String(e)}); }
})(__KIND__)"""

# 페이지에 비밀번호 값(또는 금고 값으로 채운 칸)이 남아 있는지 — 스크린샷 차단 판단용(확인 실패 시 보수적으로 '있음')
SECRET_PRESENT_SCRIPT = r"""(function(){/*BROCCOLI_SECRET_PRESENT*/
  try {
    var els=document.querySelectorAll('input[type="password"], input[data-broc-secret="1"]');
    for(var i=0;i<els.length;i++){ if(String(els[i].value||'').length>0) return '1'; }
    return '0';
  } catch(e){ return '1'; }
})()"""


def secret_focus_script(kind: str) -> str:
    """kind: 'password' | 'username' — __KIND__ 자리에 JSON 문자열 리터럴을 넣는다."""
    return SECRET_FOCUS_SCRIPT.replace("__KIND__", json.dumps("password" if str(kind) == "password" else "username"))


# ── 브라우저 탐지 ────────────────────────────────────────────────────
def _browser_candidates() -> list[str]:
    out: list[str] = []
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
        out = [
            str(Path(pf86) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(pf86) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        ]
    else:
        for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
            found = shutil.which(name)
            if found:
                out.append(found)
    return out


def browser_kind(exe: str) -> str:
    """실행 파일 이름으로 브라우저 종류를 판별한다: 'edge' | 'chrome' | ''."""
    name = Path(str(exe or "")).name.lower()
    if name.startswith("msedge"):
        return "edge"
    if name.startswith("chrome"):
        return "chrome"
    return ""


def normalize_browser_choice(value: str | None) -> str:
    """v0.5.6: browser_open 의 browser 인자 정규화 — ''(auto) | 'edge' | 'chrome'."""
    raw = str(value or "").strip().lower()
    if raw in ("", "auto", "default", "기본", "설정"):
        return ""
    if raw in ("chrome", "크롬", "google chrome", "구글 크롬", "google-chrome"):
        return "chrome"
    if raw in ("edge", "엣지", "msedge", "microsoft edge", "마이크로소프트 엣지"):
        return "edge"
    raise ValueError("browser 는 auto, edge, chrome 중 하나여야 해요.")


def browser_child_env(base: dict | None = None) -> dict:
    """브라우저(Edge/Chrome) 자식 프로세스에 넘길 환경 — Chromium 을 깨뜨리는 상속 변수를 뺀다.

    실측: `__COMPAT_LAYER=DetectorsAppHealth` 가 환경에 있으면 msedge.exe 가 즉시 exit 0 으로 끝나
    "기존 인스턴스로 넘겨져(종료 코드 0)" 오류가 난다(프로세스도 잠금 파일도 없는데도). 앱이 어떤
    런처(호환성 계층·브라우저·업데이터)에서 시작됐든 브라우저는 깨끗한 환경으로 띄운다.
    """
    env = dict(os.environ if base is None else base)
    strip = {name.upper() for name in BROWSER_ENV_STRIP}
    for key in list(env):
        if str(key).upper() in strip:
            env.pop(key, None)
    return env


def _installed_candidates(kind: str) -> list[str]:
    out: list[str] = []
    for cand in _browser_candidates():
        try:
            if cand and Path(cand).is_file() and browser_kind(cand) == kind:
                out.append(cand)
        except OSError:
            continue
    return out


def detect_browser(preferred: str | None = None) -> str | None:
    """환경변수 BROCCOLI_BROWSER_PATH → (선호) → Edge → Chrome 순서로 실행 파일 경로를 찾는다.

    preferred='edge'|'chrome' 이면 그 브라우저를 먼저 찾고, 없을 때만 나머지로 넘어간다(기본 Edge 우선).
    경로가 `.py` 면 테스트용 가짜 브라우저로 보고 현재 파이썬 인터프리터로 실행한다.
    """
    override = (os.environ.get(ENV_BROWSER_PATH) or "").strip().strip('"')
    if override and Path(override).is_file():
        return override
    order = ["edge", "chrome"]
    want = str(preferred or "").strip().lower()
    if want in order:
        order = [want] + [k for k in order if k != want]
    for kind in order:
        found = _installed_candidates(kind)
        if found:
            return found[0]
    return None


def _proxy_flags() -> list[str]:
    """프록시 인자 — 헤드리스 Edge 는 WPAD 자동 감지에서 멈출 수 있어 자동 감지를 끈다.

    명시적 프록시(환경변수 HTTP(S)_PROXY 또는 Windows 인터넷 설정 ProxyEnable=1)가 있으면
    그 주소를 --proxy-server 로 넘기고, 없으면 --no-proxy-server 로 직접 연결한다.
    """
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = (os.environ.get(key) or "").strip()
        if val.startswith(("http://", "https://")):
            return [f"--proxy-server={val.split('://', 1)[1].rstrip('/')}"]
    if os.name == "nt":
        try:
            import winreg  # noqa: PLC0415 — Windows 전용
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
                enabled = int(winreg.QueryValueEx(key, "ProxyEnable")[0] or 0)
                server = str(winreg.QueryValueEx(key, "ProxyServer")[0] or "").strip()
            if enabled and server:
                return [f"--proxy-server={server}"]
        except Exception:  # noqa: BLE001 — 레지스트리를 못 읽으면 직접 연결로 간다
            pass
    return ["--no-proxy-server"]


def launch_command(exe: str) -> list[str]:
    if exe.lower().endswith(".py"):
        return [sys.executable, exe]
    return [exe]


def _pick_free_loopback_port() -> int:
    """루프백 임시 포트 예약 — --remote-debugging-port=0 파일 경합을 줄인다."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])
    except OSError:
        return 0


def _tcp_ready(port: int, timeout: float = 0.25) -> bool:
    if not (0 < int(port) < 65536):
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _devtools_http_version(port: int, timeout: float = 0.5) -> dict:
    """CDP HTTP /json/version — 프록시를 타지 않고 127.0.0.1 에서 직접 확인한다."""
    if not (0 < int(port) < 65536):
        return {}
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(f"http://127.0.0.1:{int(port)}/json/version",
                                     headers={"Accept": "application/json"})
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def build_launch_args(exe: str, headless: bool, profile: Path | str, port: int) -> list[str]:
    """브라우저 실행 인자(테스트 가능한 순수 함수). 시작 부스트·백그라운드 유지·첫 실행 마법사를 끈다."""
    common = [
        f"--user-data-dir={Path(profile)}",
        f"--remote-debugging-port={int(port)}",
        "--remote-debugging-address=127.0.0.1",
        "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
        "--disable-background-networking", "--disable-component-update", "--disable-sync",
        "--disable-default-apps", "--no-service-autorun",
        "--disable-crash-reporter",   # v0.5.2: Edge 자동 업데이트 직후 Crashpad settings 불일치 노이즈 제거
        "--disable-features=msEdgeFirstRunExperience,msEdgeStartupBoost,msEdgeSidebarV2",
        "--lang=ko-KR",
    ] + _proxy_flags()
    if headless:
        common += ["--headless=new"]
    else:
        common += ["--window-size=1280,900"]
    return launch_command(exe) + common + ["about:blank"]


def repair_stale_crashpad(profile: Path | str, *, force: bool = False) -> bool:
    """업데이트 직후 Crashpad settings 불일치 → 그 폴더만 지워 Edge 가 새로 만들게 한다(프로필 데이터는 유지)."""
    root = Path(profile) / "Crashpad"
    if not root.exists():
        return False
    if not force and not crashpad_is_stale(profile):
        return False
    try:
        shutil.rmtree(root, ignore_errors=True)
    except OSError:
        return False
    return not root.exists()


def crashpad_is_stale(profile: Path | str) -> bool:
    """`<프로필>/Crashpad/settings.dat` 이 매직 sdPC · 버전 7 형식이 아니면 True."""
    settings = Path(profile) / "Crashpad" / "settings.dat"
    try:
        with open(settings, "rb") as fh:
            head = fh.read(8)
    except OSError:
        return False
    if len(head) < 8:
        return True
    return head[:4] != CRASHPAD_MAGIC or int.from_bytes(head[4:8], "little") != CRASHPAD_VERSION


def _wait_profile_unlocked(profile: Path | str, *, timeout: float = PROFILE_UNLOCK_WAIT_S) -> bool:
    """전용 프로필을 물고 있는 프로세스가 사라질 때까지 잠깐 기다린다(프로필 잠금 해제)."""
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        try:
            if not list_profile_processes(profile):
                return True
        except Exception:  # noqa: BLE001
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def _alternate_browser_path(exe: str) -> str | None:
    """1순위 브라우저가 미설치·복구 불가로 실패했을 때 시도할 나머지 브라우저(Edge ↔ Chrome)."""
    try:
        current = Path(exe).resolve()
    except OSError:
        current = Path(exe)
    cur_kind = browser_kind(exe)
    other = "chrome" if cur_kind == "edge" else ("edge" if cur_kind == "chrome" else "")
    if other:
        for cand in _installed_candidates(other):
            try:
                if Path(cand).resolve() != current:
                    return cand
            except OSError:
                continue
    for cand in _browser_candidates():
        try:
            p = Path(cand)
            if p.is_file() and p.resolve() != current:
                return str(p)
        except OSError:
            continue
    return None


def clear_profile_locks(profile: Path | str) -> list[str]:
    """v0.5.4: 비정상 종료가 남긴 Chromium 싱글턴 잠금 파일(SingletonLock·lockfile 등)을 지운다.

    이 전용 프로필을 물고 있는 프로세스가 **없을 때만** 부른다(실행 중 프로세스의 잠금을 지우면 프로필이 깨진다).
    """
    removed: list[str] = []
    root = Path(profile)
    for name in PROFILE_LOCK_FILES:
        target = root / name
        try:
            if target.is_symlink() or target.is_file():
                target.unlink()
                removed.append(name)
        except OSError:
            continue
    return removed


# ── 브로콜리 전용 프로필 프로세스 추적·정리 ───────────────────────────
# Chromium(Edge/Chrome)은 `--user-data-dir` 로 지정한 프로필마다 싱글턴 파이프를 만든다.
# 같은 프로필로 새 프로세스를 띄우면 기존 프로세스에 위임하고 즉시 0 으로 끝날 수 있으므로,
# 실행 전에 이 전용 프로필을 물고 있는 프로세스(명령줄의 --user-data-dir 값이 정확히 일치하는 것만!)
# 를 찾아 살아있는 CDP 세션은 재사용하고 응답 없는 좀비는 트리째 종료한다.
# 사용자의 평소 Chrome/Edge 는 다른 프로필을 쓰므로 이 필터에 절대 걸리지 않는다.

UDD_FLAG = "--user-data-dir="


@dataclass(frozen=True)
class ProfileProcess:
    pid: int
    ppid: int
    name: str
    command_line: str


def extract_user_data_dirs(command_line: str) -> list[str]:
    """명령줄에서 `--user-data-dir=` 값들을 꺼낸다(따옴표 세 형태 모두 지원).

    - `--user-data-dir=C:\\path\\p`
    - `--user-data-dir="C:\\path with space\\p"`
    - `"--user-data-dir=C:\\path with space\\p"`  ← Windows Popen 이 인자 전체를 따옴표로 감싼 형태
    """
    if not command_line:
        return []
    out: list[str] = []
    n = len(command_line)
    start = 0
    while True:
        idx = command_line.find(UDD_FLAG, start)
        if idx < 0:
            break
        prev = command_line[idx - 1] if idx > 0 else " "
        if prev not in (" ", "\t", "\r", "\n", '"'):
            start = idx + 1
            continue
        pos = idx + len(UDD_FLAG)
        if pos >= n:
            break
        if command_line[pos] == '"':
            end = command_line.find('"', pos + 1)
            if end < 0:
                value, start = command_line[pos + 1:], n
            else:
                value, start = command_line[pos + 1:end], end + 1
        elif prev == '"':
            end = command_line.find('"', pos)
            if end < 0:
                value, start = command_line[pos:], n
            else:
                value, start = command_line[pos:end], end + 1
        else:
            end = pos
            while end < n and command_line[end] not in (" ", "\t", "\r", "\n", '"'):
                end += 1
            value, start = command_line[pos:end], end
        value = value.strip().strip('"')
        if value:
            out.append(value)
        else:
            start = max(start, idx + len(UDD_FLAG))
    return out


def _normalize_profile_path(path: Path | str) -> str:
    text = str(path).strip().strip('"')
    try:
        text = str(Path(text).resolve())
    except (OSError, ValueError, RuntimeError):
        try:
            text = os.path.abspath(text)
        except (OSError, ValueError):
            pass
    return os.path.normcase(os.path.normpath(text))


def _command_line_matches_profile(command_line: str, profile_dir: Path | str) -> bool:
    target = _normalize_profile_path(profile_dir)
    return any(_normalize_profile_path(value) == target for value in extract_user_data_dirs(command_line))


def _is_headless_command_line(command_line: str) -> bool:
    """명령줄에 --headless(/=new) 플래그가 있는지."""
    text = str(command_line or "")
    token = "--headless"
    start = 0
    while True:
        idx = text.find(token, start)
        if idx < 0:
            return False
        after = idx + len(token)
        prev = text[idx - 1] if idx > 0 else " "
        nxt = text[after] if after < len(text) else " "
        if prev in (" ", "\t", "\r", "\n", '"') and nxt in (" ", "\t", "\r", "\n", '"', "="):
            return True
        start = idx + 1


# ── OS 프로세스 목록 ─────────────────────────────────────────
_win_api_cache: dict | None = None
_WIN_PROCESS_QUERY_INFORMATION = 0x0400
_WIN_PROCESS_VM_READ = 0x0010
_WIN_PROCESS_TERMINATE = 0x0001
_WIN_TH32CS_SNAPPROCESS = 0x00000002


def _win_api() -> dict:
    global _win_api_cache
    if _win_api_cache is not None:
        return _win_api_cache
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
        ]

    class PROCESS_BASIC_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("Reserved1", ctypes.c_void_p), ("PebBaseAddress", ctypes.c_void_p),
            ("Reserved2", ctypes.c_void_p), ("Reserved3", ctypes.c_void_p),
            ("UniqueProcessId", ctypes.c_void_p), ("Reserved4", ctypes.c_void_p),
        ]

    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32FirstW.restype = wintypes.BOOL
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.restype = wintypes.BOOL
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    k32.ReadProcessMemory.restype = wintypes.BOOL
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.TerminateProcess.restype = wintypes.BOOL
    k32.IsWow64Process.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    k32.IsWow64Process.restype = wintypes.BOOL
    ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, wintypes.ULONG, ctypes.c_void_p,
                                                wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
    ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    _win_api_cache = {
        "ctypes": ctypes, "wintypes": wintypes, "k32": k32, "ntdll": ntdll,
        "PROCESSENTRY32W": PROCESSENTRY32W, "PROCESS_BASIC_INFORMATION": PROCESS_BASIC_INFORMATION,
    }
    return _win_api_cache


def _win_process_cmdline(pid: int) -> str | None:
    """Win32 PEB 를 읽어 대상 프로세스의 전체 명령줄을 꺼낸다(같은 사용자·일반 권한 프로세스만)."""
    api = _win_api()
    ctypes = api["ctypes"]
    wintypes = api["wintypes"]
    k32, ntdll = api["k32"], api["ntdll"]
    handle = k32.OpenProcess(_WIN_PROCESS_QUERY_INFORMATION | _WIN_PROCESS_VM_READ, False, int(pid))
    if not handle:
        return None
    try:
        pbi = api["PROCESS_BASIC_INFORMATION"]()
        status = ntdll.NtQueryInformationProcess(handle, 0, ctypes.byref(pbi), ctypes.sizeof(pbi), None)
        if status != 0 or not pbi.PebBaseAddress:
            return None
        peb = int(pbi.PebBaseAddress)
        wow = wintypes.BOOL()
        is_wow = bool(k32.IsWow64Process(handle, ctypes.byref(wow)) and wow.value)

        def read(addr: int, size: int) -> bytes | None:
            try:
                buf = ctypes.create_string_buffer(size)
                got = ctypes.c_size_t(0)
                ok = k32.ReadProcessMemory(handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(got))
                if not ok or got.value < size:
                    return None
                return buf.raw
            except Exception:  # noqa: BLE001
                return None

        # WOW64(32비트) 대상은 32비트 PEB/RTL_USER_PROCESS_PARAMETERS 오프셋, 아니면 64비트
        layouts = [(0x10, 0x40, 4)] if is_wow and ctypes.sizeof(ctypes.c_void_p) == 8 else [(0x20, 0x70, 8)]
        for pp_off, cmd_off, ptr_size in layouts:
            raw = read(peb + pp_off, ptr_size)
            if not raw:
                continue
            params = int.from_bytes(raw, "little")
            if not params:
                continue
            us = read(params + cmd_off, (8 if ptr_size == 8 else 4) + ptr_size)
            buf_off = 8 if ptr_size == 8 else 4
            if not us or len(us) < buf_off + ptr_size:
                continue
            length = int.from_bytes(us[:2], "little")
            buffer = int.from_bytes(us[buf_off:buf_off + ptr_size], "little")
            if not length or not buffer or length > 65535:
                continue
            text = read(buffer, length)
            if text is None:
                continue
            return text.decode("utf-16-le", "replace")
        return None
    finally:
        k32.CloseHandle(handle)


def _windows_process_rows() -> list[ProfileProcess]:
    api = _win_api()
    ctypes = api["ctypes"]
    k32 = api["k32"]
    probe = _win_process_cmdline
    snap = k32.CreateToolhelp32Snapshot(_WIN_TH32CS_SNAPPROCESS, 0)
    if not snap:
        raise OSError("CreateToolhelp32Snapshot 실패")
    entry = api["PROCESSENTRY32W"]()
    entry.dwSize = ctypes.sizeof(entry)
    rows: list[ProfileProcess] = []
    me = os.getpid()
    try:
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            pid = int(entry.th32ProcessID)
            if pid > 0 and pid != me:
                cmd = probe(pid)
                if cmd:
                    rows.append(ProfileProcess(pid=pid, ppid=int(entry.th32ParentProcessID),
                                               name=str(entry.szExeFile), command_line=cmd))
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return rows


def _windows_live_pids() -> set[int]:
    api = _win_api()
    ctypes = api["ctypes"]
    k32 = api["k32"]
    snap = k32.CreateToolhelp32Snapshot(_WIN_TH32CS_SNAPPROCESS, 0)
    if not snap:
        return set()
    entry = api["PROCESSENTRY32W"]()
    entry.dwSize = ctypes.sizeof(entry)
    pids: set[int] = set()
    try:
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            pids.add(int(entry.th32ProcessID))
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return pids


def _windows_process_rows_powershell() -> list[ProfileProcess]:
    """네이티브 조회가 실패했을 때의 폴백(PowerShell CIM)."""
    script = ("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine "
              "| ConvertTo-Json -Compress")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cp = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                        timeout=20, creationflags=flags)
    if cp.returncode != 0 or not (cp.stdout or "").strip():
        return []
    import json as _json
    try:
        data = _json.loads(cp.stdout)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    rows: list[ProfileProcess] = []
    me = os.getpid()
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            pid = int(item.get("ProcessId") or 0)
            ppid = int(item.get("ParentProcessId") or 0)
        except (TypeError, ValueError):
            continue
        cmd = str(item.get("CommandLine") or "")
        if pid > 0 and pid != me and cmd:
            rows.append(ProfileProcess(pid=pid, ppid=ppid, name=str(item.get("Name") or ""), command_line=cmd))
    return rows


def _posix_process_rows() -> list[ProfileProcess]:
    rows: list[ProfileProcess] = []
    me = os.getpid()
    proc = Path("/proc")
    if proc.is_dir():
        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            if pid == me:
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
                stat = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if not raw:
                continue
            args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
            if not args:
                continue
            try:
                rparen = stat.rfind(")")
                fields = stat[rparen + 2:].split()
                ppid = int(fields[1])
            except (ValueError, IndexError):
                ppid = 0
            rows.append(ProfileProcess(pid=pid, ppid=ppid, name=args[0],
                                       command_line=subprocess.list2cmdline(args)))
        return rows
    # /proc 이 없는 POSIX(macOS 등)
    try:
        cp = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=10)
    except Exception:  # noqa: BLE001
        return []
    for line in (cp.stdout or "").splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if pid != me:
            rows.append(ProfileProcess(pid=pid, ppid=ppid, name=parts[2].split(" ", 1)[0],
                                       command_line=parts[2]))
    return rows


def _os_process_rows() -> list[ProfileProcess]:
    if os.name == "nt":
        try:
            return _windows_process_rows()
        except Exception:  # noqa: BLE001 — 네이티브 조회 실패 시 PowerShell 폴백
            return _windows_process_rows_powershell()
    return _posix_process_rows()


def _os_live_pids() -> set[int]:
    if os.name == "nt":
        try:
            return _windows_live_pids()
        except Exception:  # noqa: BLE001
            return set()
    alive: set[int] = set()
    if Path("/proc").is_dir():
        for entry in Path("/proc").iterdir():
            if entry.name.isdigit():
                alive.add(int(entry.name))
        return alive
    try:
        cp = subprocess.run(["ps", "-axo", "pid="], capture_output=True, text=True, timeout=10)
        for line in (cp.stdout or "").splitlines():
            if line.strip().isdigit():
                alive.add(int(line.strip()))
    except Exception:  # noqa: BLE001
        pass
    return alive


def list_profile_processes(profile_dir: Path | str) -> list[ProfileProcess]:
    """`--user-data-dir` 값이 이 전용 프로필과 정확히 일치하는 살아있는 프로세스만 돌려준다."""
    target = _normalize_profile_path(profile_dir)
    try:
        rows = _os_process_rows()
    except Exception:  # noqa: BLE001
        return []
    me = os.getpid()
    return [r for r in rows if r.pid != me and
            any(_normalize_profile_path(v) == target for v in extract_user_data_dirs(r.command_line))]


def _tree_kill_order(rows: list[ProfileProcess], matched: list[int]) -> list[int]:
    """매칭된 프로세스와 그 자식(손자 포함)을 자식→부모 순서로 나열한다."""
    children: dict[int, list[int]] = {}
    for r in rows:
        children.setdefault(r.ppid, []).append(r.pid)
    order: list[int] = []
    seen: set[int] = set()
    me = os.getpid()

    def visit(pid: int) -> None:
        if pid in seen or pid == me or pid <= 0:
            return
        seen.add(pid)
        for child in children.get(pid, ()):
            visit(child)
        order.append(pid)

    for pid in matched:
        visit(pid)
    return order


def _terminate_pid_list(pids: list[int]) -> None:
    if os.name == "nt":
        try:
            api = _win_api()
            k32 = api["k32"]
        except Exception:  # noqa: BLE001
            return
        me = os.getpid()
        for pid in pids:
            if pid <= 0 or pid == me:
                continue
            handle = k32.OpenProcess(_WIN_PROCESS_TERMINATE, False, int(pid))
            if not handle:
                continue
            try:
                k32.TerminateProcess(handle, 1)
            finally:
                k32.CloseHandle(handle)
        return
    import signal
    me = os.getpid()
    for pid in pids:
        if pid <= 0 or pid == me:
            continue
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


def _merge_process_rows(primary: list[ProfileProcess], extra: list[ProfileProcess]) -> list[ProfileProcess]:
    out: dict[int, ProfileProcess] = {}
    for row in list(extra) + list(primary):
        if row.pid > 0:
            out[row.pid] = row
    return list(out.values())


def _profile_processes_deep(profile_dir: Path | str) -> list[ProfileProcess]:
    """네이티브 조회 + PowerShell CIM 폴백을 합쳐 프로필을 물고 있는 프로세스를 빠짐없이 찾는다."""
    target = _normalize_profile_path(profile_dir)
    rows = list_profile_processes(profile_dir)
    if os.name == "nt":
        try:
            ps_rows = _windows_process_rows_powershell()
        except Exception:  # noqa: BLE001
            ps_rows = []
        rows = _merge_process_rows(rows, ps_rows)
        me = os.getpid()
        rows = [r for r in rows if r.pid != me and
                any(_normalize_profile_path(v) == target for v in extract_user_data_dirs(r.command_line))]
    return rows


def terminate_profile_processes(profile_dir: Path | str, *, wait_s: float = 3.0,
                                deep: bool = False) -> list[int]:
    """이 전용 프로필(--user-data-dir 정확히 일치) 프로세스 트리 전체를 종료하고 사라질 때까지 기다린다.

    반환: 종료 신호를 보낸 PID 목록. 다른 프로필(사용자의 평소 Chrome/Edge 포함)은 건드리지 않는다.
    deep=True 면 Windows 에서 PowerShell CIM 조회도 합쳐 네이티브 조회가 놓친 프로세스까지 찾는다.
    """
    target = _normalize_profile_path(profile_dir)
    killed: list[int] = []
    deadline = time.monotonic() + max(0.2, float(wait_s))
    me = os.getpid()
    for _round in range(3):
        try:
            rows = _profile_processes_deep(profile_dir) if deep else _os_process_rows()
        except Exception:  # noqa: BLE001
            break
        matched = [r.pid for r in rows if r.pid != me and
                   any(_normalize_profile_path(v) == target for v in extract_user_data_dirs(r.command_line))]
        if not matched:
            break
        order = _tree_kill_order(rows, matched)
        _terminate_pid_list(order)
        for pid in order:
            if pid not in killed:
                killed.append(pid)
        targets = set(order)
        while time.monotonic() < deadline:
            alive = _os_live_pids()
            if not (targets & alive):
                break
            time.sleep(0.04)
        if time.monotonic() >= deadline:
            break
    return killed


class BrowserManager:
    """브라우저 프로세스 1개(탭 1개)를 관리한다. 한 번에 한 동작(락)."""

    def __init__(self, data_dir: Path | str, *, idle_seconds: float | None = None,
                 clock=time.monotonic, popen=None, quiet_s: float | None = None,
                 launch_timeout_s: float | None = None):
        self.data_dir = Path(data_dir)
        self.idle_seconds = float(IDLE_SECONDS if idle_seconds is None else idle_seconds)
        self._clock = clock
        self._popen = popen or subprocess.Popen
        # 기본값은 호출 시점의 모듈 상수에서 읽는다(테스트가 상수만 줄여 빠르게 돌릴 수 있게)
        self.quiet_s = float(SETTLE_QUIET_S if quiet_s is None else quiet_s)
        self.launch_timeout_s = float(LAUNCH_TIMEOUT_S if launch_timeout_s is None else launch_timeout_s)
        self.proc = None
        self.headless: bool | None = None
        self.cdp: CDPClient | None = None
        self.session_id = ""
        self.port = 0
        self.last_url = ""
        self.last_title = ""
        self._last_snapshot: dict | None = None
        self._last_activity = clock()
        self._lock = threading.RLock()
        self._guard = None
        self._binary = ""
        self._target_id = ""
        # v0.7.3: 최상위 프레임 id — 서드파티/보조 iframe(hovercard 등)의 frameNavigated 가
        # 현재 탭 URL(last_url)을 덮어쓰지 않도록 구분한다.
        self._main_frame_id = ""
        self.keep_headful = False  # takeover 완료 후 로그인 세션을 유지하려고 헤드풀 창을 그대로 쓴다
        # v0.5.2 P1: 보안 로그인 — 금고 값 입력 시각·최근 로그인 카드 동의(호스트별)
        self._secret_filled_at: float | None = None
        self._login_consent: dict[str, float] = {}
        # v0.5.4: 실제로 띄운 프로필(핸드오프 재시도용 임시 프로필이면 그 경로) · 임시 프로필 목록
        self._active_profile: Path | None = None
        self._fresh_profiles: list[Path] = []
        # v0.7.1: 같은 화면에서 browser_read 를 연속 호출하지 않도록 화면 변경 순번·읽기 캐시를 둔다
        self._screen_seq = 0
        self._read_cache: dict[str, dict] = {}

    def _touch_screen(self) -> None:
        """페이지를 실제로 바꾼 조작(이동·클릭·입력) 뒤 호출 — 같은 실행의 browser_read 캐시를 무효로 한다."""
        self._screen_seq = int(getattr(self, "_screen_seq", 0)) + 1
        self._read_cache = {}

    # ── 경로 ─────────────────────────────────────────────
    @property
    def root_dir(self) -> Path:
        return self.data_dir / "browser"

    @property
    def profile_dir(self) -> Path:
        return self.root_dir / "profile"

    @property
    def active_profile(self) -> Path:
        """v0.5.4: 지금 세션이 쓰는 프로필 경로(핸드오프 재시도로 새 임시 프로필을 쓰면 그 경로)."""
        return self._active_profile or self.profile_dir

    @property
    def running(self) -> bool:
        # proc 가 None 이어도 cdp 가 있으면 살아있는 것 — 이전 실행/다른 곳에서 띄운 전용 프로필 세션에
        # CDP 로 재부착(재사용)한 경우다.
        if self.cdp is None:
            return False
        return self.proc is None or self.proc.poll() is None

    def state(self) -> dict:
        exe = self._binary or detect_browser(self._preferred_browser())
        mode = None
        if self.running:
            mode = "headless" if self.headless else "headful"
        return {"running": self.running, "mode": mode, "url": self.last_url, "title": self.last_title,
                "installed": exe, "profile_dir": str(self.profile_dir)}

    # ── 수명 관리 ────────────────────────────────────────
    def ensure(self, headless: bool = True, browser: str | None = None) -> None:
        """브라우저 세션을 준비한다.

        v0.5.6: browser='chrome'|'edge' 를 주면 기본 설정·기존에 열려 있는 다른 브라우저와 무관하게
        그 브라우저로 연다(다른 종류가 떠 있으면 닫고 요청한 브라우저를 새로 띄운다).
        """
        requested = normalize_browser_choice(browser)
        with self._lock:
            self._last_activity = self._clock()
            alive = self.running
            cur_kind = browser_kind(self._binary) if alive else ""
            last_url = self.last_url
            if alive and requested and cur_kind and cur_kind != requested:
                # 명시적으로 다른 브라우저를 요청 → 기존 세션을 닫고 요청한 브라우저로 전환
                self._close_process()
                alive = False
                last_url = ""
            if alive and self.headless == headless:
                return
            # takeover 로그인 세션 보존: 사용자가 직접 조작한 헤드풀 창은 자동화 도구가 다시 불러도
            # 껐다 켜지 않고 그대로 재사용한다(쿠키·세션 쿠키 유실 방지).
            if alive and headless and self.headless is False and self.keep_headful:
                return
            preferred = requested or (cur_kind if cur_kind in ("edge", "chrome") else None)
            if self.proc is not None or self.cdp is not None:
                self._close_process()
            self._launch(bool(headless), preferred=preferred)
            if last_url and last_url not in ("", "about:blank"):
                try:
                    self.navigate(last_url)
                except BrowserError:
                    pass

    def keep_headful_session(self) -> bool:
        """takeover 완료 직후 호출 — 헤드풀 창을 닫지 않고 로그인 세션을 그대로 유지한다."""
        with self._lock:
            if not self.running or self.headless is not False:
                return False
            self.keep_headful = True
            self._last_activity = self._clock()
            # v0.5.2: 로그인 직후 쿠키를 DPAPI 금고에 바로 백업한다(강제 종료·재시작 대비)
            self.snapshot_session()
            return True

    # ── 로그인 세션(쿠키) 보존 — v0.5.2 P0 ───────────────────
    def snapshot_session(self) -> int:
        """실행 중이면 동의한 사이트의 쿠키(세션 쿠키 포함)를 DPAPI 금고에 저장한다(실패는 조용히 0)."""
        if not self.running:
            return 0
        try:
            return browser_session.snapshot_via(self, self.data_dir)
        except Exception:  # noqa: BLE001
            return 0

    def restore_session(self) -> int:
        """금고에 백업된 쿠키(동의한 사이트·미만료)를 기동 직후 브라우저에 되돌린다."""
        if not self.running:
            return 0
        try:
            return browser_session.restore_via(self, self.data_dir)
        except Exception:  # noqa: BLE001
            return 0

    # ── 보안 로그인(금고 값 입력·차단) — v0.5.2 P1 ────────────
    def note_login_consent(self, host: str) -> None:
        """보안 로그인 카드로 사용자가 그 사이트 자격증명을 맡긴 직후 — 같은 턴의 fill_secret 승인 부담을 줄인다."""
        key = str(host or "").strip().lower()
        if key:
            self._login_consent[key] = time.monotonic()

    def has_login_consent(self, host: str, *, window_s: float = 900.0) -> bool:
        ts = self._login_consent.get(str(host or "").strip().lower())
        return bool(ts) and (time.monotonic() - ts) <= float(window_s)

    def fill_secret(self, field: str, secret: str) -> dict:
        """금고에서 꺼낸 값을 페이지 입력칸에 CDP Input.insertText 로 직접 입력한다.

        값은 반환값·예외 메시지·로그 어디에도 넣지 않는다. 반환: {ok, field, type}
        """
        with self._lock:
            self._ensure_live()
            self._last_activity = self._clock()
            kind = "password" if str(field or "").lower() == "password" else "username"
            if not secret:
                raise BrowserError("저장된 값이 비어 있어요.", "permanent")
            try:
                data = self._eval_json(secret_focus_script(kind))
            except BrowserError:
                data = {"ok": False}
            if not data.get("ok"):
                raise BrowserError(
                    "비밀번호 입력칸을 찾지 못했어요. 로그인 페이지가 열려 있는지 확인하세요." if kind == "password"
                    else "아이디 입력칸을 찾지 못했어요. 로그인 페이지가 열려 있는지 확인하세요.", "permanent")
            self.call("Input.insertText", {"text": secret}, session_id=self.session_id)
            self._touch_screen()
            self._secret_filled_at = time.monotonic()
            self._wait(total=ACTION_WAIT_S, min_wait=0.15)
            return {"ok": True, "field": kind, "type": str(data.get("type") or "")}

    def page_has_filled_secret(self) -> bool:
        """페이지에 비밀번호 값(또는 금고 값으로 채운 칸)이 남아 있으면 True. 확인 실패 시 보수적으로 True."""
        if not self.running:
            return False
        try:
            return str(self.evaluate(SECRET_PRESENT_SCRIPT)).strip() != "0"
        except Exception:  # noqa: BLE001
            return True

    def stop(self) -> None:
        with self._lock:
            self._close_process()
            self._last_snapshot = None
            self._touch_screen()

    def close_if_idle(self) -> bool:
        with self._lock:
            if not self.running:
                return False
            if self._clock() - self._last_activity < self.idle_seconds:
                return False
            self._close_process()
            self._last_snapshot = None
            return True

    def reset_profile(self) -> dict:
        """실행 중이면 종료하고 browser/ 폴더(프로필·로그인 세션·캐시)를 지운다."""
        with self._lock:
            self._close_process()
            self._last_snapshot = None
            self.last_url = ""
            self.last_title = ""
            self._main_frame_id = ""
            root = self.root_dir
            removed = False
            try:
                if root.exists():
                    shutil.rmtree(root, ignore_errors=False)
                removed = not root.exists()
            except OSError:
                removed = False
            saved_cleared = False
            try:
                saved_cleared = browser_session.clear(self.data_dir)   # v0.5.2: 백업 쿠키도 함께 삭제
            except Exception:  # noqa: BLE001
                saved_cleared = False
            return {"removed": removed, "path": str(root), "saved_session_cleared": saved_cleared}

    # ── 프로세스 ─────────────────────────────────────────
    def _preferred_browser(self) -> str:
        """v0.5.4: 설정 browser.default_browser(edge|chrome, 기본 edge) 를 DB 에서 읽는다."""
        db_path = self.data_dir / "data" / "broccoli.db"
        if not db_path.is_file():
            return "edge"
        try:
            conn = sqlite3.connect(str(db_path), timeout=0.5)
            try:
                row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?",
                                   ("browser.default_browser",)).fetchone()
            finally:
                conn.close()
            if row and row[0]:
                val = json.loads(row[0])
                if isinstance(val, str) and val.strip().lower() in DEFAULT_BROWSER_CHOICES:
                    return val.strip().lower()
        except Exception:  # noqa: BLE001 — 설정을 못 읽으면 기본 Edge
            pass
        return "edge"

    def _connect_existing_cdp(self, profile: Path) -> CDPClient | None:
        """`<프로필>/DevToolsActivePort` 로 기존 전용 프로필 브라우저의 CDP 에 붙어 보고 살아있으면 클라이언트를 돌려준다."""
        port_file = profile / DEVTOOLS_FILE
        try:
            text = port_file.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return None
        lines = text.splitlines()
        if len(lines) < 2:
            return None
        try:
            port = int(lines[0].strip())
        except ValueError:
            return None
        ws = lines[1].strip()
        if not (0 < port < 65536) or not ws.startswith("/"):
            return None
        client = CDPClient("127.0.0.1", port, ws)
        try:
            client.connect(timeout=1.5)
            res = client.send("Target.getTargets", timeout=2.0)
        except Exception:  # noqa: BLE001 — CDPError·소켓 오류 모두 '응답 없음'
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass
            return None
        if not isinstance(res, dict) or not isinstance(res.get("targetInfos"), list):
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass
            return None
        return client

    def _attach_existing_client(self, client: CDPClient, headless: bool, exe: str) -> bool:
        self.proc = None
        self.cdp = client
        self.session_id = ""
        self._target_id = ""
        self.port = client.port
        self.headless = bool(headless)
        self._binary = exe or self._binary
        try:
            self._attach_session()
            self._drain_now()
            return True
        except Exception:  # noqa: BLE001 — 재부착 실패는 좀비로 보고 정리 후 새로 띄운다
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass
            self.cdp = None
            self.proc = None
            self.session_id = ""
            self._target_id = ""
            self.headless = None
            return False

    def _recover_or_clear_existing(self, profile: Path, headless: bool, exe: str,
                                   *, deep: bool = False) -> bool:
        """이 전용 프로필을 물고 있는 기존 프로세스가 있으면 복구한다.

        - 살아있는 유효한 CDP 세션이면 그대로 재사용한다(새 프로세스를 띄우지 않는다).
        - 응답하지 않는 좀비(또는 헤드풀 창이 필요한데 기존이 헤드리스인 경우)는
          `--user-data-dir` 가 이 프로필과 정확히 일치하는 프로세스 트리만 안전하게 종료한다.
        - deep=True: Windows 에서 PowerShell CIM 까지 합쳐 확인(핸드오프·종료 코드 0 복구용).
        반환: 기존 CDP 세션을 재사용했으면 True, 아니면(정리 후 새로 띄워야 하면) False.
        """
        try:
            existing = _profile_processes_deep(profile) if deep else list_profile_processes(profile)
        except Exception:  # noqa: BLE001
            existing = []
        if not existing:
            return False
        existing_headless = any(_is_headless_command_line(p.command_line) for p in existing)
        # 자동화(헤드리스) 요청은 살아있는 세션을 그대로 쓴다. 사람이 조작하는 창(headless=False)이
        # 필요한데 기존 세션이 헤드리스면 닫고 헤드풀로 새로 띄운다.
        if headless or not existing_headless:
            client = self._connect_existing_cdp(profile)
            if client is not None:
                if self._attach_existing_client(client, headless, exe):
                    return True
        # 응답 없는 좀비/핸드오프 원인 프로세스 — 이 전용 프로필을 물고 있는 프로세스 트리만 종료
        try:
            terminate_profile_processes(profile, wait_s=3.0, deep=deep)
        except Exception:  # noqa: BLE001
            pass
        return False

    def _wait_external_cdp(self, profile: Path, headless: bool, exe: str,
                           wait_s: float = 1.5) -> bool:
        """루트 프로세스가 exit 0 으로 위임된 뒤에도 다른 프로세스가 CDP 를 열 때까지 잠깐 기다린다."""
        deadline = time.monotonic() + max(0.2, float(wait_s))
        last_scan = 0.0
        while time.monotonic() < deadline:
            client = self._connect_existing_cdp(profile)
            if client is not None and self._attach_existing_client(client, headless, exe):
                return True
            now = time.monotonic()
            if now - last_scan >= 0.5:
                last_scan = now
                try:
                    existing = _profile_processes_deep(profile)
                except Exception:  # noqa: BLE001
                    existing = []
                if not existing:
                    # 아직 새 프로세스가 안 떴을 수 있으니 잠깐 더 기다린다
                    time.sleep(0.15)
                    continue
            time.sleep(0.1)
        return False

    def _stop_spawned_proc(self, proc, profile: Path) -> None:
        """실패한 실행 프로세스와 그 프로필 트리를 정리한다."""
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        try:
            terminate_profile_processes(profile, wait_s=2.0)
        except Exception:  # noqa: BLE001
            pass

    def _fresh_temp_profile(self, exe: str = "") -> Path:
        """v0.5.4: 핸드오프(종료 코드 0) 재시도용 새 임시 프로필 폴더(root/profile-fresh-<exe>-<hex>)."""
        tag = "".join(ch for ch in Path(exe).stem.lower() if ch.isalnum())[:12] if exe else ""
        folder = self.root_dir / f"{FRESH_PROFILE_PREFIX}{tag or 'tmp'}-{secrets.token_hex(4)}"
        folder.mkdir(parents=True, exist_ok=True)
        self._fresh_profiles.append(folder)
        return folder

    def _discard_temp_profile(self, folder: Path) -> None:
        """실패한 임시 프로필은 그 프로필을 물고 있는 프로세스만 정리하고 폴더를 지운다."""
        try:
            terminate_profile_processes(folder, wait_s=1.5, deep=True)
        except Exception:  # noqa: BLE001
            pass
        try:
            shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass
        try:
            self._fresh_profiles.remove(folder)
        except ValueError:
            pass

    def _try_launch(self, exe: str, profile: Path, headless: bool, *,
                    max_attempts: int = 3, legacy_headless: bool = True) -> tuple[bool, str]:
        """실행 파일 1개로 `profile` 에 브라우저를 띄워 본다 → (성공 여부, 마지막 오류 메시지)."""
        port_file = profile / DEVTOOLS_FILE
        last_err = ""
        try:
            repair_stale_crashpad(profile)
        except Exception:  # noqa: BLE001
            pass
        is_fake = exe.lower().endswith(".py")
        if headless:
            modes: list[str | None] = ["--headless=new", "--headless"] if legacy_headless else ["--headless=new"]
        else:
            modes = [None]
        last_attempt = max(1, int(max_attempts)) - 1
        for mode_name in modes:
            for attempt in range(last_attempt + 1):
                try:
                    port_file.unlink()
                except OSError:
                    pass
                chosen_port = 0 if is_fake else _pick_free_loopback_port()
                if not is_fake and chosen_port <= 0:
                    last_err = "로컬 CDP 포트를 잡지 못했어요"
                    continue
                if not is_fake:
                    # 방금 닫힌 이전 Edge 가 프로필 잠금을 놓을 때까지 잠깐 기다린다(exit 21 예방)
                    _wait_profile_unlocked(profile, timeout=PROFILE_UNLOCK_WAIT_S)
                    # v0.5.4: 프로필을 물고 있는 프로세스가 없으면 잔존 잠금 파일(SingletonLock 등)을 먼저 치운다
                    try:
                        if not list_profile_processes(profile):
                            clear_profile_locks(profile)
                    except Exception:  # noqa: BLE001
                        pass
                argv = build_launch_args(exe, bool(headless), profile, chosen_port)
                if mode_name == "--headless":
                    # 구형 헤드리스 폴백(테스트용 .py 는 build_launch_args 가 --headless=new 만 넣는다)
                    argv = [a.replace("--headless=new", "--headless") for a in argv]
                launch_wall = time.time()
                try:
                    proc = self._popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       env=browser_child_env())
                except OSError as exc:
                    last_err = str(exc)
                    break
                ok, port, ws = self._wait_devtools(
                    profile, proc, expected_port=(chosen_port if not is_fake else 0),
                    launch_wall=launch_wall)
                if ok:
                    client = CDPClient("127.0.0.1", port, ws)
                    try:
                        client.connect(timeout=5.0)
                        self.proc = proc
                        self.cdp = client
                        self.port = port
                        self.headless = headless
                        self._binary = exe
                        self._active_profile = profile
                        self._attach_session()
                        self._drain_now()
                        self.restore_session()   # v0.5.2: 동의한 사이트의 백업 쿠키 복원(실패는 조용히 무시)
                        return True, ""
                    except (CDPError, BrowserError) as exc:
                        try:
                            client.close()
                        except Exception:  # noqa: BLE001
                            pass
                        self.cdp = None
                        self.proc = None
                        last_err = exc.message if isinstance(exc, BrowserError) else str(exc)
                        self._stop_spawned_proc(proc, profile)
                        if self._recover_or_clear_existing(profile, headless, exe, deep=True):
                            return True, ""
                        break
                rc = proc.poll()
                if rc == PROFILE_IN_USE_EXIT and not is_fake:
                    # 실측 확인: 같은 프로필을 다른 Edge 가 잡고 있으면 두 번째 인스턴스가 출력 없이 종료 코드 21 로 끝난다.
                    # 이 경우는 프로필 잠금 문제이므로 전용 프로필 프로세스만 정리한 뒤 잠금을 기다려 재시도한다(Chrome 폴백 아님).
                    last_err = "프로필이 다른 Edge 프로세스에 잠겨 있었어요(종료 코드 21)"
                    self._stop_spawned_proc(proc, profile)
                    try:
                        terminate_profile_processes(profile, wait_s=2.5, deep=True)
                    except Exception:  # noqa: BLE001
                        pass
                    _wait_profile_unlocked(profile, timeout=PROFILE_UNLOCK_WAIT_S)
                    if not is_fake:
                        try:
                            if not list_profile_processes(profile):
                                clear_profile_locks(profile)
                        except Exception:  # noqa: BLE001
                            pass
                    if attempt < last_attempt:
                        time.sleep(PROFILE_LOCK_RETRY_S)
                        continue
                    break
                if rc == 0:
                    # 핸드오프: 기존 프로필 보유 프로세스가 CDP 를 열었는지 확인/재사용,
                    # 없으면 응답 없는 좀비를 딥스캔으로 정리한 뒤 재시도한다.
                    if self._recover_or_clear_existing(profile, headless, exe, deep=True):
                        return True, ""
                    if self._wait_external_cdp(profile, headless, exe, wait_s=1.2):
                        return True, ""
                    # 혹시 딥스캔에서 못 본 다른 프로세스가 잠깐 뒤 CDP 를 열 수 있으니 한 번 더 확인
                    if self._recover_or_clear_existing(profile, headless, exe, deep=True):
                        return True, ""
                    last_err = HANDOFF_ERROR
                    try:
                        terminate_profile_processes(profile, wait_s=2.0, deep=True)
                    except Exception:  # noqa: BLE001
                        pass
                    if not is_fake:
                        try:
                            if not list_profile_processes(profile):
                                clear_profile_locks(profile)
                        except Exception:  # noqa: BLE001
                            pass
                    if attempt == 0 and last_attempt > 0:
                        continue  # 깨끗하게 정리했으니 새 포트로 한 번 더
                    break
                if rc is not None:
                    last_err = f"브라우저가 시작 직후 종료됐어요(종료 코드 {rc})"
                    self._stop_spawned_proc(proc, profile)
                    if attempt < last_attempt:
                        # 업데이트 직후 Crashpad 불일치 등 시작 실패 — Crashpad 폴더만 비우고 잠금 해제를 기다려 재시도
                        try:
                            repair_stale_crashpad(profile, force=(attempt >= 1))
                        except Exception:  # noqa: BLE001
                            pass
                        _wait_profile_unlocked(profile, timeout=PROFILE_UNLOCK_WAIT_S)
                        time.sleep(PROFILE_LOCK_RETRY_S)
                        continue
                    break
                else:
                    # 타임아웃 또는 포트 대기 실패 — 혹시 늦게 뜬 다른 프로세스가 CDP 를 열었는지 확인
                    if self._recover_or_clear_existing(profile, headless, exe, deep=True):
                        return True, ""
                    last_err = "DevToolsActivePort/CDP 포트가 제한 시간 안에 열리지 않았어요"
                    if attempt == 0 and last_attempt > 0:
                        # 좀비를 정리하고 새 포트로 한 번 더 시도
                        terminate_profile_processes(profile, wait_s=2.0, deep=True)
                        try:
                            port_file.unlink()
                        except OSError:
                            pass
                        continue
                self._stop_spawned_proc(proc, profile)
        return False, last_err

    def _launch(self, headless: bool, preferred: str | None = None) -> None:
        """브라우저 실행 — v0.5.4: 백엔드가 스스로 잔존 잠금·프로세스를 정리하고 깨끗한 환경으로 띄운다.

        - 1순위: 요청 브라우저(명시 browser 인자) 또는 설정의 기본 브라우저(기본 Edge). 미설치면 나머지로 폴백.
        - 1순위가 핸드오프(종료 코드 0)로 실패 → 새 임시 프로필로 1회 재시도(백엔드 자가 복구).
        - 그래도 복구 불가로 실패 → 나머지 브라우저(Edge ↔ Chrome)로만 자동 폴백.
        """
        primary_exe = detect_browser(preferred or self._preferred_browser())
        if not primary_exe:
            raise BrowserError("Microsoft Edge 또는 Chrome이 설치되어 있지 않아요. "
                               "브라우저 없이 읽을 수 있는 fetch_url 을 대신 쓸게요.", "no_browser")
        profile = self.profile_dir
        self._active_profile = profile
        try:
            profile.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise BrowserError(f"브라우저 프로필 폴더를 만들지 못했어요: {exc}", "permanent") from None
        # 1) 기존 전용 프로필 프로세스가 있으면: 살아있는 CDP 는 재사용, 응답 없는 좀비는 정리
        if self._recover_or_clear_existing(profile, headless, primary_exe, deep=True):
            return
        # v0.5.4: 비정상 종료가 남긴 잠금 파일(SingletonLock·SingletonSocket·SingletonCookie·lockfile)을 먼저 치운다
        if not primary_exe.lower().endswith(".py"):
            try:
                if not list_profile_processes(profile):
                    clear_profile_locks(profile)
            except Exception:  # noqa: BLE001
                pass

        # 2) 1순위(기본 브라우저) 정상 프로필
        ok, err = self._try_launch(primary_exe, profile, headless)
        if ok:
            return
        # 3) 기존 인스턴스로 넘겨져 종료 코드 0 → 새 임시 프로필로 1순위 재시도 1회
        if err == HANDOFF_ERROR:
            fresh = self._fresh_temp_profile(primary_exe)
            ok, err2 = self._try_launch(primary_exe, fresh, headless, max_attempts=1, legacy_headless=False)
            if ok:
                return
            self._discard_temp_profile(fresh)
            self._active_profile = profile
            err = err2 or err

        # 4) 1순위가 미설치·복구 불가로 실패 → 나머지 브라우저로만 자동 폴백 (Edge ↔ Chrome)
        alt = _alternate_browser_path(primary_exe)
        if alt:
            if not alt.lower().endswith(".py"):
                try:
                    if not list_profile_processes(profile):
                        clear_profile_locks(profile)
                except Exception:  # noqa: BLE001
                    pass
            ok, err3 = self._try_launch(alt, profile, headless)
            if ok:
                return
            if err3 == HANDOFF_ERROR:
                fresh = self._fresh_temp_profile(alt)
                ok, err4 = self._try_launch(alt, fresh, headless, max_attempts=1, legacy_headless=False)
                if ok:
                    return
                self._discard_temp_profile(fresh)
                self._active_profile = profile
                err = err4 or err
            else:
                err = err3 or err
        raise BrowserError(f"브라우저를 시작하지 못했어요: {err}", "transient")

    def _wait_devtools(self, profile: Path, proc, *, expected_port: int = 0,
                       launch_wall: float = 0.0) -> tuple[bool, int, str]:
        """브라우저 CDP 준비 완료 대기.

        - `DevToolsActivePort` 파일 내용 검증 + 실제 TCP 리스닝 확인(파일만 생기고 포트가 죽은 경우 방지)
        - 명시 포트를 넘긴 경우 `/json/version` 의 webSocketDebuggerUrl 로 ws 경로 확보
        - 파일이 실행 전 낡은 것(launch_wall 이전 mtime)이면 무시
        - 루트 프로세스가 exit 0 으로 핸드오프한 경우는 즉시 실패로 돌려 `_launch` 가 복구하게 한다
        """
        port_file = profile / DEVTOOLS_FILE
        deadline = time.monotonic() + self.launch_timeout_s
        while time.monotonic() < deadline:
            # 1) DevToolsActivePort 파일
            try:
                st = port_file.stat()
                fresh = (not launch_wall) or (st.st_mtime >= launch_wall - 1.0)
            except OSError:
                fresh = False
            if fresh:
                try:
                    text = port_file.read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    text = ""
                if text:
                    lines = text.splitlines()
                    if len(lines) >= 2:
                        try:
                            port = int(lines[0].strip())
                            ws = lines[1].strip()
                            if 0 < port < 65536 and ws.startswith("/") and _tcp_ready(port, 0.15):
                                return True, port, ws
                        except ValueError:
                            pass
            # 2) 명시 포트 HTTP /json/version (파일이 없거나 늦게 쓰이는 경우)
            if expected_port:
                if _tcp_ready(expected_port, 0.15):
                    info = _devtools_http_version(expected_port, timeout=0.4)
                    ws_url = str(info.get("webSocketDebuggerUrl") or "")
                    if ws_url:
                        parsed = urlparse(ws_url)
                        ws = parsed.path or "/"
                        if parsed.query:
                            ws += "?" + parsed.query
                        if ws.startswith("/"):
                            return True, expected_port, ws
            if proc is not None and proc.poll() is not None:
                return False, 0, ""
            time.sleep(0.05)
        return False, 0, ""

    def _attach_session(self) -> None:
        targets = self.call("Target.getTargets").get("targetInfos") or []
        tid = ""
        for item in targets:
            if isinstance(item, dict) and item.get("type") == "page":
                tid = str(item.get("targetId") or "")
                break
        if not tid:
            tid = str(self.call("Target.createTarget", {"url": "about:blank"}).get("targetId") or "")
        attached = self.call("Target.attachToTarget", {"targetId": tid, "flatten": True})
        self.session_id = str(attached.get("sessionId") or "")
        self._target_id = tid
        if not self.session_id:
            raise CDPError("브라우저 탭에 연결하지 못했어요.")
        for method in ("Page.enable", "Runtime.enable", "Network.enable"):
            self.call(method, session_id=self.session_id)
        try:
            tree = self.call("Page.getFrameTree", {}, session_id=self.session_id)
            frame = ((tree or {}).get("frameTree") or {}).get("frame") or {}
            self._main_frame_id = str(frame.get("id") or "")
        except BrowserError:
            self._main_frame_id = ""
        try:
            self.call("Browser.setDownloadBehavior", {"behavior": "deny"})
        except BrowserError:
            try:
                self.call("Page.setDownloadBehavior", {"behavior": "deny"}, session_id=self.session_id)
            except BrowserError:
                pass

    def _close_process(self) -> None:
        self.keep_headful = False
        # v0.5.2: 닫기 전에 쿠키를 금고에 백업한다(세션 쿠키 포함 — 강제 종료·재시작 뒤 로그인 유지)
        if self.cdp is not None and self.running:
            self.snapshot_session()
        proc, client = self.proc, self.cdp
        self.proc = None
        self.cdp = None
        self.session_id = ""
        self.headless = None
        self._target_id = ""
        self._main_frame_id = ""
        if client is not None:
            # Browser.close = 정상 종료 요청. Chromium 이 쿠키·세션을 프로필에 flush 할 시간을 준다.
            try:
                client.send("Browser.close", timeout=2.0)
            except Exception:  # noqa: BLE001
                pass
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass
        profile = self.active_profile
        # 1) 정상 종료를 먼저 기다린다(강제 terminate/kill 보다 우선 — 쿠키 flush 보장)
        if proc is not None:
            try:
                proc.wait(timeout=GRACEFUL_CLOSE_S)
            except Exception:  # noqa: BLE001
                try:
                    proc.terminate()
                    proc.wait(timeout=2.0)
                except Exception:  # noqa: BLE001
                    try:
                        proc.kill()
                        proc.wait(timeout=1.0)
                    except Exception:  # noqa: BLE001
                        pass
        # 2) 외부에서 재사용하던 세션(proc=None) 포함 — 프로필 프로세스가 스스로 끝나길 기다린다
        deadline = time.monotonic() + GRACEFUL_CLOSE_S
        while time.monotonic() < deadline:
            try:
                if not list_profile_processes(profile):
                    break
            except Exception:  # noqa: BLE001
                break
            time.sleep(0.1)
        # 3) 그래도 남은 전용 프로필 프로세스 트리만 강제 정리(사용자의 평소 브라우저는 불침해)
        try:
            if list_profile_processes(profile):
                terminate_profile_processes(profile, wait_s=3.0, deep=True)
        except Exception:  # noqa: BLE001
            pass
        try:
            (profile / DEVTOOLS_FILE).unlink()
        except OSError:
            pass
        self._active_profile = None
        # v0.5.4: 핸드오프 재시도로 만든 임시 프로필은 세션이 끝나면 정리한다
        for tmp in list(self._fresh_profiles):
            try:
                terminate_profile_processes(tmp, wait_s=1.0, deep=False)
            except Exception:  # noqa: BLE001
                pass
            try:
                shutil.rmtree(tmp, ignore_errors=True)
            except OSError:
                pass
        self._fresh_profiles = []
        time.sleep(0.25)  # 프로필 잠금·디스크 flush 여유

    # ── CDP 래퍼 ─────────────────────────────────────────
    def call(self, method: str, params: dict | None = None, *, session_id: str | None = None,
             timeout: float = 15.0) -> dict:
        if self.cdp is None or (self.proc is not None and self.proc.poll() is not None):
            raise BrowserError("브라우저가 실행 중이 아니에요.", "transient")
        try:
            return self.cdp.send(method, params, session_id=session_id, timeout=timeout)
        except CDPError as exc:
            raise BrowserError(f"브라우저 통신 오류: {exc}", "transient") from None

    def evaluate(self, expression: str, *, timeout: float = 15.0):
        res = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True},
                        session_id=self.session_id, timeout=timeout)
        if res.get("exceptionDetails"):
            detail = res.get("exceptionDetails") or {}
            text = str((detail.get("exception") or {}).get("description") or detail.get("text") or "오류")
            raise BrowserError(f"페이지 스크립트 실행 오류: {text[:200]}", "transient")
        value = (res.get("result") or {}).get("value")
        return value

    def _eval_json(self, expression: str) -> dict:
        try:
            raw = self.evaluate(expression)
        except BrowserError:
            raise
        if isinstance(raw, dict):
            return raw
        try:
            data = json.loads(raw or "{}")
        except (TypeError, ValueError):
            raise BrowserError("페이지 응답을 해석하지 못했어요.", "transient") from None
        return data if isinstance(data, dict) else {}

    def set_guard(self, fn) -> None:
        """문서 URL 검사기 — 위반 문자열을 돌려주면 차단한다."""
        self._guard = fn

    def clear_guard(self) -> None:
        self._guard = None

    def discard_blocked_page(self) -> None:
        """정책을 어긴 문서를 버린다 — 로딩 중지 + 빈 페이지로 비우고 마지막 스냅샷·URL 기록을 지운다.

        v0.5.7 보안: 사후 이벤트 검사만으로는 위험 주소의 내용이 페이지에 남아, 이어서 부른
        browser_read/browser_screenshot 이 그 내용을 읽어 갈 수 있었다. 위반 시 페이지를 즉시 비운다.
        """
        try:
            self.call("Page.stopLoading", {}, session_id=self.session_id, timeout=2.0)
        except BrowserError:
            pass
        try:
            self.call("Page.navigate", {"url": "about:blank"}, session_id=self.session_id, timeout=3.0)
        except BrowserError:
            pass
        self.last_url = "about:blank"
        self.last_title = ""
        self._last_snapshot = None
        try:
            self._drain_now(0.0)  # about:blank 이동으로 생긴 이벤트(about: 는 검사 제외)를 비운다
        except BrowserError:
            pass

    def _check_doc_url(self, url: str) -> None:
        if not url or url.startswith("about:blank"):
            return
        guard = self._guard
        if guard is None:
            return
        try:
            problem = guard(url)
        except Exception:  # noqa: BLE001 — 검사기 오류는 막는 쪽으로
            problem = f"주소를 검사하지 못했어요: {url}"
        if problem:
            self.discard_blocked_page()
            raise BrowserPolicyError(str(problem))

    def _handle_event(self, method: str, params: dict) -> None:
        if method == "Page.frameNavigated":
            frame = params.get("frame") or {}
            url = str(frame.get("url") or "")
            fid = str(frame.get("id") or "")
            parent_id = str(frame.get("parentId") or "")
            # v0.7.3: parentId 가 있거나 알려진 최상위 프레임 id 와 다르면 iframe(서브프레임)이다.
            # Gmail hovercard(contacts.google.com/widget/hovercard/v2) 같은 보조 프레임이
            # 현재 탭 URL·직접 조작 카드 사이트·요소 탐색 기준을 덮어쓰지 않게 한다.
            is_main = (not parent_id) and (not self._main_frame_id or not fid or fid == self._main_frame_id)
            if is_main and fid:
                self._main_frame_id = fid
            if url and not url.startswith("about:"):
                self._check_doc_url(url)
            if is_main and url:
                self.last_url = url
                if url != "about:blank":
                    self._secret_filled_at = None   # 다른 페이지로 이동하면 비밀번호 입력 상태 해제
        elif method == "Network.requestWillBeSent":
            if params.get("type") == "Document":
                url = str((params.get("request") or {}).get("url") or "")
                # Network 이벤트는 last_url 을 바꾸지 않는다 — 서브프레임이어도 정책 검사만 한다.
                if url and not url.startswith("about:"):
                    self._check_doc_url(url)
        elif method == "Page.javascriptDialogOpening":
            try:
                self.call("Page.handleJavaScriptDialog", {"accept": False}, session_id=self.session_id, timeout=2.0)
            except BrowserError:
                pass

    def _drain_now(self, wait_s: float = 0.0) -> None:
        """지금 쌓인 이벤트를 처리한다(이벤트 처리 중 정책 위반은 조용히 삼키지 않고 올린다)."""
        if self.cdp is None:
            return
        deadline = time.monotonic() + wait_s
        while True:
            if time.monotonic() >= deadline and wait_s <= 0:
                ev = self.cdp.next_event(0.0)
            else:
                ev = self.cdp.next_event(min(0.05, max(0.0, deadline - time.monotonic())) if wait_s > 0 else 0.0)
            if ev is None:
                return
            method, params, _sid = ev
            self._handle_event(method, params)

    def _wait(self, total: float, min_wait: float) -> None:
        quiet = self.quiet_s
        start = time.monotonic()
        last = start
        deadline = start + total
        while True:
            now = time.monotonic()
            if now >= deadline:
                break
            ev = self.cdp.next_event(min(quiet, max(0.0, deadline - now))) if self.cdp else None
            if ev is None:
                now2 = time.monotonic()
                if (now2 - last) >= quiet and (now2 - start) >= min_wait:
                    break
                if self.cdp is None:
                    break
                continue
            method, params, _sid = ev
            last = time.monotonic()
            self._handle_event(method, params)

    def _ensure_live(self) -> None:
        if not self.running:
            raise BrowserError("브라우저가 실행 중이 아니에요.", "transient")

    # ── 페이지 동작 ──────────────────────────────────────
    def navigate(self, url: str, *, timeout: float = LOAD_TIMEOUT_S) -> None:
        with self._lock:
            self._ensure_live()
            self._last_activity = self._clock()
            res = self.call("Page.navigate", {"url": url}, session_id=self.session_id, timeout=timeout)
            error_text = str(res.get("errorText") or "")
            if error_text:
                raise BrowserError(f"페이지를 열지 못했어요: {url} ({error_text})", "transient")
            self._wait(total=timeout, min_wait=0.2)
            if self.last_url and self.last_url.startswith("about:") and url.startswith("http"):
                self.last_url = url
            self._touch_screen()

    def snapshot(self, max_chars: int = 6000, include_elements: bool = True) -> dict:
        with self._lock:
            self._ensure_live()
            self._last_activity = self._clock()
            data = self._eval_json(SNAPSHOT_SCRIPT)
            if not data.get("ok"):
                raise BrowserError(f"페이지 내용을 읽지 못했어요: {str(data.get('err') or '')[:160]}", "transient")
            text_full = str(data.get("text") or "")
            els = data.get("els") if isinstance(data.get("els"), list) else []
            url = str(data.get("url") or self.last_url)
            title = str(data.get("title") or "")
            self.last_url = url
            self.last_title = title
            self._last_snapshot = {"url": url, "title": title, "elements": list(els[:80])}
            return {"url": url, "title": title, "text": text_full[:max_chars],
                    "truncated": len(text_full) > max_chars,
                    "elements": list(els[:80]) if include_elements else []}

    def last_snapshot(self) -> dict | None:
        snap = self._last_snapshot
        if not snap:
            return None
        return {"url": snap.get("url", ""), "title": snap.get("title", ""),
                "elements": list(snap.get("elements") or [])}

    def click(self, index: int) -> None:
        with self._lock:
            self._ensure_live()
            self._last_activity = self._clock()
            rect = self._eval_json(rect_script(int(index)))
            if not rect.get("ok"):
                raise BrowserError("요소를 찾지 못했어요. 페이지가 바뀌었을 수 있어요. "
                                   "browser_read 로 최신 요소 목록을 다시 확인하세요.", "permanent")
            if not rect.get("hit"):
                raise BrowserError("요소 위에 다른 것이 겹쳐 있어 누를 수 없어요. "
                                   "브라우저 창에서 직접 눌러 주세요(browser_takeover).", "permanent")
            x, y = rect.get("x", 0), rect.get("y", 0)
            for kind, buttons in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 0)):
                self.call("Input.dispatchMouseEvent",
                          {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1, "buttons": buttons},
                          session_id=self.session_id)
            self._touch_screen()
            self._wait(total=ACTION_WAIT_S, min_wait=0.2)

    def _press_key(self, key: str, code: str, vk: int, *, modifiers: int = 0,
                   text: str | None = None) -> None:
        """CDP 실제 키 이벤트(keyDown+keyUp)를 보낸다 — Enter·Ctrl+A·Backspace·End 용."""
        base: dict = {"key": key, "code": code, "windowsVirtualKeyCode": int(vk),
                      "nativeVirtualKeyCode": int(vk)}
        if modifiers:
            base["modifiers"] = int(modifiers)
        down = {"type": "keyDown", **base}
        if text is not None:
            down["text"] = text
        self.call("Input.dispatchKeyEvent", down, session_id=self.session_id)
        self.call("Input.dispatchKeyEvent", {"type": "keyUp", **base}, session_id=self.session_id)

    def _type_rich(self, index: int, value: str, probe: dict, *, clear: bool) -> dict:
        """contenteditable·role=textbox 리치 에디터에 실제 클릭·키 입력으로 타이핑하고 반영을 검증한다."""
        if probe.get("hit", True):
            x, y = probe.get("x", 0), probe.get("y", 0)
            for kind, buttons in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 0)):
                self.call("Input.dispatchMouseEvent",
                          {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1, "buttons": buttons},
                          session_id=self.session_id)
        if clear:
            self._press_key("a", "KeyA", 65, modifiers=2)       # Ctrl+A 전체 선택
            self._press_key("Backspace", "Backspace", 8)
        else:
            self._press_key("End", "End", 35, modifiers=2)      # 기존 내용 끝으로 커서 이동
        chars = list(str(value))
        k = 0
        while k < len(chars):
            ch = chars[k]
            if ch == "\r":
                k += 1
                if k < len(chars) and chars[k] == "\n":
                    k += 1
                self._press_key("Enter", "Enter", 13, text="\r")
                continue
            if ch == "\n":
                self._press_key("Enter", "Enter", 13, text="\r")
                k += 1
                continue
            self.call("Input.insertText", {"text": ch}, session_id=self.session_id)
            k += 1
        read = self._eval_json(rich_readback_script(int(index)))
        ok = bool(read.get("ok"))
        after_len = int(read.get("len") or 0) if ok else 0
        inputs = int(read.get("inputs") or 0) if ok else 0
        before_len = int(probe.get("before") or 0)
        if value:
            verified = ok and (inputs > 0 or after_len > before_len or (bool(clear) and after_len > 0))
        else:
            verified = ok and (inputs > 0 or (bool(clear) and after_len == 0))
        if not verified:
            raise BrowserError("리치 에디터에 입력이 반영되지 않았어요. 페이지 구조가 특수하니 "
                               "browser_takeover로 브라우저 창을 띄워 직접 입력하시게 안내하세요.", "permanent")
        return {"ok": True, "rich": bool(probe.get("rich")), "keyboard": True, "verified": True,
                "tag": str(probe.get("tag") or ""), "role": str(probe.get("role") or ""),
                "chars": len(str(value)), "clear": bool(clear)}

    def type_text(self, index: int, value: str, *, clear: bool = True, submit: bool = False) -> dict:
        sensitive_msg = ("비밀번호·결제 정보 같은 민감한 입력칸에는 제가 입력할 수 없어요. "
                         "대신 브라우저 창을 띄워 직접 입력하시게 browser_takeover 로 안내하세요.")
        with self._lock:
            self._ensure_live()
            self._last_activity = self._clock()
            value = str(value)
            probe = self._eval_json(rich_focus_script(int(index)))
            if str(probe.get("err") or "") == "sensitive":
                raise BrowserError(sensitive_msg, "sensitive")
            role = str(probe.get("role") or "").lower()
            # v0.7.1: role=combobox/searchbox 입력칸(Gmail 받는사람 등)은 JS 값 대입이 먹지 않으므로
            # 리치 에디터와 같은 실제 클릭·키 입력(insertText) 경로로 입력하고 값을 되읽어 확인한다.
            if probe.get("ok") and (probe.get("rich") or role in ("combobox", "searchbox")):
                meta = self._type_rich(int(index), value, probe, clear=bool(clear))
                if submit:
                    self._press_key("Enter", "Enter", 13, text="\r")
                self._touch_screen()
                self._wait(total=ACTION_WAIT_S, min_wait=0.2)
                return meta
            res = self._eval_json(fill_script(int(index), value, bool(clear)))
            if not res.get("ok"):
                err = str(res.get("err") or "")
                if err == "sensitive":
                    raise BrowserError(sensitive_msg, "sensitive")
                raise BrowserError("요소를 찾지 못했어요. 페이지가 바뀌었을 수 있어요. "
                                   "browser_read 로 최신 요소 목록을 다시 확인하세요.", "permanent")
            if submit:
                self._press_key("Enter", "Enter", 13, text="\r")
            self._touch_screen()
            self._wait(total=ACTION_WAIT_S, min_wait=0.2)
            return {"ok": True, "rich": False, "verified": True, "tag": str(res.get("tag") or ""),
                    "role": "", "chars": len(value), "clear": bool(clear)}

    def screenshot(self, full_page: bool = False) -> bytes:
        with self._lock:
            self._ensure_live()
            self._last_activity = self._clock()
            # v0.5.2 P1 가드레일: 비밀번호가 입력된 화면은 캡처 금지(값이 페이지에 남아 있는 동안 — 언제 채워졌든)
            if self.page_has_filled_secret():
                raise BrowserPolicyError(
                    "비밀번호가 입력된 화면은 캡처할 수 없어요. 로그인 버튼을 누르거나 페이지를 옮긴 뒤 다시 시도하세요.")
            params: dict = {"format": "png"}
            if full_page:
                try:
                    metrics = self.call("Page.getLayoutMetrics", {}, session_id=self.session_id)
                    size = metrics.get("cssContentSize") or {}
                    width = float(size.get("width") or 1280)
                    height = min(float(size.get("height") or 900), 8000.0)
                    params = {"format": "png", "captureBeyondViewport": True,
                              "clip": {"x": 0, "y": 0, "width": width, "height": height, "scale": 1}}
                except BrowserError:
                    params = {"format": "png"}
            res = self.call("Page.captureScreenshot", params, session_id=self.session_id, timeout=20.0)
            try:
                data = base64.b64decode(str(res.get("data") or ""))
            except Exception:  # noqa: BLE001
                data = b""
            if not data:
                raise BrowserError("스크린샷을 받지 못했어요.", "transient")
            if len(data) > 1_500_000:
                try:
                    jpeg = self.call("Page.captureScreenshot", {"format": "jpeg", "quality": 80},
                                     session_id=self.session_id, timeout=20.0)
                    small = base64.b64decode(str(jpeg.get("data") or ""))
                    if small:
                        return small
                except Exception:  # noqa: BLE001
                    pass
            return data


# ── 프로세스 전역 레지스트리(앱 하나당 데이터 폴더별 관리자 1개) ─────────
_registry_lock = threading.RLock()
_managers: dict[str, BrowserManager] = {}
_watchdog: threading.Thread | None = None
_watchdog_stop = threading.Event()


def manager_for(settings) -> BrowserManager | None:
    data_dir = getattr(settings, "data_dir", None)
    if data_dir is None:
        return None
    key = str(Path(data_dir).resolve()).casefold()
    with _registry_lock:
        m = _managers.get(key)
        if m is None:
            m = BrowserManager(Path(data_dir))
            _managers[key] = m
        _start_watchdog_locked()
        return m


def _start_watchdog_locked() -> None:
    global _watchdog
    if _watchdog is not None and _watchdog.is_alive():
        return
    _watchdog_stop.clear()

    def loop() -> None:
        while not _watchdog_stop.wait(30.0):
            try:
                close_all_if_idle()
            except Exception:  # noqa: BLE001
                pass

    _watchdog = threading.Thread(target=loop, name="broccoli-browser-idle", daemon=True)
    _watchdog.start()


def close_all_if_idle() -> list[str]:
    closed: list[str] = []
    with _registry_lock:
        managers = list(_managers.items())
    for key, m in managers:
        try:
            if m.running:
                m.snapshot_session()   # v0.5.2: 30초마다 쿠키 백업(강제 종료 대비)
        except Exception:  # noqa: BLE001
            pass
        try:
            if m.close_if_idle():
                closed.append(key)
        except Exception:  # noqa: BLE001
            pass
    return closed


def shutdown_all() -> None:
    with _registry_lock:
        managers = list(_managers.values())
    for m in managers:
        try:
            m.stop()
        except Exception:  # noqa: BLE001
            pass


def reset_registry_for_tests() -> None:
    """테스트 전용 — 모든 관리자를 멈추고 레지스트리를 비운다(프로세스 종료·디렉터리 정리는 호출자가)."""
    with _registry_lock:
        for m in list(_managers.values()):
            try:
                m.stop()
            except Exception:  # noqa: BLE001
                pass
        _managers.clear()


atexit.register(shutdown_all)

__all__ = [
    "BrowserError", "BrowserPolicyError", "BrowserManager", "ProfileProcess", "detect_browser",
    "launch_command", "build_launch_args", "_proxy_flags", "extract_user_data_dirs", "list_profile_processes",
    "terminate_profile_processes", "crashpad_is_stale", "repair_stale_crashpad",
    "clear_profile_locks", "PROFILE_LOCK_FILES", "FRESH_PROFILE_PREFIX", "HANDOFF_ERROR",
    "BROWSER_ENV_STRIP", "browser_child_env", "browser_kind", "normalize_browser_choice", "DEFAULT_BROWSER_CHOICES",
    "PROFILE_IN_USE_EXIT", "CRASHPAD_VERSION",
    "manager_for", "close_all_if_idle", "shutdown_all", "reset_registry_for_tests",
    "SNAPSHOT_SCRIPT", "rect_script", "fill_script", "rich_focus_script", "rich_readback_script",
    "IDLE_SECONDS", "LOAD_TIMEOUT_S", "ACTION_WAIT_S", "SETTLE_QUIET_S", "ENV_BROWSER_PATH",
]
