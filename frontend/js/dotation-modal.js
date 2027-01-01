// Bouton « Gérer une dotation » (accueil) : une seule entrée, puis « Que voulez-vous faire ? ».
// - Une personne arrive      : nom + prénom, vérification des doublons, puis formulaire prérempli ;
// - Modifier un dossier      : recherche d'une personne, puis les actions adaptées à chacun de ses dossiers ;
// - Une personne nous quitte : fenêtre de restitution existante (openNewRestitutionModal, storage.js).
// La fenêtre ne choisit jamais un dossier à la place de l'utilisateur (homonymes, dossiers multiples) et n'en ouvre aucun
// toute seule : ouvrir un dossier non signé journalise une réouverture.
// Chargé après storage.js : les boutons portent data-action / data-id, exécutés par DRAFT_ACTION_MAP.
// Accès direct : index.html#dotation=arrivee | modification | depart (palette Ctrl+K).

const DOTATION_PREFILL_KEY = "dotationPrefill"; // lu puis effacé par app.js ; jamais dans l'URL (historique, journaux)
const DOTATION_MAX_PEOPLE = 20;
const DOTATION_MIN_QUERY = 2;

function hasDotationRight(user, permission) {
  return Boolean(user?.permissions?.includes("*") || user?.permissions?.includes(permission));
}

const DOTATION_CHOICES = [
  {
    key: "arrivee",
    label: "Une personne arrive",
    hint: "Créer un dossier et attribuer du matériel ou des accès.",
    allowed: (user) => hasDotationRight(user, "forms.create"),
    open: () => showDotationArrival()
  },
  {
    key: "modification",
    label: "Modifier un dossier",
    hint: "La personne reste : ajouter ou retirer du matériel, changer de service, terminer un dossier.",
    allowed: (user) => hasDotationRight(user, "forms.read_list") && (hasDotationRight(user, "forms.edit") || canAdjustDossier(user)),
    open: () => showDotationChange()
  },
  {
    key: "depart",
    label: "Une personne nous quitte",
    hint: "Récupérer tout son matériel et clôturer son dossier.",
    allowed: (user) => hasDotationRight(user, "forms.restitution"),
    open: () => {
      const canGoBack = allowedDotationChoices(sessionInfo).length > 1;
      closeDotationModal({ restoreFocus: false });
      void openNewRestitutionModal({
        title: "Une personne nous quitte",
        onBack: canGoBack ? () => void openDotationModal() : null,
        returnFocus: dotationOpener
      });
    }
  }
];

function allowedDotationChoices(user) {
  return DOTATION_CHOICES.filter((choice) => choice.allowed(user));
}

// ── Règle : actions proposées pour UN dossier, selon son état et les droits ──
// `hasOpenDossier` : la personne a un autre dossier ouvert ; une nouvelle attribution créerait alors un doublon.
function resolveDotationActions(draft, user, hasOpenDossier) {
  const status = draft.status || "draft";
  const canEdit = hasDotationRight(user, "forms.edit") && user?.data_scope !== "masked";
  const inRestitution = ["returned", "partial_return"].includes(status) || hasRestitutionData(draft);
  const open = { action: "editDraft", label: "Ouvrir" };
  const actions = [];

  if (!inRestitution) {
    const pendingSignature = (draft.data?.ajustements || []).some((event) => event.status === "pending_signature");
    if (status === "active" && canAdjustDossier(user)) {
      actions.push(pendingSignature
        ? { action: "openAdjustmentSignature", label: "Signer l'ajustement" }
        : { action: "openAdjustment", label: "Gérer les ressources" });
    }
    actions.push(["draft", "partial_assignment"].includes(status) && canEdit ? { ...open, label: "Reprendre" } : open);
  } else if (status !== "returned" && canOpenRestitution(draft, { canRestitution: hasDotationRight(user, "forms.restitution") })) {
    actions.push({ action: "openRestitution", label: "Poursuivre la restitution" });
  } else {
    actions.push(open);
  }
  if (["returned", "partial_return", "cancelled"].includes(status) && !hasOpenDossier && hasDotationRight(user, "forms.create") && user?.data_scope !== "masked") {
    actions.push({ action: "newAssignmentForPerson", label: "Nouvelle attribution" });
  }
  return actions;
}

// Dossier d'attribution encore ouvert : à compléter, à signer ou actif (hors restitution).
function isOpenAssignment(draft) {
  return ["draft", "partial_assignment", "awaiting_signature", "active"].includes(draft.status || "draft") && !hasRestitutionData(draft);
}

