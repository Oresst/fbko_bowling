(() => {
    const schedule = document.querySelector('.schedule');
    const nav = schedule.querySelector('.month-nav');
    const months = [...schedule.querySelectorAll('.schedule-month')];
    const [previous, next] = nav.querySelectorAll('button');
    const status = nav.querySelector('[role="status"]');
    const mobile = window.matchMedia('(max-width: 800px)');
    const motion = window.matchMedia('(prefers-reduced-motion: no-preference)');
    let index = Math.max(0, months.findIndex(month => month.querySelector('[aria-current="date"]')));

    function show(target) {
        if (!months[target]) return;
        const direction = target - index;
        months[index].classList.remove('is-active');
        index = target;
        const month = months[index];
        month.classList.add('is-active');
        const focused = document.activeElement;
        previous.disabled = index === 0;
        next.disabled = index === months.length - 1;
        if (focused === next && next.disabled) previous.focus({preventScroll: true});
        if (focused === previous && previous.disabled) next.focus({preventScroll: true});
        status.textContent = `${month.querySelector('h2').textContent}, ${index + 1} из ${months.length}`;
        if (direction && motion.matches) {
            month.animate([
                {transform: `translateX(${direction * 12}px)`, opacity: .65},
                {transform: 'translateX(0)', opacity: 1},
            ], {duration: 180, easing: 'ease-out'});
        }
    }

    previous.addEventListener('click', () => show(index - 1));
    next.addEventListener('click', () => show(index + 1));
    nav.addEventListener('keydown', event => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
        event.preventDefault();
        show(index + (event.key === 'ArrowLeft' ? -1 : 1));
    });

    let start;
    schedule.addEventListener('pointerdown', event => {
        if (!mobile.matches || !event.isPrimary || !event.target.closest('.month-panel')) return;
        start = event;
        event.target.setPointerCapture(event.pointerId);
    });
    schedule.addEventListener('pointercancel', () => { start = null; });
    schedule.addEventListener('pointerup', event => {
        if (start?.pointerId !== event.pointerId) return;
        const dx = event.clientX - start.clientX;
        const dy = event.clientY - start.clientY;
        start = null;
        if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy)) {
            show(index + (dx < 0 ? 1 : -1));
        }
    });

    show(index);
    nav.hidden = false;
})();
