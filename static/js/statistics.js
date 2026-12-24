(() => {
    const {init, element, athlete} = divisionTabs;
    const fields = ['tournament_count', 'game_count', 'best', 'worst', 'average', 'total'];

    function pagination(base, page, pages) {
        const nav = element('nav', 'pagination');
        nav.ariaLabel = 'Страницы статистики';
        function link(number, label) {
            const a = element('a');
            const url = new URL(base);
            url.searchParams.set('page', number);
            a.href = url;
            a.ariaLabel = label;
            a.textContent = number;
            return a;
        }
        function arrow(direction, number, label, text) {
            const a = link(number, label);
            a.rel = direction;
            a.className = direction + ' arrow';
            a.replaceChildren(element('span', '', text));
            return a;
        }
        if (page > 1) nav.append(arrow('prev', page - 1, 'Предыдущая страница', 'Назад'));
        const numbers = element('div', 'page-numbers');
        let last = 0;
        for (let n = 1; n <= pages; n++) {
            if (n > 1 && n < pages && Math.abs(page - n) > 1) continue;
            if (n - last === 2) numbers.append(link(last + 1, 'Страница ' + (last + 1)));
            else if (n - last > 2) numbers.append(element('span', '', '…'));
            if (n === page) {
                const current = element('span', '', n);
                current.setAttribute('aria-current', 'page');
                numbers.append(current);
            } else {
                numbers.append(link(n, 'Страница ' + n));
            }
            last = n;
        }
        nav.append(numbers);
        if (page < pages) nav.append(arrow('next', page + 1, 'Следующая страница', 'Вперёд'));
        return nav;
    }

    init(({root, division, label, data, params, source, initial}) => {
        if (initial) return;
        const year = root.querySelector('[name="year"]').value;
        const size = Number(root.dataset.pageSize);
        const pages = Math.ceil(data.length / size);
        const requested = Number(params.get('page') ?? 1);
        const page = !Number.isInteger(requested) ? 1 :
            (requested > 0 && requested <= pages ? requested : pages || 1);
        const start = (page - 1) * size;
        const rows = data.slice(start, start + size);
        const table = root.querySelector('table');
        const count = root.querySelector('.result-count');
        const empty = root.querySelector('.empty');
        const pager = root.querySelector('.statistics-pages');
        root.querySelector('[name="division"]').value = division;
        document.title = 'Общая статистика за ' + year + ' год · ' + label +
            (page > 1 ? ' · Страница ' + page : '') + ' — ФБКО';
        empty.textContent = 'В зачёте «' + label + '» за ' + year + ' год пока нет результатов.';
        empty.hidden = !!data.length;
        table.hidden = count.hidden = !data.length;
        table.ariaLabel = label + ' · Статистика за ' + year + ' год';
        count.textContent = (start + 1) + '–' + (start + rows.length) + ' из ' + data.length;
        const headers = table.tHead.rows[0].cells;
        headers[1].textContent = division === 'women' ? 'Спортсменка' : 'Спортсмен';
        const body = table.tBodies[0];
        body.replaceChildren();
        rows.forEach((player, index) => {
            const tr = body.insertRow();
            tr.append(element('td', 'position', start + index + 1));
            const name = element('th');
            name.scope = 'row';
            name.append(athlete(player, player.first_name + ' ' + player.last_name));
            if (player.grade) name.append(element('span', '', player.grade));
            tr.append(name);
            fields.forEach((field, i) => {
                const cell = tr.insertCell();
                cell.dataset.label = headers[i + 2].textContent;
                cell.textContent = field === 'average' ? player.average.replace('.', ',') : player[field];
            });
        });
        pager.replaceChildren();
        if (pages > 1) {
            const base = root.querySelector('[data-division][aria-current]').href;
            pager.append(pagination(base, page, pages));
            if (source?.closest('.pagination')) {
                table.tabIndex = -1;
                table.focus({preventScroll: true});
                root.querySelector('.archive-tools').scrollIntoView({block: 'start'});
            }
        }
    });
})();
