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

    function remeasure() {
        width = undefined;
        fitScores();
    }

    fitScores();
    scroller.addEventListener('scoreschange', remeasure);
    window.addEventListener('resize', fitScores);
    if ('ResizeObserver' in window) new ResizeObserver(fitScores).observe(container);
    document.fonts.ready.then(remeasure);
});
