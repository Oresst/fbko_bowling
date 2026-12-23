(() => {
    const root = document.documentElement;
    const scheme = window.matchMedia('(prefers-color-scheme: dark)');
    const key = 'fbko-theme';
    let preference;
    try {
        preference = localStorage.getItem(key);
    } catch {
        // При запрете хранилища выбор действует до перехода на другую страницу.
    }
    root.dataset.theme = ['light', 'dark'].includes(preference)
        ? preference : (scheme.matches ? 'dark' : 'light');

    document.addEventListener('DOMContentLoaded', () => {
        const theme = document.querySelector('.theme');
        function setTheme(value) {
            root.dataset.theme = value;
            theme.setAttribute('aria-pressed', String(value === 'dark'));
        }

        setTheme(root.dataset.theme);
        theme.hidden = false;
        theme.addEventListener('click', () => {
            preference = root.dataset.theme === 'dark' ? 'light' : 'dark';
            setTheme(preference);
            try {
                localStorage.setItem(key, preference);
            } catch {
                // Переключатель работает и без localStorage.
            }
        });

        scheme.addEventListener('change', event => {
            if (!preference) setTheme(event.matches ? 'dark' : 'light');
        });
    });
})();
