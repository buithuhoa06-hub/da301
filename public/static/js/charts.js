/* ECharts 5 Executive Studio Chart Suite (TGDD Warm Gold & Charcoal Theme + ResizeObserver) */
window.MWG = window.MWG || {};

(function (ns) {
  const instances = new Map();
  const observers = new Map();

  const PALETTE = {
    ink: "#1E293B",
    inkSoft: "#334155",
    gold: "#EAB308",
    amber: "#D97706",
    green: "#0F7B3E",
    greenBright: "#10B981",
    red: "#DC2626",
    blue: "#2563EB",
    slate: "#64748B",
    gridLine: "#F1E9CC",
    axisLine: "#E2D6A7",
    text: "#3F3C32",
    muted: "#716C5C",
  };

  const TOOLTIP_STYLE = {
    backgroundColor: "rgba(24, 24, 27, 0.94)",
    borderColor: "#FFD400",
    borderWidth: 1,
    padding: [10, 14],
    textStyle: { color: "#FFFDF5", fontSize: 12.5, fontFamily: "Inter, Segoe UI, sans-serif" },
    extraCssText: "border-radius: 12px; box-shadow: 0 8px 24px rgba(0,0,0,0.22);",
  };

  function fmtNum(v, digits = 2) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toLocaleString("vi-VN", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  }

  function observeChartResize(domEl, chart, key) {
    if (typeof ResizeObserver === "undefined" || !domEl) return;
    if (observers.has(key)) {
      observers.get(key).disconnect();
      observers.delete(key);
    }
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.floor(entry.contentRect.width);
        const h = Math.floor(entry.contentRect.height);
        if (w > 40 && h > 40 && chart && !chart.isDisposed()) {
          requestAnimationFrame(() => {
            if (!chart.isDisposed()) chart.resize();
          });
        }
      }
    });
    ro.observe(domEl);
    observers.set(key, ro);
  }

  ns.getChart = function (domId) {
    const el = document.getElementById(domId);
    if (!el) return null;
    let chart = instances.get(domId);
    if (chart && chart.isDisposed()) {
      instances.delete(domId);
      chart = null;
    }
    if (!chart) {
      chart = echarts.init(el, null, { renderer: "canvas" });
      instances.set(domId, chart);
      observeChartResize(el, chart, domId);
    }
    return chart;
  };

  ns.resizeAllCharts = function () {
    instances.forEach((ch, domId) => {
      const el = document.getElementById(domId);
      if (ch && !ch.isDisposed() && el && el.clientWidth > 40 && el.clientHeight > 40) {
        ch.resize();
      }
    });
  };

  window.addEventListener("resize", () => {
    requestAnimationFrame(() => ns.resizeAllCharts());
  });

  ns.renderEmptyChart = function (domId, msg = "Không có dữ liệu phù hợp bộ lọc hiện tại") {
    const ch = ns.getChart(domId);
    if (!ch) return;
    ch.clear();
    ch.setOption({
      title: {
        text: msg,
        left: "center",
        top: "middle",
        textStyle: { color: PALETTE.muted, fontSize: 13.5, fontWeight: 600 },
      },
    });
  };

  /* 1. Executive Trend Combo Chart (Revenue + Gross Profit + GM%) */
  ns.renderComboTrend = function (domId, seriesData) {
    if (!seriesData || !seriesData.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    const rotateX = seriesData.length > 10 ? 35 : 0;
    ch.setOption(
      {
        tooltip: {
          ...TOOLTIP_STYLE,
          trigger: "axis",
          axisPointer: { type: "shadow", shadowStyle: { color: "rgba(255, 212, 0, 0.14)" } },
          formatter: (params) => {
            if (!params || !params.length) return "";
            const title = `<div style="font-weight:800;color:#FFD400;margin-bottom:5px">${params[0].axisValue}</div>`;
            const rows = params
              .map((p) => {
                const unit = p.seriesName.includes("%") ? "%" : " tỷ VNĐ";
                return `<div style="display:flex;justify-content:space-between;gap:14px"><span>${p.marker}${p.seriesName}</span><strong>${fmtNum(p.value)}${unit}</strong></div>`;
              })
              .join("");
            return title + rows;
          },
        },
        legend: {
          top: 4,
          left: "center",
          itemWidth: 12,
          itemHeight: 8,
          itemGap: 16,
          textStyle: { fontSize: 12, color: PALETTE.text, fontWeight: 600 },
        },
        grid: { left: 16, right: 16, top: 48, bottom: rotateX ? 18 : 12, containLabel: true },
        xAxis: {
          type: "category",
          data: seriesData.map((d) => d.period),
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          axisLabel: { fontSize: 11, color: PALETTE.text, rotate: rotateX, margin: 10 },
        },
        yAxis: [
          {
            type: "value",
            name: "Tỷ VNĐ",
            alignTicks: true,
            nameTextStyle: { fontSize: 11.5, color: PALETTE.muted, padding: [0, 0, 4, 0] },
            axisLabel: { fontSize: 11, color: PALETTE.muted, formatter: (v) => fmtNum(v, 0) },
            splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
          },
          {
            type: "value",
            name: "GM%",
            min: 0,
            alignTicks: true,
            nameTextStyle: { fontSize: 11.5, color: PALETTE.amber, padding: [0, 0, 4, 0] },
            axisLabel: { fontSize: 11, color: PALETTE.amber, formatter: "{value}%" },
            splitLine: { show: false },
          },
        ],
        series: [
          {
            name: "Doanh thu thuần",
            type: "bar",
            barMaxWidth: 24,
            barGap: "18%",
            itemStyle: { color: PALETTE.ink, borderRadius: [5, 5, 0, 0] },
            data: seriesData.map((d) => +(d.net_revenue / 1e9).toFixed(2)),
          },
          {
            name: "Lợi nhuận gộp",
            type: "bar",
            barMaxWidth: 24,
            itemStyle: { color: PALETTE.greenBright, borderRadius: [5, 5, 0, 0] },
            data: seriesData.map((d) => +(d.gross_profit / 1e9).toFixed(2)),
          },
          {
            name: "Biên gộp (%)",
            type: "line",
            yAxisIndex: 1,
            smooth: 0.3,
            symbol: "circle",
            symbolSize: 7,
            lineStyle: { width: 2.8, color: PALETTE.amber },
            itemStyle: { color: "#FFD400", borderColor: PALETTE.amber, borderWidth: 2 },
            data: seriesData.map((d) => d.gross_margin_pct),
          },
        ],
      },
      true
    );
  };

  /* 2. Category Revenue & Gross Margin Chart */
  ns.renderCategoryChart = function (domId, cats) {
    if (!cats || !cats.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    const shortCat = (name) =>
      name
        .replace("Đồng hồ thông minh", "Đồng hồ\nthông minh")
        .replace("Dịch vụ bảo hành", "Dịch vụ\nbảo hành")
        .replace("Máy tính bảng", "Máy tính\nbảng");
    ch.setOption(
      {
        tooltip: {
          ...TOOLTIP_STYLE,
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: (params) => {
            if (!params || !params.length) return "";
            const idx = params[0].dataIndex;
            const c = cats[idx];
            return `<div style="font-weight:800;color:#FFD400;margin-bottom:5px">${c.category}</div>
              <div>Doanh thu thuần: <strong>${fmtNum(c.net_revenue / 1e9)} tỷ VNĐ</strong> (${c.revenue_share_pct}%)</div>
              <div>Lợi nhuận gộp: <strong>${fmtNum(c.gross_profit / 1e9)} tỷ VNĐ</strong> (${c.gp_share_pct}%)</div>
              <div>Biên gộp (GM%): <strong style="color:#FFD400">${fmtNum(c.gross_margin_pct)}%</strong></div>`;
          },
        },
        legend: {
          top: 4,
          left: "center",
          itemWidth: 12,
          itemHeight: 8,
          itemGap: 14,
          textStyle: { fontSize: 12, color: PALETTE.text, fontWeight: 600 },
        },
        grid: { left: 16, right: 16, top: 48, bottom: 12, containLabel: true },
        xAxis: {
          type: "category",
          data: cats.map((c) => shortCat(c.category)),
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          axisLabel: { fontSize: 11.2, color: PALETTE.text, interval: 0, lineHeight: 15, margin: 10 },
        },
        yAxis: [
          {
            type: "value",
            name: "Tỷ VNĐ",
            alignTicks: true,
            nameTextStyle: { fontSize: 11.5, color: PALETTE.muted },
            axisLabel: { fontSize: 11, color: PALETTE.muted, formatter: (v) => fmtNum(v, 0) },
            splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
          },
          {
            type: "value",
            name: "Biên gộp %",
            min: 0,
            alignTicks: true,
            nameTextStyle: { fontSize: 11.5, color: PALETTE.amber },
            axisLabel: { fontSize: 11, color: PALETTE.amber, formatter: "{value}%" },
            splitLine: { show: false },
          },
        ],
        series: [
          {
            name: "Doanh thu (tỷ)",
            type: "bar",
            barMaxWidth: 28,
            itemStyle: { color: PALETTE.ink, borderRadius: [5, 5, 0, 0] },
            data: cats.map((c) => +(c.net_revenue / 1e9).toFixed(2)),
          },
          {
            name: "Lợi nhuận gộp (tỷ)",
            type: "bar",
            barMaxWidth: 28,
            itemStyle: { color: PALETTE.greenBright, borderRadius: [5, 5, 0, 0] },
            data: cats.map((c) => +(c.gross_profit / 1e9).toFixed(2)),
          },
          {
            name: "Biên gộp (%)",
            type: "line",
            yAxisIndex: 1,
            symbol: "circle",
            symbolSize: 8,
            lineStyle: { width: 2.8, color: PALETTE.amber },
            itemStyle: { color: "#FFD400", borderColor: PALETTE.amber, borderWidth: 2 },
            label: { show: true, position: "top", formatter: "{c}%", fontSize: 10.5, fontWeight: 700, color: PALETTE.amber },
            data: cats.map((c) => c.gross_margin_pct),
          },
        ],
      },
      true
    );
  };

  /* 3. Region & Store Size Revenue per Store Chart */
  ns.renderRegionSizeChart = function (domId, byRegion, bySize) {
    const items = (byRegion || []).concat(bySize || []);
    if (!items.length) return ns.renderEmptyChart(domId, "Không có chiều Khu vực/Quy mô trên tập dữ liệu này");
    const ch = ns.getChart(domId);
    if (!ch) return;
    const regLen = (byRegion || []).length;
    ch.setOption(
      {
        tooltip: {
          ...TOOLTIP_STYLE,
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: (params) => {
            const x = items[params[0].dataIndex];
            return `<div style="font-weight:800;color:#FFD400;margin-bottom:4px">${x.group} (${x.store_count} CH)</div>
              <div>Doanh thu TB / CH: <strong>${fmtNum(x.revenue_per_store / 1e9, 1)} tỷ VNĐ</strong></div>
              <div>Tổng doanh thu: <strong>${fmtNum(x.net_revenue / 1e9, 1)} tỷ VNĐ</strong></div>
              <div>Biên lợi nhuận gộp: <strong>${fmtNum(x.gross_margin_pct)}%</strong></div>`;
          },
        },
        grid: { left: 16, right: 16, top: 38, bottom: 12, containLabel: true },
        xAxis: {
          type: "category",
          data: items.map((x) => `${x.group}\n(${x.store_count} CH)`),
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          axisLabel: { fontSize: 11.2, color: PALETTE.text, interval: 0, lineHeight: 15, margin: 10 },
        },
        yAxis: {
          type: "value",
          name: "DT TB / CH (tỷ)",
          nameTextStyle: { fontSize: 11.5, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        series: [
          {
            name: "Doanh thu TB / Cửa hàng",
            type: "bar",
            barMaxWidth: 40,
            itemStyle: {
              borderRadius: [6, 6, 0, 0],
              color: (p) => (p.dataIndex < regLen ? PALETTE.ink : PALETTE.green),
            },
            label: { show: true, position: "top", fontSize: 11, fontWeight: 700, color: PALETTE.text, formatter: "{c} tỷ" },
            data: items.map((x) => +(x.revenue_per_store / 1e9).toFixed(1)),
          },
        ],
      },
      true
    );
  };

  /* 4. Campaign Effectiveness Horizontal Diverging Bar Chart */
  ns.renderPromoBarChart = function (domId, campaigns) {
    if (!campaigns || !campaigns.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    const rev = [...campaigns];
    ch.setOption(
      {
        tooltip: {
          ...TOOLTIP_STYLE,
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: (params) => {
            const c = rev[params[0].dataIndex];
            return `<div style="font-weight:800;color:#FFD400;margin-bottom:5px">${c.campaign_id} — ${c.campaign_name}</div>
              <div>Loại: ${c.campaign_type} (Giảm ${c.discount_pct}%)</div>
              <div>IncGP thực: <strong style="color:${c.inc_gp >= 0 ? "#4ade80" : "#f87171"}">${fmtNum(c.inc_gp / 1e9)} tỷ VNĐ</strong></div>
              <div>IncSales thực: ${fmtNum(c.inc_sales / 1e9)} tỷ VNĐ</div>
              <div>Pull-Forward: ${c.pull_pct}% · Rebate hòa vốn: ${c.rebate_be_pct}%</div>
              <div>Khuyến nghị: <strong style="color:#FFD400">${c.decision}</strong></div>`;
          },
        },
        grid: { left: 12, right: 44, top: 18, bottom: 26, containLabel: true },
        xAxis: {
          type: "value",
          name: "Tỷ VNĐ",
          nameTextStyle: { fontSize: 11, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        yAxis: {
          type: "category",
          inverse: true,
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          data: rev.map((c) => `${c.campaign_id} ${c.campaign_name}`),
          axisLabel: { fontSize: 11, color: PALETTE.text, width: 175, overflow: "truncate" },
        },
        series: [
          {
            name: "IncGP (tỷ VNĐ)",
            type: "bar",
            barMaxWidth: 16,
            data: rev.map((c) => {
              const val = +(c.inc_gp / 1e9).toFixed(2);
              return {
                value: val,
                itemStyle: {
                  color: val > 0 ? PALETTE.green : c.decision.includes("BỎ") ? PALETTE.red : PALETTE.amber,
                  borderRadius: val >= 0 ? [0, 5, 5, 0] : [5, 0, 0, 5],
                },
                label: {
                  show: true,
                  position: val >= 0 ? "right" : "left",
                  fontSize: 10.5,
                  fontWeight: 700,
                  color: val >= 0 ? PALETTE.green : PALETTE.red,
                  formatter: `${val > 0 ? "+" : ""}${val}`,
                },
              };
            }),
          },
        ],
      },
      true
    );
  };

  /* 5. Campaign Types Grouped Bar Chart */
  ns.renderPromoTypesChart = function (domId, byType) {
    if (!byType || !byType.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    ch.setOption(
      {
        tooltip: { ...TOOLTIP_STYLE, trigger: "axis", axisPointer: { type: "shadow" } },
        legend: { top: 4, left: "center", textStyle: { fontSize: 11.5, color: PALETTE.text, fontWeight: 600 } },
        grid: { left: 16, right: 16, top: 44, bottom: 12, containLabel: true },
        xAxis: {
          type: "category",
          data: byType.map((t) => t.campaign_type.replace(" ", "\n")),
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          axisLabel: { fontSize: 11, color: PALETTE.text, interval: 0, lineHeight: 14 },
        },
        yAxis: {
          type: "value",
          name: "Tỷ VNĐ",
          nameTextStyle: { fontSize: 11, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        series: [
          {
            name: "Chi phí CK (tỷ)",
            type: "bar",
            barMaxWidth: 26,
            itemStyle: { color: PALETTE.slate, borderRadius: [5, 5, 0, 0] },
            data: byType.map((t) => +(t.discount_cost / 1e9).toFixed(2)),
          },
          {
            name: "IncGP thực (tỷ)",
            type: "bar",
            barMaxWidth: 26,
            data: byType.map((t) => ({
              value: +(t.inc_gp / 1e9).toFixed(2),
              itemStyle: {
                color: t.inc_gp >= 0 ? PALETTE.green : PALETTE.red,
                borderRadius: t.inc_gp >= 0 ? [5, 5, 0, 0] : [0, 0, 5, 5],
              },
            })),
          },
        ],
      },
      true
    );
  };

  /* 6. Shift Attach Rate Chart */
  ns.renderShiftAttachChart = function (domId, shifts) {
    if (!shifts || !shifts.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    ch.setOption(
      {
        tooltip: { ...TOOLTIP_STYLE, trigger: "axis", axisPointer: { type: "shadow" } },
        legend: { top: 4, left: "center", textStyle: { fontSize: 12, color: PALETTE.text, fontWeight: 600 } },
        grid: { left: 16, right: 16, top: 44, bottom: 12, containLabel: true },
        xAxis: {
          type: "category",
          data: shifts.map((s) => `Ca ${s.shift}\n(${s.traffic_share_pct}% lưu lượng)`),
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          axisLabel: { fontSize: 11.5, color: PALETTE.text, interval: 0, lineHeight: 15 },
        },
        yAxis: {
          type: "value",
          name: "Tỷ lệ (%)",
          max: 70,
          nameTextStyle: { fontSize: 11, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted, formatter: "{value}%" },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        series: [
          {
            name: "Bán kèm Phụ kiện (%)",
            type: "bar",
            barMaxWidth: 42,
            itemStyle: {
              borderRadius: [6, 6, 0, 0],
              color: (p) => (shifts[p.dataIndex].shift === "Tối" ? PALETTE.red : PALETTE.ink),
            },
            label: { show: true, position: "top", formatter: "{c}%", fontWeight: 700, color: PALETTE.text },
            data: shifts.map((s) => s.acc_attach_rate_pct),
          },
          {
            name: "Bán kèm BHMR (%)",
            type: "bar",
            barMaxWidth: 42,
            itemStyle: { color: PALETTE.green, borderRadius: [6, 6, 0, 0] },
            label: { show: true, position: "top", formatter: "{c}%", fontWeight: 700, color: PALETTE.green },
            data: shifts.map((s) => s.ew_attach_rate_pct),
          },
        ],
      },
      true
    );
  };

  /* 7. Variance R² Decomposition Chart */
  ns.renderVarianceR2Chart = function (domId, varianceR2) {
    if (!varianceR2 || !varianceR2.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    const sorted = [...varianceR2].sort((a, b) => b.r2_acc_pct - a.r2_acc_pct);
    ch.setOption(
      {
        tooltip: { ...TOOLTIP_STYLE, trigger: "axis", axisPointer: { type: "shadow" } },
        legend: { top: 4, left: "center", textStyle: { fontSize: 11.5, color: PALETTE.text, fontWeight: 600 } },
        grid: { left: 12, right: 34, top: 40, bottom: 16, containLabel: true },
        xAxis: {
          type: "value",
          name: "R² (%)",
          nameTextStyle: { fontSize: 11, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted, formatter: "{value}%" },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        yAxis: {
          type: "category",
          inverse: true,
          axisLine: { lineStyle: { color: PALETTE.axisLine } },
          axisTick: { show: false },
          data: sorted.map((x) => x.factor),
          axisLabel: { fontSize: 11, color: PALETTE.text },
        },
        series: [
          {
            name: "R² Phụ kiện (%)",
            type: "bar",
            barMaxWidth: 14,
            itemStyle: { color: PALETTE.ink, borderRadius: [0, 5, 5, 0] },
            label: { show: true, position: "right", formatter: "{c}%", fontSize: 10.8, fontWeight: 700, color: PALETTE.text },
            data: sorted.map((x) => x.r2_acc_pct),
          },
          {
            name: "R² BHMR (%)",
            type: "bar",
            barMaxWidth: 14,
            itemStyle: { color: PALETTE.gold, borderRadius: [0, 5, 5, 0] },
            data: sorted.map((x) => x.r2_ew_pct),
          },
        ],
      },
      true
    );
  };

  /* 8. POS Audit Control Chart (80 Stores) */
  ns.renderAuditControlChart = function (domId, allStores) {
    if (!allStores || !allStores.length) return ns.renderEmptyChart(domId);
    const ch = ns.getChart(domId);
    if (!ch) return;
    const normal = allStores.filter((s) => !s.is_outlier);
    const outliers = allStores.filter((s) => s.is_outlier);
    ch.setOption(
      {
        tooltip: {
          ...TOOLTIP_STYLE,
          trigger: "item",
          formatter: (p) => {
            const s = p.data.raw;
            return `<div style="font-weight:800;color:#FFD400;margin-bottom:4px">${s.store_id} — ${s.store_name}</div>
              <div>Khu vực: ${s.region} / ${s.store_size}</div>
              <div>Tỷ lệ OOS: <strong>${s.oos_rate_pct}%</strong> (Z-score: <strong>${s.z_score > 0 ? "+" : ""}${s.z_score}</strong>)</div>
              <div>Sai ngành hàng: ${s.cat_oos_lines} dòng · Vượt trần 300k: ${s.gift_oos_lines} dòng</div>
              <div>Thiệt hại: <strong style="color:#f87171">${ns.fmtTyFull(s.oos_vnd)}</strong></div>`;
          },
        },
        legend: { top: 4, left: "center", textStyle: { fontSize: 12, color: PALETTE.text, fontWeight: 600 } },
        grid: { left: 16, right: 24, top: 44, bottom: 26, containLabel: true },
        xAxis: {
          type: "value",
          name: "Z-score độ lệch chuẩn",
          nameLocation: "middle",
          nameGap: 26,
          nameTextStyle: { fontSize: 11.5, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        yAxis: {
          type: "value",
          name: "Tỷ lệ dòng lỗi (%)",
          nameTextStyle: { fontSize: 11.5, color: PALETTE.muted },
          axisLabel: { fontSize: 11, color: PALETTE.muted, formatter: "{value}%" },
          splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
        },
        series: [
          {
            name: `${normal.length} CH Bình thường (Z ≤ 3)`,
            type: "scatter",
            symbolSize: 10,
            itemStyle: { color: PALETTE.green, opacity: 0.72 },
            data: normal.map((s) => ({ value: [s.z_score, s.oos_rate_pct], raw: s })),
          },
          {
            name: "Cụm Bất thường POS (Z > 3)",
            type: "scatter",
            symbolSize: 16,
            itemStyle: { color: PALETTE.red, borderColor: "#ffffff", borderWidth: 2 },
            label: { show: true, position: "top", formatter: (p) => p.data.raw.store_id, fontSize: 11, fontWeight: 700, color: PALETTE.red },
            labelLayout: { hideOverlap: true },
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: PALETTE.red, type: "dashed", width: 1.5 },
              label: { formatter: "Ngưỡng Z = 3", color: PALETTE.red, fontSize: 11, fontWeight: 700 },
              data: [{ xAxis: 3 }],
            },
            data: outliers.map((s) => ({ value: [s.z_score, s.oos_rate_pct], raw: s })),
          },
        ],
      },
      true
    );
  };

  /* 9. Smart Inline Chat Chart (Zero Squishing, Full-Width ResizeObserver, Rich Formatting!) */
  ns.renderInlineChatChart = function (domEl, spec) {
    if (!domEl || !spec || !Array.isArray(spec.labels) || !spec.labels.length) return;

    const mountChart = () => {
      const w = domEl.clientWidth;
      const h = domEl.clientHeight;
      if (w < 160 || h < 120) return false;

      const existing = echarts.getInstanceByDom(domEl);
      if (existing) existing.dispose();

      const ch = echarts.init(domEl, null, { renderer: "canvas" });
      const key = domEl.id || `inline-${Date.now()}`;
      instances.set(key, ch);
      observeChartResize(domEl, ch, key);
      setTimeout(() => { if (!ch.isDisposed()) ch.resize(); }, 320);

      const labels = spec.labels.map((x) => String(x));
      const maxLabelLen = Math.max(...labels.map((s) => s.length));
      const rotateX = labels.length > 9 || (labels.length > 5 && maxLabelLen > 12) ? 28 : 0;

      const commonTitle = {
        text: spec.title || "",
        left: "center",
        top: 4,
        textStyle: { fontSize: 13.2, fontWeight: 800, color: PALETTE.ink, width: Math.max(200, w - 36), overflow: "truncate" },
      };

      const commonLegend = {
        top: 28,
        left: "center",
        itemWidth: 12,
        itemHeight: 8,
        itemGap: 16,
        textStyle: { fontSize: 11.8, color: PALETTE.text, fontWeight: 600 },
      };

      // Normalize specs that use bar_line OR bar+line series
      if (spec.type === "bar_line" || (Array.isArray(spec.bar_data) && Array.isArray(spec.line_data))) {
        const barSeries = Array.isArray(spec.series) ? spec.series[0] : null;
        const lineSeries = Array.isArray(spec.series) ? spec.series[1] : null;
        const barName = spec.bar_name || barSeries?.name || "Giá trị";
        const lineName = spec.line_name || lineSeries?.name || "Tỷ lệ (%)";
        const barData = Array.isArray(spec.bar_data) ? spec.bar_data : (barSeries?.data || []);
        const lineData = Array.isArray(spec.line_data) ? spec.line_data : (lineSeries?.data || []);
        const barUnit = barName.includes("tỷ") ? " tỷ" : barName.includes("triệu") ? " tr" : "";
        const lineIsPct = lineName.includes("%") || lineName.toLowerCase().includes("tỷ lệ") || lineName.toLowerCase().includes("biên");

        ch.setOption({
          title: commonTitle,
          tooltip: {
            ...TOOLTIP_STYLE,
            trigger: "axis",
            axisPointer: { type: "shadow", shadowStyle: { color: "rgba(255, 212, 0, 0.14)" } },
            formatter: (params) => {
              if (!params || !params.length) return "";
              const head = `<div style="font-weight:800;color:#FFD400;margin-bottom:5px">${params[0].axisValue}</div>`;
              const rows = params
                .map((p) => {
                  const u = p.seriesType === "line" && lineIsPct ? "%" : barUnit;
                  return `<div style="display:flex;justify-content:space-between;gap:14px"><span>${p.marker}${p.seriesName}</span><strong>${fmtNum(p.value)}${u}</strong></div>`;
                })
                .join("");
              return head + rows;
            },
          },
          legend: commonLegend,
          grid: { left: 16, right: 16, top: 68, bottom: rotateX ? 18 : 12, containLabel: true },
          xAxis: {
            type: "category",
            data: labels,
            axisLine: { lineStyle: { color: PALETTE.axisLine } },
            axisTick: { show: false },
            axisLabel: { fontSize: 11.2, color: PALETTE.text, rotate: rotateX, interval: labels.length > 16 ? "auto" : 0, margin: 10 },
          },
          yAxis: [
            {
              type: "value",
              name: barName.includes("tỷ") ? "Tỷ VNĐ" : "",
              alignTicks: true,
              nameTextStyle: { fontSize: 11, color: PALETTE.muted },
              axisLabel: { fontSize: 11, color: PALETTE.muted, formatter: (v) => fmtNum(v, 0) },
              splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
            },
            {
              type: "value",
              name: lineIsPct ? "%" : "",
              alignTicks: true,
              nameTextStyle: { fontSize: 11, color: PALETTE.amber },
              axisLabel: { fontSize: 11, color: PALETTE.amber, formatter: lineIsPct ? "{value}%" : "{value}" },
              splitLine: { show: false },
            },
          ],
          series: [
            {
              name: barName,
              type: "bar",
              barMaxWidth: 32,
              itemStyle: { color: PALETTE.ink, borderRadius: [5, 5, 0, 0] },
              data: barData,
            },
            {
              name: lineName,
              type: "line",
              yAxisIndex: 1,
              smooth: 0.28,
              symbol: "circle",
              symbolSize: 7,
              lineStyle: { width: 2.8, color: PALETTE.amber },
              itemStyle: { color: "#FFD400", borderColor: PALETTE.amber, borderWidth: 2 },
              data: lineData,
            },
          ],
        });
      } else {
        const seriesList = Array.isArray(spec.series) && spec.series.length ? spec.series : [];
        const isHorizontal = seriesList.length === 1 && labels.length >= 5 && maxLabelLen > 14;
        const barColors = [PALETTE.ink, PALETTE.green, PALETTE.amber, PALETTE.blue];

        if (isHorizontal) {
          const s0 = seriesList[0];
          ch.setOption({
            title: commonTitle,
            tooltip: { ...TOOLTIP_STYLE, trigger: "axis", axisPointer: { type: "shadow" } },
            legend: commonLegend,
            grid: { left: 14, right: 42, top: 62, bottom: 16, containLabel: true },
            xAxis: {
              type: "value",
              axisLabel: { fontSize: 11, color: PALETTE.muted },
              splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
            },
            yAxis: {
              type: "category",
              inverse: true,
              data: labels,
              axisLine: { lineStyle: { color: PALETTE.axisLine } },
              axisTick: { show: false },
              axisLabel: { fontSize: 11.2, color: PALETTE.text, width: 170, overflow: "truncate" },
            },
            series: [
              {
                name: s0.name || "Giá trị",
                type: "bar",
                barMaxWidth: 20,
                data: (s0.data || []).map((val) => ({
                  value: val,
                  itemStyle: {
                    color: Number(val) < 0 ? PALETTE.red : PALETTE.ink,
                    borderRadius: Number(val) >= 0 ? [0, 5, 5, 0] : [5, 0, 0, 5],
                  },
                  label: {
                    show: true,
                    position: Number(val) >= 0 ? "right" : "left",
                    fontSize: 11,
                    fontWeight: 700,
                    color: Number(val) < 0 ? PALETTE.red : PALETTE.text,
                    formatter: () => fmtNum(val),
                  },
                })),
              },
            ],
          });
        } else {
          ch.setOption({
            title: commonTitle,
            tooltip: { ...TOOLTIP_STYLE, trigger: "axis", axisPointer: { type: "shadow" } },
            legend: commonLegend,
            grid: { left: 16, right: 16, top: 66, bottom: rotateX ? 18 : 12, containLabel: true },
            xAxis: {
              type: "category",
              data: labels,
              axisLine: { lineStyle: { color: PALETTE.axisLine } },
              axisTick: { show: false },
              axisLabel: { fontSize: 11.2, color: PALETTE.text, rotate: rotateX, interval: 0, margin: 10 },
            },
            yAxis: {
              type: "value",
              axisLabel: { fontSize: 11, color: PALETTE.muted },
              splitLine: { lineStyle: { color: PALETTE.gridLine, type: "dashed" } },
            },
            series: seriesList.map((s, i) => ({
              name: s.name || `Chuỗi ${i + 1}`,
              type: "bar",
              barMaxWidth: 34,
              itemStyle: {
                borderRadius: [6, 6, 0, 0],
                color: (p) => (Number(p.value) < 0 ? PALETTE.red : barColors[i % barColors.length]),
              },
              label: {
                show: labels.length <= 8 && seriesList.length <= 2,
                position: "top",
                fontSize: 10.8,
                fontWeight: 700,
                color: PALETTE.text,
                formatter: (p) => fmtNum(p.value, Number.isInteger(Number(p.value)) ? 0 : 2),
              },
              data: s.data || [],
            })),
          });
        }
      }
      return true;
    };

    // Wait for full flex layout & bubble animation to settle before initial render
    requestAnimationFrame(() => {
      if (!mountChart()) {
        const waitRo = new ResizeObserver(() => {
          if (mountChart()) waitRo.disconnect();
        });
        waitRo.observe(domEl);
      }
    });
  };
})(window.MWG);
