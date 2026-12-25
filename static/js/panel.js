(() => {
    const menu = document.querySelector('.panel-toggle');
    menu.hidden = false;
    menu.addEventListener('click', () => {
        menu.setAttribute('aria-expanded', String(menu.getAttribute('aria-expanded') !== 'true'));
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
            menu.setAttribute('aria-expanded', 'false');
            menu.focus();
        }
    });

    const backup = document.querySelector('.backup-create');
    if (backup) {
        const button = backup.querySelector('button');
        const label = button.textContent;
        backup.addEventListener('submit', () => {
            button.disabled = true;
            button.textContent = 'Создаём копию…';
        });
        window.addEventListener('pageshow', () => {
            if (button.disabled) {
                button.disabled = false;
                button.textContent = label;
            }
        });
    }

    const form = document.querySelector('.filters');
    if (!form) return;
    form.querySelector('button').hidden = true;
    let timer;
    let controller;

    async function updateRecords() {
        const url = new URL(form.action);
        const filters = new URLSearchParams(new FormData(form));
        for (const [name, value] of [...filters]) {
            if (!value) filters.delete(name);
        }
        url.search = filters.toString();
        controller = new AbortController();
        const {signal} = controller;
        try {
            const response = await fetch(url, {signal});
            if (!response.ok || response.redirected) throw new Error();
            const html = await response.text();
            if (signal.aborted) return;
            const page = new DOMParser().parseFromString(html, 'text/html');
            document.querySelector('.count').textContent = page.querySelector('.count').textContent;
            document.querySelector('#panel-records').replaceWith(page.querySelector('#panel-records'));
            history.replaceState(null, '', url);
        } catch {
            if (!signal.aborted) location.assign(url);
        }
    }

    function applyFilters(delay = 0) {
        clearTimeout(timer);
        controller?.abort();
        timer = setTimeout(updateRecords, delay);
    }

    form.querySelector('input').addEventListener('input', () => applyFilters(200));
    for (const select of form.querySelectorAll('select')) {
        select.addEventListener('change', () => applyFilters());
    }
    form.addEventListener('submit', event => {
        event.preventDefault();
        applyFilters();
    });
})();

document.addEventListener('submit', event => {
    const form = event.target;
    if (!form.matches('.publication-form')) return;
    const publish = event.submitter.value === 'publish';
    let question = publish ? 'Опубликовать новость?' : 'Снять новость с публикации?';
    if (form.hasAttribute('data-tournament')) {
        question += publish ? ' Турнир тоже будет опубликован.' : ' Статус турнира сохранится.';
    }
    if (!window.confirm(question)) event.preventDefault();
});
