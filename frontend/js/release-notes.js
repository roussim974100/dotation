// Fenêtre « Nouveautés » : ce que chaque version apporte aux utilisateurs (backend/release_notes.json, GET /api/release-notes).
// Chargé À LA DEMANDE par ui.js (clic sur la version du pied de page) : aucune page HTML n'a à le déclarer.
(function () {
  "use strict";

  const RECENT = 4; // versions affichées d'emblée, les autres sont repliées
  const TYPES = { new: "Nouveau", improved: "Amélioré", fixed: "Corrigé" };
  let modal = null;
  let opener = null;

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function formatDay(iso) {
    const [year, month, day] = iso.split("-").map(Number);
    return new Date(year, month - 1, day).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" }).replace(/^1 /, "1er ");
  }

  function renderVersion(entry, current) {
    return `
      <section class="release-note">
        <h3 class="release-note__title">Version ${esc(entry.version)}
          <span class="release-note__date">${esc(formatDay(entry.date))}${entry.version === current ? " · version installée" : ""}</span>
        </h3>
        <ul class="release-note__list">
          ${entry.changes.map((change) => `
          <li><span class="release-note__type release-note__type--${esc(change.type)}">${esc(TYPES[change.type] || "")}</span> <span>${esc(change.text)}</span></li>`).join("")}
        </ul>
      </section>`;
  }

  function close() {
    document.removeEventListener("keydown", onKeydown);
    modal?.remove();
    modal = null;
    opener?.focus?.();
  }

  function onKeydown(event) {
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = [...modal.querySelectorAll("button, summary, [tabindex='0']")];
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (!modal.contains(document.activeElement) || (event.shiftKey && document.activeElement === first)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  async function open(from) {
    if (modal) return;
    const response = await fetch("/api/release-notes", { credentials: "same-origin" });
    if (!response.ok) throw new Error("release_notes_unavailable");
    const { current, versions } = await response.json();
    if (modal) return; // double clic : une seule fenêtre
    const render = (list) => list.map((entry) => renderVersion(entry, current)).join("");
    const older = versions.slice(RECENT);
    opener = from;
    modal = document.createElement("div");
    modal.className = "password-generator-modal";
    modal.id = "releaseNotesModal";
    modal.innerHTML = `
      <div class="password-generator-modal__backdrop" data-release-notes-close></div>
      <div class="password-generator-modal__dialog release-notes" role="dialog" aria-modal="true" aria-labelledby="releaseNotesTitle">
        <div class="password-generator-modal__header">
          <h2 class="section-title mb-0" id="releaseNotesTitle">Nouveautés</h2>
          <button class="btn btn-outline-secondary btn-sm" type="button" data-release-notes-close>Fermer</button>
        </div>
        <div class="password-generator-modal__content release-notes__content" tabindex="0" role="region" aria-label="Historique des versions">
          ${render(versions.slice(0, RECENT))}
          ${older.length ? `<details class="release-notes__older"><summary>Versions précédentes (${older.length})</summary>${render(older)}</details>` : ""}
        </div>
      </div>`;
    modal.addEventListener("click", (event) => {
      if (event.target.closest("[data-release-notes-close]")) close();
    });
    document.body.appendChild(modal);
    document.addEventListener("keydown", onKeydown);
    modal.querySelector("button").focus();
  }

  window.AQuaiReleaseNotes = { open };
})();
