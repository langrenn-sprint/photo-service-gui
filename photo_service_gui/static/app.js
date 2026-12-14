"use strict";

document.addEventListener("DOMContentLoaded", () => {
  const menuButtons = document.querySelectorAll(
    ".dropdown > button[aria-controls]",
  );
  const closeMenus = () => {
    menuButtons.forEach((button) => {
      button.closest(".dropdown").classList.remove("is-open");
      button.setAttribute("aria-expanded", "false");
    });
  };
  menuButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const dropdown = button.closest(".dropdown");
      const isOpen = dropdown.classList.contains("is-open");
      closeMenus();
      dropdown.classList.toggle("is-open", !isOpen);
      button.setAttribute("aria-expanded", String(!isOpen));
    });
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".dropdown")) {
      closeMenus();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeMenus();
    }
  });

  document.querySelectorAll("form[data-track-changes]").forEach((form) => {
    const saveButtons = form.querySelectorAll("[data-save-button]");
    const snapshot = () =>
      JSON.stringify(
        [...form.elements]
          .filter(
            (element) =>
              element.name &&
              !element.disabled &&
              !["button", "submit"].includes(element.type),
          )
          .map((element) => [
            element.name,
            ["checkbox", "radio"].includes(element.type)
              ? element.checked
              : element.value,
          ]),
      );
    const initialValue = snapshot();
    const updateSaveState = () => {
      const changed = snapshot() !== initialValue;
      saveButtons.forEach((button) => {
        button.disabled = !changed;
      });
    };

    form.addEventListener("input", updateSaveState);
    form.addEventListener("change", updateSaveState);
    form.addEventListener("submit", (event) => {
      const button = event.submitter;
      if (button && button.matches("[data-save-button]")) {
        button.textContent = button.dataset.savingText || "Lagrer …";
        button.disabled = true;
      }
    });
    updateSaveState();
  });

  document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.passwordToggle);
      if (!input) {
        return;
      }

      const showPassword = input.type === "password";
      input.type = showPassword ? "text" : "password";
      button.textContent = showPassword ? "Skjul" : "Vis";
      button.setAttribute("aria-pressed", String(showPassword));
      button.setAttribute(
        "aria-label",
        showPassword ? "Skjul passord" : "Vis passord",
      );
    });
  });
});
