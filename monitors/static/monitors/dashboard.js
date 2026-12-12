(() => {
  const dashboard = document.getElementById("dashboard");
  const toggle = document.getElementById("auto-refresh-toggle");
  const note = document.getElementById("refresh-note");
  if (!dashboard || !toggle || !note) return;

  const refreshKey = "gs_auto_refresh";
  const regions = [
    "dashboard-hero-status",
    "dashboard-hero-gauge",
    "dashboard-kpis",
    "dashboard-incidents",
    "dashboard-monitors",
    "dashboard-activity",
    "dashboard-recent-incidents",
  ];
  let refreshing = false;
  let refreshAfterCheck = false;
  let pointerRegion = null;

  // A classe is-entering já vem do template, para a animação começar na pintura.
  setTimeout(() => dashboard.classList.remove("is-entering"), 1500);

  try {
    const saved = localStorage.getItem(refreshKey);
    if (saved !== null) toggle.checked = saved === "true";
  } catch {
    // Sem armazenamento, a preferência continua disponível nesta página.
  }

  toggle.addEventListener("change", () => {
    try {
      localStorage.setItem(refreshKey, String(toggle.checked));
    } catch {
      // O estado do próprio controle ainda governa a atualização nesta aba.
    }
    if (toggle.checked) void refresh();
    else note.hidden = true;
  });

  dashboard.addEventListener("pointerdown", (event) => {
    pointerRegion = event.target.closest("#dashboard-incidents, #dashboard-monitors");
  });
  for (const name of ["pointerup", "pointercancel"]) {
    window.addEventListener(name, () => { pointerRegion = null; });
  }

  function signature(region) {
    const copy = region.cloneNode(true);
    for (const token of copy.querySelectorAll('input[name="csrfmiddlewaretoken"]')) {
      token.removeAttribute("value");
    }
    return copy.innerHTML;
  }

  async function refresh(requested = false) {
    if (refreshing || (!requested && !toggle.checked) || document.hidden) return;
    refreshing = true;
    try {
      const response = await fetch(location.href, {
        cache: "no-store", mode: "same-origin", signal: AbortSignal.timeout(4000)
      });
      if (!response.ok || response.redirected) throw new Error("Painel indisponível");
      const updated = new DOMParser().parseFromString(await response.text(), "text/html");
      if (!updated.getElementById("dashboard")) throw new Error("Resposta sem o painel");
      if ((!requested && !toggle.checked) || document.hidden) return;

      const top = window.scrollY;
      const left = window.scrollX;
      let changed = false;
      for (const id of regions) {
        const current = document.getElementById(id);
        const next = updated.getElementById(id);
        if (!current || !next || current === pointerRegion || current.contains(document.activeElement)) continue;
        // Não troca a região sob o mouse: o clique não pode cair num cartão novo.
        if (current.matches(":hover")) continue;
        if (current.querySelector('[data-check-active]')) continue;
        if (signature(current) === signature(next)) continue;
        current.replaceChildren(...next.childNodes);
        for (const [chave, valor] of Object.entries(next.dataset)) {
          current.dataset[chave] = valor;
        }
        changed = true;
      }
      // O gráfico é redesenhado pelo próprio script, sem recriar o contêiner.
      const graficoAtual = document.getElementById("dashboard-chart");
      const graficoNovo = updated.getElementById("dashboard-chart");
      if (graficoAtual && graficoNovo && graficoAtual.dataset.points !== graficoNovo.dataset.points) {
        graficoAtual.dataset.points = graficoNovo.dataset.points;
        changed = true;
      }

      if (changed) window.scrollTo({ top, left, behavior: "instant" });
      document.dispatchEvent(new CustomEvent("dashboard-refreshed"));
      note.hidden = true;
    } catch {
      if (toggle.checked) {
        note.textContent = "Não foi possível atualizar. Os últimos dados continuam visíveis.";
        note.hidden = false;
      }
    } finally {
      refreshing = false;
      if (refreshAfterCheck) {
        refreshAfterCheck = false;
        void refresh(true);
      }
    }
  }

  document.addEventListener("manual-check-finished", () => {
    if (refreshing) refreshAfterCheck = true;
    else void refresh(true);
  });
  setInterval(() => { void refresh(); }, 5000);
})();