// ── Recherche ──
// Liste demandée directement au serveur : listForms() rendrait le cache local en cas de panne, et « aucun dossier » serait faux.
async function loadDotationPeople() {
  const drafts = await requestJson("/api/forms");
  return groupDraftsByPerson(Array.isArray(drafts) ? drafts : []).map(({ primary, others }) => {
    const members = [primary, ...others].sort((a, b) => Number(isOpenAssignment(b)) - Number(isOpenAssignment(a))
      || new Date(b.updatedAt || 0) - new Date(a.updatedAt || 0));
    return { members, hasOpenDossier: members.some(isOpenAssignment) };
  });
}

function dotationWords(text) {
  return normalizeText(text).split(/[^a-z0-9]+/).filter(Boolean);
}

// Tous les mots saisis, dans n'importe quel ordre (« Marie Dupont » comme « Dupont Marie »), sans accents.
function searchDotationPeople(people, query) {
  const words = dotationWords(query);
  return people.filter(({ members }) => members.some((draft) => {
    const haystack = dotationWords([draft.nom, draft.prenom, getDraftServiceValue(draft)].join(" ")).join(" ");
    return words.every((word) => haystack.includes(word));
  }));
}

// Même identité (nom et prénom, même inversés) ; le service n'est pas comparé : la personne a pu en changer.
function findDotationNamesakes(people, nom, prenom) {
  const identity = (...parts) => dotationWords(parts.join(" ")).sort().join(" ");
  const wanted = identity(nom, prenom);
  return people.filter(({ members }) => members.some((draft) => identity(draft.nom, draft.prenom) === wanted));
}

function renderDotationPeople(people, user) {
  return people.slice(0, DOTATION_MAX_PEOPLE).map(({ members, hasOpenDossier }) => `
    <li class="dotation-person">
      ${members.map((draft) => {
        const name = `${draft.prenom || ""} ${draft.nom || ""}`.trim() || "Dossier sans nom";
        const details = [
          getDraftServiceValue(draft), draft.fonction,
          draft.updatedAt ? `mis à jour le ${new Date(draft.updatedAt).toLocaleDateString("fr-FR")}` : ""
        ].filter(Boolean).join(" · ");
        return `
        <div class="dotation-dossier">
          <div class="dotation-dossier__text">
            <strong>${escapeHtml(name)}</strong> <span class="dotation-dossier__status">${escapeHtml(formatDraftStatusLabel(draft))}</span>
            <span class="d-block small text-muted">${escapeHtml(details)}</span>
          </div>
          <div class="dotation-dossier__actions">
            ${resolveDotationActions(draft, user, hasOpenDossier).map((action, index) => `<button class="btn btn-sm ${index === 0 ? "btn-primary" : "btn-outline-primary"}" type="button" data-action="${action.action}" data-id="${escapeHtml(draft.id)}" aria-label="${escapeHtml(`${action.label} : ${name}`)}">${escapeHtml(action.label)}</button>`).join("")}
          </div>
        </div>`;
      }).join("")}
    </li>`).join("");
}

// ── Fenêtre ──
let dotationOpener = null;
let dotationStep = 0; // jeton : une réponse arrivée après un changement d'étape est ignorée

function onDotationKeydown(event) {
  const modal = document.getElementById("dotationModal");
  if (!modal || modal.classList.contains("d-none")) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeDotationModal();
    return;
  }
  if (event.key !== "Tab") return;
  const focusable = [...modal.querySelectorAll("button, input, a[href]")].filter((el) => !el.disabled && el.offsetParent !== null);
  if (!focusable.length) return;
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

function closeDotationModal({ restoreFocus = true } = {}) {
  const modal = document.getElementById("dotationModal");
  if (!modal) return;
  dotationStep += 1;
  modal.classList.add("d-none");
  modal.setAttribute("aria-hidden", "true");
  document.removeEventListener("keydown", onDotationKeydown);
  if (restoreFocus) dotationOpener?.focus?.();
}

function renderDotationStep(title, content, { back = true } = {}) {
  let modal = document.getElementById("dotationModal");
  if (!modal) {
    modal = document.createElement("div");
    modal.className = "password-generator-modal d-none";
    modal.id = "dotationModal";
    modal.addEventListener("click", (event) => {
      if (event.target.closest("[data-dotation-close]")) {
        closeDotationModal();
      } else if (event.target.closest("[data-dotation-back]")) {
        showDotationChoices();
      } else if (event.target.closest("[data-action]")) {
        closeDotationModal({ restoreFocus: false }); // l'action est ensuite exécutée par le gestionnaire commun des listes
      }
    });
    document.body.appendChild(modal);
  }
  dotationStep += 1;
  modal.innerHTML = `
    <div class="password-generator-modal__backdrop" data-dotation-close></div>
    <div class="password-generator-modal__dialog dotation-dialog" role="dialog" aria-modal="true" aria-labelledby="dotationModalTitle">
      <div class="password-generator-modal__header">
        <h2 class="section-title mb-0" id="dotationModalTitle">${escapeHtml(title)}</h2>
        <div class="d-flex gap-2">
          ${back && allowedDotationChoices(sessionInfo).length > 1 ? '<button class="btn btn-outline-secondary btn-sm" type="button" data-dotation-back>Retour</button>' : ""}
          <button class="btn btn-outline-secondary btn-sm" type="button" data-dotation-close>Fermer</button>
        </div>
      </div>
      <div class="password-generator-modal__content">${content}</div>
    </div>`;
  if (modal.classList.contains("d-none")) {
    modal.classList.remove("d-none");
    modal.setAttribute("aria-hidden", "false");
    document.addEventListener("keydown", onDotationKeydown);
  }
  return modal;
}

