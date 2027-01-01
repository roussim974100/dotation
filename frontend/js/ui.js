// ── CSRF token global ─────────────────────────────────────────────────────
// Chargé une fois par page, partagé par tous les modules (storage.js, admin.js…)
let _csrfTokenCache = null;

async function getCsrfToken() {
  if (_csrfTokenCache) return _csrfTokenCache;
  try {
    const res = await fetch("/api/csrf-token", { credentials: "same-origin", cache: "no-store" });
    const data = await res.json();
    _csrfTokenCache = data.token || "";
  } catch (_) {
    _csrfTokenCache = "";
  }
  return _csrfTokenCache;
}

function invalidateCsrfToken() {
  _csrfTokenCache = null;
}
// ─────────────────────────────────────────────────────────────────────────

function initBackToTop() {
  if (!document.body.classList.contains("app-shell")) {
    return;
  }

  const button = document.createElement("button");
  button.type = "button";
  button.className = "back-to-top";
  button.id = "backToTopBtn";
  button.textContent = "Haut";
  button.setAttribute("aria-label", "Revenir en haut de la page");
  document.body.appendChild(button);

  const toggleVisibility = () => {
    button.classList.toggle("is-visible", window.scrollY > 320);
  };

  button.addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  const updateButtonPosition = () => {
    const baseOffset = window.innerWidth <= 767.98 ? 12 : 16;
    const actionBars = Array.from(document.querySelectorAll(".action-bar"));
    const extraOffset = actionBars.reduce((maxOffset, bar) => {
      const rect = bar.getBoundingClientRect();
      const overlap = Math.max(0, window.innerHeight - rect.top);
      return Math.max(maxOffset, overlap > 0 ? overlap + 12 : 0);
    }, 0);
    button.style.bottom = `${baseOffset + extraOffset}px`;
  };

  const handleViewportChange = () => {
    toggleVisibility();
    updateButtonPosition();
  };

  window.addEventListener("scroll", handleViewportChange, { passive: true });
  window.addEventListener("resize", updateButtonPosition);
  toggleVisibility();
  updateButtonPosition();
}

function initContextualHelpLinks() {
  const currentRelativeUrl = `${window.location.pathname.split("/").pop() || "index.html"}${window.location.search || ""}${window.location.hash || ""}`;

  document.querySelectorAll("a[data-help-page]").forEach((link) => {
    const page = link.dataset.helpPage;
    if (!page) {
      return;
    }

    const targetUrl = new URL(link.getAttribute("href") || "help.html", window.location.href);
    targetUrl.searchParams.set("page", page);
    targetUrl.searchParams.set("return", currentRelativeUrl);
    link.setAttribute("href", `${targetUrl.pathname}${targetUrl.search}`);
  });
}

function repairMojibakeText(value) {
  const text = String(value || "");
  const mojibakeMarkers = ["Ã", "Â", "ï¿½", "�"];
  if (!mojibakeMarkers.some((marker) => text.includes(marker))) {
    return text;
  }

  const tryDecode = (input) => {
    try {
      const bytes = Uint8Array.from([...input].map((character) => character.charCodeAt(0) & 0xff));
      return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch (error) {
      return input;
    }
  };

  let repaired = text;
  for (let index = 0; index < 3; index += 1) {
    const candidate = tryDecode(repaired);
    if (candidate === repaired) {
      break;
    }
    repaired = candidate;
    if (!mojibakeMarkers.some((marker) => repaired.includes(marker))) {
      break;
    }
  }
  return repaired;
}

function repairMojibakeInNode(root) {
  if (!root) {
    return;
  }

  if (root.nodeType === Node.TEXT_NODE) {
    const repaired = repairMojibakeText(root.textContent);
    if (repaired !== root.textContent) {
      root.textContent = repaired;
    }
    return;
  }

  if (root.nodeType !== Node.ELEMENT_NODE) {
    return;
  }

  ["placeholder", "title", "aria-label", "value"].forEach((attribute) => {
    if (root.hasAttribute(attribute)) {
      const repaired = repairMojibakeText(root.getAttribute(attribute));
      if (repaired !== root.getAttribute(attribute)) {
        root.setAttribute(attribute, repaired);
      }
    }
  });

  for (const child of root.childNodes) {
    repairMojibakeInNode(child);
  }
}

function initMojibakeRepair() {
  document.title = repairMojibakeText(document.title);
  repairMojibakeInNode(document.body);

  const observer = new MutationObserver((mutations) => {
    mutations.forEach((mutation) => {
      if (mutation.type === "characterData") {
        repairMojibakeInNode(mutation.target);
      }
      mutation.addedNodes.forEach((node) => repairMojibakeInNode(node));
    });
  });

  observer.observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true
  });
}

let workflowDialogResolver = null;
let signatureValidityDialogResolver = null;

