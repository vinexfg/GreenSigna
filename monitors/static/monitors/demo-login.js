(() => {
  const form = document.getElementById("access-form");
  if (!form) return;

  const field = form.querySelector(".access-pin");
  const pin = field.querySelector("input");
  const slots = [...field.querySelectorAll(".access-pin-slots span")];
  const status = document.querySelector("#access-card [role='status']");
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let sending = false;

  function updateSlots() {
    const length = pin.value.length;
    slots.forEach((slot, index) => {
      slot.toggleAttribute("data-filled", index < length);
      slot.toggleAttribute("data-current", index === Math.min(length, slots.length - 1));
    });
  }

  form.addEventListener("submit", async (event) => {
    if (sending) {
      event.preventDefault();
      return;
    }
    sending = true;
    form.setAttribute("aria-busy", "true");
    field.inert = true;
    status.textContent = "Validando o código…";

    if (reducedMotion.matches) return;
    event.preventDefault();
    const animations = slots.flatMap((slot) => slot.getAnimations());
    await Promise.allSettled(animations.map((animation) => animation.finished));
    // A validação nativa já ocorreu em requestSubmit, antes da animação.
    HTMLFormElement.prototype.submit.call(form);
  });

  pin.addEventListener("input", (event) => {
    updateSlots();
    if (!event.isComposing && pin.value.length === slots.length && pin.validity.valid && !sending) {
      form.requestSubmit();
    }
  });
  pin.addEventListener("focus", updateSlots);

  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      form.reset();
      sending = false;
      field.inert = false;
      status.textContent = "";
      form.removeAttribute("aria-busy");
    }
    updateSlots();
  });

  updateSlots();
  form.setAttribute("data-auto-submit", "");
  if (matchMedia("(pointer: fine)").matches) pin.focus({ preventScroll: true });
})();
