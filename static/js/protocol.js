(() => {
    const results = document.getElementById('results');
    const links = results.querySelectorAll('.stage-links a');

    function showStage() {
        const stage = Array.from(links).find(link => link.hash === location.hash)?.hash || '#qualification';
        for (const link of links) {
            const active = link.hash === stage;
            link.setAttribute('aria-current', active ? 'location' : 'false');
            results.querySelector(link.hash).hidden = !active;
        }
        if (location.hash === stage) results.scrollIntoView();
    }

    showStage();
    window.addEventListener('hashchange', showStage);

    const search = results.querySelector('.player-search');
    const input = search.querySelector('input');
    const rows = results.querySelectorAll('[data-names]');
    const scroller = results.querySelector('.scores');
    const normalize = text => text.toLowerCase().replaceAll('ё', 'е');

    function filterPlayers() {
        const words = normalize(input.value).trim().split(/\s+/);
        let found = false;
        for (const row of rows) {
            const names = normalize(row.dataset.names);
            row.hidden = !words.every(word => names.includes(word));
            if (!row.hidden) found = true;
        }
        scroller.scrollTop = 0;
        results.querySelector('.no-player').hidden = found;
    }

    search.hidden = false;
    input.addEventListener('input', filterPlayers);
    filterPlayers();
})();
