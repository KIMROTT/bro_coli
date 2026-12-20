/* M4-5 API 키 도움말 — 온보딩 1단계와 설정 > AI 연결에서 함께 쓰는 공통 모달.
 * 정적 데이터만 사용한다(네트워크 호출 없음, API 키를 읽거나 입력받지 않음).
 * 사용자가 [공식 사이트 열기] 링크를 눌렀을 때만 새 탭으로 외부로 이동한다.
 * 공식 URL 확인일: 2026-12-16 (구현 시 curl -L 로 접속 확인). */
(function () {
  "use strict";

  var API_HELP = {
    revision: "2026-12-18",
    title: "AI 열쇠 도움말",
    summary: "브로콜리는 무료 앱이에요. AI 회사에 쓴 만큼만 내는 방식이에요.",
    introTitle: "AI 열쇠가 뭔가요?",
    intro: [
      {
        t: "앱은 무료, 요금은 AI 회사에",
        b: "브로콜리 앱 자체는 내 PC에서 돌아가는 무료 앱이에요. AI를 쓸 때 드는 요금은 각 AI 회사(OpenAI·Anthropic·Google 등)에 사용자가 직접 내는 방식이에요. 대화에서 주고받은 글의 양(토큰)에 비례해서 요금이 붙어요."
      },
      {
        t: "API 키는 나만의 개인 열쇠",
        b: "API 키는 그 AI 회사 서비스에서 '내가 맞다'고 확인하는 개인 열쇠예요. 비밀번호처럼 다뤄 주세요. 채팅창·스크린샷·남에게 절대 보여 주지 말고, 다른 사람이 쓰는 앱에 붙여넣지 마세요."
      },
      {
        t: "키는 이 PC에만 안전하게 저장",
        b: "브로콜리는 AI 열쇠를 이 PC에만 암호화 저장하고, 저장한 뒤에는 화면에 다시 표시하지 않아요. 요금은 사용자가 해당 AI 회사에 직접 결제해요."
      },
      {
        t: "처음엔 소액부터, 한도는 설정에서",
        b: "처음에는 선불 크레딧을 조금만 충전하거나 월 지출 한도를 낮게 잡아 보세요. 설정의 이번 달 사용 한도(원)에 도달하면 경고하거나 멈추게 할 수 있어요. 모델마다 단가가 달라요."
      },
      {
        t: "로컬 모델은 키도 요금도 없어요",
        b: "내 PC의 Ollama·LM Studio 같은 로컬 모델은 API 키가 필요 없고 사용료도 들지 않아요. 대신 내 PC의 메모리·그래픽카드·저장 공간을 써요."
      }
    ],
    commonTitle: "꼭 지켜 주세요",
    common: [
      "API 키는 비밀번호처럼 관리하세요. 남에게 보여 주거나 공용 PC에 저장하지 마세요.",
      "키가 인터넷에 올라간 것 같으면 해당 회사 콘솔에서 바로 키를 없애고 새 키를 발급받으세요.",
      "브로콜리나 다른 앱이 'API 키를 다시 입력하라'며 수상한 팝업을 띄워도 이 화면 외에는 믿지 마세요. 이 도움말은 키를 묻지 않아요.",
      "요금·사용량·한도는 각 AI 회사의 공식 콘솔에서 직접 확인하세요. 앱의 예상 비용은 참고용 추정치예요.",
      "요청 한도 초과가 나면 잠시 기다리거나, 공급자 콘솔에서 지출 한도·무료 등급 한도를 확인하세요."
    ],
    providers: {
      openai: {
        name: "OpenAI",
        tagline: "ChatGPT를 만드는 회사의 AI API",
        steps: [
          "platform.openai.com 에 로그인하고 [API keys] 메뉴로 들어가요.",
          "[Create new secret key]로 새 키를 만들고 이름을 적어요(예: broccoli-pc). 키는 만든 직후에만 전체가 보여요.",
          "키를 복사해 이 앱의 OpenAI API 키 칸에 붙여넣고 [키 저장]을 눌러요.",
          "결제/크레딧이 없으면 API 호출이 실패해요. [Billing]에서 결제 수단을 등록하고 소액 크레딧을 충전해요."
        ],
        links: [
          { label: "API 키 발급 (platform.openai.com/api-keys)", url: "https://platform.openai.com/api-keys" },
          { label: "요금·결제 (Billing)", url: "https://platform.openai.com/settings/organization/billing" },
          { label: "공식 문서", url: "https://platform.openai.com/docs" }
        ],
        cautions: [
          "ChatGPT Plus/Pro 같은 ChatGPT 구독과 API 요금은 별도예요. 구독 중이어도 API 크레딧은 따로 필요해요.",
          "API는 보통 선불 크레딧을 쓰는 방식이라 크레딧이 떨어지면 요청 한도 초과나 결제 오류가 나요.",
          "프로젝트·조직별 사용 한도와 키 권한을 확인하고, 유출 시 키를 폐기한 뒤 새로 발급하세요."
        ]
      },
      anthropic: {
        name: "Anthropic",
        tagline: "Claude를 만드는 회사의 AI API",
        steps: [
          "Claude 개발자 콘솔(platform.claude.com)에 로그인하고 API Keys 메뉴로 가요.",
          "[Create Key]로 새 키를 만들고 이름을 적어요. 키는 생성 직후 정해진 화면에서만 확인할 수 있어요.",
          "키를 복사해 이 앱의 Anthropic API 키 칸에 붙여넣고 [키 저장]을 눌러요.",
          "Billing(결제) 화면에서 크레딧을 충전하거나 지출 한도를 확인해요."
        ],
        links: [
          { label: "API 키 관리 (platform.claude.com/keys/api-keys)", url: "https://platform.claude.com/keys/api-keys" },
          { label: "사용량·결제 (platform.claude.com/spending/billing)", url: "https://platform.claude.com/spending/billing" },
          { label: "공식 문서", url: "https://docs.anthropic.com" }
        ],
        cautions: [
          "Claude Pro/Max 구독과 API 사용료는 별도예요. 구독이 있어도 API는 따로 과금돼요.",
          "크레딧 선구매·월 지출 한도·짧은 시간 요청 제한을 콘솔에서 확인하세요.",
          "키가 유출되면 콘솔에서 즉시 폐기하고 새 키를 발급하세요."
        ]
      },
      gemini: {
        name: "Google Gemini",
        tagline: "Google AI Studio의 Gemini API",
        /* v0.5.8: 실제 AI Studio 화면 캡처(web/assets/api-guide/)로 만든 단계별 이미지 가이드 */
        guide: {
          title: "화면 그대로 따라 하기 (한 단계씩)",
          intro: "빨간 박스·번호가 있는 곳을 차례대로 누르면 돼요. 1단계는 이미 약관에 동의한 계정이면 건너뛰어요.",
          steps: [
            {
              short: "약관 동의",
              title: "Google 로그인 후 약관 동의 → [계속]",
              desc: "처음 로그인하면 '빌드를 시작하기 전에' 화면이 나와요. 필수 항목(만 18세 이상·개발자 확인)에 체크하고 [계속]을 눌러요. 이미 동의한 계정이면 이 화면이 나오지 않아요.",
              img: "/assets/api-guide/gemini-step1.webp",
              alt: "AI Studio 약관 동의 화면에서 필수 체크박스와 계속 버튼을 빨간 박스로 표시한 캡처"
            },
            {
              short: "API 키 만들기",
              title: "API 키 목록에서 [API 키 만들기] 클릭",
              desc: "API 키 페이지 오른쪽 위의 [API 키 만들기] 버튼을 눌러요.",
              img: "/assets/api-guide/gemini-step2.webp",
              alt: "API 키 페이지 오른쪽 위의 API 키 만들기 버튼을 빨간 박스로 표시한 캡처"
            },
            {
              short: "프로젝트 만들기",
              title: "'새 키 만들기' 창에서 [+ 프로젝트 만들기] 선택",
              desc: "'새 키 만들기' 창에서 프로젝트 선택 칸을 열고 [+ 프로젝트 만들기]를 골라요.",
              img: "/assets/api-guide/gemini-step3.webp",
              alt: "새 키 만들기 창의 프로젝트 드롭다운에서 프로젝트 만들기 항목을 빨간 박스로 표시한 캡처"
            },
            {
              short: "새 프로젝트",
              title: "프로젝트 이름을 영문으로 입력 → [프로젝트 만들기] → [키 만들기]",
              desc: "기본값 'Gemini 프로젝트'는 한글이라 오류가 나요. my-gemini-key 처럼 영문·숫자로 바꾸고 [프로젝트 만들기]를 누른 뒤, 이어서 [키 만들기]를 누르면 키가 만들어져요.",
              img: "/assets/api-guide/gemini-step4.webp",
              alt: "새 프로젝트 만들기 창에서 한글 기본값 때문에 오류가 난 모습과 영문 이름 입력·프로젝트 만들기 버튼을 표시한 캡처"
            },
            {
              short: "키 복사",
              title: "상세 창에서 [키 복사] 누르기 — 전체 키가 복사돼요",
              desc: "목록에 줄여 보인 … 표시는 일부예요. 키를 클릭해 연 상세 창에서 [키 복사]를 누르면 전체 키(AIza 또는 AQ.로 시작)가 복사돼요.",
              img: "/assets/api-guide/gemini-step5.webp",
              alt: "API 키 세부정보 창에서 키 문자열을 가리고 키 복사 버튼을 빨간 박스로 표시한 캡처"
            },
            {
              short: "붙여넣고 연결",
              title: "브로콜리 키 입력칸에 붙여넣고 [이 키로 연결] → 연결 성공",
              desc: "복사한 키를 브로콜리 마법사의 키 입력칸에 붙여넣고 [이 키로 연결]을 눌러요. 아래에 모델 이름(예: gemini-3.8-flash)이 보이면 연결 성공! 방금 만든 키는 활성화까지 최대 1분 걸릴 수 있어요.",
              img: "/assets/api-guide/gemini-step6.webp",
              alt: "브로콜리 온보딩에서 키 연결을 마치고 모델 이름이 표시된 화면 캡처"
            }
          ]
        },
        steps: [
          "Google AI Studio(aistudio.google.com/apikey)에 Google 계정으로 로그인해요.",
          "[API 키 만들기 / Create API key]를 누르고 [새 프로젝트에서 API 키 만들기 / Create API key in new project]를 골라요.",
          "목록에 보이는 줄임 표시(…)가 아니라, 키를 클릭해 연 상세 창에서 [Copy key]를 눌러 전체 키(AIza 또는 AQ.로 시작)를 복사해요.",
          "키를 복사해 이 앱의 Google Gemini API 키 칸에 붙여넣고 [키 저장]을 눌러요. 방금 만든 새 키는 활성화까지 최대 1분 걸릴 수 있어요.",
          "무료 등급과 유료 등급의 한도·정책이 다르니 공식 문서에서 사용량 한도를 확인해요."
        ],
        links: [
          { label: "API 키 발급 (Google AI Studio)", url: "https://aistudio.google.com/app/apikey" },
          { label: "API 키 공식 문서", url: "https://ai.google.dev/gemini-api/docs/api-key" }
        ],
        cautions: [
          "무료 등급은 요청 수·속도 한도가 낮고, 입력한 내용이 서비스 개선에 쓰이는 등 유료 등급과 데이터 정책이 다를 수 있어요.",
          "유료 사용은 Google Cloud 결제(청구) 연결이 필요할 수 있어요. 요금·한도는 공식 문서와 콘솔에서 확인하세요.",
          "요청 한도 초과가 나면 잠시 후 다시 시도하거나 한도를 높여야 해요."
        ]
      },
      opengateway: {
        name: "OpenGateway",
        tagline: "여러 모델을 하나의 키와 주소로 쓰는 게이트웨이",
        steps: [
          "opengateway.ai 공식 사이트에 접속해 안내에 따라 콘솔/대시보드로 들어가요.",
          "API Keys 메뉴에서 새 키를 만들고 이름을 적어요(예: broccoli-pc).",
          "키를 복사해 이 앱의 OpenGateway API 키 칸에 붙여넣고 [키 저장]을 눌러요.",
          "모델 ID는 보통 '회사/모델' 형식이에요(예: deepseek/deepseek-v4.1-flash-eco). 모델 목록을 불러오거나 직접 입력해요."
        ],
        links: [
          { label: "공식 사이트", url: "https://opengateway.ai/" },
          { label: "공식 문서", url: "https://opengateway.ai/docs" },
          { label: "API 주소 (base URL)", url: "https://apis.opengateway.ai/v1" }
        ],
        cautions: [
          "키 발급 화면의 위치는 사이트 개편에 따라 달라질 수 있어요. 공식 사이트의 API Keys/콘솔 메뉴를 찾아 주세요.",
          "잔액·사용 한도·허용 모델은 OpenGateway 콘솔에서 확인하고, 키가 유출되면 폐기 후 재발급하세요.",
          "모델 ID 형식이 일반 공급자와 달라요. 목록에서 고르거나 '회사/모델' 형식으로 입력하세요."
        ]
      },
      custom: {
        name: "직접 입력(OpenAI 호환)",
        tagline: "사내 서버·사설 게이트웨이·OpenAI 호환 서버",
        steps: [
          "사용할 서버가 OpenAI 호환 API(/v1/chat/completions 등)를 제공하는지 관리자에게 확인해요.",
          "서버 주소(base URL)를 이 앱의 '서버 주소' 칸에 입력하고 [주소 저장]을 눌러요.",
          "서버가 키를 요구하면 해당 서버 관리자가 발급한 키를 API 키 칸에 저장해요(키가 필요 없는 사내 서버도 있어요).",
          "모델 ID는 서버에서 안내한 이름을 직접 입력해요."
        ],
        links: [],
        cautions: [
          "믿을 수 있는 서버에만 연결하세요. 모르는 서버에 API 키나 개인 정보를 보내면 안 돼요.",
          "요금·한도·로그 보관 정책은 해당 서버 관리자에게 확인하세요."
        ]
      },
      local: {
        name: "내 PC (Ollama · LM Studio)",
        tagline: "내 PC에서 직접 돌리는 로컬 AI — 키·사용료 없음",
        steps: [
          "Ollama(ollama.com/download) 또는 LM Studio(lmstudio.ai)를 내 PC에 설치해요.",
          "앱을 실행하고 모델을 하나 내려받은 뒤 로컬 서버를 켜요. (Ollama는 보통 11434, LM Studio는 1234 포트)",
          "이 앱에서 '내 PC (Ollama · LM Studio)' 공급자를 고르고 서버 주소를 확인해요(기본 http://127.0.0.1:11434/v1).",
          "모델 목록을 불러와 1순위 모델을 골라요. API 키는 필요 없어요."
        ],
        links: [
          { label: "Ollama 다운로드", url: "https://ollama.com/download" },
          { label: "LM Studio 공식 사이트", url: "https://lmstudio.ai" }
        ],
        cautions: [
          "로컬 모델은 API 키 발급도 사용료도 없어요. 대신 내 PC의 RAM·GPU·전력·저장 공간을 사용해요.",
          "모델 파일은 몇 GB~수십 GB가 될 수 있어요. 처음 받을 때 시간이 걸려요.",
          "모델마다 라이선스가 다르니 상업적 사용 전에 확인하고, 서버 주소가 다르면 직접 입력하세요."
        ]
      }
    }
  };

  var TAB_ORDER = ["gemini", "openai", "anthropic", "opengateway", "custom", "local"];
  var lastFocus = null;
  var escHandler = null;
  var activeProvider = "";

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function closeHelp() {
    var root = document.getElementById("api-help-root");
    if (!root) return;
    root.remove();
    if (escHandler) { document.removeEventListener("keydown", escHandler, true); escHandler = null; }
    if (document.body) document.body.classList.remove("api-help-open");
    if (lastFocus && typeof lastFocus.focus === "function") {
      try { lastFocus.focus(); } catch (err) { /* ignore */ }
    }
    lastFocus = null;
  }

  function copyText(text) {
    var toast = (window.Broccoli && window.Broccoli.toast) ? window.Broccoli.toast : function () {};
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast("주소를 복사했어요"); })
        .catch(function () { toast("복사하지 못했어요 — 주소를 길게 눌러 선택해 주세요"); });
    } else {
      toast("복사하지 못했어요 — 주소를 직접 선택해 주세요");
    }
  }

  /* ── v0.5.8: 발급 가이드 전용 모달 — 해당 업체의 단계별 이미지 가이드만 바로 보여 준다 ── */
  var guideEscHandler = null;
  var guideLastFocus = null;

  function closeGuide() {
    var root = document.getElementById("api-guide-root");
    if (!root) return;
    root.remove();
    if (guideEscHandler) { document.removeEventListener("keydown", guideEscHandler, true); guideEscHandler = null; }
    if (guideLastFocus && typeof guideLastFocus.focus === "function") {
      try { guideLastFocus.focus(); } catch (err) { /* ignore */ }
    }
    guideLastFocus = null;
  }

  function openGuide(providerId) {
    var pid = (providerId && API_HELP.providers[providerId] && API_HELP.providers[providerId].guide) ? providerId : "gemini";
    var p = API_HELP.providers[pid];
    if (!p || !p.guide) { openApiHelp(pid); return; }
    closeGuide();
    guideLastFocus = document.activeElement;
    guideIdx[pid] = 0;
    var root = document.createElement("div");
    root.id = "api-guide-root";
    root.className = "modal-root api-help-root api-guide-root";
    var heading = pid === "gemini" ? "Google AI Studio 발급 가이드" : (p.name + " 발급 가이드");
    root.innerHTML =
      '<div class="modal api-help-modal api-guide-modal" role="dialog" aria-modal="true" aria-labelledby="api-guide-modal-title" tabindex="-1">' +
      '  <div class="modal-head api-help-head">' +
      '    <div><h2 class="modal-title" id="api-guide-modal-title">' + esc(heading) + '</h2>' +
      '    <p class="api-help-summary">그림을 따라 차례대로 누르면 돼요.</p></div>' +
      '    <button class="icon-btn api-help-close" type="button" id="api-guide-close" aria-label="가이드 닫기" title="닫기">✕</button>' +
      '  </div>' +
      '  <div class="api-help-scroll">' + guideHtml(p.guide) + '</div>' +
      '</div>';
    document.body.appendChild(root);
    var modal = root.querySelector(".api-guide-modal");
    root.addEventListener("mousedown", function (e) { if (e.target === root) closeGuide(); });
    root.querySelector("#api-guide-close").addEventListener("click", closeGuide);
    guideEscHandler = function (e) {
      if (!document.getElementById("api-guide-root")) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeGuide(); return; }
      if (e.key === "Tab" && modal) {
        var items = Array.prototype.slice.call(modal.querySelectorAll('button, a[href], [tabindex]:not([tabindex="-1"])'))
          .filter(function (el) { return !el.disabled && el.offsetParent !== null; });
        if (!items.length) return;
        var first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", guideEscHandler, true);
    paintGuide(root, pid);
    var closeBtn = root.querySelector("#api-guide-close");
    if (closeBtn) closeBtn.focus();
  }

  /* ── v0.5.8: 단계별 이미지 가이드 — 탭·이전/다음으로 1→N 단계를 넘겨 본다 ── */
  var guideIdx = {};

  function guideHtml(guide) {
    return '<section class="api-guide" aria-label="' + esc(guide.title || "단계별 이미지 가이드") + '">' +
      '<div class="api-guide-head"><h4 class="api-guide-title">' + esc(guide.title || "") + '</h4>' +
      (guide.intro ? '<p class="api-guide-intro">' + esc(guide.intro) + '</p>' : '') + '</div>' +
      '<div class="api-guide-body" data-guide-body></div></section>';
  }

  function paintGuide(root, pid) {
    var p = API_HELP.providers[pid];
    if (!p || !p.guide) return;
    var steps = p.guide.steps || [];
    var box = root.querySelector("[data-guide-body]");
    if (!box || !steps.length) return;
    var i = Math.max(0, Math.min(guideIdx[pid] || 0, steps.length - 1));
    guideIdx[pid] = i;
    var st = steps[i];
    var tabs = steps.map(function (s, idx) {
      return '<button class="api-guide-tab' + (idx === i ? " active" : "") + '" type="button" role="tab"' +
        ' aria-selected="' + (idx === i ? "true" : "false") + '" data-guide-step="' + idx + '">' +
        esc((idx + 1) + "단계" + (s.short ? " · " + s.short : "")) + '</button>';
    }).join("");
    box.innerHTML =
      '<div class="api-guide-tabs" role="tablist" aria-label="가이드 단계">' + tabs + '</div>' +
      '<figure class="api-guide-stage">' +
      '<img class="api-guide-img" src="' + esc(st.img || "") + '" alt="' + esc(st.alt || st.title || "") + '" loading="lazy" />' +
      '<div class="api-guide-missing" hidden>' + esc(st.fallback || "이미지를 불러오지 못했어요. 아래 설명을 따라 해 주세요.") + '</div>' +
      '<figcaption class="api-guide-cap"><strong>' + esc((i + 1) + "단계. " + (st.title || "")) + '</strong>' +
      (st.desc ? '<span>' + esc(st.desc) + '</span>' : '') + '</figcaption></figure>' +
      '<div class="api-guide-nav">' +
      '<button class="btn small ghost" type="button" data-guide-prev' + (i === 0 ? " disabled" : "") + '>← 이전</button>' +
      '<span class="api-guide-count">' + (i + 1) + ' / ' + steps.length + '</span>' +
      '<button class="btn small primary" type="button" data-guide-next' + (i === steps.length - 1 ? " disabled" : "") + '>다음 →</button>' +
      '</div>';
    var img = box.querySelector(".api-guide-img");
    var missing = box.querySelector(".api-guide-missing");
    if (img && missing) {
      var fail = function () { img.hidden = true; missing.hidden = false; };
      img.addEventListener("error", fail);
      if (img.complete && img.naturalWidth === 0) fail();
    }
    box.querySelectorAll("[data-guide-step]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        guideIdx[pid] = Number(btn.getAttribute("data-guide-step")) || 0;
        paintGuide(root, pid);
      });
    });
    var prev = box.querySelector("[data-guide-prev]"), next = box.querySelector("[data-guide-next]");
    if (prev) prev.addEventListener("click", function () { guideIdx[pid] = Math.max(0, i - 1); paintGuide(root, pid); });
    if (next) next.addEventListener("click", function () { guideIdx[pid] = Math.min(steps.length - 1, i + 1); paintGuide(root, pid); });
  }

  function providerPanelHtml(pid) {
    var p = API_HELP.providers[pid];
    if (!p) {
      return '<p class="field-hint">이 공급자의 공식 사이트에서 API 키를 발급받아 이 화면의 API 키 칸에 입력해 주세요. 자세한 사항은 공급자 공식 문서를 확인해 주세요.</p>';
    }
    var h = [];
    h.push('<p class="api-help-tagline">' + esc(p.tagline || "") + '</p>');
    if (p.guide && p.guide.steps && p.guide.steps.length) h.push(guideHtml(p.guide));
    if (p.steps && p.steps.length) {
      h.push('<h4 class="api-help-sub">키 발급·연결 방법</h4><ol class="api-help-steps">');
      p.steps.forEach(function (step) { h.push('<li>' + esc(step) + '</li>'); });
      h.push('</ol>');
    }
    if (p.links && p.links.length) {
      h.push('<h4 class="api-help-sub">공식 주소</h4>');
      p.links.forEach(function (link) {
        h.push('<div class="api-help-link-row">' +
          '<a class="api-help-link" href="' + esc(link.url) + '" target="_blank" rel="noopener noreferrer">' + esc(link.label) + '</a>' +
          '<span class="api-help-url mono">' + esc(link.url) + '</span>' +
          '<button class="btn small" type="button" data-help-copy="' + esc(link.url) + '">복사</button>' +
          '</div>');
      });
    }
    if (p.cautions && p.cautions.length) {
      h.push('<h4 class="api-help-sub">충전·한도 주의사항</h4><ul class="api-help-cautions">');
      p.cautions.forEach(function (c) { h.push('<li>' + esc(c) + '</li>'); });
      h.push('</ul>');
    }
    return h.join("");
  }

  function paintProvider(root, pid) {
    if (!API_HELP.providers[pid]) pid = TAB_ORDER[0];
    activeProvider = pid;
    root.querySelectorAll("[data-help-tab]").forEach(function (btn) {
      var on = btn.getAttribute("data-help-tab") === pid;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
      btn.setAttribute("tabindex", on ? "0" : "-1");
    });
    var panel = root.querySelector("#api-help-panel");
    if (panel) {
      panel.setAttribute("aria-labelledby", "api-help-tab-" + pid);
      panel.innerHTML = providerPanelHtml(pid);
      panel.querySelectorAll("[data-help-copy]").forEach(function (btn) {
        btn.addEventListener("click", function () { copyText(btn.getAttribute("data-help-copy") || ""); });
      });
      paintGuide(root, pid);
    }
  }

  function openApiHelp(providerId) {
    closeHelp();
    closeGuide();
    lastFocus = document.activeElement;
    var initial = providerId && API_HELP.providers[providerId] ? providerId : "";
    if (!initial) {
      var current = "";
      try {
        var snap = window.Broccoli && window.Broccoli.state && window.Broccoli.state.settings;
        current = (snap && snap.settings && snap.settings["llm.provider"]) || "";
      } catch (err) { current = ""; }
      initial = API_HELP.providers[current] ? current : TAB_ORDER[0];
    }

    var tabs = TAB_ORDER.map(function (pid) {
      var p = API_HELP.providers[pid];
      return '<button class="api-help-tab" type="button" role="tab" id="api-help-tab-' + pid + '" data-help-tab="' + pid +
        '" aria-controls="api-help-panel" aria-selected="false" tabindex="-1">' + esc((p && p.name) || pid) + '</button>';
    }).join("");

    var intro = API_HELP.intro.map(function (item) {
      return '<div class="api-help-intro-item"><strong>' + esc(item.t) + '</strong><p>' + esc(item.b) + '</p></div>';
    }).join("");
    var common = API_HELP.common.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join("");

    var root = document.createElement("div");
    root.id = "api-help-root";
    root.className = "modal-root api-help-root";
    root.innerHTML =
      '<div class="modal api-help-modal" role="dialog" aria-modal="true" aria-labelledby="api-help-title" tabindex="-1">' +
      '  <div class="modal-head api-help-head">' +
      '    <div><h2 class="modal-title" id="api-help-title">' + esc(API_HELP.title) + '</h2>' +
      '    <p class="api-help-summary" id="api-help-summary">업체별 API 키 발급 방법과 요금·한도 주의사항을 함께 안내해요.</p></div>' +
      '    <button class="icon-btn api-help-close" type="button" id="api-help-close" aria-label="도움말 닫기" title="닫기">✕</button>' +
      '  </div>' +
      '  <div class="api-help-scroll">' +
      '    <section class="api-help-intro" aria-labelledby="api-help-intro-title">' +
      '      <h3 class="api-help-title" id="api-help-intro-title">' + esc(API_HELP.introTitle) + '</h3>' +
      '      <p class="api-help-lead">' + esc(API_HELP.summary) + '</p>' + intro +
      '    </section>' +
      '    <section class="api-help-provider" aria-label="AI 업체별 안내">' +
      '      <h3 class="api-help-title">업체별 API 키 발급 방법</h3>' +
      '      <div class="api-help-tabs" role="tablist" aria-label="AI 업체 선택">' + tabs + '</div>' +
      '      <div class="api-help-panel" id="api-help-panel" role="tabpanel"></div>' +
      '    </section>' +
      '    <section class="api-help-common" aria-label="공통 주의사항">' +
      '      <h3 class="api-help-title">' + esc(API_HELP.commonTitle) + '</h3>' +
      '      <ul class="api-help-cautions">' + common + '</ul>' +
      '    </section>' +
      '  </div>' +
      '</div>';
    document.body.appendChild(root);
    if (document.body) document.body.classList.add("api-help-open");

    var modal = root.querySelector(".api-help-modal");
    root.addEventListener("mousedown", function (e) { if (e.target === root) closeHelp(); });
    root.querySelector("#api-help-close").addEventListener("click", closeHelp);
    root.querySelectorAll("[data-help-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () { paintProvider(root, btn.getAttribute("data-help-tab")); });
    });
    escHandler = function (e) {
      if (!document.getElementById("api-help-root")) return;
      if (e.key === "Escape") {
        e.preventDefault(); e.stopPropagation(); closeHelp();
        return;
      }
      if (e.key === "Tab" && modal) {
        var items = Array.prototype.slice.call(modal.querySelectorAll('button, a[href], [tabindex]:not([tabindex="-1"])'))
          .filter(function (el) { return !el.disabled && el.offsetParent !== null; });
        if (!items.length) return;
        var first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", escHandler, true);
    guideIdx[initial] = 0;
    paintProvider(root, initial);
    var closeBtn = root.querySelector("#api-help-close");
    if (closeBtn) closeBtn.focus();
  }

  function open() {
    var args = Array.prototype.slice.call(arguments);
    return openApiHelp(args[0] || "");
  }

  window.BroccoliApiHelp = {
    data: API_HELP,
    providerOrder: TAB_ORDER.slice(),
    open: open,
    openGuide: openGuide,
    close: closeHelp,
    closeGuide: closeGuide
  };
  window.Broccoli = window.Broccoli || {};
  window.Broccoli.openApiHelp = open;
})();
