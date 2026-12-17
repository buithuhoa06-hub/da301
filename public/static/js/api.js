/* API Client, Formatters, Safe Markdown Renderer & Toast Utilities */
window.MWG = window.MWG || {};

(function (ns) {
  ns.state = {
    activeModule: "chat",
    activeDatasetId: "mwg_default",
    filterOptions: null,
    dashboardFilters: {},
    dashboardData: null,
    insightsData: null,
    reportData: null,
  };

  ns.esc = function (str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  };

  ns.fmtTy = function (vnd) {
    const n = Number(vnd || 0);
    if (Math.abs(n) >= 1e9) {
      return (n / 1e9).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " tỷ";
    }
    if (Math.abs(n) >= 1e6) {
      return (n / 1e6).toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " tr";
    }
    return Math.round(n).toLocaleString("vi-VN") + " đ";
  };

  ns.fmtTyFull = function (vnd) {
    const n = Number(vnd || 0);
    if (Math.abs(n) >= 1e9) {
      return (n / 1e9).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " tỷ VNĐ";
    }
    if (Math.abs(n) >= 1e6) {
      return (n / 1e6).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " triệu VNĐ";
    }
    return Math.round(n).toLocaleString("vi-VN") + " VNĐ";
  };

  ns.fmtInt = function (v) {
    return Math.round(Number(v || 0)).toLocaleString("vi-VN");
  };

  ns.fmtPct = function (v, digits = 2) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits }) + "%";
  };

  ns.fmtSignedPP = function (v) {
    const n = Number(v || 0);
    const sign = n > 0 ? "+" : "";
    return `${sign}${n.toFixed(1)} đpt`;
  };

  ns.toast = function (msg, isError = false) {
    const box = document.getElementById("toast-container");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast" + (isError ? " error" : "");
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  };

  ns.buildQuery = function (params) {
    const qs = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== null && v !== undefined && String(v).trim() !== "") {
        qs.set(k, String(v));
      }
    });
    const s = qs.toString();
    return s ? `?${s}` : "";
  };

  ns.apiGet = async function (path, params) {
    const res = await fetch(path + ns.buildQuery(params));
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        if (j.detail) detail = j.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  };

  ns.apiPost = async function (path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        if (j.detail) detail = j.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  };

  /* Lightweight, safe Markdown renderer for AI Chat (supports headings, tables, bold, italic, code, lists) */
  ns.renderMarkdown = function (mdText) {
    const lines = String(mdText || "").split(/\r?\n/);
    let html = "";
    let inList = false;
    let inTable = false;
    let tableRows = [];

    const fmtInline = (s) => {
      let t = ns.esc(s);
      t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
      t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      t = t.replace(/\*([^*]+)\*/g, "<em>$1</em>");
      return t;
    };

    const flushList = () => {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
    };

    const flushTable = () => {
      if (!inTable || tableRows.length === 0) {
        inTable = false;
        tableRows = [];
        return;
      }
      const parseCells = (r) =>
        r.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
      const header = parseCells(tableRows[0]);
      const bodyStart = tableRows.length > 1 && /^[\|\s:\-]+$/.test(tableRows[1]) ? 2 : 1;
      html += '<div class="tbl-scroll"><table><thead><tr>';
      header.forEach((h) => { html += `<th>${fmtInline(h)}</th>`; });
      html += "</tr></thead><tbody>";
      for (let i = bodyStart; i < tableRows.length; i++) {
        const cells = parseCells(tableRows[i]);
        html += "<tr>";
        cells.forEach((c) => { html += `<td>${fmtInline(c)}</td>`; });
        html += "</tr>";
      }
      html += "</tbody></table></div>";
      inTable = false;
      tableRows = [];
    };

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (line.startsWith("|") && line.endsWith("|")) {
        flushList();
        inTable = true;
        tableRows.push(line);
        continue;
      } else if (inTable) {
        flushTable();
      }

      if (!line) {
        flushList();
        continue;
      }
      if (line.startsWith("#### ")) {
        flushList();
        html += `<h4>${fmtInline(line.slice(5))}</h4>`;
      } else if (line.startsWith("### ")) {
        flushList();
        html += `<h3>${fmtInline(line.slice(4))}</h3>`;
      } else if (line.startsWith("## ")) {
        flushList();
        html += `<h3>${fmtInline(line.slice(3))}</h3>`;
      } else if (line.startsWith("- ") || line.startsWith("* ")) {
        if (!inList) {
          html += "<ul>";
          inList = true;
        }
        html += `<li>${fmtInline(line.slice(2))}</li>`;
      } else {
        flushList();
        html += `<p>${fmtInline(line)}</p>`;
      }
    }
    flushList();
    flushTable();
    return html;
  };
})(window.MWG);
