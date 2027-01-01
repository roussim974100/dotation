// Fiche d'un dossier : suivi d'un changement de service (contrôle de chaque ressource conservée) et d'un départ.
// Données : GET /api/forms/<id>/follow-up ; réponses : POST, avec le droit « forms.followup ». Ne bloque jamais le dossier.
(function () {
  "use strict";

  const container = document.getElementById("followUpPanel");
  const formId = new URLSearchParams(window.location.search).get("id");
  if (!container || !formId) {
    return;
  }

  // Une réponse = une entrée : bouton affiché, texte tant que l'action reste à faire, texte une fois réglée.
  const DECISIONS = {
    unchanged: { label: "Inchangé", settled: "Inchangé" },
    modify: { label: "À modifier", todo: "À modifier", settled: "Modifié", done: "Fait : modifié" },
    remove: { label: "À retirer", todo: "À retirer", settled: "Retiré", hint: "Se termine seul quand la ressource est retirée avec « Ajuster »." },
    replace: { label: "À remplacer", todo: "À remplacer", settled: "Remplacé", done: "Fait : remplacé", hint: "Retirez l'ancienne ressource et ajoutez la nouvelle avec « Ajuster », puis cliquez « Fait »." },
  };
  const ERRORS = {
    still_held: "L'ancienne ressource est encore au nom de la personne : retirez-la d'abord avec « Ajuster ».",
    check_closed: "Ce contrôle n'est plus en cours. Rechargez la page.",
    forbidden: "Vous n'avez pas le droit de répondre à ce contrôle.",
  };

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const day = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR") : "");
  const signature = (by, at) => [by ? `par ${esc(by)}` : "", at ? `le ${esc(day(at))}` : ""].filter(Boolean).join(" ");
  let data = null;

  function progress(settled, total) {
    return settled === total
      ? '<span class="follow-up__status follow-up__status--done">✓ Terminé</span>'
      : `<span class="follow-up__status">${settled} sur ${total} réglé${settled > 1 ? "s" : ""}</span>`;
  }

  function lineStatus(line) {
    const decision = DECISIONS[line.decision];
    if (line.state === "to_check") {
      return "⏳ À vérifier";
    }
    if (line.state === "to_do") {
      return `⏳ ${decision.todo}`;
    }
    // Rendue sans réponse, ou rendue alors qu'elle était « à modifier » : c'est le retrait qui a réglé la ligne.
    const returned = !line.held && !line.done_at && line.decision !== "unchanged";
    return `✓ ${returned || !decision ? "Retiré" : decision.settled}`;
  }

  function renderLine(check, line, index) {
    const decision = DECISIONS[line.decision];
    const details = [
      line.decided_at ? `${decision.label}, répondu ${signature(line.decided_by, line.decided_at)}` : "",
      line.done_at ? `fait ${signature(line.done_by, line.done_at)}` : "",
      line.note ? `« ${esc(line.note)} »` : "",
    ].filter(Boolean).join(" · ");
    const answerable = check.active && data.canAnswer && line.held;
    const canFinish = check.active && data.canAnswer && line.state === "to_do" && decision.done;
    const choices = Object.entries(DECISIONS).map(([key, entry]) =>
      `<button type="button" class="btn btn-sm btn-outline-secondary" data-decision="${key}" aria-pressed="${line.decision === key}">${entry.label}</button>`).join("");
    const form = `<div class="follow-up__answer" role="group" aria-label="Réponse pour ${esc(line.label)}">
        <input class="form-control form-control-sm" type="text" maxlength="500" id="followUpNote${index}" aria-label="Commentaire pour ${esc(line.label)} (facultatif)" placeholder="Commentaire (facultatif)" value="${esc(line.note)}">
        ${choices}
      </div>`;
    return `<li class="list-group-item follow-up__line" data-line="${index}">
      <div><strong>${esc(line.label)}</strong> — ${lineStatus(line)}</div>
      ${details ? `<div class="text-muted">${details}</div>` : ""}
      ${line.state === "to_do" && decision.hint ? `<div class="form-text">${decision.hint}</div>` : ""}
      ${canFinish ? `<button type="button" class="btn btn-sm btn-primary" data-finish>${decision.done}</button>` : ""}
      ${answerable ? (line.decision ? `<details class="follow-up__change"><summary>Changer la réponse</summary>${form}</details>` : form) : ""}
    </li>`;
  }

  function renderCheck(check) {
    const waiting = check.items.filter((line) => line.state === "to_check");
    const body = check.items.length
      ? `<ul class="list-group">${check.items.map((line, index) => renderLine(check, line, index)).join("")}</ul>`
      : '<p class="mb-0">Aucune ressource conservée : rien à vérifier.</p>';
    const all = check.active && data.canAnswer && waiting.length > 1
      ? `<button type="button" class="btn btn-sm btn-outline-secondary mt-2" data-all-unchanged>Tout le reste est inchangé (${waiting.length})</button>`
      : "";
    return `<section class="follow-up__block" data-check="${esc(check.id)}">
      <h2 class="h5">Mobilité : ${esc(check.from || "sans service")} → ${esc(check.to)} ${progress(check.settled, check.total)}</h2>
      <p class="text-muted mb-2">Changement enregistré ${signature(check.by, check.at)}. Vérifiez chaque ressource conservée, même si rien ne change. Ce contrôle ne bloque pas le dossier.</p>
      ${body}${all}
    </section>`;
  }

  function renderDeparture(departure) {
    const lines = departure.items.map((line) => {
      const todo = { material: "À rendre", access: "À fermer", signature: "À recueillir" }[line.type];
      const done = { material: "Réglé", access: "Fermé", signature: "Réglée" }[line.type];
      const who = line.settled ? signature(line.by, line.at) : "";
      return `<li class="list-group-item"><strong>${esc(line.label)}</strong> — ${line.settled ? `✓ ${done}` : `⏳ ${todo}`}${who ? ` <span class="text-muted">· ${who}</span>` : ""}</li>`;
    }).join("");
    return `<section class="follow-up__block" data-departure>
      <h2 class="h5">Départ ${progress(departure.settled, departure.total)}</h2>
      <ul class="list-group">${lines}</ul>
      <a class="btn btn-sm btn-outline-secondary mt-2" href="restitution.html?id=${encodeURIComponent(formId)}">Ouvrir la restitution</a>
    </section>`;
  }

  function render(message = "", isError = false) {
    const current = data.mobility.filter((check) => check.active);
    const past = data.mobility.filter((check) => !check.active);
    container.classList.toggle("d-none", !data.mobility.length && !data.departure);
    container.innerHTML = `
      ${data.departure ? renderDeparture(data.departure) : ""}
      ${current.map(renderCheck).join("")}
      ${past.length ? `<details class="follow-up__past"><summary>Contrôles de mobilité précédents (${past.length})</summary>${past.map(renderCheck).join("")}</details>` : ""}
      <div class="service-tasks__feedback${isError ? " password-change-modal__feedback password-change-modal__feedback--error" : ""}" role="status" tabindex="-1" data-feedback>${esc(message)}</div>`;
  }

  async function answer(checkId, lines, body, message) {
    container.querySelectorAll("button").forEach((button) => { button.disabled = true; });
    try {
      const response = await fetch(`/api/forms/${encodeURIComponent(formId)}/follow-up`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": await getCsrfToken() },
        body: JSON.stringify({ checkId, itemKeys: lines.map((line) => line.item_key), ...body }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(ERRORS[result.error] || "Impossible d'enregistrer cette réponse. Rechargez la page et réessayez.");
      }
      data = result;
      render(message);
    } catch (error) {
      render(error instanceof TypeError ? "Connexion au serveur impossible. Réessayez." : error.message, true);
    }
    container.querySelector("[data-feedback]").focus({ preventScroll: true });  // le bouton cliqué a disparu : le clavier reste ici
  }

  container.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    const check = data?.mobility.find((entry) => entry.id === button?.closest("[data-check]")?.dataset.check);
    if (!check) {
      return;
    }
    if (button.hasAttribute("data-all-unchanged")) {
      const waiting = check.items.filter((line) => line.state === "to_check");
      answer(check.id, waiting, { decision: "unchanged" }, `${waiting.length} ressources notées « Inchangé ».`);
      return;
    }
    const row = button.closest("[data-line]");
    const line = check.items[Number(row.dataset.line)];
    if (button.hasAttribute("data-finish")) {
      answer(check.id, [line], { done: true }, `${line.label} : terminé.`);
    } else if (button.dataset.decision) {
      answer(check.id, [line], { decision: button.dataset.decision, note: row.querySelector("input").value },
        `${line.label} : « ${DECISIONS[button.dataset.decision].label} » enregistré.`);
    }
  });

  async function load() {
    try {
      const response = await fetch(`/api/forms/${encodeURIComponent(formId)}/follow-up`, { credentials: "same-origin" });
      if (!response.ok) {
        return;  // pas de droit de lecture, dossier introuvable : on n'affiche rien
      }
      data = await response.json();
      render();
      if (window.location.hash === "#followUpPanel") {
        container.scrollIntoView();
      }
    } catch (error) {
      /* l'absence de cet encart ne doit jamais gêner la fiche */
    }
  }

  load();
})();
