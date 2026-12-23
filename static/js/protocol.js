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

    const viewer = results.querySelector('.photo-viewer');
    if (!viewer?.showModal) return;

    const photos = results.querySelectorAll('.tournament-photos a');
    const image = viewer.querySelector('img');
    let current = 0;

    function showPhoto(index) {
        current = (index + photos.length) % photos.length;
        image.src = photos[current].href;
        image.alt = photos[current].querySelector('img').alt;
        viewer.querySelector('span').textContent = `${current + 1} / ${photos.length}`;
    }

    photos.forEach((photo, index) => {
        photo.addEventListener('click', event => {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            showPhoto(index);
            viewer.showModal();
        });
    });
    for (const button of viewer.querySelectorAll('[data-step]')) {
        button.hidden = photos.length < 2;
        button.addEventListener('click', () => showPhoto(current + Number(button.dataset.step)));
    }
    viewer.addEventListener('keydown', event => {
        if (event.key === 'ArrowLeft') showPhoto(current - 1);
        if (event.key === 'ArrowRight') showPhoto(current + 1);
    });
    viewer.querySelector('.close-photo').addEventListener('click', () => viewer.close());
    viewer.addEventListener('click', event => {
        if (event.target === viewer) viewer.close();
    });
    window.addEventListener('hashchange', () => viewer.close());
})();