function ensureWorkflowDialog() {
  let overlay = document.getElementById("workflowDialog");
  if (overlay) {
    return overlay;
  }

  overlay = document.createElement("div");
  overlay.id = "workflowDialog";
  overlay.className = "workflow-dialog is-hidden";
  overlay.setAttribute("aria-hidden", "true");
  overlay.innerHTML = `
    <div class="workflow-dialog__backdrop" data-workflow-close="backdrop"></div>
    <div class="workflow-dialog__panel" role="dialog" aria-modal="true" aria-labelledby="workflowDialogTitle">
      <div class="workflow-dialog__header">
        <div class="workflow-dialog__spinner" id="workflowDialogSpinner" aria-hidden="true"></div>
        <div>
          <strong id="workflowDialogTitle">Traitement en cours</strong>
          <p id="workflowDialogText"></p>
        </div>
      </div>
      <ul id="workflowDialogSteps" class="workflow-dialog__list"></ul>
      <div id="workflowDialogActions" class="workflow-dialog__actions d-none">
        <button type="button" class="btn btn-outline-secondary d-none" id="workflowDialogSecondaryBtn"></button>
        <button type="button" class="btn btn-primary" id="workflowDialogConfirmBtn">OK</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);

  overlay.querySelector("#workflowDialogConfirmBtn")?.addEventListener("click", () => {
    const resolver = workflowDialogResolver;
    closeWorkflowDialog();
    if (resolver) {
      resolver("confirm");
    }
  });

  overlay.querySelector("#workflowDialogSecondaryBtn")?.addEventListener("click", () => {
    const resolver = workflowDialogResolver;
    closeWorkflowDialog();
    if (resolver) {
      resolver("secondary");
    }
  });

  overlay.querySelector("[data-workflow-close='backdrop']")?.addEventListener("click", () => {
    if (!workflowDialogResolver) {
      return;
    }
    const resolver = workflowDialogResolver;
    closeWorkflowDialog();
    resolver("secondary");
  });

  return overlay;
}

function getWorkflowStepStateLabel(status) {
  if (status === "active") {
    return "En cours";
  }
  if (status === "done") {
    return "Terminé";
  }
  if (status === "error") {
    // Utilise uniquement pour les ressources pas encore completement renseignees (le dossier reste modifiable,
    // ce n'est jamais un blocage reel) : "Erreur" etait inutilement alarmant pour une simple information.
    return "À compléter";
  }
  return "À traiter";
}

function renderWorkflowDialog(options = {}) {
  const overlay = ensureWorkflowDialog();
  const titleNode = overlay.querySelector("#workflowDialogTitle");
  const textNode = overlay.querySelector("#workflowDialogText");
  const spinnerNode = overlay.querySelector("#workflowDialogSpinner");
  const stepsNode = overlay.querySelector("#workflowDialogSteps");
  const actionsNode = overlay.querySelector("#workflowDialogActions");
  const confirmNode = overlay.querySelector("#workflowDialogConfirmBtn");
  const secondaryNode = overlay.querySelector("#workflowDialogSecondaryBtn");
  const steps = Array.isArray(options.steps) ? options.steps : [];

  workflowDialogResolver = typeof options.onResolve === "function" ? options.onResolve : workflowDialogResolver;

  titleNode.textContent = options.title || "Traitement en cours";
  textNode.textContent = options.text || "";
  spinnerNode.classList.toggle("d-none", Boolean(options.hideSpinner));
  stepsNode.innerHTML = steps.map((step) => `
    <li class="workflow-dialog__item is-${step.status || "pending"}">
      <span class="workflow-dialog__bullet" aria-hidden="true"></span>
      <div class="workflow-dialog__content">
        <span class="workflow-dialog__label">${repairMojibakeText(step.label || "")}</span>
        <span class="workflow-dialog__state">${getWorkflowStepStateLabel(step.status || "pending")}</span>
      </div>
    </li>
  `).join("");

  const showConfirm = Boolean(options.showConfirm);
  const showSecondary = Boolean(options.secondaryLabel);
  actionsNode.classList.toggle("d-none", !showConfirm && !showSecondary);
  confirmNode.classList.toggle("d-none", !showConfirm);
  confirmNode.className = `btn ${options.confirmClass || "btn-primary"}`;
  confirmNode.textContent = options.confirmLabel || "OK";
  secondaryNode.classList.toggle("d-none", !showSecondary);
  secondaryNode.textContent = options.secondaryLabel || "";

  overlay.classList.remove("is-hidden");
  overlay.setAttribute("aria-hidden", "false");
}

function closeWorkflowDialog() {
  const overlay = document.getElementById("workflowDialog");
  if (!overlay) {
    return;
  }
  overlay.classList.add("is-hidden");
  overlay.setAttribute("aria-hidden", "true");
  workflowDialogResolver = null;
}

function showWorkflowDialog(options = {}) {
  workflowDialogResolver = null;
  renderWorkflowDialog(options);
}

function askWorkflowDialog(options = {}) {
  return new Promise((resolve) => {
    workflowDialogResolver = resolve;
    renderWorkflowDialog(options);
  });
}

function ensureSignatureValidityDialog() {
  let overlay = document.getElementById("signatureValidityDialog");
  if (overlay) {
    return overlay;
  }

  overlay = document.createElement("div");
  overlay.id = "signatureValidityDialog";
  overlay.className = "workflow-dialog is-hidden";
  overlay.setAttribute("aria-hidden", "true");
  overlay.innerHTML = `
    <div class="workflow-dialog__backdrop" data-signature-validity-close="backdrop"></div>
    <div class="workflow-dialog__panel signature-validity-dialog__panel" role="dialog" aria-modal="true" aria-labelledby="signatureValidityDialogTitle">
      <div class="workflow-dialog__header">
        <div class="workflow-dialog__spinner d-none" aria-hidden="true"></div>
        <div>
          <strong id="signatureValidityDialogTitle">Validité du lien</strong>
          <p id="signatureValidityDialogText"></p>
        </div>
      </div>
      <div class="signature-validity-dialog__body">
        <label class="form-label" for="signatureValidityDaysInput">Durée de validité</label>
        <div class="signature-validity-dialog__row">
          <input class="form-control" id="signatureValidityDaysInput" type="number" min="1" max="30" step="1" value="7">
          <span class="signature-validity-dialog__suffix">jours</span>
        </div>
        <p class="signature-validity-dialog__hint">Choisissez une durée comprise entre 1 et 30 jours.</p>
        <p class="signature-validity-dialog__error d-none" id="signatureValidityDialogError"></p>
      </div>
      <div class="workflow-dialog__actions">
        <button type="button" class="btn btn-outline-secondary" id="signatureValidityDialogCancelBtn">Annuler</button>
        <button type="button" class="btn btn-primary" id="signatureValidityDialogConfirmBtn">Continuer</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);

  const resolveAndClose = (value) => {
    const resolver = signatureValidityDialogResolver;
    closeSignatureValidityDialog();
    if (resolver) {
      resolver(value);
    }
  };

  overlay.querySelector("#signatureValidityDialogCancelBtn")?.addEventListener("click", () => {
    resolveAndClose(null);
  });

  overlay.querySelector("#signatureValidityDialogConfirmBtn")?.addEventListener("click", () => {
    const input = overlay.querySelector("#signatureValidityDaysInput");
    const errorNode = overlay.querySelector("#signatureValidityDialogError");
    const rawValue = Number.parseInt(input?.value || "7", 10);
    const sanitized = Number.isFinite(rawValue) ? rawValue : NaN;
    if (!Number.isFinite(sanitized) || sanitized < 1 || sanitized > 30) {
      errorNode.textContent = "Veuillez saisir une durée valide entre 1 et 30 jours.";
      errorNode.classList.remove("d-none");
      input?.focus();
      return;
    }
    errorNode.classList.add("d-none");
    resolveAndClose(sanitized);
  });

  overlay.querySelector("[data-signature-validity-close='backdrop']")?.addEventListener("click", () => {
    resolveAndClose(null);
  });

  overlay.querySelector("#signatureValidityDaysInput")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      overlay.querySelector("#signatureValidityDialogConfirmBtn")?.click();
    }
  });

  return overlay;
}

