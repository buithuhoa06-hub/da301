/* Module 1: Executive Dashboard Controller */
window.MWG = window.MWG || {};

(function (ns) {
  let cachedStoresAll = [];

  function populateSelect(id, items, defaultLabel, valueKey = null, labelFn = null) {
    const sel = document.getElementById(id);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = `<option value="">${ns.esc(defaultLabel)}</option>`;
    (items || []).forEach((it) => {
      const val = valueKey ? it[valueKey] : it;
      const lbl = labelFn ? labelFn(it) : String(val);
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = lbl;
      sel.appendChild(opt);
    });
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }

  ns.populateAllFilterDropdowns = function (opts) {
    populateSelect("dash-year", opts.years, "Tất cả năm");
    populateSelect("dash-quarter", opts.quarters, "Tất cả các quý");
    populateSelect("dash-region", opts.regions, "Toàn quốc");
    populateSelect("dash-size", opts.store_sizes, "Tất cả quy mô");
    populateSelect("dash-category", opts.categories, "Tất cả ngành hàng");
    populateSelect(
      "dash-store",
      opts.stores,
      `Tất cả (${(opts.stores || []).length} CH)`,
      "store_id",
      (s) => `${s.store_id}${s.region ? ` — ${s.region} (${s.store_size})` : ""}`
    );

    // Sync Reports filter selects
    populateSelect("rep-year", opts.years, "Tất cả năm");
    populateSelect("rep-region", opts.regions, "Toàn quốc");
  };

  ns.readDashboardFilters = function () {
    return {
      year: document.getElementById("dash-year")?.value || "",
      quarter: document.getElementById("dash-quarter")?.value || "",
      region: document.getElementById("dash-region")?.value || "",
      store_size: document.getElementById("dash-size")?.value || "",
      category: document.getElementById("dash-category")?.value || "",
      store_id: document.getElementById("dash-store")?.value || "",
      granularity: document.getElementById("dash-granularity")?.value || "month",
      store_metric: document.getElementById("dash-store-metric")?.value || "gross_profit",
      promo_method: document.getElementById("promo-method")?.value || "did",
      rebate_pct: document.getElementById("promo-rebate")?.value || "0",
    };
  };

  function renderPrimaryKPIs(k) {
    const yoyRev =
      k.yoy_revenue_growth_pct !== null && k.yoy_revenue_growth_pct !== undefined
        ? `<span class="badge ${k.yoy_revenue_growth_pct >= 0 ? "b-green" : "b-red"}">${k.yoy_revenue_growth_pct >= 0 ? "+" : ""}${k.yoy_revenue_growth_pct}% YoY</span>`
        : `<span class="badge b-slate">${ns.fmtInt(k.total_txns)} đơn</span>`;
    const yoyGp =
      k.yoy_gp_growth_pct !== null && k.yoy_gp_growth_pct !== undefined
        ? `<span class="badge ${k.yoy_gp_growth_pct >= 0 ? "b-green" : "b-red"}">${k.yoy_gp_growth_pct >= 0 ? "+" : ""}${k.yoy_gp_growth_pct}% YoY</span>`
        : `<span class="badge b-blue">Pre-Rebate</span>`;

    document.getElementById("dash-kpi-primary").innerHTML = `
      <div class="kpi-card accent-blue">
        <div class="kpi-top-row">
          <span class="kpi-label">Tổng Doanh thu thuần</span>
          ${yoyRev}
        </div>
        <div class="kpi-value">${ns.fmtTyFull(k.total_net_revenue)}</div>
        <div class="kpi-sub">DT gộp: ${ns.fmtTy(k.total_gross_revenue)} · Chiết khấu: ${ns.fmtTy(k.total_discount)}</div>
      </div>

      <div class="kpi-card">
        <div class="kpi-top-row">
          <span class="kpi-label">Tổng Giá vốn (COGS)</span>
          <span class="badge b-slate">Đã bù vốn 0đ</span>
        </div>
        <div class="kpi-value">${ns.fmtTyFull(k.total_cogs)}</div>
        <div class="kpi-sub">Tỷ trọng COGS / DT thuần: ${k.total_net_revenue ? ((k.total_cogs / k.total_net_revenue) * 100).toFixed(2) : "0.00"}%</div>
      </div>

      <div class="kpi-card accent-green">
        <div class="kpi-top-row">
          <span class="kpi-label">Tổng Lợi nhuận gộp</span>
          ${yoyGp}
        </div>
        <div class="kpi-value">${ns.fmtTyFull(k.total_gross_profit)}</div>
        <div class="kpi-sub">Lãi gộp ghi sổ <b>Pre-Rebate</b> (chưa trừ hỗ trợ hãng)</div>
      </div>

      <div class="kpi-card accent-gold">
        <div class="kpi-top-row">
          <span class="kpi-label">Tỷ suất Lợi nhuận gộp (GM%)</span>
          <span class="badge b-amber">${k.store_count} CH · ${k.category_count} ngành</span>
        </div>
        <div class="kpi-value">${ns.fmtPct(k.gross_margin_pct)}</div>
        <div class="kpi-sub">AOV hoàn tất: ${ns.fmtTy(k.aov_completed)} · Máy chính: ${ns.fmtTy(k.aov_main_device)}</div>
      </div>
    `;

    const accStr = k.acc_attach_rate_pct !== null && k.acc_attach_rate_pct !== undefined ? ns.fmtPct(k.acc_attach_rate_pct) : "N/A";
    const ewStr = k.ew_attach_rate_pct !== null && k.ew_attach_rate_pct !== undefined ? ns.fmtPct(k.ew_attach_rate_pct) : "N/A";
    document.getElementById("dash-kpi-secondary").innerHTML = `
      <div class="mini-kpi">
        <div>
          <div class="mini-kpi-lbl">Giao dịch &amp; Đổi trả</div>
          <div class="mini-kpi-sub">${ns.fmtInt(k.completed_txns)} hoàn tất · ${ns.fmtInt(k.return_txns)} đổi trả</div>
        </div>
        <div class="mini-kpi-val">${ns.fmtPct(k.return_rate_pct)}</div>
      </div>
      <div class="mini-kpi">
        <div>
          <div class="mini-kpi-lbl">Bán kèm Phụ kiện (Acc)</div>
          <div class="mini-kpi-sub">Trên ${ns.fmtInt(k.completed_main_txns)} đơn máy chính</div>
        </div>
        <div class="mini-kpi-val">${accStr}</div>
      </div>
      <div class="mini-kpi">
        <div>
          <div class="mini-kpi-lbl">Bán kèm Bảo hành (EW)</div>
          <div class="mini-kpi-sub">Biên lợi nhuận dịch vụ ~68,7%</div>
        </div>
        <div class="mini-kpi-val">${ewStr}</div>
      </div>
      <div class="mini-kpi">
        <div>
          <div class="mini-kpi-lbl">Rò rỉ Giảm giá OOS</div>
          <div class="mini-kpi-sub">${ns.fmtInt(k.oos_lines)} dòng vi phạm (${ns.fmtPct(k.oos_rate_pct)})</div>
        </div>
        <div class="mini-kpi-val" style="color:${k.oos_vnd > 0 ? "#c62828" : "#0f7b3e"}">${ns.fmtTy(k.oos_vnd)}</div>
      </div>
    `;
  }

  function renderCategoriesTable(cats) {
    const tbody = document.getElementById("dash-category-tbody");
    if (!cats || !cats.length) {
      tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;color:#64748b;padding:18px">Không có dữ liệu ngành hàng.</td></tr>';
      return;
    }
    tbody.innerHTML = cats
      .map((c) => {
        const grpBadge =
          c.is_main_device === null
            ? '<span class="badge b-slate">CSV</span>'
            : c.is_main_device
            ? '<span class="badge b-blue">Thiết bị chính</span>'
            : '<span class="badge b-green">Bán kèm biên cao</span>';
        const gmClass = c.gross_margin_pct >= 40 ? "b-green" : c.gross_margin_pct < 12 ? "b-amber" : "b-blue";
        return `<tr>
          <td><strong>${ns.esc(c.category)}</strong></td>
          <td>${grpBadge}</td>
          <td class="num">${ns.fmtTyFull(c.net_revenue)}</td>
          <td class="num">${ns.fmtPct(c.revenue_share_pct)}</td>
          <td class="num">${ns.fmtTyFull(c.cogs)}</td>
          <td class="num"><strong>${ns.fmtTyFull(c.gross_profit)}</strong></td>
          <td class="num">${ns.fmtPct(c.gp_share_pct)}</td>
          <td class="num"><span class="badge ${gmClass}">${ns.fmtPct(c.gross_margin_pct)}</span></td>
          <td class="num">${ns.fmtInt(c.quantity)}</td>
        </tr>`;
      })
      .join("");
  }

  function formatStoreMetricVal(s, metric) {
    if (metric === "net_revenue") return ns.fmtTyFull(s.net_revenue);
    if (metric === "gross_margin_pct") return ns.fmtPct(s.gross_margin_pct);
    if (metric === "acc_adj_diff_pp") return ns.fmtSignedPP(s.acc_adj_diff_pp);
    if (metric === "priority_score") return `Điểm ${s.priority_score}/100`;
    return ns.fmtTyFull(s.gross_profit);
  }

  function renderTopBottomStores(storesPkg) {
    const metric = storesPkg.metric || "gross_profit";
    const meta = storesPkg.metric_meta || {};
    const descEl = document.getElementById("dash-store-criterion-desc");
    if (descEl && meta.label) {
      descEl.textContent = `Tiêu chí hiện tại: ${meta.label} (${storesPkg.total_stores || 0} cửa hàng khớp bộ lọc)`;
    }

    const renderList = (arr, isTop) => {
      if (!arr || !arr.length) return '<div class="empty-state">Không có dữ liệu cửa hàng.</div>';
      return arr
        .map(
          (s, idx) => `
        <div class="store-rank-row">
          <div class="store-rank-main">
            <span class="rank-num ${isTop ? "rank-top" : "rank-bot"}">${idx + 1}</span>
            <div>
              <div class="store-rank-title">${ns.esc(s.store_id)} — ${ns.esc(s.store_name || s.store_id)}</div>
              <div class="store-rank-meta">${ns.esc(s.region || "N/A")} · ${ns.esc(s.store_size || "—")} · GM ${ns.fmtPct(s.gross_margin_pct)}${s.acc_adj_diff_pp !== undefined ? ` · PK Adj ${ns.fmtSignedPP(s.acc_adj_diff_pp)}` : ""}</div>
            </div>
          </div>
          <div class="store-rank-metrics">
            <div class="store-rank-primary">${formatStoreMetricVal(s, metric)}</div>
            <div class="store-rank-secondary">DT: ${ns.fmtTy(s.net_revenue)} · LG: ${ns.fmtTy(s.gross_profit)}</div>
          </div>
        </div>`
        )
        .join("");
    };

    document.getElementById("dash-top3-stores").innerHTML = renderList(storesPkg.top_stores, true);
    document.getElementById("dash-bottom3-stores").innerHTML = renderList(storesPkg.bottom_stores, false);
    cachedStoresAll = storesPkg.all_stores || [];
    renderAllStoresTable();
  }

  function renderAllStoresTable() {
    const q = (document.getElementById("dash-store-search")?.value || "").trim().toLowerCase();
    const rows = q
      ? cachedStoresAll.filter((s) =>
          `${s.store_id} ${s.store_name} ${s.region} ${s.store_size} ${s.city || ""}`.toLowerCase().includes(q)
        )
      : cachedStoresAll;
    const tbody = document.getElementById("dash-all-stores-tbody");
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:#64748b;padding:16px">Không tìm thấy cửa hàng phù hợp.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .map((s) => {
        const adj = s.acc_adj_diff_pp ?? 0;
        const prio = s.priority_score ?? 0;
        return `<tr>
          <td>${s.rank || "—"}</td>
          <td><strong>${ns.esc(s.store_id)}</strong><div style="font-size:11px;color:#64748b">${ns.esc(s.city || "")}</div></td>
          <td>${ns.esc(s.region || "—")} / ${ns.esc(s.store_size || "—")}</td>
          <td class="num">${ns.fmtTy(s.net_revenue)}</td>
          <td class="num"><strong>${ns.fmtTy(s.gross_profit)}</strong></td>
          <td class="num">${ns.fmtPct(s.gross_margin_pct)}</td>
          <td class="num"><span class="badge ${adj >= 0 ? "b-green" : adj < -5 ? "b-red" : "b-amber"}">${ns.fmtSignedPP(adj)}</span></td>
          <td class="num"><span class="badge ${prio >= 50 ? "b-red" : prio >= 30 ? "b-amber" : "b-slate"}">${prio}</span></td>
        </tr>`;
      })
      .join("");
  }

  function renderPromoTab(promo) {
    const banner = document.getElementById("promo-alert-banner");
    const s = promo.summary || {};
    if (!promo.campaigns || !promo.campaigns.length) {
      banner.innerHTML = '<div class="alert-banner info">Dữ liệu hiện tại không có bảng chiến dịch khuyến mãi (CT001–CT020).</div>';
      ns.renderEmptyChart("chart-promo-incgp", "Không có dữ liệu chiến dịch");
      ns.renderEmptyChart("chart-promo-types", "Không có dữ liệu chiến dịch");
      document.getElementById("promo-type-tbody").innerHTML = "";
      document.getElementById("promo-campaigns-tbody").innerHTML = "";
      return;
    }
    const worst = s.worst_campaign;
    const best = s.best_campaign;
    banner.innerHTML = `<div class="alert-banner">
      <strong>⚠️ Cảnh báo danh mục KM (${(promo.method || "did").toUpperCase()}, Rebate +${promo.rebate_pct}%):</strong>
      Có <b>${s.losing_count}/${s.total_campaigns} chiến dịch LỖ lãi gộp thực</b> (Tổng IncGP: <b>${ns.fmtTyFull(s.total_inc_gp)}</b>, Kéo nhu cầu: ${ns.fmtTyFull(s.total_pull_fwd)}).
      ${worst ? `Lỗ nặng nhất: <b>${worst.campaign_id} ${worst.campaign_name} (${ns.fmtTyFull(worst.inc_gp)})</b>.` : ""}
      ${best ? ` Sinh lời tốt nhất: <b>${best.campaign_id} ${best.campaign_name} (+${ns.fmtTyFull(best.inc_gp)})</b>.` : ""}
    </div>`;

    ns.renderPromoBarChart("chart-promo-incgp", promo.campaigns);
    ns.renderPromoTypesChart("chart-promo-types", promo.by_type);

    document.getElementById("promo-type-tbody").innerHTML = (promo.by_type || [])
      .map(
        (t) => `<tr>
          <td><strong>${ns.esc(t.campaign_type)}</strong></td>
          <td class="num">${t.campaign_count} (${t.losing_count} lỗ)</td>
          <td class="num">${ns.fmtTy(t.discount_cost)}</td>
          <td class="num"><strong style="color:${t.inc_gp >= 0 ? "#0f7b3e" : "#c62828"}">${t.inc_gp >= 0 ? "+" : ""}${ns.fmtTy(t.inc_gp)}</strong></td>
          <td class="num">${t.roi_pct !== null ? `${t.roi_pct}%` : "N/A"}</td>
        </tr>`
      )
      .join("");

    document.getElementById("promo-campaigns-tbody").innerHTML = promo.campaigns
      .map((c) => {
        const decCls = c.decision.includes("GIỮ") ? "b-green" : c.decision.includes("BỎ") ? "b-red" : "b-amber";
        return `<tr>
          <td><strong>${ns.esc(c.campaign_id)}</strong></td>
          <td>${ns.esc(c.campaign_name)}</td>
          <td>${ns.esc(c.campaign_type)}</td>
          <td class="num">${c.discount_pct}%</td>
          <td class="num">${ns.fmtTy(c.discount_cost)}</td>
          <td class="num">${c.inc_sales >= 0 ? "+" : ""}${ns.fmtTy(c.inc_sales)}</td>
          <td class="num"><strong style="color:${c.inc_gp >= 0 ? "#0f7b3e" : "#c62828"}">${c.inc_gp >= 0 ? "+" : ""}${ns.fmtTy(c.inc_gp)}</strong></td>
          <td class="num">${c.pull_pct}%</td>
          <td class="num">${c.rebate_be_pct}%</td>
          <td><span style="font-size:11.5px;color:#475569">${ns.esc(c.pt_status)}</span></td>
          <td><span class="badge ${decCls}">${ns.esc(c.decision)}</span></td>
        </tr>`;
      })
      .join("");
  }

  function renderCrossSellTab(shiftPay, crossSell) {
    ns.renderShiftAttachChart("chart-shift-attach", shiftPay.by_shift);
    ns.renderVarianceR2Chart("chart-variance-r2", crossSell.variance_r2);

    const ex = shiftPay.exact_sku_matching?.full_period;
    const noteEl = document.getElementById("exact-sku-summary-note");
    if (ex && ex.matched_skus) {
      noteEl.innerHTML = `Exact-SKU Matching (${ex.matched_skus} SKU): <b>${ex.selection_bias_share_pct}%</b> chênh AOV là Selection Bias, nhưng Trả góp 0% vẫn tăng thực BHMR <b>+${ex.matched_delta_ew_pp} đpt</b> (không tăng đổi trả).`;
    }

    document.getElementById("payment-tbody").innerHTML = (shiftPay.by_payment || [])
      .map(
        (p) => `<tr>
          <td><strong>${ns.esc(p.payment_method)}</strong></td>
          <td class="num">${ns.fmtInt(p.main_txns)}</td>
          <td class="num">${ns.fmtTy(p.aov_main_device)}</td>
          <td class="num">${ns.fmtPct(p.high_tier_15m_share_pct, 1)}</td>
          <td class="num">${ns.fmtPct(p.acc_attach_rate_pct)}</td>
          <td class="num"><span class="badge ${p.ew_attach_rate_pct > 14 ? "b-green" : "b-slate"}">${ns.fmtPct(p.ew_attach_rate_pct)}</span></td>
          <td class="num">${ns.fmtPct(p.return_rate_pct, 3)}</td>
        </tr>`
      )
      .join("");

    document.getElementById("mba-tbody").innerHTML = (crossSell.mba_rules || [])
      .slice(0, 15)
      .map(
        (r) => `<tr>
          <td><strong>${ns.esc(r.rule)}</strong></td>
          <td class="num">${ns.fmtInt(r.co_count)}</td>
          <td class="num">${Number(r.confidence_pct).toFixed(2)}%</td>
          <td class="num"><span class="badge b-blue">${Number(r.lift).toFixed(2)}×</span></td>
          <td class="num"><strong>${ns.fmtTy(r.consequent_gp)}</strong></td>
        </tr>`
      )
      .join("");
  }

  function renderAuditTab(audit) {
    const s = audit.summary || {};
    const banner = document.getElementById("audit-alert-banner");
    if (!s.total_oos_lines) {
      banner.innerHTML = '<div class="alert-banner ok">Không ghi nhận dòng vi phạm giảm giá sai phạm vi (OOS) trong phạm vi lọc hiện tại.</div>';
      ns.renderEmptyChart("chart-audit-control", "Không có dữ liệu kiểm toán POS");
      document.getElementById("audit-outliers-tbody").innerHTML = "";
      document.getElementById("audit-samples-tbody").innerHTML = "";
      return;
    }

    banner.innerHTML = `<div class="alert-banner">
      <strong>🛡️ Phát hiện Kiểm toán POS (χ² = ${ns.fmtInt(s.chi2_homogeneity)}, p ≈ 0):</strong>
      Tổng <b>${ns.fmtInt(s.total_oos_lines)} dòng sai phạm (${ns.fmtPct(s.oos_rate_pct)})</b> — thiệt hại <b>${ns.fmtTyFull(s.total_oos_vnd)}</b>.
      Trong đó <b>${ns.fmtInt(s.cat_not_eligible_lines)} dòng sai ngành hàng</b> tập trung 100% tại <b>${s.outlier_store_count} cửa hàng lỗi cấu hình POS cục bộ</b> (${(s.outlier_store_ids || []).join(", ")})
      và <b>${ns.fmtInt(s.gift_exceeds_300k_lines)} dòng vượt trần quà tặng 300.000đ</b> toàn chuỗi.
    </div>`;

    ns.renderAuditControlChart("chart-audit-control", audit.all_stores);

    const topAudit = (audit.all_stores || []).slice(0, 12);
    document.getElementById("audit-outliers-tbody").innerHTML = topAudit
      .map(
        (st) => `<tr>
          <td><strong>${ns.esc(st.store_id)}</strong></td>
          <td>${ns.esc(st.region)} / ${ns.esc(st.store_size)}</td>
          <td class="num">${ns.fmtInt(st.oos_lines)}</td>
          <td class="num"><span class="badge ${st.is_outlier ? "b-red" : "b-green"}">${ns.fmtPct(st.oos_rate_pct)}</span></td>
          <td class="num">${st.z_score > 0 ? "+" : ""}${st.z_score}</td>
          <td class="num"><strong>${ns.fmtTy(st.oos_vnd)}</strong></td>
        </tr>`
      )
      .join("");

    document.getElementById("audit-samples-tbody").innerHTML = (audit.samples || [])
      .map(
        (r) => `<tr>
          <td><code>${ns.esc(r.txn_id)}</code></td>
          <td>${ns.esc(r.txn_date)}</td>
          <td>${ns.esc(r.store_id)} / ${ns.esc(r.staff_group)}</td>
          <td>${ns.esc(r.campaign_id)} (${ns.esc(r.campaign_name || "")})</td>
          <td>${ns.esc(r.product_name)} <span class="badge b-slate">${ns.esc(r.category)}</span></td>
          <td class="num"><strong>${ns.fmtInt(r.oos_vnd)} đ</strong></td>
          <td><span class="badge ${r.discount_audit_status === "CATEGORY_NOT_ELIGIBLE" ? "b-red" : "b-amber"}">${ns.esc(r.discount_audit_status)}</span></td>
        </tr>`
      )
      .join("");
  }

  ns.loadDashboard = async function () {
    const stateBanner = document.getElementById("dash-state-banner");
    stateBanner.innerHTML = '<div class="alert-banner info">⏳ Đang tính toán KPI &amp; biểu đồ trực tiếp từ Python/Pandas...</div>';
    try {
      const f = ns.readDashboardFilters();
      ns.state.dashboardFilters = f;
      const data = await ns.apiGet("/api/dashboard/overview", f);
      ns.state.dashboardData = data;
      stateBanner.innerHTML = "";

      if (data.kpis.total_txns === 0) {
        stateBanner.innerHTML = '<div class="alert-banner warn">Không có giao dịch nào khớp với tổ hợp bộ lọc đã chọn. Hãy bấm "Đặt lại" để xem toàn bộ dữ liệu.</div>';
      }

      renderPrimaryKPIs(data.kpis);
      ns.renderComboTrend("chart-dash-trend", data.time_series.series);
      ns.renderCategoryChart("chart-dash-category", data.categories.categories);
      renderCategoriesTable(data.categories.categories);
      renderTopBottomStores(data.stores);
      ns.renderRegionSizeChart("chart-dash-region", data.region_size.by_region, data.region_size.by_store_size);
      renderPromoTab(data.campaigns);
      renderCrossSellTab(data.shift_payment, data.cross_sell);
      renderAuditTab(data.audit);
      setTimeout(() => ns.resizeAllCharts(), 60);
    } catch (err) {
      stateBanner.innerHTML = `<div class="error-state">❌ Lỗi tải Executive Dashboard: ${ns.esc(err.message)}</div>`;
      ns.toast("Lỗi tải Dashboard: " + err.message, true);
    }
  };

  ns.initDashboardEvents = function () {
    document.getElementById("btn-dash-apply")?.addEventListener("click", ns.loadDashboard);
    document.getElementById("btn-dash-reset")?.addEventListener("click", () => {
      ["dash-year", "dash-quarter", "dash-region", "dash-size", "dash-category", "dash-store"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.value = "";
      });
      document.getElementById("dash-granularity").value = "month";
      document.getElementById("dash-store-metric").value = "gross_profit";
      ns.loadDashboard();
    });

    ["dash-store-metric", "promo-method", "promo-rebate", "dash-granularity"].forEach((id) => {
      document.getElementById(id)?.addEventListener("change", ns.loadDashboard);
    });

    document.getElementById("dash-store-search")?.addEventListener("input", renderAllStoresTable);

    // Dashboard subtabs
    document.querySelectorAll("#dash-subtabs .subtab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.subtab;
        document.querySelectorAll("#dash-subtabs .subtab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll("#mod-dashboard .subtab-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(`dash-sub-${target}`)?.classList.add("active");
        requestAnimationFrame(() => ns.resizeAllCharts());
        setTimeout(() => ns.resizeAllCharts(), 260);
      });
    });
  };
})(window.MWG);