function showDotationChoices() {
  const choices = allowedDotationChoices(sessionInfo);
  const modal = renderDotationStep("Que voulez-vous faire ?", choices.map((choice) => `
    <button class="dotation-choice" type="button" data-dotation-choice="${choice.key}">
      <strong>${escapeHtml(choice.label)}</strong>
      <span>${escapeHtml(choice.hint)}</span>
    </button>`).join(""), { back: false });
  modal.querySelectorAll("[data-dotation-choice]").forEach((button) => {
    button.addEventListener("click", () => choices.find((choice) => choice.key === button.dataset.dotationChoice).open());
  });
  modal.querySelector("[data-dotation-choice]")?.focus();
}

const DOTATION_IDENTITY_FIELDS = [
  { key: "nom", label: "Nom" },
  { key: "prenom", label: "Prénom" }
];

function startDotationForm(identity) {
  try {
    sessionStorage.setItem(DOTATION_PREFILL_KEY, JSON.stringify(identity));
  } catch (error) { /* stockage indisponible : le formulaire s'ouvre vide */ }
  window.location.href = "form.html";
}

function showDotationArrival() {
  const modal = renderDotationStep("Une personne arrive", `
    <form id="dotationArrivalForm" novalidate>
      <div class="row g-2">
        ${DOTATION_IDENTITY_FIELDS.map((field) => `
        <div class="col-sm-6">
          <label class="form-label" for="dotation_${field.key}">${field.label} *</label>
          <input class="form-control" id="dotation_${field.key}" type="text" autocomplete="off" required>
        </div>`).join("")}
      </div>
      <div class="password-generator-modal__actions mt-3">
        <button class="btn btn-link" type="button" id="dotationSkip">Créer sans rechercher</button>
        <button class="btn btn-primary" type="submit" id="dotationArrivalSubmit">Continuer</button>
      </div>
    </form>
    <p class="mb-0" id="dotationStatus" role="status"></p>
    <ul class="dotation-people" id="dotationResults"></ul>
    <div class="password-generator-modal__actions d-none" id="dotationCreateWrap">
      <button class="btn btn-outline-primary" type="button" id="dotationCreateAnyway">Créer quand même un nouveau dossier</button>
    </div>`);
  const step = dotationStep;
  const byId = (id) => modal.querySelector(`#${id}`);
  const status = byId("dotationStatus");
  const submit = byId("dotationArrivalSubmit");
  const readIdentity = () => Object.fromEntries(DOTATION_IDENTITY_FIELDS.map(({ key }) => [key, byId(`dotation_${key}`).value.trim()]));
  const clearResults = () => {
    status.textContent = "";
    byId("dotationResults").innerHTML = "";
    byId("dotationCreateWrap").classList.add("d-none");
  };
  // Une identité corrigée après coup rend la vérification caduque.
  DOTATION_IDENTITY_FIELDS.forEach(({ key }) => byId(`dotation_${key}`).addEventListener("input", clearResults));
  byId("dotationSkip").addEventListener("click", () => startDotationForm(readIdentity()));
  byId("dotationCreateAnyway").addEventListener("click", () => startDotationForm(readIdentity()));
  byId("dotationArrivalForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    const identity = readIdentity();
    clearResults();
    const missing = DOTATION_IDENTITY_FIELDS.find(({ key }) => !identity[key]);
    if (missing) {
      status.textContent = "Le nom et le prénom sont obligatoires.";
      byId(`dotation_${missing.key}`).focus();
      return;
    }
    // Sans accès à la liste, ou avec des noms masqués, il n'y a rien à comparer.
    if (!hasDotationRight(sessionInfo, "forms.read_list") || sessionInfo?.data_scope === "masked") {
      startDotationForm(identity);
      return;
    }
    submit.disabled = true;
    status.textContent = "Recherche d'un dossier existant…";
    let namesakes;
    try {
      namesakes = findDotationNamesakes(await loadDotationPeople(), identity.nom, identity.prenom);
    } catch (error) {
      if (step !== dotationStep) return;
      submit.disabled = false;
      status.textContent = "La vérification est indisponible. Réessayez, ou créez le dossier sans rechercher.";
      return;
    }
    if (step !== dotationStep) return;
    submit.disabled = false;
    const current = readIdentity();
    if (current.nom !== identity.nom || current.prenom !== identity.prenom) {
      status.textContent = ""; // saisie modifiée pendant la recherche : résultat sans objet
      return;
    }
    if (!namesakes.length) {
      startDotationForm(identity);
      return;
    }
    status.textContent = "Un dossier existe déjà à ce nom. Vérifiez qu'il ne s'agit pas de la même personne.";
    byId("dotationResults").innerHTML = renderDotationPeople(namesakes, sessionInfo);
    byId("dotationCreateWrap").classList.remove("d-none");
  });
  byId("dotation_nom").focus();
}

