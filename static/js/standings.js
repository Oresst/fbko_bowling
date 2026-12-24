(() => {
    const {init, element, athlete} = divisionTabs;
    function renderTable({qualification, rows}) {
        const wrapper = element('div', 'standings-scroll');
        wrapper.tabIndex = 0;
        const table = element('table');
        const header = table.createTHead().insertRow();
        const hasPoints = qualification && rows[0].rounds.length;
        const labels = [qualification ? '№' : 'Матч', 'Участники', 'Игры', 'Сумма'];
        if (hasPoints) labels.push('Очки');
        if (!qualification) labels.push('Исход');
        labels.push('Место в турнире');
        for (const label of labels) header.append(element('th', '', label));
        const body = table.createTBody();
        rows.forEach((row, index) => {
            const tr = body.insertRow();
            tr.insertCell().textContent = qualification ? index + 1 : row.match_no;
            const names = element('th');
            names.scope = 'row';
            for (const player of row.names || []) {
                if (names.childNodes.length) names.append(', ');
                names.append(row.rounds.length || !row.games.length ? player.name : athlete(player));
            }
            tr.append(names);
            const games = tr.insertCell();
            games.textContent = row.games.join(' · ');
            function throws(label, values) {
                if (values?.length) games.append(element('br'), 'Ролл-офф за ' + label + ' · ' + values.join(' '));
            }
            for (const round of row.rounds) {
                throws('игру 1', round.rolof_1);
                throws('игру 2', round.rolof_2);
            }
            throws('матч', row.rolof);
            tr.insertCell().textContent = row.total;
            if (hasPoints) tr.insertCell().textContent = row.points;
            if (!qualification) tr.insertCell().textContent = row.outcome;
            tr.insertCell().textContent = row.place ?? '—';
        });
        wrapper.append(table);
        return wrapper;
    }

    init(({root, data, changed}) => {
        if (!changed) return;
        const tables = root.querySelector('.division-tables');
        tables.replaceChildren();
        for (const group of data) tables.append(element('h3', '', group.label), renderTable(group));
        if (!data.length) tables.append(element('p', '', 'Результаты доступны в протоколе турнира.'));
    });
})();
