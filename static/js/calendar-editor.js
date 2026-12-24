(() => {
    const form = document.querySelector('.calendar-editor');
    const {starts_on: start, ends_on: end, regulation, regulation_file: file} = form.elements;
    const name = form.querySelector('#file-name');
    const remove = form.querySelector('.remove-image');
    let previousRegulation = regulation?.value;

    let previousStart = start.value;
    function updateDates() {
        if (previousStart && end.value === previousStart) end.value = start.value;
        end.min = start.value;
        previousStart = start.value;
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
    remove.addEventListener('click', () => {
        clearFile();
        if (regulation) regulation.value = previousRegulation;
    });
    regulation?.addEventListener('change', () => {
        previousRegulation = regulation.value;
        clearFile();
    });
    updateFile();
})();
