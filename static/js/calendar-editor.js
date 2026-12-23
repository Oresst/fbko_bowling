(() => {
    const form = document.querySelector('.calendar-editor');
    const {starts_on: start, ends_on: end, regulation, regulation_file: file} = form.elements;
    const name = form.querySelector('#file-name');
    const remove = form.querySelector('.remove-image');

    function updateDates() {
        end.min = start.value;
    }
    start.addEventListener('change', updateDates);
    updateDates();

    function updateFile() {
        const selected = file.files[0];
        name.textContent = selected ? selected.name : 'Выбрать файл';
        remove.hidden = !selected;
        if (selected && regulation) regulation.value = '';
    }
    file.addEventListener('change', updateFile);
    function clearFile() {
        file.value = '';
        updateFile();
    }
    remove.addEventListener('click', clearFile);
    regulation?.addEventListener('change', clearFile);
    updateFile();
})();