function closeSignatureValidityDialog() {
  const overlay = document.getElementById("signatureValidityDialog");
  if (!overlay) {
    return;
  }
  overlay.classList.add("is-hidden");
  overlay.setAttribute("aria-hidden", "true");
  signatureValidityDialogResolver = null;
}

function askSignatureValidityDialog(options = {}) {
  return new Promise((resolve) => {
    const overlay = ensureSignatureValidityDialog();
    signatureValidityDialogResolver = resolve;

    const titleNode = overlay.querySelector("#signatureValidityDialogTitle");
    const textNode = overlay.querySelector("#signatureValidityDialogText");
    const inputNode = overlay.querySelector("#signatureValidityDaysInput");
    const errorNode = overlay.querySelector("#signatureValidityDialogError");
    const confirmNode = overlay.querySelector("#signatureValidityDialogConfirmBtn");

    titleNode.textContent = options.title || "Validité du lien";
    textNode.textContent = options.text || "Définissez la durée de validité du lien de signature à distance.";
    inputNode.value = String(options.defaultValue || 7);
    inputNode.min = "1";
    inputNode.max = String(options.maxDays || 30);
    errorNode.textContent = "";
    errorNode.classList.add("d-none");
    confirmNode.textContent = options.confirmLabel || "Continuer";

    overlay.classList.remove("is-hidden");
    overlay.setAttribute("aria-hidden", "false");
    window.setTimeout(() => inputNode.focus(), 0);
  });
}

function createConfettiPiece(index) {
  const piece = document.createElement("span");
  piece.className = "completion-celebration__piece";
  piece.style.left = `${Math.random() * 100}%`;
  piece.style.animationDelay = `${(index % 12) * 0.06}s`;
  piece.style.animationDuration = `${2 + Math.random() * 1.4}s`;
  piece.style.background = ["#0f5b8d", "#d9a441", "#64a7d9", "#1f8f59"][index % 4];
  piece.style.transform = `translateY(-12vh) rotate(${Math.random() * 180}deg)`;
  return piece;
}

function playConfettiCelebration() {
  return new Promise((resolve) => {
    const layer = document.createElement("div");
    layer.className = "completion-celebration completion-celebration--confetti";
    for (let index = 0; index < 42; index += 1) {
      layer.appendChild(createConfettiPiece(index));
    }
    document.body.appendChild(layer);
    window.setTimeout(() => {
      layer.remove();
      resolve();
    }, 2600);
  });
}

function playBoatDepartureCelebration() {
  return new Promise((resolve) => {
    const layer = document.createElement("div");
    layer.className = "completion-celebration completion-celebration--boat";
    layer.innerHTML = `
      <div class="boat-departure">
        <div class="boat-departure__waves"></div>
        <div class="boat-departure__boat">
          <span class="boat-departure__flag" aria-hidden="true"></span>
          <span class="boat-departure__cabin" aria-hidden="true"></span>
          <span class="boat-departure__hull" aria-hidden="true"></span>
        </div>
      </div>
    `;
    document.body.appendChild(layer);
    window.setTimeout(() => {
      layer.remove();
      resolve();
    }, 2800);
  });
}

function playCompletionCelebration(kind) {
  if (kind === "boat") {
    return playBoatDepartureCelebration();
  }
  return playConfettiCelebration();
}

// ── Toasts ────────────────────────────────────────────────────────────────
// Remplace window.alert() pour les retours utilisateur non bloquants.
// Usage : showToast("Message", "success" | "error" | "warning" | "info", durationMs)

function _getToastStack() {
  let stack = document.getElementById("toastStack");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "toastStack";
    stack.className = "toast-stack";
    stack.setAttribute("aria-live", "polite");
    stack.setAttribute("aria-atomic", "false");
    document.body.appendChild(stack);
  }
  return stack;
}

