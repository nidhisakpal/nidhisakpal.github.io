(() => {
  const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
  let preference = null;

  try {
    preference = localStorage.getItem('darkMode');
  } catch {
    // The theme switch still works when storage is unavailable.
  }

  function applyTheme() {
    const dark = preference === null ? systemTheme.matches : preference === 'enabled';
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    document.querySelector('.theme-switch')?.setAttribute('aria-pressed', String(dark));
  }

  applyTheme();
  systemTheme.addEventListener('change', applyTheme);
  window.addEventListener('storage', (event) => {
    if (event.key === 'darkMode' || event.key === null) {
      preference = event.newValue;
      applyTheme();
    }
  });

  document.addEventListener('DOMContentLoaded', () => {
    const themeSwitch = document.querySelector('.theme-switch');
    themeSwitch.hidden = false;
    applyTheme();
    themeSwitch.addEventListener('click', () => {
      preference = document.documentElement.dataset.theme === 'dark' ? 'disabled' : 'enabled';
      applyTheme();
      try {
        localStorage.setItem('darkMode', preference);
      } catch {
        // Keep the preference for the current page.
      }
    });
  });
})();
