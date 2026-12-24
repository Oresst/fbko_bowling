// В атрибуте лежат только данные. Имена и подписи вставляем как текст.
const divisionTabs = (() => {
    function element(tag, className = '', text = '') {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== '') node.textContent = text;
        return node;
    }

    function athlete(player, name = player.name) {
        if (!player.url) return document.createTextNode(name);
        const link = element('a', 'athlete-link', name);
        link.href = player.url;
        return link;
    }

    function init(render) {
        const root = document.querySelector('[data-divisions]');
        const divisions = JSON.parse(root.dataset.divisions);
        const links = [...root.querySelectorAll('a[data-division]')];
        let previous;

        function update(source) {
            const params = new URLSearchParams(location.search);
            const code = params.getAll('division').at(-1);
            const division = Object.hasOwn(divisions, code) ? code : 'men';
            const label = links.find(link => link.dataset.division === division).textContent;
            for (const link of links) {
                if (link.dataset.division === division) link.setAttribute('aria-current', 'page');
                else link.removeAttribute('aria-current');
            }
            render({
                root, division, label, data: divisions[division], params, source,
                initial: previous === undefined, changed: previous !== undefined && previous !== division,
            });
            previous = division;
        }

        root.addEventListener('click', event => {
            const link = event.target.closest('a[data-division], a[aria-controls], .pagination a');
            if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey ||
                event.shiftKey || event.altKey) return;
            event.preventDefault();
            if (link.href !== location.href) history.pushState(null, '', link.href);
            update(link);
        });
        window.addEventListener('popstate', () => update());
        update();
    }

    return {init, element, athlete};
})();
