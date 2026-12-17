/* TGDD AI Agent Dedicated Q&A Page Controller + Cute Running Robot Loading Animation */
window.MWG = window.MWG || {};

(function (ns) {
  const history = [];

  const MINI_ROBOT_SVG = `
    <svg viewBox="0 0 64 64" width="24" height="24" xmlns="http://www.w3.org/2000/svg">
      <line x1="32" y1="8" x2="32" y2="16" stroke="#1A1A1A" stroke-width="3.4" stroke-linecap="round"/>
      <circle cx="32" cy="7" r="4.2" fill="#FFD400" stroke="#1A1A1A" stroke-width="2.6"/>
      <rect x="12" y="16" width="40" height="30" rx="12" fill="#FFD400" stroke="#1A1A1A" stroke-width="3.2"/>
      <rect x="18" y="22" width="28" height="17" rx="7" fill="#1A1A1A"/>
      <circle cx="26.5" cy="30" r="2.8" fill="#FFD400"/>
      <circle cx="37.5" cy="30" r="2.8" fill="#FFD400"/>
      <path d="M28.5 35 Q32 38 35.5 35" fill="none" stroke="#FFD400" stroke-width="2.2" stroke-linecap="round"/>
    </svg>
  `;

  /* Cute Small Animated Running Yellow Robot for Loading State */
  const RUNNING_ROBOT_HTML = `
    <div class="robot-loading-box">
      <div class="robot-track-stage" aria-hidden="true">
        <div class="robot-track-road"></div>
        <div class="robot-runner-mover">
          <svg viewBox="0 0 74 64" width="52" height="48" class="robot-runner-svg" xmlns="http://www.w3.org/2000/svg">
            <!-- Cute speed dust puffs trailing behind -->
            <g class="run-dust">
              <circle cx="9" cy="49" r="3.4" fill="#E8D47A" />
              <circle cx="15" cy="52" r="2.3" fill="#F2E29A" />
              <line x1="4" y1="30" x2="14" y2="30" stroke="#D9BE48" stroke-width="2.2" stroke-linecap="round" />
              <line x1="7" y1="36" x2="15" y2="36" stroke="#D9BE48" stroke-width="2" stroke-linecap="round" />
            </g>

            <!-- Bouncing Running Robot -->
            <g class="run-body-bob">
              <!-- Back Leg -->
              <g class="run-leg-a">
                <path d="M31 44 L25 56" stroke="#1A1A1A" stroke-width="5.4" stroke-linecap="round" />
              </g>
              <!-- Front Leg -->
              <g class="run-leg-b">
                <path d="M41 44 L48 55" stroke="#1A1A1A" stroke-width="5.4" stroke-linecap="round" />
              </g>

              <!-- Back Arm -->
              <g class="run-arm-a">
                <path d="M26 35 L18 42" stroke="#1A1A1A" stroke-width="6.4" stroke-linecap="round" />
                <path d="M26 35 L18 42" stroke="#FFD400" stroke-width="3" stroke-linecap="round" />
              </g>

              <!-- Antenna -->
              <line x1="36" y1="7" x2="36" y2="14" stroke="#1A1A1A" stroke-width="2.6" stroke-linecap="round" />
              <circle cx="36" cy="5.5" r="3.4" fill="#FFD400" stroke="#1A1A1A" stroke-width="2.2" />

              <!-- Torso -->
              <rect x="24" y="31" width="24" height="16" rx="7" fill="#FFD400" stroke="#1A1A1A" stroke-width="2.6" />
              <rect x="30" y="35" width="12" height="7.5" rx="3.5" fill="#FFFDF5" stroke="#1A1A1A" stroke-width="1.8" />

              <!-- Head -->
              <rect x="21" y="13" width="30" height="21" rx="9" fill="#FFD400" stroke="#1A1A1A" stroke-width="2.8" />
              <rect x="26" y="17.5" width="21" height="12.5" rx="5.5" fill="#1A1A1A" />
              <circle cx="33" cy="23.5" r="2.3" fill="#FFD400" />
              <circle cx="42" cy="23.5" r="2.3" fill="#FFD400" />
              <circle cx="33.8" cy="22.7" r="0.8" fill="#FFFFFF" />
              <circle cx="42.8" cy="22.7" r="0.8" fill="#FFFFFF" />
              <path d="M35.5 26.8 Q38 29 40.5 26.8" fill="none" stroke="#FFD400" stroke-width="1.6" stroke-linecap="round" />

              <!-- Front Arm -->
              <g class="run-arm-b">
                <path d="M46 35 L55 31" stroke="#1A1A1A" stroke-width="6.4" stroke-linecap="round" />
                <path d="M46 35 L55 31" stroke="#FFD400" stroke-width="3" stroke-linecap="round" />
              </g>
            </g>
          </svg>
        </div>
      </div>
      <div class="robot-loading-caption">
        <span>Robot TGDĐ đang chạy truy xuất số liệu &amp; phân tích...</span>
      </div>
    </div>
  `;

  const STARTER_PROMPTS = [
    {
      label: "⏰ Khung giờ cao điểm & điểm nghẽn bán kèm",
      q: "Khung giờ nào trong ngày có doanh thu cao nhất nhưng tỷ lệ bán kèm phụ kiện lại giảm? Đề xuất giải pháp vận hành.",
    },
    {
      label: "👥 Khách thành viên vs Vãng lai (2025)",
      q: "So sánh giá trị đơn hàng (AOV), tỷ lệ bán kèm và đổi trả giữa khách thành viên với khách vãng lai năm 2025?",
    },
    {
      label: "💎 Phân khúc giá máy & tỷ lệ mua BHMR",
      q: "Phân khúc giá máy chính nào (<5tr, 5-15tr, 15-25tr, >=25tr) có tỷ lệ mua bảo hành mở rộng cao nhất?",
    },
    {
      label: "🏷️ Siêu sale 9.9 năm 2025 có lời không?",
      q: "Chương trình Siêu sale 9.9 năm 2025 có lời không? Phân tích nguyên nhân và bài học cho các đợt sale tới.",
    },
    {
      label: "🛒 Gợi ý combo bán kèm cho khách mua Laptop",
      q: "Khách mua Laptop nên được gợi ý combo sản phẩm bán kèm nào để tối ưu lãi gộp?",
    },
  ];

  function renderChatStarter() {
    const box = document.getElementById("chat-messages");
    if (!box) return;
    box.innerHTML = `
      <div class="chat-starter-panel" id="chat-starter-panel">
        <div class="chat-starter-title">Bạn muốn phân tích vấn đề kinh doanh nào của TGDĐ?</div>
        <div class="chat-starter-sub">Nhập câu hỏi bất kỳ vào khung bên dưới hoặc chọn nhanh 1 gợi ý để bắt đầu:</div>
        <div class="starter-chip-grid">
          ${STARTER_PROMPTS.map(
            (p) => `<button type="button" class="quick-chip" data-q="${ns.esc(p.q)}">${p.label}</button>`
          ).join("")}
        </div>
      </div>
    `;
    box.querySelectorAll(".quick-chip").forEach((btn) => {
      btn.addEventListener("click", () => ns.sendChatQuestion(btn.dataset.q));
    });
  }

  ns.clearChatConversation = function (showToast = false) {
    history.length = 0;
    renderChatStarter();
    const input = document.getElementById("chat-input");
    if (input) {
      input.value = "";
      input.focus();
    }
    if (showToast) ns.toast("Đã làm mới hội thoại.");
  };

  function appendUserBubble(text) {
    document.getElementById("chat-starter-panel")?.remove();
    const box = document.getElementById("chat-messages");
    const row = document.createElement("div");
    row.className = "msg-row user";
    row.innerHTML = `<div class="msg-bubble">${ns.esc(text)}</div>`;
    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
  }

  function appendLoadingBubble() {
    const box = document.getElementById("chat-messages");
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.id = "chat-loading-row";
    row.innerHTML = `
      <div class="msg-avatar-robot" aria-hidden="true">${MINI_ROBOT_SVG}</div>
      <div class="msg-bubble">${RUNNING_ROBOT_HTML}</div>
    `;
    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
  }

  function appendAssistantBubble(res) {
    document.getElementById("chat-loading-row")?.remove();
    const box = document.getElementById("chat-messages");
    const row = document.createElement("div");
    row.className = "msg-row assistant";

    const ev = res.evidence_summary || {};
    const scopeStr =
      typeof ev.scope === "object" && ev.scope
        ? Object.entries(ev.scope)
            .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
            .join(" · ")
        : "";

    const footnoteHtml = res.refused
      ? `<div class="evidence-footnote">
          <span class="badge b-red">🛑 Đã từ chối an toàn</span>
          <span>Ngoài phạm vi dữ liệu kinh doanh TGDĐ (80 CH, 2024–2025) hoặc Mục 10.1</span>
        </div>`
      : `<div class="evidence-footnote">
          <span class="badge b-green">✓ Đã đối soát số liệu thực</span>
          ${scopeStr ? `<span>Phạm vi: <b>${ns.esc(scopeStr)}</b></span>` : ""}
          ${ev.sample_size_n ? `<span>• Cỡ mẫu: <b>n = ${ns.fmtInt(ev.sample_size_n)}</b></span>` : ""}
        </div>`;

    const chartId = res.chart_spec ? `chat-chart-${Date.now()}-${Math.floor(Math.random() * 1000)}` : null;
    const chartHtml = chartId ? `<div id="${chartId}" class="chat-inline-chart"></div>` : "";

    const followupsHtml = (res.follow_up_suggestions || []).length
      ? `<div class="followup-bar">${res.follow_up_suggestions
          .map((q) => `<button class="followup-chip" type="button" data-q="${ns.esc(q)}">↪ ${ns.esc(q)}</button>`)
          .join("")}</div>`
      : "";

    row.innerHTML = `
      <div class="msg-avatar-robot" aria-hidden="true">${MINI_ROBOT_SVG}</div>
      <div class="msg-bubble ${res.refused ? "bubble-refusal" : ""}">
        <div class="md-body">${ns.renderMarkdown(res.answer_markdown)}</div>
        ${chartHtml}
        ${footnoteHtml}
        ${followupsHtml}
      </div>
    `;
    box.appendChild(row);

    row.querySelectorAll(".followup-chip").forEach((btn) => {
      btn.addEventListener("click", () => ns.sendChatQuestion(btn.dataset.q));
    });

    if (chartId && res.chart_spec) {
      const chartEl = document.getElementById(chartId);
      requestAnimationFrame(() => ns.renderInlineChatChart(chartEl, res.chart_spec));
    }

    box.scrollTop = box.scrollHeight;
  }

  ns.sendChatQuestion = async function (questionText) {
    const q = (questionText || "").trim();
    if (!q) return;

    if (ns.state.activeModule !== "chat") {
      ns.switchModule("chat");
    }

    const input = document.getElementById("chat-input");
    const sendBtn = document.getElementById("btn-chat-send");
    if (input) input.value = "";
    if (sendBtn) sendBtn.disabled = true;

    appendUserBubble(q);
    appendLoadingBubble();
    history.push({ role: "user", content: q });

    try {
      const useLlm = document.getElementById("chat-use-llm")?.checked !== false;
      const res = await ns.apiPost("/api/chat", {
        question: q,
        history: history.slice(-6),
        filters: {},
        use_llm: useLlm,
      });
      history.push({ role: "assistant", content: res.answer_markdown });
      appendAssistantBubble(res);
    } catch (err) {
      document.getElementById("chat-loading-row")?.remove();
      const box = document.getElementById("chat-messages");
      const errRow = document.createElement("div");
      errRow.className = "msg-row assistant";
      errRow.innerHTML = `
        <div class="msg-avatar-robot" aria-hidden="true">${MINI_ROBOT_SVG}</div>
        <div class="msg-bubble bubble-refusal"><div class="error-state">❌ Không thể xử lý câu hỏi: ${ns.esc(err.message)}</div></div>
      `;
      box.appendChild(errRow);
      box.scrollTop = box.scrollHeight;
    } finally {
      if (sendBtn) sendBtn.disabled = false;
      input?.focus();
    }
  };

  ns.initChatEvents = function () {
    renderChatStarter();

    document.getElementById("chat-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const val = document.getElementById("chat-input")?.value || "";
      ns.sendChatQuestion(val);
    });

    document.getElementById("btn-chat-clear")?.addEventListener("click", () => {
      ns.clearChatConversation(true);
    });

    document.getElementById("btn-back-welcome")?.addEventListener("click", () => {
      ns.switchModule("welcome");
    });
  };
})(window.MWG);
