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
