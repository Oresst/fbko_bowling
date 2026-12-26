(() => {
    const form = document.querySelector('.document-editor');
    const {file, title, document_type: type} = form.elements;
    const name = form.querySelector('#file-name');
    const size = form.querySelector('#file-size');
    const remove = form.querySelector('.remove-image');
    const hint = form.querySelector('#type-hint');
    const visibility = form.querySelector('#document-visibility');
    const defaultHint = hint.textContent;
    const links = form.querySelector('#document-links');
    if (links) {
        form.addEventListener('submit', event => {
            if (!window.confirm(links.textContent + ' Сохранить изменения?')) event.preventDefault();
        });
    }
    const hints = {
        federation: 'Вкладка на сайте — «Документы федерации».',
        regulation: 'Вкладка на сайте — «Регламенты». Файл можно прикрепить к событиям календаря.',
        news: 'Документ можно прикрепить к новости. В общем каталоге он скрыт, но доступен по прямой ссылке.',
    };
    function updateType() {
        hint.textContent = hints[type.value] || defaultHint;
        visibility.hidden = type.value === 'news';
    }
    type.addEventListener('change', updateType);
    updateType();

    let suggestedTitle = '';
    function updateFile() {
        const selected = file.files[0];
        name.textContent = selected ? selected.name : 'Выбрать файл';
        size.textContent = selected ? Math.ceil(selected.size / 1024).toLocaleString('ru') + ' КБ' : 'Один документ PDF';
        remove.hidden = !selected;
        if (!title.value.trim() || title.value === suggestedTitle) {
            suggestedTitle = selected ? selected.name.replace(/\.pdf$/i, '').slice(0, title.maxLength) : '';
            title.value = suggestedTitle;
        }
    }
    file.addEventListener('change', updateFile);
    remove.addEventListener('click', () => {
        file.value = '';
        updateFile();
        file.focus();
    });
    updateFile();
})();