function showDotationChange() {
  const modal = renderDotationStep("Modifier un dossier", `
    <div>
      <label class="form-label" for="dotationSearch">Pour qui ?</label>
      <input class="form-control" id="dotationSearch" type="search" placeholder="Nom, prénom ou service" autocomplete="off">
    </div>
    <p class="form-text mb-0" id="dotationStatus" role="status">Chargement des dossiers…</p>
    <button class="btn btn-outline-secondary btn-sm d-none" type="button" id="dotationRetry">Réessayer</button>
    <ul class="dotation-people" id="dotationResults"></ul>`);
  const step = dotationStep;
  const search = modal.querySelector("#dotationSearch");
  const status = modal.querySelector("#dotationStatus");
  const results = modal.querySelector("#dotationResults");
  const retry = modal.querySelector("#dotationRetry");
  let people = null;

  const render = () => {
    if (!people) return;
    const query = search.value.trim();
    if (query.length < DOTATION_MIN_QUERY) {
      results.innerHTML = "";
      status.textContent = `Saisissez au moins ${DOTATION_MIN_QUERY} caractères.`;
      return;
    }
    const matches = searchDotationPeople(people, query);
    results.innerHTML = renderDotationPeople(matches, sessionInfo);
    status.textContent = !matches.length ? "Aucun dossier trouvé parmi ceux que vous pouvez consulter."
      : matches.length > DOTATION_MAX_PEOPLE ? `${matches.length} personnes trouvées : précisez la recherche pour voir les autres.`
      : `${matches.length} personne${matches.length > 1 ? "s" : ""} trouvée${matches.length > 1 ? "s" : ""}.`;
  };
  const load = async () => {
    retry.classList.add("d-none");
    status.textContent = "Chargement des dossiers…";
    try {
      const loaded = await loadDotationPeople();
      if (step !== dotationStep) return;
      people = loaded;
      render();
    } catch (error) {
      if (step !== dotationStep) return;
      status.textContent = "La recherche est indisponible.";
      retry.classList.remove("d-none");
    }
  };
  search.addEventListener("input", render);
  retry.addEventListener("click", () => void load());
  search.focus();
  void load();
}

// Ouvre la fenêtre ; `key` va directement à un choix. Un seul choix autorisé : l'étape « Que voulez-vous faire ? » est sautée.
async function openDotationModal(key = "") {
  const user = await getSessionInfo();
  const choices = allowedDotationChoices(user);
  const choice = key ? choices.find((item) => item.key === key) : choices.length === 1 ? choices[0] : null;
  if (!choices.length || (key && !choice)) {
    showToast("Votre profil ne permet pas cette action.", "warning");
    return;
  }
  const modal = document.getElementById("dotationModal");
  if (!modal || modal.classList.contains("d-none")) {
    const active = document.activeElement;
    dotationOpener = active && active !== document.body ? active : document.getElementById("newFormBtn");
  }
  if (choice) choice.open();
  else showDotationChoices();
}

function openDotationFromHash() {
  const match = /^#dotation=([a-z]+)$/.exec(window.location.hash);
  if (!match) return;
  history.replaceState(null, "", window.location.pathname + window.location.search); // un rechargement ne rouvre pas la fenêtre
  void openDotationModal(match[1]);
}

document.addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("newFormBtn");
  if (!button) return;
  button.addEventListener("click", () => void openDotationModal());
  document.getElementById("emptyStateNewFormBtn")?.addEventListener("click", () => void openDotationModal("arrivee"));
  void getSessionInfo().then((user) => button.classList.toggle("d-none", !allowedDotationChoices(user).length));
  window.addEventListener("hashchange", openDotationFromHash);
  openDotationFromHash();
});
