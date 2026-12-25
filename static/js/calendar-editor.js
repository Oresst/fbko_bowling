(() => {
    const form = document.querySelector('.calendar-editor');
    const {starts_on: start, ends_on: end, regulation} = form.elements;
    const file = form.querySelector('input[type=file]');
    const name = form.querySelector('#file-name');
    const remove = form.querySelector('.remove-image');
    let previousRegulation = regulation?.value;

    const formatField = form.querySelector('[data-format-kind]');
    if (formatField) {
        const {kind, tournament_type: format} = form.elements;
        function updateFormat() {
            const required = kind.value === formatField.dataset.formatKind;
            formatField.hidden = !required;
            format.disabled = !required;
            format.required = required;
        }
        kind.addEventListener('change', updateFormat);
        updateFormat();
    }

    const protocolLink = form.querySelector('#protocol-link');
    if (protocolLink) {
        const listUrl = protocolLink.href;
        const protocol = form.elements.protocol;
        const warning = form.querySelector('.protocol-change');
        const confirm = form.elements.confirm_protocol;
        function updateProtocol(event) {
            if (warning) {
                warning.hidden = protocol.value === warning.dataset.current;
                if (confirm) {
                    confirm.required = !warning.hidden;
                    if (event || warning.hidden) confirm.checked = false;
                }
            }
            protocolLink.href = protocol.value
                ? protocolLink.dataset.detail.replace('/0/', '/' + protocol.value + '/') : listUrl;
            protocolLink.textContent = protocol.value ? 'Открыть выбранный протокол ↗' : 'Посмотреть протоколы ↗';
        }
        protocol.addEventListener('change', updateProtocol);
        updateProtocol();
    }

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
