document.addEventListener('DOMContentLoaded', () => {
  // Mobile sidebar toggle
  const sidebar = document.getElementById('pkSidebar');
  const backdrop = document.getElementById('pkSidebarBackdrop');
  const toggleBtn = document.getElementById('pkSidebarToggle');

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove('open');
    if (backdrop) backdrop.classList.remove('show');
  }

  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener('click', () => {
      sidebar.classList.toggle('open');
      if (backdrop) backdrop.classList.toggle('show');
    });
  }
  if (backdrop) {
    backdrop.addEventListener('click', closeSidebar);
  }

  // Light / Dark theme toggle
  const themeToggle = document.getElementById('pkThemeToggle');
  const themeIcon = document.getElementById('pkThemeIcon');
  function syncThemeIcon() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    if (themeIcon) {
      themeIcon.classList.toggle('bi-sun', isDark);
      themeIcon.classList.toggle('bi-moon-stars', !isDark);
    }
  }
  syncThemeIcon();
  if (themeToggle) {
    themeToggle.addEventListener('click', () => {
      const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
      if (isDark) {
        document.documentElement.removeAttribute('data-theme');
        localStorage.setItem('pk-theme', 'light');
      } else {
        document.documentElement.setAttribute('data-theme', 'dark');
        localStorage.setItem('pk-theme', 'dark');
      }
      syncThemeIcon();
    });
  }

  // Auto-dismiss toasts after 5 seconds
  document.querySelectorAll('.pk-toast').forEach((el) => {
    setTimeout(() => {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
      if (bsAlert) bsAlert.close();
    }, 5000);
  });

  // Confirmation dialogs for buttons/forms with data-confirm
  document.querySelectorAll('[data-confirm]').forEach((el) => {
    el.addEventListener('click', (e) => {
      const msg = el.getAttribute('data-confirm');
      if (!window.confirm(msg)) {
        e.preventDefault();
      }
    });
  });

  // Interactive star rating widgets
  document.querySelectorAll('.pk-star-widget').forEach((widget) => {
    const input = document.getElementById(widget.dataset.target);
    const stars = widget.querySelectorAll('i');
    const render = (val) => {
      stars.forEach((s, idx) => {
        s.classList.toggle('active', idx < val);
        s.classList.toggle('bi-star-fill', idx < val);
        s.classList.toggle('bi-star', idx >= val);
      });
    };
    render(parseInt(input?.value || '5', 10));
    stars.forEach((star, idx) => {
      star.addEventListener('click', () => {
        if (input) input.value = idx + 1;
        render(idx + 1);
      });
    });
  });
});

// Shared Create/Edit modal controller for CRUD pages
window.pkInitCrudModal = function (cfg) {
  const modalEl = document.getElementById(cfg.modalId);
  if (!modalEl || !window.bootstrap) return;

  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  const form = modalEl.querySelector('form');
  const titleEl = modalEl.querySelector('.modal-title');
  const submitBtn = modalEl.querySelector('[type="submit"]');
  const createOnlyEls = modalEl.querySelectorAll('.js-create-only');
  const editOnlyEls = modalEl.querySelectorAll('.js-edit-only');

  function setGroupVisible(els, visible) {
    els.forEach((el) => {
      el.classList.toggle('d-none', !visible);
      el.querySelectorAll('input, select, textarea').forEach((input) => {
        input.disabled = !visible;
      });
    });
  }

  function openCreateMode() {
    form.action = cfg.createUrl;
    form.reset();
    if (titleEl) titleEl.textContent = cfg.createTitle;
    if (submitBtn) submitBtn.textContent = cfg.createSubmitText || cfg.createTitle;
    setGroupVisible(createOnlyEls, true);
    setGroupVisible(editOnlyEls, false);
  }

  const createBtn = document.getElementById(cfg.createBtnId);
  if (createBtn) {
    createBtn.addEventListener('click', openCreateMode);
  }

  document.querySelectorAll(cfg.editBtnSelector || '.js-edit-item').forEach((btn) => {
    btn.addEventListener('click', () => {
      form.action = btn.dataset.editUrl;
      if (titleEl) titleEl.textContent = cfg.editTitle;
      if (submitBtn) submitBtn.textContent = cfg.editSubmitText || 'Save Changes';
      setGroupVisible(createOnlyEls, false);
      setGroupVisible(editOnlyEls, true);
      if (typeof cfg.fillEditFields === 'function') {
        cfg.fillEditFields(form, btn);
      }
      modal.show();
    });
  });

  if (cfg.hasCreateErrors) {
    openCreateMode();
    modal.show();
  }
};