function showToast(message, type, duration, action) {
  const _type = type || "info";
  const _duration = typeof duration === "number" ? duration : 4000;
  const icons = { success: "✓", error: "✕", warning: "⚠", info: "ℹ" };

  const stack = _getToastStack();
  const toast = document.createElement("div");
  toast.className = `toast toast--${_type}`;
  toast.setAttribute("role", "status");

  const icon = document.createElement("i");
  icon.className = "toast__icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = icons[_type] || icons.info;

  const msg = document.createElement("span");
  msg.className = "toast__msg";
  msg.textContent = String(message || "");

  const closeBtn = document.createElement("button");
  closeBtn.className = "toast__close";
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", "Fermer");
  closeBtn.textContent = "×";

  const dismiss = () => {
    if (toast.classList.contains("is-dismissing")) return;
    toast.classList.add("is-dismissing");
    toast.addEventListener("animationend", () => toast.remove(), { once: true });
  };

  if (action && action.label && typeof action.onClick === "function") {
    const actionBtn = document.createElement("button");
    actionBtn.className = "toast__action";
    actionBtn.type = "button";
    actionBtn.textContent = action.label;
    actionBtn.addEventListener("click", () => {
      dismiss();
      action.onClick();
    });
    toast.append(icon, msg, actionBtn, closeBtn);
  } else {
    toast.append(icon, msg, closeBtn);
  }

  closeBtn.addEventListener("click", dismiss);
  stack.appendChild(toast);

  if (_duration > 0) {
    setTimeout(dismiss, _duration);
  }
}

// ── Confirm dialog ────────────────────────────────────────────────────────
// Remplace window.confirm() — retourne une Promise<boolean>.
// Usage : const ok = await askConfirm("Supprimer ?", { confirmLabel: "Supprimer", confirmClass: "btn-danger" })

function askConfirm(message, options) {
  const opts = options || {};
  return askWorkflowDialog({
    title: opts.title || "Confirmation",
    text: message,
    hideSpinner: true,
    showConfirm: true,
    confirmLabel: opts.confirmLabel || "Confirmer",
    confirmClass: opts.confirmClass || "btn-primary",
    secondaryLabel: opts.cancelLabel || "Annuler",
  }).then(function(result) { return result === "confirm"; });
}

// ─────────────────────────────────────────────────────────────────────────────

window.repairMojibakeText = repairMojibakeText;
window.repairMojibakeInNode = repairMojibakeInNode;
window.showWorkflowDialog = showWorkflowDialog;
window.askWorkflowDialog = askWorkflowDialog;
window.closeWorkflowDialog = closeWorkflowDialog;
window.playCompletionCelebration = playCompletionCelebration;
window.showToast = showToast;
window.askConfirm = askConfirm;

// ───────────────────────────────────────────────────────
// Menu utilisateur : dark mode toggle, changement mdp
// ───────────────────────────────────────────────────────

const DARK_MODE_KEY = "userDarkModePreference";

function isDarkModeActive() {
  return document.documentElement.dataset.colorMode === "dark";
}

function updateDarkModeLabel() {
  const btn = document.getElementById("darkModeToggle");
  if (btn) {
    btn.textContent = isDarkModeActive() ? "\u2600 Mode clair" : "\u263E Mode sombre";
  }
}

function toggleDarkMode() {
  const next = isDarkModeActive() ? "light" : "dark";
  localStorage.setItem(DARK_MODE_KEY, next);
  if (typeof applyBrandingTheme === "function") {
    applyBrandingTheme(window.APP_BRANDING || {});
  }
  updateDarkModeLabel();
}

// Menu du compte : UNE seule definition, generee sur toutes les pages (le HTML statique des pages n'est plus qu'un repli).
// Ordre fixe : identite, « espaces » autorises par les droits (ajoutes apres /api/session), compte, aide, deconnexion.
function buildUserMenuPanel(menu) {
  const panel = menu.querySelector(".user-menu__panel");
  if (!panel) {
    return;
  }
  const onAccount = window.location.pathname.endsWith("account.html") ? ' aria-current="page"' : "";
  panel.innerHTML = `
    <div class="user-menu__header">
      <span class="user-menu__name" id="userMenuName"></span>
      <span class="user-menu__role" id="userMenuRole"></span>
    </div>
    <div id="userMenuSpaces" class="d-none"><div class="user-menu__sep"></div></div>
    <a class="user-menu__item" id="accountLink" href="account.html"${onAccount}>Mon profil</a>
    <a class="user-menu__item" id="tasksLink" href="tasks.html"${window.location.pathname.endsWith("tasks.html") ? ' aria-current="page"' : ""}>Mes tâches</a>
    <button class="user-menu__item" type="button" id="darkModeToggle">Mode sombre</button>
    <button class="user-menu__item" type="button" id="changePasswordBtn">Changer le mot de passe</button>
    <a class="user-menu__item" data-help-page="dashboard" href="help.html?page=dashboard">Aide générale</a>
    <div class="user-menu__sep"></div>
    <a class="user-menu__item user-menu__item--danger" href="/logout">Déconnexion</a>`;
}

