(() => {
  const container = document.getElementById("latency-chart-container");
  const data = document.getElementById("latency-chart-data");
  if (!container || !data) return;

  const threshold = Number(container.dataset.limit);
  const points = JSON.parse(JSON.parse(data.textContent));
  if (!Array.isArray(points) || points.length === 0 || !Number.isFinite(threshold)) return;

  const narrow = container.clientWidth < 560;
  const left = narrow ? 14 : 66;
  const width = narrow ? Math.max(320, points.length * 14 + left + 15) : Math.max(720, points.length * 25 + 78);
  const height = 218;
  const top = 16;
  const bottom = height - 35;
  const right = width - 15;
  const plotWidth = right - left;
  const max = Math.ceil(Math.max(threshold * 1.2, ...points.map(({ ms }) => ms), 100) / 50) * 50;
  const scaleY = (ms) => bottom - (ms / max) * (bottom - top);
  const step = plotWidth / points.length;
  const barWidth = Math.max(10, Math.min(42, step - 5));

  function svg(tag, attributes, label) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, String(value));
    if (label !== undefined) element.textContent = label;
    return element;
  }

  const chart = svg("svg", {
    viewBox: `0 0 ${width} ${height}`, class: narrow ? "latency-chart is-narrow" : "latency-chart", role: "img",
    "aria-label": `Gráfico de latência. Limite de lentidão de ${threshold} ms.`
  });
  for (const value of [max, Math.round(max / 2), 0]) {
    const y = scaleY(value);
    chart.append(svg("line", { x1: left, y1: y, x2: right, y2: y, class: "chart-grid" }));
    if (!narrow) {
      chart.append(svg("text", { x: left - 8, y: y + 4, "text-anchor": "end", class: "chart-label" }, `${value} ms`));
    }
  }
  const thresholdY = scaleY(threshold);
  chart.append(svg("line", { x1: left, y1: thresholdY, x2: right, y2: thresholdY, class: "chart-limit" }));

  for (const [index, point] of points.entries()) {
    const center = left + (index + 0.5) * step;
    const y = Math.min(scaleY(point.ms), bottom - 3);
    const label = !point.success ? "Falha" : point.is_slow ? "Lento" : "Normal";
    const tone = !point.success ? "tone-red" : point.is_slow ? "tone-amber" : "tone-green";
    const bar = svg("rect", { x: center - barWidth / 2, y, width: barWidth, height: bottom - y, rx: 3, class: `chart-bar ${tone}` });
    bar.append(svg("title", {}, `${point.label} · ${point.ms} ms · ${label}`));
    chart.append(bar);

    if (index === 0 || index === points.length - 1 || (index % (narrow ? 10 : 6) === 0 && index < points.length - 3)) {
      chart.append(svg("text", { x: center, y: bottom + 20, "text-anchor": "middle", class: "chart-label" }, point.label));
    }
  }
  const limitLabel = document.createElement("p");
  limitLabel.className = "chart-caption subtext";
  limitLabel.textContent = `Linha tracejada: limite de lentidão de ${threshold} ms.`;
  container.replaceChildren(chart, limitLabel);
})();
