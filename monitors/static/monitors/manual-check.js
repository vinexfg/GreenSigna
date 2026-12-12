(() => {
  const tray = document.getElementById("check-notifications");
  const template = document.getElementById("check-notification-template");
  if (!tray || !template) return;

  const notifications = new Map();
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const options = { headers: { Accept: "application/json" }, mode: "same-origin", cache: "no-store" };

  function notification(action, name) {
    notifications.get(action)?.remove();
    const card = template.content.firstElementChild.cloneNode(true);
    const title = card.querySelector("[data-check-title]");
    const body = card.querySelector("[data-check-message]");
    const close = card.querySelector("button");
    title.textContent = name;
    close.addEventListener("click", () => {
      notifications.delete(action);
      card.remove();
    });
    tray.prepend(card);
    notifications.set(action, card);
    return (message, state = "pending") => {
      if (body.textContent !== message) body.textContent = message;
      card.dataset.state = state;
      close.hidden = state === "pending";
    };
  }

  function resultMessage(result) {
    const measures = [
      result.status_code == null ? null : `HTTP ${result.status_code}`,
      result.response_time_ms == null ? null : `${result.response_time_ms} ms`,
    ].filter(Boolean).join(" · ");
    if (!result.success) {
      return ["A checagem registrou uma falha.", result.failure_reason].filter(Boolean).join(" ");
    }
    const summary = result.slow ? "Checagem concluída com resposta lenta." : "Checagem concluída. Serviço respondeu.";
    return measures ? `${summary} ${measures}` : summary;
  }

  async function follow(url, timeout, show, label) {
    const started = Date.now();
    const deadline = started + Math.max(30000, (timeout + 20) * 1000);
    while (Date.now() < deadline) {
      let response;
      try {
        response = await fetch(url, { ...options, signal: AbortSignal.timeout(5000) });
      } catch {
        show("Reconectando para consultar o resultado…");
        await wait(2000);
        continue;
      }
      if (!response.ok || response.redirected) {
        show("Acompanhar a verificação ficou indisponível. Atualize a página para consultar o resultado.", "warning");
        return;
      }
      const result = await response.json();
      if (result.state === "completed") {
        show(resultMessage(result), result.success ? (result.slow ? "warning" : "success") : "error");
        return;
      }
      if (result.state === "cancelled") {
        show("A verificação foi cancelada antes de produzir um resultado.", "warning");
        return;
      }
      const running = result.state === "running";
      const delayed = Date.now() - started >= 12000;
      label.textContent = running ? "Verificando…" : "Na fila…";
      show(running ? "Verificando o serviço…" : delayed ? "Ainda na fila. Aguardando o processo de monitoramento (worker)." : "Na fila. Aguardando o início da verificação…");
      await wait(delayed ? 2000 : 900);
    }
    show("O acompanhamento terminou sem receber um resultado. Confira a fila e se o worker está ativo.", "warning");
  }

  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("form[data-manual-check]") || event.defaultPrevented) return;
    const label = form.querySelector("[data-check-label]");
    const button = form.querySelector('button[type="submit"]');
    event.preventDefault();
    if (button.disabled) return;
    const show = notification(form.action, form.dataset.manualCheck);
    const body = new FormData(form);
    form.dataset.checkActive = "true";
    button.setAttribute("aria-busy", "true");
    button.disabled = true;
    label.textContent = "Solicitando…";
    show("Solicitando verificação…");

    try {
      const response = await fetch(form.action, {
        ...options, method: "POST", body, signal: AbortSignal.timeout(7000),
      });
      if (response.redirected || !response.headers.get("content-type")?.includes("application/json")) {
        show("Não foi possível confirmar a solicitação. Atualize a página para verificar a sessão e o estado do monitor.", "warning");
        return;
      }
      const data = await response.json();
      if (!response.ok) {
        show(data.message || "Não foi possível solicitar a verificação.", "error");
        return;
      }
      await follow(data.status_url, data.timeout_seconds, show, label);
    } catch {
      show("Não foi possível acompanhar a solicitação. Confira o estado do monitor antes de tentar novamente.", "warning");
    } finally {
      delete form.dataset.checkActive;
      button.removeAttribute("aria-busy");
      button.disabled = false;
      label.textContent = "Verificar agora";
      document.dispatchEvent(new Event("manual-check-finished"));
    }
  });

  // O painel troca as regiões sozinho. Nas outras telas a página recarrega para
  // mostrar o resultado, depois de dar tempo de ler o aviso.
  document.addEventListener("manual-check-finished", () => {
    if (document.getElementById("dashboard")) return;
    setTimeout(() => window.location.reload(), 2000);
  });
})();
