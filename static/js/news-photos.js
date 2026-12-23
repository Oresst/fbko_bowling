(() => {
    const viewer = document.querySelector('.photo-viewer');
    if (!viewer?.showModal) return;

    const photos = document.querySelectorAll('.tournament-photos a');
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
