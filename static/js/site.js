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
        const menu = document.querySelector('.menu-toggle');
        const nav = document.getElementById('navigation');
        const header = document.querySelector('.site-header');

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

        const yearFilter = document.querySelector('.year-filter');
        if (yearFilter) {
            yearFilter.querySelector('select').addEventListener('change', () => yearFilter.submit());
            yearFilter.querySelector('button').hidden = true;
        }

        function setOpen(open) {
            menu.setAttribute('aria-expanded', String(open));
        }
        menu.hidden = false;
        menu.addEventListener('click', () => setOpen(menu.getAttribute('aria-expanded') !== 'true'));
        document.addEventListener('click', event => {
            if (!header.contains(event.target) || nav.contains(event.target)) setOpen(false);
        });
        header.addEventListener('focusout', event => {
            if (event.relatedTarget && !header.contains(event.relatedTarget)) setOpen(false);
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
                setOpen(false);
                menu.focus();
            }
        });
        window.matchMedia('(max-width: 1100px)').addEventListener('change', () => setOpen(false));
    });
})();