// Bouton « Accueil » : même place et même aspect sur toutes les pages sauf l'accueil (le lien du HTML, présent sur certaines
// pages, est repris ; absent, il est créé). Le logo ramène aussi à l'accueil, mais rien ne l'indique.
function initHomeLink(actions) {
  if (/^\/(index\.html)?$/.test(window.location.pathname)) {
    return;
  }
  let link = [...actions.children].find((node) => node.matches('a[href="index.html"]') && node.textContent.trim() === "Accueil");
  if (!link) {
    link = document.createElement("a");
    link.className = "btn btn-outline-light";
    link.href = "index.html";
  }
  link.innerHTML = '<span aria-hidden="true">🏠</span> Accueil';
  link.dataset.homeButton = "";
  actions.insertBefore(link, actions.firstElementChild);
}

function initUserMenu() {
  const menu = document.getElementById("userMenu");
  if (!menu) {
    return;
  }
  buildUserMenuPanel(menu);
  initHomeLink(menu.parentNode);

  // Fermer le menu au clic externe
  document.addEventListener("click", (e) => {
    if (menu.open && !menu.contains(e.target)) {
      menu.open = false;
    }
  });

  // Dark mode toggle
  const darkBtn = document.getElementById("darkModeToggle");
  if (darkBtn) {
    darkBtn.addEventListener("click", (e) => {
      e.preventDefault();
      toggleDarkMode();
    });
  }

  // Changement de mot de passe
  const pwdBtn = document.getElementById("changePasswordBtn");
  if (pwdBtn) {
    pwdBtn.addEventListener("click", (e) => {
      e.preventDefault();
      menu.open = false;
      openPasswordChangeModal();
    });
  }

  // Mettre à jour le label du toggle
  updateDarkModeLabel();

  // Observer data-color-mode pour garder le label synchronisé
  const observer = new MutationObserver(() => updateDarkModeLabel());
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-color-mode"] });

  // Injecter l'identité utilisateur
  populateUserMenuIdentity();
}

// Entrees de menu reservees a un droit precis, distinctes de "Administration".
// Ajouter une entree ici suffit : le menu est genere sur toutes les pages.
const USER_MENU_FEATURE_LINKS = [
  {
    id: "parcLink",
    label: "Parc matériel",
    navHint: "Historique des objets",
    href: "parc.html",
    isAllowed: (user) => (user.permissions || []).includes("forms.read_list") || (user.permissions || []).includes("*")
  },
  {
    id: "dbLink",
    label: "Base de données",
    navHint: "Sauvegarde et restauration",
    href: "admin-db.html",
    isAllowed: (user) => Boolean(user.db_manage) || (user.permissions || []).includes("*") || (user.permissions || []).includes("db.manage")
  }
];

// Espaces du menu du compte, dans l'ordre d'affichage.
const USER_MENU_SPACES = [
  {
    id: "adminLink", label: "Administration", href: "admin.html",
    isAllowed: (user) => (user.permissions || []).includes("users.manage") || (user.permissions || []).includes("*")
  },
  { id: "execDashboardLink", label: "Synthèse", href: "executive-dashboard.html", isAllowed: (user) => Boolean(user.groups?.includes("direction") || user.is_admin) },
  ...USER_MENU_FEATURE_LINKS
];

function renderUserMenuFeatureLinks(user) {
  // Meme entree dans la navigation laterale des pages d'administration.
  document.querySelectorAll(".admin-nav:not([data-managed])").forEach((nav) => {
    USER_MENU_FEATURE_LINKS.forEach((link) => {
      if (nav.querySelector(`[href="${link.href}"]`) || !link.isAllowed(user)) return;
      const item = document.createElement("a");
      item.className = "admin-nav__link";
      item.href = link.href;
      item.dataset.featureNav = link.id;
      item.innerHTML = `<span>${link.label}</span><small>${link.navHint || ""}</small>`;
      if (window.location.pathname.endsWith(link.href)) item.setAttribute("aria-current", "page");
      nav.appendChild(item);
    });
  });
  const spaces = document.getElementById("userMenuSpaces");
  if (!spaces) return;
  let shown = 0;
  USER_MENU_SPACES.forEach((link) => {
    if (document.getElementById(link.id) || !link.isAllowed(user)) return;
    const item = document.createElement("a");
    item.id = link.id;
    item.className = "user-menu__item user-menu__item--feature";
    item.href = link.href;
    item.textContent = link.label;
    if (window.location.pathname.endsWith(link.href)) item.setAttribute("aria-current", "page");
    spaces.insertBefore(item, spaces.querySelector(".user-menu__sep"));
    shown += 1;
  });
  spaces.classList.toggle("d-none", shown === 0);
}

async function populateUserMenuIdentity() {
  try {
    const response = await fetch("/api/session", { credentials: "same-origin", cache: "no-store" });
    if (!response.ok) {
      return;
    }
    const user = await response.json();
    const nameEl = document.getElementById("userMenuName");
    const roleEl = document.getElementById("userMenuRole");
    const btnEl = document.getElementById("userMenuBtn");
    const fullName = `${user.first_name || ""} ${user.last_name || ""}`.trim();
    if (nameEl) nameEl.textContent = fullName || user.username || "";
    if (roleEl) roleEl.textContent = user.is_admin ? "Administrateur" : (user.groups || []).join(", ") || "Utilisateur";
    if (btnEl) btnEl.childNodes[0].textContent = user.username || "Mon compte";

    renderUserMenuFeatureLinks(user);
    initReleaseNotes();
  } catch (_) {
    // silently ignore
  }
}

// ─── Modale changement de mot de passe ─────────────

