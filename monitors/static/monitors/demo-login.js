(() => {
  const form = document.getElementById("access-form");
  if (!form) return;

  const grupo = document.getElementById("access-pin");
  const caixas = [...form.querySelectorAll(".otp-box")];
  const digitos = [...form.querySelectorAll(".otp-digit")];
  const senha = document.getElementById("id_password");
  const status = form.querySelector(".access-status");
  const caminho = form.querySelector(".otp-path");
  const tracejado = form.querySelector(".otp-dashes");
  const revelador = form.querySelector(".otp-reveal-path");
  const visto = form.querySelector(".otp-tick");
  const choque = form.querySelector(".otp-shock");
  const semAnimacao = matchMedia("(prefers-reduced-motion: reduce)");
  let enviando = false;

  function juntar() {
    senha.value = digitos.map((caixa) => caixa.value).join("");
  }

  function completa() {
    return digitos.every((caixa) => /^\d$/.test(caixa.value));
  }

  function medidas() {
    // offsetWidth ignora a escala do foco, que ainda está em transição.
    const caixa = caixas[0];
    const vao = parseFloat(getComputedStyle(grupo).columnGap) || 16;
    return { passo: caixa.offsetWidth + vao, altura: caixa.offsetHeight };
  }

  /* As caixas viram um quadrado, o caminho tracejado liga os cantos,
     e no fim todas se juntam no centro. */
  function animarCaixas() {
    const { passo, altura } = medidas();
    const centros = [-1.5, -0.5, 0.5, 1.5].map((fator) => fator * passo);
    const gradeX = [-0.75, -0.75, 0.75, 0.75].map((fator) => fator * passo);
    const gradeY = [-0.75, 0.75, -0.75, 0.75].map((fator) => fator * altura);

    caixas.forEach((caixa, indice) => {
      caixa.style.zIndex = String(4 - indice);
      const noQuadrado = `translate(${gradeX[indice] - centros[indice]}px, ${gradeY[indice]}px)`;
      caixa.animate(
        [
          { transform: "translate(0px, 0px)", offset: 0 },
          { transform: noQuadrado, offset: 0.19 },
          { transform: noQuadrado, offset: 0.86 },
          { transform: `translate(${-centros[indice]}px, 0px)`, offset: 1 },
        ],
        { duration: 2100, easing: "ease-in-out", fill: "forwards" }
      );
    });
  }

  function animarCaminho() {
    const { passo, altura } = medidas();
    const gradeX = passo * 0.75;
    const gradeY = altura * 0.75;
    const d = `M ${-gradeX} ${gradeY} L ${-gradeX} ${-gradeY} L ${gradeX} ${-gradeY} L ${gradeX} ${gradeY} Z`;
    tracejado.setAttribute("d", d);
    revelador.setAttribute("d", d);
    const comprimento = tracejado.getTotalLength();
    revelador.style.strokeDasharray = `${comprimento}`;
    revelador.animate(
      [{ strokeDashoffset: comprimento }, { strokeDashoffset: 0 }],
      { duration: 1300, delay: 400, easing: "ease-in-out", fill: "forwards" }
    );
  }

  function soltarConfetes() {
    if (semAnimacao.matches) return;
    const cores = ["#34d399", "#6ee7b7", "#22c55e"];
    for (let i = 0; i < 40; i += 1) {
      const tamanho = 6 + (i % 3) * 4;
      const angulo = (i * 137.5) * Math.PI / 180;
      const distancia = 100 + (i % 5) * 50;
      const redondo = i % 2 === 0;
      const ponto = document.createElement("span");
      ponto.className = "confete";
      ponto.style.width = `${tamanho}px`;
      ponto.style.height = `${tamanho}px`;
      ponto.style.marginLeft = `${-tamanho / 2}px`;
      ponto.style.marginTop = `${-tamanho / 2}px`;
      ponto.style.background = cores[i % 3];
      ponto.style.borderRadius = redondo ? "50%" : "2px";
      const fimX = Math.cos(angulo) * distancia;
      const fimY = Math.sin(angulo) * distancia + distancia * 0.2;
      ponto.animate(
        [
          { transform: "translate(0px, 0px) scale(0) rotate(0deg)", opacity: 0, offset: 0 },
          { transform: `translate(${fimX * 0.1}px, ${fimY * 0.1}px) scale(1) rotate(0deg)`, opacity: 1, offset: 0.1 },
          { transform: `translate(${fimX}px, ${fimY}px) scale(1) rotate(${redondo ? 0 : 720}deg)`, opacity: 1, offset: 0.8 },
          { transform: `translate(${fimX * 1.15}px, ${fimY * 1.15}px) scale(0) rotate(${redondo ? 0 : 720}deg)`, opacity: 0, offset: 1 },
        ],
        { duration: 1200 + (i % 3) * 200, easing: "ease-out", fill: "forwards" }
      );
      grupo.appendChild(ponto);
      setTimeout(() => ponto.remove(), 2200);
    }
  }

  function animarSucesso() {
    animarCaixas();
    animarCaminho();
    setTimeout(() => caminho.classList.add("is-gone"), 1800);
    setTimeout(() => {
      visto.classList.add("is-on");
      choque.classList.add("is-on");
      soltarConfetes();
    }, 2100);
  }

  function enviar() {
    if (enviando) return;
    enviando = true;
    juntar();
    form.classList.add("is-complete");
    document.getElementById("access-card")?.classList.add("is-complete");
    form.setAttribute("aria-busy", "true");
    digitos.forEach((caixa) => {
      caixa.readOnly = true;
      caixa.blur();
    });
    status.textContent = "Código recebido. Validando…";
    const enviarFormulario = () => HTMLFormElement.prototype.submit.call(form);
    if (semAnimacao.matches) {
      setTimeout(enviarFormulario, 150);
      return;
    }
    animarSucesso();
    setTimeout(enviarFormulario, 3300);
  }

  digitos.forEach((caixa, indice) => {
    caixa.addEventListener("input", () => {
      if (enviando) return;
      const digito = caixa.value.replace(/\D/g, "").slice(-1);
      caixa.value = digito;
      if (digito && indice < digitos.length - 1) digitos[indice + 1].focus();
      juntar();
      if (completa()) enviar();
    });

    caixa.addEventListener("keydown", (evento) => {
      if (evento.key === "Backspace" && !caixa.value && indice > 0) {
        evento.preventDefault();
        digitos[indice - 1].value = "";
        digitos[indice - 1].focus();
        juntar();
      }
      if (evento.key === "ArrowLeft" && indice > 0) digitos[indice - 1].focus();
      if (evento.key === "ArrowRight" && indice < digitos.length - 1) digitos[indice + 1].focus();
    });

    caixa.addEventListener("paste", (evento) => {
      evento.preventDefault();
      if (enviando) return;
      const colado = (evento.clipboardData?.getData("text") ?? "").replace(/\D/g, "").slice(0, 4);
      if (!colado) return;
      colado.split("").forEach((digito, posicao) => {
        if (digitos[posicao]) digitos[posicao].value = digito;
      });
      digitos[Math.min(colado.length, digitos.length - 1)].focus();
      juntar();
      if (completa()) enviar();
    });
  });

  if (grupo.dataset.erro) {
    digitos[0].focus();
  } else if (!semAnimacao.matches) {
    digitos[0].focus({ preventScroll: true });
  } else {
    digitos[0].focus();
  }
})();
