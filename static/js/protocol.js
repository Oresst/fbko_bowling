(() => {
    const {init, element, athlete} = divisionTabs;
    const results = document.getElementById('results');
    const tabs = [...results.querySelectorAll('.stage-links a')];
    const search = results.querySelector('.player-search');
    const input = search.querySelector('input');
    const scroller = results.querySelector('.scores');
    const table = scroller.querySelector('table');
    const compact = results.querySelector('.compact-scores');
    const doubles = !!results.closest('.doubles');
    const normalize = text => text.toLowerCase().replaceAll('ё', 'е');

    function filterPlayers() {
        const words = normalize(input.value).trim().split(/\s+/);
        let found = false;
        for (const row of results.querySelectorAll('[data-names]')) {
            const names = normalize(row.dataset.names);
            row.hidden = !words.every(word => names.includes(word));
            if (!row.hidden) found = true;
        }
        scroller.scrollTop = 0;
        results.querySelector('.no-player').hidden = scroller.hidden || found;
    }

    function qualificationRow(entry) {
        const body = element('tbody');
        const players = entry.players || [entry];
        players.forEach((player, index) => {
            const row = body.insertRow();
            if (!index) {
                const seed = element('td', 'seed', entry.seed);
                seed.rowSpan = players.length;
                row.append(seed);
            }
            const name = element('th', 'athlete');
            name.scope = 'row';
            name.append(athlete(player));
            row.append(name, element('td', 'grade', player.grade));
            for (const score of player.games) row.insertCell().textContent = score;
            if (doubles) row.insertCell().textContent = player.total;
            if (!index) {
                const total = element('td', 'total', entry.total);
                const average = element('td', '', entry.average.replace('.', ','));
                total.rowSpan = average.rowSpan = players.length;
                row.append(total, average);
            }
        });
        return body;
    }

    function compactRow(entry) {
        const details = element('details');
        const summary = element('summary');
        const names = element('span');
        if (doubles) summary.append(element('span', 'pair-position', entry.seed));
        summary.append(names, element('strong', '', entry.total));
        const content = element('div', 'score-breakdown');
        const meta = element('div', 'score-meta');
        const average = element('span', '', doubles ? 'Средний пары ' : 'Средний ');
        average.append(element('b', '', entry.average.replace('.', ',')));
        meta.append(element('span', '', entry.seed + '-е место'), average);
        content.append(meta);
        for (const player of entry.players || [entry]) {
            names.append(element('span', 'score-name', player.name));
            if (doubles) {
                const line = element('div', 'score-player');
                const name = element('b');
                name.append(athlete(player));
                line.append(name, element('b', '', player.total));
                content.append(line);
            } else if (player.url) {
                content.append(athlete(player, 'Статистика спортсмена'));
            }
            const games = element('dl', 'game-scores');
            player.games.forEach((score, i) => {
                const game = element('div');
                game.append(element('dt', '', 'Игра ' + (i + 1)), element('dd', '', score));
                games.append(game);
            });
            content.append(element('div', 'score-meta', player.grade), games);
        }
        details.append(summary, content);
        return details;
    }

    function qualification({rows, cutoff}, women) {
        const tools = results.querySelector('.qualification-tools');
        const rules = tools.querySelector('p');
        tools.hidden = scroller.hidden = compact.hidden = !rows.length;
        results.querySelector('.no-results').hidden = !!rows.length;
        rules.textContent = doubles ? 'Пар — ' + rows.length + ' · По 6 игр у каждого. ' :
            (women ? 'Участниц' : 'Участников') + ' — ' + rows.length + ' · 6 игр. ';
        if (cutoff) {
            const qualified = doubles ? ['Восемь лучших пар', 'Четыре лучшие пары'] : ['Восемь лучших', 'Четыре лучших'];
            rules.append(element('strong', '', qualified[cutoff === 8 ? 0 : 1]),
                cutoff === 8 ? ' выходят в четвертьфинал.' : ' выходят в полуфинал.');
        }
        if (!doubles) table.tHead.querySelector('.athlete').textContent = women ? 'Спортсменка' : 'Спортсмен';
        table.replaceChildren(table.tHead);
        compact.replaceChildren(compact.querySelector('.score-titles'));
        for (const entry of rows) {
            const body = qualificationRow(entry);
            const details = compactRow(entry);
            for (const row of [body, details]) {
                row.dataset.names = (entry.players || [entry]).map(player => player.name).join(' ');
                row.classList.toggle('qualified', entry.seed <= cutoff);
                row.classList.toggle('cutoff', entry.seed === cutoff);
            }
            table.append(body);
            compact.append(details);
        }
        input.value = '';
        filterPlayers();
        scroller.dispatchEvent(new Event('scoreschange'));
    }

    function sideNode(side, rows, scoreboard = false) {
        const entry = rows[side.seed - 1];
        const players = entry.players || [entry];
        const box = element('div', scoreboard ? 'score-side' : 'side');
        const name = element(scoreboard ? 'strong' : 'div');
        if (scoreboard) {
            if (side.won) box.append(document.getElementById('trophy').content.cloneNode(true));
            players.forEach((player, i) => {
                if (i) name.append(element('br'));
                name.append(athlete(player));
            });
        } else {
            box.append(element('span', 'seed', side.seed));
            players.forEach((player, i) => {
                const line = element('div', 'match-player');
                line.append(athlete(player));
                if (doubles) line.append(element('small', '', side.scores[i]));
                name.append(line);
            });
        }
        if (side.won) box.classList.add(scoreboard ? 'champion' : 'won');
        if (side.throws) name.append(element('small', 'rolloff', 'Ролл-офф · ' + side.throws));
        box.append(name, element(scoreboard ? 'b' : 'strong', '', side.score));
        return box;
    }

    function playoffs({rows, rounds, bronze, cutoff}, label, women) {
        const section = results.querySelector('#playoffs');
        if (!section) return;
        const board = document.querySelector('.scoreboard');
        const note = results.querySelector('.table-note');
        board.hidden = note.hidden = !rounds.length;
        document.querySelector('.report-venue').hidden = !board.hidden;
        const bracket = section.querySelector('.bracket');
        bracket.replaceChildren();
        board.querySelectorAll('.score-side').forEach(node => node.remove());
        if (!rounds.length) return;
        note.querySelector('span').textContent = doubles ?
            'Пары, вышедшие в ' + (cutoff === 8 ? 'четвертьфинал' : 'полуфинал') :
            (women ? 'Участницы ' : 'Участники ') + (cutoff === 8 ? 'четвертьфинала' : 'полуфинала');
        board.querySelector('h2').textContent = 'Финал · ' + label;
        for (const side of rounds.at(-1).matches[0]) board.append(sideNode(side, rows, true));

        function match(sides) {
            const box = element('div', 'match');
            for (const side of sides) box.append(sideNode(side, rows));
            return box;
        }
        for (const round of rounds) {
            const column = element('section', 'round');
            if (round === rounds.at(-1)) column.classList.add('final');
            const fixtures = element('div', 'matches');
            round.matches.forEach((sides, index) => {
                const fixture = element('div', 'fixture');
                if (!index) fixture.append(element('h2', '', round.title));
                fixture.append(match(sides));
                fixtures.append(fixture);
            });
            column.append(fixtures);
            bracket.append(column);
        }
        if (bronze) {
            const third = element('section', 'bronze');
            third.append(element('h2', '', 'Матч за 3-е место'), match(bronze));
            bracket.append(third);
        }
    }

    input.addEventListener('input', filterPlayers);
    search.hidden = false;
    filterPlayers();
    init(({division, data, label, params, changed, source}) => {
        if (changed) {
            qualification(data, division === 'women');
            playoffs(data, label, division === 'women');
        }
        const stage = params.get('stage');
        const selected = tabs.find(tab => tab.getAttribute('aria-controls') === stage &&
            (stage !== 'playoffs' || data.rounds.length)) || tabs[0];
        for (const link of results.querySelectorAll('a[aria-controls]')) {
            const target = link.getAttribute('aria-controls');
            const url = new URL(link.href);
            url.searchParams.set('division', division);
            link.href = url;
            if (!tabs.includes(link)) continue;
            link.hidden = target === 'playoffs' && !data.rounds.length;
            link.setAttribute('aria-current', link === selected ? 'page' : 'false');
            document.getElementById(target).hidden = link !== selected;
        }
        results.querySelector('.photo-viewer[open]')?.close();
        if (source?.matches('.table-note a')) selected.focus();
        if (source?.closest('section[hidden]')) {
            results.querySelector('section:not([hidden]) [data-division][aria-current]')?.focus({preventScroll: true});
        }
    });
})();