// forced = true : compte au mot de passe d'origine (admin/admin) ; la fenêtre ne se ferme pas tant que le mot de passe
// n'est pas changé (ni Annuler, ni Échap, ni clic à côté). Le serveur refuse de toute façon le reste (403).
function openPasswordChangeModal({ forced = false } = {}) {
  if (document.getElementById("passwordChangeModal")) {
    return;
  }
  const backdrop = document.createElement("div");
  backdrop.id = "passwordChangeModal";
  backdrop.className = "password-change-modal__backdrop";
  backdrop.dataset.forced = forced ? "1" : "";
  backdrop.innerHTML = `
    <div class="password-change-modal__dialog" role="dialog" aria-modal="true" aria-labelledby="pwdTitle">
      <h3 id="pwdTitle">${forced ? "Choisissez votre mot de passe" : "Changer le mot de passe"}</h3>
      ${forced ? '<p class="alert alert-warning" style="font-size:0.88rem;">Votre mot de passe est celui d’origine ou a été défini par un administrateur : il n’est donc pas confidentiel. Choisissez-en un nouveau avant de continuer.</p>' : ""}
      <div style="display:grid;gap:0.85rem;">
        <div>
          <label class="form-label" for="pwdCurrent">Mot de passe actuel</label>
          <input class="form-control" type="password" id="pwdCurrent" autocomplete="current-password">
        </div>
        <div>
          <label class="form-label" for="pwdNew">Nouveau mot de passe</label>
          <input class="form-control" type="password" id="pwdNew" autocomplete="new-password">
        </div>
        <div>
          <label class="form-label" for="pwdConfirm">Confirmer le nouveau mot de passe</label>
          <input class="form-control" type="password" id="pwdConfirm" autocomplete="new-password">
        </div>
        <p style="margin:0;font-size:0.82rem;color:var(--muted);">12 caractères minimum, majuscule, minuscule, chiffre et caractère spécial.</p>
      </div>
      <div id="pwdFeedback"></div>
      <div class="password-change-modal__actions">
        ${forced ? "" : '<button class="btn btn-outline-secondary" type="button" id="pwdCancelBtn">Annuler</button>'}
        <button class="btn btn-primary" type="button" id="pwdSubmitBtn">Valider</button>
      </div>
    </div>`;
  document.body.appendChild(backdrop);

  // Fermer au clic sur backdrop
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop && !forced) {
      closePasswordChangeModal();
    }
  });

  document.getElementById("pwdCancelBtn")?.addEventListener("click", closePasswordChangeModal);
  document.getElementById("pwdSubmitBtn").addEventListener("click", submitPasswordChange);

  // Fermer avec Escape
  backdrop._escHandler = (e) => {
    if (e.key === "Escape" && !forced) {
      closePasswordChangeModal();
    }
  };
  document.addEventListener("keydown", backdrop._escHandler);

  document.getElementById("pwdCurrent").focus();
}

function closePasswordChangeModal() {
  const modal = document.getElementById("passwordChangeModal");
  if (modal) {
    if (modal._escHandler) {
      document.removeEventListener("keydown", modal._escHandler);
    }
    modal.remove();
  }
}

const PASSWORD_ERROR_MESSAGES = {
  missing_fields: "Veuillez remplir tous les champs.",
  invalid_current_password: "Le mot de passe actuel est incorrect.",
  password_too_short: "Le nouveau mot de passe est trop court (12 caractères minimum).",
  password_missing_upper: "Le mot de passe doit contenir au moins une majuscule.",
  password_missing_lower: "Le mot de passe doit contenir au moins une minuscule.",
  password_missing_digit: "Le mot de passe doit contenir au moins un chiffre.",
  password_missing_special: "Le mot de passe doit contenir au moins un caractère spécial.",
  password_unchanged: "Le nouveau mot de passe doit être différent de l'actuel.",
};

// ─── Session terminée ailleurs ─────────────────────
// Le serveur refuse une session dont le mot de passe a changé, dont le compte est désactivé ou qui a expiré (401). Une page
// déjà ouverte ne le sait qu'à sa prochaine requête : on renvoie vers la connexion dès qu'une requête reçoit ce 401, et on
// contrôle la session au retour sur l'onglet puis chaque minute. Ce contrôle ne prolonge pas la session (X-Session-Check).
const SESSION_CHECK_INTERVAL_MS = 60 * 1000;
let sessionRedirectStarted = false;

function redirectToLoginAfterSessionEnd() {
  if (sessionRedirectStarted) {
    return;
  }
  sessionRedirectStarted = true;
  window.location.assign("/login?error=session");
}

function initSessionWatch() {
  if (!document.getElementById("userMenu") || window.__sessionWatchStarted) {
    return;  // pages publiques (signature, connexion) : pas de session à surveiller
  }
  window.__sessionWatchStarted = true;

  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const response = await nativeFetch(input, init);
    if (response.status === 401) {
      const url = new URL(typeof input === "string" ? input : (input.url || ""), window.location.origin);
      const isApi = url.origin === window.location.origin && url.pathname.startsWith("/api/");
      const isPublic = /^\/api\/(auth|signature|restitution-signature|adjustment-signature)\//.test(url.pathname);
      if (isApi && !isPublic) {
        redirectToLoginAfterSessionEnd();
      }
    }
    return response;
  };

  const check = () => {
    if (document.visibilityState === "hidden") {
      return;
    }
    window.fetch("/api/session", { credentials: "same-origin", headers: { "X-Session-Check": "1" } })
      .then((response) => (response.ok ? response.json() : null))
      .then((session) => {
        if (session && typeof session.notifications_count === "number") {
          updateNotificationBadge(session.notifications_count);  // même requête que le contrôle de session : pas de second sondage
        }
      })
      .catch(() => {});
  };
  document.addEventListener("visibilitychange", check);
  window.addEventListener("focus", check);
  window.setInterval(check, SESSION_CHECK_INTERVAL_MS);
}

