/* Module 5: Business Reports & Multi-Format Export Controller */
window.MWG = window.MWG || {};

(function (ns) {
  function getReportFilters() {
    return {
      year: document.getElementById("rep-year")?.value || "",
      region: document.getElementById("rep-region")?.value || "",
    };
  }

  ns.loadReportPreview = async function () {
    const box = document.getElementById("report-preview-container");
    box.innerHTML = '<div class="loading-box">⏳ Đang tổng hợp báo cáo tổng quan kinh doanh từ dữ liệu thực tế...</div>';
    try {
      const rep = await ns.apiGet("/api/reports/preview", getReportFilters());
      ns.state.reportData = rep;
      const k = rep.kpis;
      const ds = rep.dataset_info || {};

      const catRows = (rep.categories || [])
        .map(
          (c) => `<tr>
            <td><strong>${ns.esc(c.category)}</strong></td>
            <td class="num">${ns.fmtTyFull(c.net_revenue)}</td>
            <td class="num">${ns.fmtPct(c.revenue_share_pct)}</td>
            <td class="num">${ns.fmtTyFull(c.cogs)}</td>
            <td class="num"><strong>${ns.fmtTyFull(c.gross_profit)}</strong></td>
            <td class="num"><strong>${ns.fmtPct(c.gross_margin_pct)}</strong></td>
          </tr>`
        )
        .join("");

      const storeRows = [
        ...(rep.top_stores || []).map((s) => ({ grp: "Top 3", cls: "b-green", ...s })),
        ...(rep.bottom_stores || []).map((s) => ({ grp: "Bottom 3", cls: "b-red", ...s })),
      ]
        .map(
          (s) => `<tr>
            <td><span class="badge ${s.cls}">${s.grp}</span></td>
            <td><strong>${ns.esc(s.store_id)}</strong> — ${ns.esc(s.store_name || "")}</td>
            <td>${ns.esc(s.region || "—")} / ${ns.esc(s.store_size || "—")}</td>
            <td class="num">${ns.fmtTyFull(s.net_revenue)}</td>
            <td class="num"><strong>${ns.fmtTyFull(s.gross_profit)}</strong></td>
            <td class="num">${ns.fmtPct(s.gross_margin_pct)}</td>
          </tr>`
        )
        .join("");

      const insHtml = (rep.insights || [])
        .map(
          (i, idx) => `<div style="padding:10px 14px;background:#f8fafd;border:1px solid #e2e8f0;border-left:4px solid ${i.severity === "CRITICAL" ? "#c62828" : i.severity === "OPPORTUNITY" ? "#0f7b3e" : "#b45309"};border-radius:8px;margin-bottom:8px;">
            <div style="font-weight:800;color:#0b1f3a">${idx + 1}. [${ns.esc(i.severity)}] ${ns.esc(i.title)}</div>
            <div style="font-size:12.6px;color:#475569;margin-top:4px">${ns.esc(i.summary)}</div>
            <div style="font-size:11.8px;color:#64748b;margin-top:4px"><b>Bằng chứng:</b> ${(i.evidence || []).map(ns.esc).join(" · ")}</div>
          </div>`
        )
        .join("");

      const actRows = (rep.action_plan || [])
        .map(
          (a) => `<tr>
            <td><strong>${ns.esc(a.priority)}</strong></td>
            <td>${ns.esc(a.owner)}</td>
            <td>${ns.esc(a.action)}</td>
            <td><strong>${ns.esc(a.kpi_target)}</strong></td>
          </tr>`
        )
        .join("");

      box.innerHTML = `
        <div class="report-banner">
          <h2>${ns.esc(rep.title)}</h2>
          <p>${ns.esc(rep.subtitle)} | Nguồn: <strong>${ns.esc(ds.name)}</strong> | Đối soát: <strong>${ns.esc(ds.reconciliation_status)}</strong> | Tạo lúc: ${ns.esc(rep.generated_at)}</p>
        </div>

        <h3 class="report-sec-title">1. Tổng hợp Chỉ số Kinh doanh Chính (KPI Scorecard)</h3>
        <div class="kpi-grid-4">
          <div class="kpi-card accent-blue"><div class="kpi-label">Tổng Doanh thu thuần</div><div class="kpi-value" style="font-size:20px">${ns.fmtTyFull(k.total_net_revenue)}</div><div class="kpi-sub">Chiết khấu: ${ns.fmtTy(k.total_discount)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Tổng Giá vốn (COGS)</div><div class="kpi-value" style="font-size:20px">${ns.fmtTyFull(k.total_cogs)}</div><div class="kpi-sub">Đã bù vốn 0đ (Pre-Rebate)</div></div>
          <div class="kpi-card accent-green"><div class="kpi-label">Tổng Lợi nhuận gộp</div><div class="kpi-value" style="font-size:20px">${ns.fmtTyFull(k.total_gross_profit)}</div><div class="kpi-sub">${ns.fmtInt(k.total_txns)} giao dịch</div></div>
          <div class="kpi-card accent-gold"><div class="kpi-label">Tỷ suất Lợi nhuận gộp</div><div class="kpi-value" style="font-size:20px">${ns.fmtPct(k.gross_margin_pct)}</div><div class="kpi-sub">Đổi trả: ${ns.fmtPct(k.return_rate_pct)}</div></div>
        </div>

        <h3 class="report-sec-title">2. Doanh thu &amp; Lợi nhuận theo Ngành hàng</h3>
        <div class="tbl-scroll">
          <table class="data-table">
            <thead><tr><th>Ngành hàng</th><th class="num">Doanh thu thuần</th><th class="num">Tỷ trọng DT</th><th class="num">Giá vốn</th><th class="num">Lợi nhuận gộp</th><th class="num">Biên gộp</th></tr></thead>
            <tbody>${catRows}</tbody>
          </table>
        </div>

        <h3 class="report-sec-title">3. Top 3 &amp; Bottom 3 Cửa hàng (Theo Lợi nhuận gộp)</h3>
        <div class="tbl-scroll">
          <table class="data-table">
            <thead><tr><th>Nhóm</th><th>Cửa hàng</th><th>Khu vực / Quy mô</th><th class="num">Doanh thu thuần</th><th class="num">Lợi nhuận gộp</th><th class="num">Biên gộp</th></tr></thead>
            <tbody>${storeRows}</tbody>
          </table>
        </div>

        <h3 class="report-sec-title">4. Các Phát hiện Trọng yếu từ AI Insights</h3>
        ${insHtml}

        <h3 class="report-sec-title">5. Đề xuất Hành động Quản trị 90 ngày</h3>
        <div class="tbl-scroll">
          <table class="data-table">
            <thead><tr><th>Mốc ưu tiên</th><th>Bộ phận phụ trách</th><th>Hành động triển khai</th><th>KPI mục tiêu</th></tr></thead>
            <tbody>${actRows}</tbody>
          </table>
        </div>

        <div class="alert-banner info" style="margin-top:18px;margin-bottom:0">
          <strong>🛡️ Quản trị &amp; Minh bạch dữ liệu:</strong><br/>
          ${(rep.governance_notes || []).map((n) => `• ${ns.esc(n)}`).join("<br/>")}
        </div>
      `;
    } catch (err) {
      box.innerHTML = `<div class="error-state">❌ Lỗi tổng hợp báo cáo: ${ns.esc(err.message)}</div>`;
    }
  };

  ns.initReportsEvents = function () {
    document.getElementById("btn-rep-refresh")?.addEventListener("click", ns.loadReportPreview);
    ["rep-year", "rep-region"].forEach((id) => {
      document.getElementById(id)?.addEventListener("change", ns.loadReportPreview);
    });

    document.querySelectorAll("[data-export]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const fmt = btn.dataset.export;
        const params = { ...getReportFilters(), format: fmt };
        const url = "/api/reports/export" + ns.buildQuery(params);
        ns.toast(`Đang xuất báo cáo định dạng .${fmt.toUpperCase()}...`);
        window.location.href = url;
      });
    });
  };
})(window.MWG);
