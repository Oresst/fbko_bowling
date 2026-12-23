document.querySelectorAll('[data-score-table]').forEach(scroller => {
    const table = scroller.querySelector('table');
    const container = scroller.parentElement;
    let width;

    function fitScores() {
        if (!container.clientWidth || width === container.clientWidth) return;
        width = container.clientWidth;
        // Измеряем полную таблицу, даже если до изменения ширины она была скрыта.
        scroller.dataset.layout = 'table';
        if (table.offsetWidth > scroller.clientWidth) scroller.dataset.layout = 'compact';
    }

    fitScores();
    window.addEventListener('resize', fitScores);
    window.addEventListener('hashchange', fitScores);
    if ('ResizeObserver' in window) new ResizeObserver(fitScores).observe(container);
    document.fonts.ready.then(() => {
        width = undefined;
        fitScores();
    });
});
