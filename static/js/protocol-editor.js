(() => {
    const form = document.querySelector('.protocol-editor');
    const file = form.elements.file;
    const name = form.querySelector('#file-name');
    const size = form.querySelector('#file-size');
    const remove = form.querySelector('.remove-image');
    const submit = form.querySelector('[type=submit]');
    const result = document.getElementById('protocol-check');
    const buttonLabel = submit.textContent;
    const initialName = name.textContent;
    const initialSize = size.textContent;
    let controller;

    function resetCheck() {
        controller?.abort();
        result.replaceChildren();
        submit.disabled = false;
        submit.textContent = buttonLabel;
    }
    function showSelection() {
        const selected = file.files[0];
        name.textContent = selected ? selected.name : initialName;
        size.textContent = selected ? Math.ceil(selected.size / 1024).toLocaleString('ru') + ' КБ' : initialSize;
        remove.hidden = !selected;
    }

    form.addEventListener('input', resetCheck);
    file.addEventListener('change', showSelection);
    remove.onclick = () => {
        file.value = '';
        resetCheck();
        showSelection();
        file.focus();
    };
    showSelection();

    form.onsubmit = async event => {
        event.preventDefault();
        if (submit.disabled) return;
        controller = new AbortController();
        const {signal} = controller;
        submit.disabled = true;
        submit.textContent = 'Проверяем…';
        try {
            const response = await fetch(form.action, {
                method: 'POST', body: new FormData(form), signal, redirect: 'error',
                headers: {'X-Requested-With': 'XMLHttpRequest'},
            });
            if (!response.ok) throw new Error();
            const html = await response.text();
            if (signal.aborted) return;
            result.innerHTML = html;
        } catch {
            if (signal.aborted) return;
            result.textContent = 'Не удалось проверить файл. Повторите попытку.';
        } finally {
            if (!signal.aborted) {
                submit.disabled = false;
                submit.textContent = buttonLabel;
                result.focus();
            }
        }
    };
})();
