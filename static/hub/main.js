import { renderOrganismosDirectory, renderPersonasDirectory, renderProveedoresDirectory } from "./directory.js";
import { renderHubHome } from "./home.js";
import { renderJutepExplorer } from "./jutep.js";
import { renderOrganismoProfile } from "./organismo.js";
import { openPdfSummaryModal } from "./pdf_modal.js";
import { renderPersonaProfile } from "./persona.js";
import { renderProveedorProfile } from "./proveedor.js";
import { parseHubRoute, routeToNavKey } from "./router.js";

function highlightHubNav(navKey) {
  document.querySelectorAll("[data-hub-nav]").forEach((el) => {
    el.classList.toggle("is-active", el.dataset.hubNav === navKey);
  });
  if (navKey) {
    document.querySelectorAll("[data-view]").forEach((el) => el.classList.remove("is-active"));
    document.querySelectorAll(".view-pane").forEach((p) => {
      p.classList.toggle("is-active", p.id === "view-hub");
    });
    const moreBtn = document.querySelector("#btn-topbar-more");
    if (moreBtn) moreBtn.classList.remove("is-active");
    const newBtn = document.querySelector("#btn-topbar-new");
    if (newBtn) newBtn.hidden = true;
  }
}

function clearHubNav() {
  document.querySelectorAll("[data-hub-nav]").forEach((el) => el.classList.remove("is-active"));
}

async function renderCurrentRoute(pushPath = null) {
  const container = document.querySelector("#view-hub");
  if (!container) return;
  if (pushPath !== null && pushPath !== window.location.pathname) {
    window.history.pushState({}, "", pushPath);
  }
  const route = parseHubRoute(window.location.pathname) || { name: "home" };
  highlightHubNav(routeToNavKey(route));
  container.scrollTop = 0;

  if (route.name === "home") {
    await renderHubHome(container, navigate);
  } else if (route.name === "organismos") {
    await renderOrganismosDirectory(container);
  } else if (route.name === "organismo") {
    await renderOrganismoProfile(container, route.slug);
  } else if (route.name === "proveedores") {
    await renderProveedoresDirectory(container);
  } else if (route.name === "proveedor") {
    await renderProveedorProfile(container, route.rut);
  } else if (route.name === "personas") {
    await renderPersonasDirectory(container);
  } else if (route.name === "persona") {
    await renderPersonaProfile(container, route.slug);
  } else if (route.name === "jutep") {
    await renderJutepExplorer(container);
  }
}

export function navigate(path) {
  // Close legacy drawer/menus if open
  const drawerBackdrop = document.querySelector("#drawer-backdrop");
  if (drawerBackdrop && !drawerBackdrop.hidden) drawerBackdrop.click();
  const moreMenu = document.querySelector("#topbar-more-menu");
  if (moreMenu && !moreMenu.hidden) {
    moreMenu.hidden = true;
    document.querySelector("#btn-topbar-more")?.setAttribute("aria-expanded", "false");
  }
  renderCurrentRoute(path);
}

function initHub() {
  const hubPane = document.querySelector("#view-hub");
  if (!hubPane) return;

  // Global delegated link interception for Hub routes
  document.addEventListener("click", (e) => {
    const link = e.target.closest?.("[data-hub-link]");
    if (link) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      const href = link.getAttribute("href");
      if (href && href.startsWith("/")) {
        e.preventDefault();
        navigate(href);
      }
      return;
    }

    const navBtn = e.target.closest?.("[data-hub-nav]");
    if (navBtn) {
      e.preventDefault();
      const target = navBtn.dataset.hubPath || "/";
      navigate(target);
      return;
    }

    const pdfBtn = e.target.closest?.("[data-hub-pdf-url]");
    if (pdfBtn) {
      e.preventDefault();
      openPdfSummaryModal({
        url: pdfBtn.dataset.hubPdfUrl || "",
        title: pdfBtn.dataset.hubPdfTitle || "Documento oficial",
        context: pdfBtn.dataset.hubPdfContext || "",
      });
      return;
    }

    const askBtn = e.target.closest?.("[data-hub-ask]");
    if (askBtn) {
      e.preventDefault();
      const q = askBtn.dataset.hubAsk || "";
      clearHubNav();
      if (typeof window.__ucSwitchView === "function") {
        window.__ucSwitchView("asistente");
      }
      const promptEl = document.querySelector("#prompt-input");
      if (promptEl && q) {
        promptEl.value = q;
        promptEl.dispatchEvent(new Event("input", { bubbles: true }));
        promptEl.focus();
      }
    }
  });

  window.addEventListener("popstate", () => {
    const route = parseHubRoute(window.location.pathname);
    if (route) renderCurrentRoute(null);
  });

  window.addEventListener("uc:view-change", (ev) => {
    const v = ev?.detail?.view;
    if (v && v !== "hub") {
      clearHubNav();
    }
  });

  window.__ucHub = {
    navigate,
    goHome: () => navigate("/"),
  };

  renderCurrentRoute(null);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initHub);
} else {
  initHub();
}
