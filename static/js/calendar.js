(() => {
    const schedule = document.querySelector('.schedule');
    const mobile = window.matchMedia('(max-width: 800px)');
    let activeDay;

    function hideEvents() {
        if (!activeDay) return;
        activeDay.nextElementSibling.hidden = true;
        activeDay = null;
    }

    function showEvents(day) {
        if (day === activeDay || !day.getClientRects().length) return;
        hideEvents();
        activeDay = day;
        const tooltip = day.nextElementSibling;
        const cell = day.parentElement.getBoundingClientRect();
        tooltip.hidden = false;
        const above = cell.top - 12;
        const below = window.innerHeight - cell.bottom - 12;
        const height = tooltip.scrollHeight + 2;
        const onTop = mobile.matches
            ? below < height && above > below
            : above >= height || above > below;
        tooltip.style.maxHeight = `${onTop ? above : below}px`;
        tooltip.style.bottom = onTop ? '100%' : 'auto';
        tooltip.style.top = onTop ? 'auto' : '100%';
        const width = tooltip.offsetWidth;
        const centered = cell.left + (cell.width - width) / 2;
        const left = Math.max(12, Math.min(centered, document.documentElement.clientWidth - width - 12));
        tooltip.style.left = `${left - cell.left}px`;
    }

    for (const day of schedule.querySelectorAll('.schedule-day')) {
        const cell = day.parentElement;
        cell.removeAttribute('title');
        cell.addEventListener('pointerenter', event => {
            if (event.pointerType === 'mouse') showEvents(day);
        });
        cell.addEventListener('pointerleave', event => {
            if (event.pointerType === 'mouse' && day === activeDay) hideEvents();
        });
        day.addEventListener('focus', () => {
            if (day.matches(':focus-visible')) showEvents(day);
        });
        day.addEventListener('blur', () => {
            if (day === activeDay) hideEvents();
        });
        day.addEventListener('click', event => {
            if (day === activeDay && event.pointerType !== 'mouse') hideEvents();
            else showEvents(day);
        });
    }
    document.addEventListener('pointerdown', event => {
        if (activeDay && !activeDay.parentElement.contains(event.target)) hideEvents();
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') hideEvents();
    });
    window.addEventListener('resize', hideEvents);

    const nav = schedule.querySelector('.month-nav');
    if (!nav) return;
    const months = [...schedule.querySelectorAll('.schedule-month')];
    const [previous, next] = nav.querySelectorAll('button');
    const status = nav.querySelector('[role="status"]');
    const motion = window.matchMedia('(prefers-reduced-motion: no-preference)');
    let index = Math.max(0, months.findIndex(month => month.querySelector('[aria-current="date"]')));

    function show(target) {
        if (!months[target]) return;
        hideEvents();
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
        if (!mobile.matches || !event.isPrimary || !event.target.closest('.month-panel') ||
            event.target.closest('.day-tooltip')) return;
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
