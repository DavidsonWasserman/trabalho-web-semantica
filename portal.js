(() => {
  "use strict";

  const STORAGE_KEY = "ufrrj_semantic_mode";

  function normalizeText(value) {
    return (value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function prefersReducedMotion() {
    return (
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  function initSemanticMode() {
    const toggleBtn = document.getElementById("toggle-semantic-btn");
    const toolbar = document.getElementById("semantic-toolbar");
    if (!toggleBtn || !toolbar) return;

    const defaultOn = document.body.dataset.defaultSemantic === "true";
    let stored = null;
    try {
      stored = sessionStorage.getItem(STORAGE_KEY);
    } catch (_) {
      stored = null;
    }

    let isEnabled = stored !== null ? stored === "true" : defaultOn;

    function apply(enabled, persist) {
      isEnabled = Boolean(enabled);
      document.body.classList.toggle("semantic-mode", isEnabled);
      toolbar.hidden = !isEnabled;
      toggleBtn.setAttribute("aria-expanded", String(isEnabled));
      toggleBtn.setAttribute("aria-pressed", String(isEnabled));

      const labelEl = toggleBtn.querySelector(".semantic-label");
      if (labelEl) {
        labelEl.textContent = isEnabled
          ? "Modo Web Semântica: Ativo"
          : "Modo Web Semântica";
      }

      if (persist) {
        try {
          sessionStorage.setItem(STORAGE_KEY, String(isEnabled));
        } catch (_) {
          // Ignora ambientes sem sessionStorage
        }
      }
    }

    apply(isEnabled, false);

    toggleBtn.addEventListener("click", () => {
      apply(!isEnabled, true);
    });

    document.querySelectorAll("[data-enable-semantic]").forEach((trigger) => {
      trigger.addEventListener("click", (event) => {
        const targetId = trigger.getAttribute("data-enable-semantic");
        apply(true, true);
        if (targetId) {
          const targetEl = document.getElementById(targetId);
          if (targetEl) {
            event.preventDefault();
            targetEl.scrollIntoView({
              behavior: prefersReducedMotion() ? "auto" : "smooth",
              block: "start",
            });
          }
        }
      });
    });
  }

  function initDirectoryFilters() {
    const grid = document.getElementById("perfis-grid");
    if (!grid) return;

    const cards = Array.from(grid.querySelectorAll("[data-profile-card]"));
    const searchInput = document.getElementById("busca-perfis");
    const vinculoSelect = document.getElementById("filtro-vinculo");
    const tipoButtons = Array.from(document.querySelectorAll("[data-filter-tipo]"));
    const areaButtons = Array.from(document.querySelectorAll("[data-filter-area]"));
    const counterEl = document.getElementById("contador-perfis");
    const badgeEl = document.getElementById("filtro-ativo-badge");
    const emptyEl = document.getElementById("sem-resultados");
    const clearButtons = Array.from(
      document.querySelectorAll("#limpar-filtros, #limpar-filtros-topo")
    );

    const state = {
      q: "",
      tipo: "todos",
      vinculo: "",
      area: "",
    };

    const params = new URLSearchParams(window.location.search);
    const urlTipo = params.get("tipo");
    if (urlTipo === "docente" || urlTipo === "discente") {
      state.tipo = urlTipo;
    } else if (window.location.hash === "#docentes") {
      state.tipo = "docente";
    } else if (window.location.hash === "#discentes") {
      state.tipo = "discente";
    }

    const urlArea = params.get("area");
    if (urlArea && areaButtons.some((b) => b.dataset.filterArea === urlArea)) {
      state.area = urlArea;
    }

    const urlVinculo = params.get("vinculo");
    if (
      urlVinculo &&
      vinculoSelect &&
      Array.from(vinculoSelect.options).some((o) => o.value === urlVinculo)
    ) {
      state.vinculo = urlVinculo;
    }

    const urlQuery = params.get("q");
    if (urlQuery) {
      state.q = urlQuery;
    }

    function syncControls() {
      if (searchInput && searchInput.value !== state.q) {
        searchInput.value = state.q;
      }
      if (vinculoSelect && vinculoSelect.value !== state.vinculo) {
        vinculoSelect.value = state.vinculo;
      }
      tipoButtons.forEach((btn) => {
        const active = btn.dataset.filterTipo === state.tipo;
        btn.setAttribute("aria-pressed", String(active));
      });
      areaButtons.forEach((btn) => {
        const active = btn.dataset.filterArea === state.area;
        btn.setAttribute("aria-pressed", String(active));
      });
    }

    function applyFilters() {
      syncControls();
      const normalizedQuery = normalizeText(state.q);
      let visibleCount = 0;

      cards.forEach((card) => {
        const cardTipo = card.dataset.tipo || "";
        const cardVinculo = card.dataset.vinculo || "";
        const cardAreas = (card.dataset.areas || "").split(/\s+/).filter(Boolean);
        const cardSearch = normalizeText(card.dataset.search || "");

        const matchTipo = state.tipo === "todos" || cardTipo === state.tipo;
        const matchVinculo = !state.vinculo || cardVinculo === state.vinculo;
        const matchArea = !state.area || cardAreas.includes(state.area);
        const matchQuery = !normalizedQuery || cardSearch.includes(normalizedQuery);

        const visible = matchTipo && matchVinculo && matchArea && matchQuery;
        card.hidden = !visible;
        if (visible) visibleCount += 1;
      });

      const hasActiveFilter =
        Boolean(normalizedQuery) ||
        state.tipo !== "todos" ||
        Boolean(state.vinculo) ||
        Boolean(state.area);

      if (counterEl) {
        if (visibleCount === 0) {
          counterEl.textContent = "Nenhum perfil encontrado com os filtros atuais.";
        } else if (visibleCount === cards.length && !hasActiveFilter) {
          counterEl.textContent = `Exibindo todos os ${cards.length} perfis cadastrados.`;
        } else {
          const palavra = visibleCount === 1 ? "perfil" : "perfis";
          counterEl.textContent = `Exibindo ${visibleCount} de ${cards.length} ${palavra}.`;
        }
      }

      if (emptyEl) {
        emptyEl.hidden = visibleCount > 0;
      }

      if (badgeEl) {
        if (hasActiveFilter) {
          const parts = [];
          if (state.tipo === "docente") parts.push("Docentes");
          if (state.tipo === "discente") parts.push("Discentes");
          if (state.vinculo && vinculoSelect) {
            const opt = vinculoSelect.selectedOptions[0];
            if (opt) parts.push(opt.textContent);
          }
          if (state.area) {
            const areaBtn = areaButtons.find((b) => b.dataset.filterArea === state.area);
            if (areaBtn) parts.push(`Área: ${areaBtn.textContent.trim()}`);
          }
          if (normalizedQuery) parts.push(`Busca: "${state.q.trim()}"`);
          badgeEl.textContent = `Filtros ativos: ${parts.join(" · ")}`;
          badgeEl.hidden = false;
        } else {
          badgeEl.textContent = "";
          badgeEl.hidden = true;
        }
      }

      clearButtons.forEach((btn) => {
        if (btn.id === "limpar-filtros-topo") {
          btn.hidden = !hasActiveFilter;
        }
      });
    }

    function resetFilters() {
      state.q = "";
      state.tipo = "todos";
      state.vinculo = "";
      state.area = "";
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", window.location.pathname);
      }
      applyFilters();
    }

    if (searchInput) {
      searchInput.addEventListener("input", () => {
        state.q = searchInput.value;
        applyFilters();
      });
    }

    if (vinculoSelect) {
      vinculoSelect.addEventListener("change", () => {
        state.vinculo = vinculoSelect.value;
        applyFilters();
      });
    }

    tipoButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.tipo = btn.dataset.filterTipo || "todos";
        applyFilters();
      });
    });

    areaButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const clicked = btn.dataset.filterArea || "";
        state.area = state.area === clicked ? "" : clicked;
        applyFilters();
      });
    });

    clearButtons.forEach((btn) => {
      btn.addEventListener("click", resetFilters);
    });

    document.querySelectorAll("[data-nav-filter]").forEach((link) => {
      link.addEventListener("click", (event) => {
        const targetTipo = link.getAttribute("data-nav-filter");
        if (targetTipo === "docente" || targetTipo === "discente" || targetTipo === "todos") {
          event.preventDefault();
          state.tipo = targetTipo;
          applyFilters();
          const section = document.getElementById("perfis");
          if (section) {
            section.scrollIntoView({
              behavior: prefersReducedMotion() ? "auto" : "smooth",
              block: "start",
            });
          }
        }
      });
    });

    applyFilters();
  }

  document.addEventListener("DOMContentLoaded", () => {
    initSemanticMode();
    initDirectoryFilters();
  });
})();
