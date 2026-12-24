(() => {
    const open = document.querySelector('#open-library');
    const dialog = document.querySelector('#document-library');
    const filters = dialog.querySelector('#library-filters');
    const reset = filters.querySelector('.library-reset');
    const results = dialog.querySelector('#library-results');
    const attached = document.querySelector('#attached-documents');
    const count = dialog.querySelector('.library-count');
    const selection = new Map();
    let controller;
    let timer;

    function updateCount() {
        count.textContent = 'Выбрано — ' + selection.size;
    }

    async function load(page = 1) {
        clearTimeout(timer);
        controller?.abort();
        controller = new AbortController();
        const {signal} = controller;
        const params = new URLSearchParams(new FormData(filters));
        reset.hidden = !Array.from(params.values()).some(Boolean);
        params.set('page', page);
        results.setAttribute('aria-busy', 'true');
        results.inert = true;
        if (!results.children.length) results.textContent = 'Загрузка…';
        try {
            const response = await fetch(filters.action + '?' + params, {signal, redirect: 'error'});
            if (!response.ok) throw new Error();
            const html = await response.text();
            if (signal.aborted) return;
            results.innerHTML = html;
            for (const box of results.querySelectorAll('input[name=documents]')) {
                box.checked = selection.has(box.value);
            }
        } catch {
            if (signal.aborted) return;
            results.innerHTML = '<p role="alert">Не удалось загрузить документы. <button type="button" data-page>Повторить</button></p>';
            results.querySelector('button').dataset.page = page;
        } finally {
            if (!signal.aborted) {
                results.inert = false;
                results.setAttribute('aria-busy', 'false');
            }
        }
    }

    open.hidden = false;
    open.onclick = () => {
        selection.clear();
        for (const box of attached.querySelectorAll('input:checked')) {
            selection.set(box.value, box.closest('.document-choice'));
        }
        updateCount();
        filters.reset();
        dialog.showModal();
        load();
    };
    filters.onsubmit = event => {
        event.preventDefault();
        load();
    };
    filters.elements.q.oninput = () => {
        clearTimeout(timer);
        controller?.abort();
        timer = setTimeout(load, 250);
    };
    for (const select of filters.querySelectorAll('select')) {
        select.onchange = () => load();
    }
    reset.onclick = () => {
        filters.reset();
        load();
    };
    results.onclick = event => {
        const button = event.target.closest('button[data-page]');
        if (button) load(button.dataset.page);
    };
    results.onchange = event => {
        const box = event.target;
        if (box.checked) selection.set(box.value, box.closest('.document-choice'));
        else selection.delete(box.value);
        updateCount();
    };
    dialog.querySelector('.library-apply').onclick = () => {
        attached.replaceChildren(...selection.values());
        dialog.close();
    };
    dialog.querySelector('.library-close').onclick = dialog.querySelector('.library-cancel').onclick = () => dialog.close();
    dialog.onclose = () => {
        clearTimeout(timer);
        controller?.abort();
        results.replaceChildren();
        selection.clear();
    };
    attached.onclick = event => {
        const button = event.target.closest('button');
        if (button) button.closest('.document-choice').remove();
    };
})();
