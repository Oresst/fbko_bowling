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
        const federation = nav.querySelector('.federation-menu');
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
            if (!open) federation.open = false;
        }
        menu.hidden = false;
        menu.addEventListener('click', () => setOpen(menu.getAttribute('aria-expanded') !== 'true'));
        function closeOutside(event) {
            const target = event.target;
            if (menu.contains(target) || federation.contains(target)) return;
            if (!nav.contains(target)) {
                setOpen(false);
            } else if (!target.closest('a')) {
                federation.open = false;
            }
        }
        // При нажатии на ссылку не сдвигаем её до завершения клика.
        document.addEventListener('pointerdown', closeOutside, {capture: true});
        document.addEventListener('click', closeOutside, {capture: true});
        nav.addEventListener('click', event => {
            if (event.target.closest('a')) setOpen(false);
        });
        nav.addEventListener('focusin', event => {
            if (!federation.contains(event.target) && event.target.matches(':focus-visible')) {
                federation.open = false;
            }
        });
        header.addEventListener('focusout', event => {
            if (!event.relatedTarget) return;
            if (!header.contains(event.relatedTarget)) setOpen(false);
            else if (!nav.contains(event.relatedTarget)) federation.open = false;
        });
        document.addEventListener('keydown', event => {
            if (event.key !== 'Escape') return;
            if (federation.open) {
                federation.open = false;
                federation.querySelector('summary').focus();
            } else if (menu.getAttribute('aria-expanded') === 'true') {
                setOpen(false);
                menu.focus();
            }
        });
        window.matchMedia('(max-width: 1100px)').addEventListener('change', () => setOpen(false));
    });
})();
