/* TGDD Main Application Router (Separate Welcome Page + Chat Page + Dashboard + Reports) */
window.MWG = window.MWG || {};

(function (ns) {
  let dashboardLoaded = false;

  ns.switchModule = function (modName) {
    ns.state.activeModule = modName;

    document.querySelectorAll(".tgdd-folder-tabs .folder-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.module === modName);
    });
    document.querySelectorAll(".module-view").forEach((s) => {
      s.classList.toggle("active", s.id === `mod-${modName}`);
    });

    if (modName === "chat") {
      setTimeout(() => document.getElementById("chat-input")?.focus(), 60);
    }
    if (modName === "dashboard" && !dashboardLoaded) {
      dashboardLoaded = true;
      ns.loadDashboard();
    }
    if (modName === "reports") {
      ns.loadReportPreview();
    }
    setTimeout(() => ns.resizeAllCharts(), 80);
  };

  async function refreshAIStatus() {
    try {
      const st = await ns.apiGet("/api/ai/status");
      const lbl = document.getElementById("ai-mode-label");
      if (lbl) {
        lbl.textContent = st.gemini_configured ? "Gemini AI" : "Chế độ Offline";
      }
      const modStatus = document.getElementById("ai-config-status");
      if (modStatus) {
        modStatus.textContent = st.gemini_configured
          ? `✓ Đã kết nối Gemini API (${st.model}) kèm đối soát số liệu Python/Pandas.`
          : "Đang chạy chế độ Offline (tính toán trực tiếp Python/Pandas, không cần API Key).";
      }
    } catch (_) {}
  }

  function bindGlobalEvents() {
    document.querySelectorAll(".tgdd-folder-tabs .folder-tab").forEach((btn) => {
      btn.addEventListener("click", () => ns.switchModule(btn.dataset.module));
    });

    document.getElementById("btn-brand-home")?.addEventListener("click", () => {
      ns.switchModule("welcome");
    });

    document.getElementById("btn-start-chat")?.addEventListener("click", () => {
      ns.switchModule("chat");
    });

    document.getElementById("btn-welcome-dashboard")?.addEventListener("click", () => {
      ns.switchModule("dashboard");
    });

    // Cross-module "Hỏi AI" button handler
    document.body.addEventListener("click", (e) => {
      const btn = e.target.closest(".btn-ask-ai");
      if (!btn) return;
      const q = btn.dataset.ask;
      if (q) {
        ns.switchModule("chat");
        ns.sendChatQuestion(q);
      }
    });

    // AI Config Modal
    const modal = document.getElementById("ai-modal");
    document.getElementById("btn-open-ai-settings")?.addEventListener("click", () => {
      modal.hidden = false;
      refreshAIStatus();
    });
    document.getElementById("btn-close-ai-modal")?.addEventListener("click", () => {
      modal.hidden = true;
    });
    modal?.addEventListener("click", (e) => {
      if (e.target === modal) modal.hidden = true;
    });
    document.getElementById("btn-save-ai-config")?.addEventListener("click", async () => {
      const apiKey = document.getElementById("ai-api-key-input")?.value || "";
      const model = document.getElementById("ai-model-select")?.value || "gemini-flash-latest";
      try {
        const body = { model };
        if (apiKey.trim()) body.api_key = apiKey.trim();
        await ns.apiPost("/api/ai/config", body);
        await refreshAIStatus();
        ns.toast("Đã lưu cấu hình Gemini AI.");
        modal.hidden = true;
      } catch (err) {
        ns.toast("Lỗi lưu cấu hình: " + err.message, true);
      }
    });
    document.getElementById("btn-clear-ai-key")?.addEventListener("click", async () => {
      document.getElementById("ai-api-key-input").value = "";
      await ns.apiPost("/api/ai/config", { api_key: "" });
      await refreshAIStatus();
      ns.toast("Đã chuyển sang chế độ Offline (Python/Pandas).");
    });
  }

  async function bootstrap() {
    ns.state.activeModule = "welcome";
    bindGlobalEvents();
    ns.initChatEvents();
    ns.initDashboardEvents();
    ns.initReportsEvents();

    try {
      await refreshAIStatus();
      const opts = await ns.apiGet("/api/filters");
      ns.state.filterOptions = opts;
      ns.populateAllFilterDropdowns(opts);
    } catch (err) {
      ns.toast("Không thể kết nối máy chủ TGDĐ: " + err.message, true);
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})(window.MWG);