// ─── Nouveautés (numéro de version du pied de page) ────
// Seulement pour une personne connectée (appelé après /api/session) : ailleurs, la version reste un simple texte. La fenêtre
// (js/release-notes.js) n'est chargée qu'au premier clic. Le point « non lu » est propre à ce navigateur.
const RELEASE_NOTES_SEEN_KEY = "releaseNotesSeenVersion";
let releaseNotesScriptPromise = null;

function loadReleaseNotesScript() {
  releaseNotesScriptPromise = releaseNotesScriptPromise || new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/js/release-notes.js?v=20270101a";
    script.onload = resolve;
    script.onerror = () => {
      releaseNotesScriptPromise = null;
      reject(new Error("release_notes_script"));
    };
    document.head.appendChild(script);
  });
  return releaseNotesScriptPromise;
}

function markReleaseNotesUnread() {
  let seen = "";
  try {
    seen = localStorage.getItem(RELEASE_NOTES_SEEN_KEY) || "";
  } catch (_) { /* stockage indisponible : le point reste affiché */ }
  const unread = seen !== APP_BUILD_VERSION;
  document.querySelectorAll(".app-footer__version").forEach((node) => {
    node.classList.toggle("has-unread", unread);
    node.title = unread ? "Nouveautés non lues" : "Voir les nouveautés";
  });
}

async function openReleaseNotes(opener) {
  try {
    await loadReleaseNotesScript();
    await window.AQuaiReleaseNotes.open(opener);
  } catch (_) {
    showToast("Les nouveautés ne sont pas disponibles pour le moment. Réessayez.", "error");
    return;
  }
  try {
    localStorage.setItem(RELEASE_NOTES_SEEN_KEY, APP_BUILD_VERSION);
  } catch (_) { /* voir markReleaseNotesUnread */ }
  markReleaseNotesUnread();
}

function initReleaseNotes() {
  // Même classe que le texte d'origine : branding.js continue d'y écrire la version.
  document.querySelectorAll("span.app-footer__version").forEach((text) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = text.className;
    button.textContent = text.textContent;
    button.setAttribute("aria-haspopup", "dialog");
    button.addEventListener("click", () => void openReleaseNotes(button));
    text.replaceWith(button);
  });
  document.querySelectorAll("[data-release-notes-open]").forEach((button) => {
    button.hidden = false;
    button.addEventListener("click", () => void openReleaseNotes(button));
  });
  markReleaseNotesUnread();
}

// ─── Notifications (cloche de l'en-tête) ──────────────
// Le compteur arrive avec /api/session (déjà contrôlé chaque minute, voir initSessionWatch) ; le panneau et ses fenêtres
// (js/notifications.js) ne sont chargés qu'au premier clic.
let notificationsScriptPromise = null;

function loadNotificationsScript() {
  if (window.AQuaiNotifications) {
    return Promise.resolve();
  }
  notificationsScriptPromise = notificationsScriptPromise || new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/js/notifications.js?v=20270101a";
    script.onload = resolve;
    script.onerror = () => {
      notificationsScriptPromise = null;
      reject(new Error("notifications_script"));
    };
    document.head.appendChild(script);
  });
  return notificationsScriptPromise;
}

function updateNotificationBadge(count) {
  const bell = document.getElementById("notificationBell");
  if (!bell) {
    return;
  }
  const n = Math.max(0, Number(count) || 0);
  const previous = Number(bell.dataset.count || 0);
  bell.dataset.count = String(n);
  const badge = bell.querySelector(".notification-bell__count");
  badge.textContent = n > 9 ? "9+" : String(n);
  badge.hidden = n === 0;
  bell.setAttribute("aria-label", n ? `Notifications, ${n} à traiter` : "Notifications, rien à faire");
  const live = document.getElementById("notificationLive");
  if (live && n > previous) {
    live.textContent = n === 1 ? "1 nouvelle tâche à traiter." : `${n} tâches à traiter.`;
  }
}

function initNotificationBell(count) {
  const menu = document.getElementById("userMenu");
  if (!menu || document.getElementById("notificationBell")) {
    return;
  }
  const bell = document.createElement("button");
  bell.type = "button";
  bell.id = "notificationBell";
  bell.className = "btn btn-outline-light notification-bell";
  bell.setAttribute("aria-haspopup", "dialog");
  bell.setAttribute("aria-expanded", "false");
  bell.setAttribute("aria-controls", "notificationPanel");
  bell.innerHTML = '<span aria-hidden="true">🔔</span><span class="notification-bell__count" hidden></span>';
  menu.parentNode.insertBefore(bell, menu);
  const live = document.createElement("div");
  live.id = "notificationLive";
  live.className = "visually-hidden";
  live.setAttribute("aria-live", "polite");
  menu.parentNode.insertBefore(live, menu);
  bell.addEventListener("click", () => {
    loadNotificationsScript().then(() => window.AQuaiNotifications.togglePanel()).catch(() => showToast("Impossible de charger les notifications.", "error"));
  });
  updateNotificationBadge(count);
  live.textContent = "";
}

// Compte au mot de passe d'origine : ouvre la fenêtre de changement obligatoire (voir /api/session, must_change_password).
async function initForcedPasswordChange() {
  if (!document.getElementById("userMenu")) {
    return;
  }
  try {
    const response = await fetch("/api/session", { credentials: "same-origin" });
    if (!response.ok) {
      return;
    }
    const session = await response.json();
    if (session && session.must_change_password) {
      openPasswordChangeModal({ forced: true });
    } else if (session) {
      initNotificationBell(session.notifications_count || 0);
    }
  } catch (_) {
    /* sans réponse du serveur, le serveur refuse de toute façon les actions du compte */
  }
}

