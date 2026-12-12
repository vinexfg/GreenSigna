(() => {
  const form = document.getElementById("access-form");
  if (!form) return;

  const grupo = document.getElementById("access-pin");
  const caixas = [...form.querySelectorAll(".otp-digit")];
  const senha = document.getElementById("id_password");
  const status = form.querySelector(".access-status");
  const semAnimacao = matchMedia("(prefers-reduced-motion: reduce)");
  let enviando = false;

  function juntar() {
    senha.value = caixas.map((caixa) => caixa.value).join("");
  }

  function completa() {
    return caixas.every((caixa) => /^\d$/.test(caixa.value));
  }

  function soltarConfetes() {
    if (semAnimacao.matches) return;
    for (let i = 0; i < 24; i += 1) {
      const ponto = document.createElement("span");
      ponto.className = "confete";
      const angulo = (i * 137.5) * Math.PI / 180;
      const distancia = 90 + (i % 5) * 34;
      ponto.style.background = i % 3 === 0 ? "#34d399" : i % 3 === 1 ? "#6ee7b7" : "#22c55e";
      ponto.style.borderRadius = i % 2 === 0 ? "50%" : "2px";
      ponto.style.setProperty("--x", `${Math.cos(angulo) * distancia}px`);
      ponto.style.setProperty("--y", `${Math.sin(angulo) * distancia + distancia * 0.2}px`);
      ponto.style.animationDelay = `${(i % 4) * 40}ms`;
      grupo.appendChild(ponto);
      ponto.addEventListener("animationend", () => ponto.remove());
    }
  }

  function enviar() {
    if (enviando) return;
    enviando = true;
    juntar();
    grupo.classList.add("is-verified");
    form.classList.add("is-verified");
    form.setAttribute("aria-busy", "true");
    caixas.forEach((caixa) => { caixa.readOnly = true; });
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    soltarConfetes();
    status.textContent = "Validando o código…";
    const espera = semAnimacao.matches ? 120 : 1050;
    setTimeout(() => HTMLFormElement.prototype.submit.call(form), espera);
  }

  caixas.forEach((caixa, indice) => {
    caixa.addEventListener("input", (evento) => {
      if (enviando) return;
      const digito = caixa.value.replace(/\D/g, "").slice(-1);
      caixa.value = digito;
      if (digito && indice < caixas.length - 1) caixas[indice + 1].focus();
      juntar();
      if (completa()) enviar();
    });

    caixa.addEventListener("keydown", (evento) => {
      if (evento.key === "Backspace" && !caixa.value && indice > 0) {
        evento.preventDefault();
        caixas[indice - 1].value = "";
        caixas[indice - 1].focus();
        juntar();
      }
      if (evento.key === "ArrowLeft" && indice > 0) caixas[indice - 1].focus();
      if (evento.key === "ArrowRight" && indice < caixas.length - 1) caixas[indice + 1].focus();
    });

    caixa.addEventListener("paste", (evento) => {
      evento.preventDefault();
      if (enviando) return;
      const digitos = (evento.clipboardData?.getData("text") ?? "").replace(/\D/g, "").slice(0, 4);
      if (!digitos) return;
      digitos.split("").forEach((digito, posicao) => {
        if (caixas[posicao]) caixas[posicao].value = digito;
      });
      const proxima = caixas[Math.min(digitos.length, caixas.length - 1)];
      proxima.focus();
      juntar();
      if (completa()) enviar();
    });
  });

  if (grupo.dataset.erro) {
    caixas[0].focus();
  } else if (!semAnimacao.matches) {
    caixas[0].focus({ preventScroll: true });
  } else {
    caixas[0].focus();
  }
})();
