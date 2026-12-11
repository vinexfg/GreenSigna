(() => {
  const form = document.getElementById("access-form");
  const card = document.getElementById("access-card");
  if (!form || !card) return;

  const submit = form.querySelector('[type="submit"]');
  const label = form.querySelector("[data-submit-text]");
  function reset() {
    submit.disabled = false;
    label.textContent = "Entrar";
    form.removeAttribute("aria-busy");
  }
  window.addEventListener("pageshow", reset);
  form.addEventListener("submit", (event) => {
    if (submit.disabled) {
      event.preventDefault();
      return;
    }
    form.setAttribute("aria-busy", "true");
    submit.disabled = true;
    label.textContent = "Entrando…";
  });

  const motion = matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
  const surface = card.parentElement;
  surface.addEventListener("pointermove", (event) => {
    if (!motion.matches || card.contains(document.activeElement)) return;
    const bounds = surface.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / bounds.width;
    const y = (event.clientY - bounds.top) / bounds.height;
    card.style.setProperty("--light-x", `${x * 100}%`);
    card.style.setProperty("--lift", "-4px");
    card.style.setProperty("--tilt-x", `${(0.5 - y) * 6}deg`);
    card.style.setProperty("--tilt-y", `${(x - 0.5) * 7}deg`);
  });
  function flatten() {
    for (const name of ["--light-x", "--lift", "--tilt-x", "--tilt-y"]) card.style.removeProperty(name);
  }
  surface.addEventListener("pointerleave", flatten);
  card.addEventListener("focusin", flatten);
  motion.addEventListener("change", flatten);
})();