async function submitPasswordChange() {
  const current = document.getElementById("pwdCurrent")?.value || "";
  const newPw = document.getElementById("pwdNew")?.value || "";
  const confirm = document.getElementById("pwdConfirm")?.value || "";
  const feedback = document.getElementById("pwdFeedback");
  const submitBtn = document.getElementById("pwdSubmitBtn");

  if (!current || !newPw || !confirm) {
    showPwdFeedback(feedback, "Veuillez remplir tous les champs.", true);
    return;
  }
  if (newPw !== confirm) {
    showPwdFeedback(feedback, "Les mots de passe ne correspondent pas.", true);
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = "En cours…";

  try {
    const csrfToken = await getCsrfToken();
    const response = await fetch("/api/me/password", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ current_password: current, new_password: newPw }),
    });
    const data = await response.json();
    if (response.ok) {
      showPwdFeedback(feedback, "Mot de passe modifié avec succès.", false);
      if (document.getElementById("passwordChangeModal")?.dataset.forced) {
        setTimeout(() => window.location.assign("/"), 1000);  // recharge la page avec un compte pleinement utilisable
      } else {
        setTimeout(closePasswordChangeModal, 1500);
      }
    } else {
      const msg = PASSWORD_ERROR_MESSAGES[data.error] || data.error || "Erreur inconnue.";
      showPwdFeedback(feedback, msg, true);
    }
  } catch (_) {
    showPwdFeedback(feedback, "Erreur de connexion au serveur.", true);
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Valider";
  }
}

function showPwdFeedback(el, msg, isError) {
  if (!el) {
    return;
  }
  el.textContent = msg;
  el.className = "password-change-modal__feedback " +
    (isError ? "password-change-modal__feedback--error" : "password-change-modal__feedback--success");
}

document.addEventListener("DOMContentLoaded", () => {
  initSessionWatch();
  initForcedPasswordChange();
  document.querySelectorAll("[data-back-btn]").forEach((btn) => {
    btn.addEventListener("click", () => window.history.back());
  });
  initBackToTop();
  initContextualHelpLinks();
  initMojibakeRepair();
  initUserMenu();
});



// Fil d'Ariane et indicateur "partie 1 / partie 2" des pages de restitution.
const RESTITUTION_STEPS = [
  { step: 1, label: "Dates de départ", href: (id) => `restitution-phase1.html?id=${encodeURIComponent(id)}` },
  { step: 2, label: "État du matériel", href: (id) => `restitution.html?id=${encodeURIComponent(id)}` }
];

function renderRestitutionSteps({ current, id, name, phase1Validated }) {
  const main = document.getElementById("main");
  if (!main || !id) return;
  let host = document.getElementById("restitutionSteps");
  if (!host) {
    host = document.createElement("div");
    host.id = "restitutionSteps";
    host.className = "restitution-steps no-print";
    main.prepend(host);
  }
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const steps = RESTITUTION_STEPS.map((item) => {
    const isCurrent = item.step === current;
    const reachable = item.step === 1 || phase1Validated;
    const inner = `<span class="restitution-steps__num">${item.step}</span> ${esc(item.label)}`;
    return `<li class="restitution-steps__item${isCurrent ? " is-current" : ""}">${isCurrent || !reachable
      ? `<span${isCurrent ? ' aria-current="step"' : ""}>${inner}</span>`
      : `<a href="${item.href(id)}">${inner}</a>`}</li>`;
  }).join("");
  host.innerHTML = `
    <nav class="restitution-steps__crumb" aria-label="Fil d'Ariane">
      <a href="restitutions-pending.html">Restitutions en cours</a> <span aria-hidden="true">›</span> <span>${esc(name)}</span>
    </nav>
    <ol class="restitution-steps__list" aria-label="Étapes de la restitution">${steps}</ol>`;
}


// Raccourcis clavier des pages de liste : "/" recherche, "n" gérer une dotation, "?" aide.
// Ignores dans un champ de saisie ou avec un modificateur (pour ne pas gener Ctrl+K ni la saisie).
const KEYBOARD_SHORTCUTS = [
  { key: "/", label: "Rechercher", run: () => document.getElementById("searchInput")?.focus() },
  {
    key: "n",
    label: "Gérer une dotation / nouvelle restitution",
    run: () => {
      const button = ["newFormBtn", "newRestitutionBtn"]
        .map((id) => document.getElementById(id))
        .find((el) => el && !el.classList.contains("d-none"));
      button?.click();
    }
  },
  {
    key: "?",
    label: "Afficher les raccourcis",
    run: () => {
      if (typeof showToast === "function") {
        showToast(KEYBOARD_SHORTCUTS.map((item) => `${item.key.toUpperCase()} : ${item.label}`).join(" · ") + " · Ctrl+K : Recherche globale", "info");
      }
    }
  }
];

document.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
  const target = event.target;
  if (target && (/^(INPUT|SELECT|TEXTAREA)$/.test(target.tagName) || target.isContentEditable)) return;
  // Pas de raccourci si le focus est sur un controle (bouton, lien, menu) ou si un dialogue est ouvert.
  if (target && target.closest && target.closest("button, a, summary, details[open], [role='dialog']")) return;
  if (document.querySelector(".password-generator-modal:not(.d-none), .modal.show")) return;
  const shortcut = KEYBOARD_SHORTCUTS.find((item) => item.key === event.key.toLowerCase());
  if (!shortcut) return;
  event.preventDefault();
  shortcut.run();
});
