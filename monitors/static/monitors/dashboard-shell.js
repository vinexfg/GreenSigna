(() => {
  const sidebar = document.querySelector(".d1-sidebar");
  const path = document.querySelector(".d1-sidebar-bg path");
  const nav = document.querySelector(".d1-nav");
  const ativo = document.querySelector(".d1-nav-btn.is-active");

  function desenharRecorte() {
    if (!sidebar || !path || !ativo) return;
    const altura = Math.round(sidebar.getBoundingClientRect().height);
    if (!altura) return;
    const caixa = sidebar.getBoundingClientRect();
    const alvo = ativo.getBoundingClientRect();
    const y = Math.round(alvo.top - caixa.top + alvo.height / 2);
    const largura = 76;
    const profundidade = 20;
    const alcance = 44;
    const topo = Math.max(30, y - alcance);
    const base = Math.min(altura - 30, y + alcance);
    path.setAttribute(
      "d",
      `M 36,0 L ${largura},0 L ${largura},${topo} ` +
        `C ${largura},${y - 22} ${profundidade},${y - 24} ${profundidade},${y} ` +
        `C ${profundidade},${y + 24} ${largura},${y + 22} ${largura},${base} ` +
        `L ${largura},${altura} L 36,${altura} A 36,36 0 0,1 0,${altura - 36} ` +
        `L 0,36 A 36,36 0 0,1 36,0 Z`
    );
    path.parentElement.setAttribute("viewBox", `0 0 76 ${altura}`);
  }

  if (nav) {
    nav.addEventListener("click", (evento) => {
      const botao = evento.target.closest(".d1-nav-btn");
      if (!botao) return;
      for (const item of nav.querySelectorAll(".d1-nav-btn")) item.classList.remove("is-active");
      botao.classList.add("is-active");
      desenharRecorte();
    });
  }
  desenharRecorte();
  window.addEventListener("resize", desenharRecorte);
  window.addEventListener("load", desenharRecorte);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(desenharRecorte);
  if (sidebar && "ResizeObserver" in window) {
    new ResizeObserver(desenharRecorte).observe(sidebar);
  }

  // Relógio e data do cabeçalho.
  const relogio = document.getElementById("d1-clock");
  const data = document.getElementById("d1-date");
  function marcarHora() {
    const agora = new Date();
    if (relogio) {
      relogio.textContent = agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    }
    if (data) {
      data.textContent = agora.toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "numeric" });
    }
  }
  marcarHora();
  setInterval(marcarHora, 20000);

  // Gráfico de latência.
  const caixa = document.getElementById("dashboard-chart");
  if (!caixa) return;

  function lerPontos() {
    try {
      const pontos = JSON.parse(caixa.dataset.points || "[]");
      return Array.isArray(pontos) ? pontos : [];
    } catch {
      return [];
    }
  }

  function caminhoSuave(pontos) {
    if (pontos.length < 2) return "";
    let d = `M ${pontos[0][0]},${pontos[0][1]}`;
    for (let i = 0; i < pontos.length - 1; i += 1) {
      const atual = pontos[i];
      const proximo = pontos[i + 1];
      const meio = (atual[0] + proximo[0]) / 2;
      d += ` C ${meio},${atual[1]} ${meio},${proximo[1]} ${proximo[0]},${proximo[1]}`;
    }
    return d;
  }

  let ultimoDesenho = "";

  function desenharGrafico(forcar) {
    const pontos = lerPontos();
    if (!caixa || pontos.length < 2) return;
    if (!forcar && caixa.dataset.points === ultimoDesenho) return;
    ultimoDesenho = caixa.dataset.points || "";

    const largura = Math.max(caixa.clientWidth, 280);
    const altura = 210;
    const esquerda = 38;
    const direita = largura - 14;
    const topo = 18;
    const base = altura - 26;
    const valores = pontos.map((p) => Number(p.ms) || 0);
    // Escala curta: os tempos reais ficam entre 1 e 10 ms.
    const maximo = Math.max(10, Math.ceil((Math.max(...valores) * 1.3) / 10) * 10);
    const escalaY = (ms) => base - (ms / maximo) * (base - topo);
    const passo = (direita - esquerda) / (pontos.length - 1);
    const coords = pontos.map((p, i) => [esquerda + i * passo, escalaY(Number(p.ms) || 0)]);

    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${largura} ${altura}`);
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Latência das últimas checagens em milissegundos");

    const defs = document.createElementNS(ns, "defs");
    defs.innerHTML =
      '<linearGradient id="d1-chart-fill" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="#22c55e" stop-opacity="0.28"/>' +
      '<stop offset="100%" stop-color="#22c55e" stop-opacity="0.02"/>' +
      "</linearGradient>";
    svg.append(defs);

    for (const valor of [maximo, Math.round(maximo / 2), 0]) {
      const y = escalaY(valor);
      const linha = document.createElementNS(ns, "line");
      linha.setAttribute("x1", esquerda);
      linha.setAttribute("x2", direita);
      linha.setAttribute("y1", y);
      linha.setAttribute("y2", y);
      linha.setAttribute("class", "d1-chart-grid");
      svg.append(linha);

      const rotulo = document.createElementNS(ns, "text");
      rotulo.setAttribute("x", esquerda - 8);
      rotulo.setAttribute("y", y + 4);
      rotulo.setAttribute("text-anchor", "end");
      rotulo.setAttribute("class", "d1-chart-axis");
      rotulo.textContent = `${valor}`;
      svg.append(rotulo);
    }

    const d = caminhoSuave(coords);
    const area = document.createElementNS(ns, "path");
    area.setAttribute("d", `${d} L ${direita},${base} L ${esquerda},${base} Z`);
    area.setAttribute("class", "d1-chart-area");
    svg.append(area);

    const linha = document.createElementNS(ns, "path");
    linha.setAttribute("d", d);
    linha.setAttribute("class", "d1-chart-line");
    svg.append(linha);

    pontos.forEach((ponto, indice) => {
      const [x, y] = coords[indice];
      const circulo = document.createElementNS(ns, "circle");
      circulo.setAttribute("cx", x);
      circulo.setAttribute("cy", y);
      circulo.setAttribute("r", indice === pontos.length - 1 ? 4.5 : 3);
      const estado = !ponto.success ? "is-down" : ponto.is_slow ? "is-slow" : "";
      circulo.setAttribute("class", `d1-chart-dot ${estado}`.trim());
      const titulo = document.createElementNS(ns, "title");
      titulo.textContent = `${ponto.monitor} · ${ponto.label} · ${ponto.ms} ms`;
      circulo.append(titulo);
      svg.append(circulo);
    });

    const marcas = [0, Math.floor((pontos.length - 1) / 2), pontos.length - 1];
    for (const indice of marcas) {
      const rotulo = document.createElementNS(ns, "text");
      rotulo.setAttribute("x", coords[indice][0]);
      rotulo.setAttribute("y", altura - 6);
      rotulo.setAttribute("text-anchor", indice === 0 ? "start" : indice === pontos.length - 1 ? "end" : "middle");
      rotulo.setAttribute("class", "d1-chart-axis");
      rotulo.textContent = pontos[indice].label;
      svg.append(rotulo);
    }

    const ultimo = pontos[pontos.length - 1];
    const selo = document.createElement("span");
    selo.className = "d1-chart-badge";
    selo.textContent = `${ultimo.ms} ms`;
    const ultimoX = (coords[coords.length - 1][0] / largura) * 100;
    selo.style.left = `${Math.min(92, Math.max(8, ultimoX))}%`;
    selo.style.top = `${(coords[coords.length - 1][1] / altura) * 100}%`;

    caixa.replaceChildren(svg, selo);
  }

  desenharGrafico();
  window.addEventListener("resize", () => desenharGrafico(true));
  document.addEventListener("dashboard-refreshed", () => desenharGrafico(true));
})();
