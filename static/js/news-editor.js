(() => {
    const form = document.querySelector('form[data-preview]');
    const fields = form.elements;
    const categoryDialog = document.querySelector('#category-dialog');
    const categoryForm = categoryDialog.querySelector('form');
    const createCategory = form.querySelector('.create-category');
    const categoryError = categoryForm.querySelector('[role=alert]');
    const saveCategory = categoryForm.querySelector('[type=submit]');
    const cancelCategory = categoryForm.querySelector('[type=button]');
    createCategory.hidden = false;
    createCategory.onclick = () => {
        categoryForm.reset();
        categoryError.hidden = true;
        categoryDialog.showModal();
    };
    cancelCategory.onclick = () => categoryDialog.close();
    categoryDialog.oncancel = event => {
        if (saveCategory.disabled) event.preventDefault();
    };
    categoryForm.onsubmit = async event => {
        event.preventDefault();
        if (saveCategory.disabled) return;
        saveCategory.disabled = cancelCategory.disabled = true;
        categoryError.hidden = true;
        try {
            const response = await fetch(categoryForm.action, {
                method: 'POST', body: new FormData(categoryForm), redirect: 'error',
            });
            const data = await response.json();
            if (!response.ok) {
                categoryError.textContent = data.error;
                categoryError.hidden = false;
                categoryForm.elements.namedItem('name').focus();
                return;
            }
            const select = fields.category;
            const id = String(data.id);
            if (!Array.from(select.options).some(option => option.value === id)) {
                const next = Array.from(select.options).find(option =>
                    option.value && option.text.localeCompare(data.name, 'ru') > 0);
                select.add(new Option(data.name, id), next || null);
            }
            select.value = id;
            categoryDialog.close();
            select.focus();
        } catch {
            categoryError.textContent = 'Не удалось сохранить рубрику. Попробуйте ещё раз.';
            categoryError.hidden = false;
        } finally {
            saveCategory.disabled = cancelCategory.disabled = false;
        }
    };

    const text = fields.content;
    const preview = document.querySelector('#preview');
    const toggle = form.querySelector('.preview-toggle');
    toggle.hidden = false;
    toggle.addEventListener('click', async () => {
        if (!preview.hidden) {
            preview.hidden = true;
            text.hidden = false;
            toggle.textContent = 'Предпросмотр';
            toggle.setAttribute('aria-pressed', 'false');
            text.focus();
            return;
        }
        toggle.disabled = true;
        try {
            const response = await fetch(form.dataset.preview, {
                method: 'POST',
                headers: {'X-CSRFToken': fields.csrfmiddlewaretoken.value},
                body: new URLSearchParams({content: text.value}),
            });
            if (!response.ok || response.redirected) throw new Error();
            if (text.value.trim()) preview.innerHTML = await response.text();
            else preview.textContent = 'Описание пока пустое.';
        } catch {
            preview.textContent = 'Не удалось получить предпросмотр. Повторите попытку.';
        } finally {
            toggle.disabled = false;
        }
        toggle.setAttribute('aria-pressed', 'true');
        toggle.textContent = 'Редактировать';
        text.hidden = true;
        preview.hidden = false;
    });
    function updateSummary() {
        document.querySelector('#summary-count').textContent = fields.summary.value.length + ' / 500';
    }
    updateSummary();
    fields.summary.addEventListener('input', updateSummary);

    const published = form.hasAttribute('data-published');
    function updateTournament() {
        const linked = Boolean(fields.tournament.value);
        document.querySelector('#content-required').hidden = linked;
        let note = 'Для новости о турнире полное описание можно пропустить.';
        if (linked && !published) note = 'При публикации новости будет опубликован и турнир.';
        if (published && fields.tournament.value !== form.dataset.tournament) {
            note = linked ? 'При сохранении выбранный турнир будет опубликован.' : 'Турнир останется опубликованным.';
        }
        document.querySelector('#tournament-note').textContent = note;
        text.required = !linked;
    }
    updateTournament();
    fields.tournament.addEventListener('change', updateTournament);
    text.addEventListener('invalid', () => { if (text.hidden) toggle.click(); });

    const pdfList = form.querySelector('#pdf-selection');
    fields.pdfs.onchange = () => {
        pdfList.replaceChildren();
        for (const file of fields.pdfs.files) {
            const row = document.createElement('li');
            row.textContent = file.name;
            pdfList.append(row);
        }
        pdfList.hidden = !fields.pdfs.files.length;
    };
    form.classList.add('enhanced');
    const cover = fields.cover;
    const gallery = fields.gallery;
    const library = form.querySelector('#cover-library');
    const currentCover = form.querySelector('#current-cover');
    const switcher = form.querySelector('.cover-switch');
    function showCoverSource(id) {
        for (const button of switcher.children) {
            const panel = document.getElementById(button.getAttribute('aria-controls'));
            panel.hidden = panel.disabled = panel.id !== id;
            button.setAttribute('aria-pressed', String(!panel.hidden));
        }
    }
    if (library.elements.length) {
        switcher.hidden = false;
        for (const button of switcher.children) {
            button.onclick = () => showCoverSource(button.getAttribute('aria-controls'));
        }
        library.elements[0].required = true;
        showCoverSource(currentCover && !library.querySelector(':checked') ? 'cover-upload' : library.id);
    }
    cover.required = !currentCover;
    const clip = n => Math.min(1, Math.max(0, n));
    const crops = new Map();

    function editor(source, input, parent) {
        const node = document.querySelector('#crop-editor').content.firstElementChild.cloneNode(true);
        const box = node.querySelector('.crop-window');
        const image = box.querySelector('img');
        const zoom = node.querySelector('input');
        const url = input ? URL.createObjectURL(source) : source.href;
        box.tabIndex = 0;
        box.setAttribute('aria-label', 'Выбор области фотографии ' + (input ? source.name : source.querySelector('img').alt));
        let x = .5, y = .5, width, height, drag;
        function draw(changed = true) {
            if (!image.naturalWidth) return;
            const ratio = image.naturalWidth / image.naturalHeight / (754 / 386);
            width = Math.max(1, ratio) * zoom.value;
            height = Math.max(1, 1 / ratio) * zoom.value;
            Object.assign(image.style, {
                width: width * 100 + '%', height: height * 100 + '%',
                left: (1 - width) * x * 100 + '%', top: (1 - height) * y * 100 + '%',
            });
            if (changed) crops.set(source, [x, y, Number(zoom.value)]);
        }
        image.onload = () => {
            if (input) {
                URL.revokeObjectURL(url);
            } else {
                const [left, top, w, h] = source.dataset.crop.split(' ').map(Number);
                x = w < image.naturalWidth ? clip(left / (image.naturalWidth - w)) : .5;
                y = h < image.naturalHeight ? clip(top / (image.naturalHeight - h)) : .5;
                zoom.value = Math.min(image.naturalWidth / w, image.naturalHeight / h);
            }
            draw(false);
        };
        image.onerror = () => {
            if (input) URL.revokeObjectURL(url);
            box.textContent = 'Не удалось открыть изображение.';
        };
        image.src = url;
        zoom.addEventListener('input', () => draw());
        box.onpointerdown = e => {
            box.setPointerCapture(e.pointerId);
            drag = [e.clientX, e.clientY, x, y];
        };
        box.onlostpointercapture = () => { drag = null; };
        box.onpointermove = e => {
            if (!drag) return;
            if (width > 1) x = clip(drag[2] - (e.clientX - drag[0]) / (box.clientWidth * (width - 1)));
            if (height > 1) y = clip(drag[3] - (e.clientY - drag[1]) / (box.clientHeight * (height - 1)));
            draw();
        };
        box.onkeydown = e => {
            if (!e.key.startsWith('Arrow')) return;
            e.preventDefault();
            x = clip(x + (e.key === 'ArrowLeft' ? .05 : e.key === 'ArrowRight' ? -.05 : 0));
            y = clip(y + (e.key === 'ArrowUp' ? .05 : e.key === 'ArrowDown' ? -.05 : 0));
            draw();
        };
        const remove = node.querySelector('button');
        if (!input) remove.textContent = 'Отменить кадрирование';
        remove.onclick = () => {
            if (input) {
                const selection = new DataTransfer();
                for (const other of input.files) if (other !== source) selection.items.add(other);
                input.files = selection.files;
            } else {
                source.hidden = parent.querySelector('.edit-crop').hidden = false;
            }
            crops.delete(source);
            node.remove();
        };
        if (input) parent.append(node);
        else parent.prepend(node);
    }

    const savedPhotos = form.querySelectorAll('.saved-photo [data-photo]');
    for (const link of savedPhotos) {
        const parent = link.closest('.saved-photo');
        const button = parent.querySelector('.edit-crop');
        button.hidden = false;
        button.onclick = () => {
            button.hidden = link.hidden = true;
            editor(link, null, parent);
        };
    }

    cover.onchange = () => {
        const target = document.querySelector('#cover-preview');
        target.replaceChildren();
        if (cover.files.length) editor(cover.files[0], cover, target);
    };
    gallery.onchange = () => {
        const target = document.querySelector('#gallery-previews');
        target.replaceChildren();
        for (const file of gallery.files) editor(file, gallery, target);
    };
    form.addEventListener('submit', event => {
        const publishTournament = event.submitter?.value === 'publish' ||
            (published && fields.tournament.value !== form.dataset.tournament);
        let question = '';
        if (publishTournament && fields.tournament.value) {
            question = 'Опубликовать турнир «' + fields.tournament.selectedOptions[0].text + '» вместе с новостью?';
        } else if (event.submitter?.value === 'publish' && form.querySelector('button[name=action][value=save]')) {
            question = 'Опубликовать новость?';
        }
        if (question && !window.confirm(question)) {
            event.preventDefault();
            return;
        }
        const rects = {};
        for (const link of savedPhotos) {
            if (crops.has(link)) rects[link.dataset.photo] = crops.get(link);
        }
        [cover.matches(':disabled') ? null : cover.files[0], ...gallery.files].forEach((file, i) => {
            if (crops.has(file)) rects[i] = crops.get(file);
        });
        fields.crops.value = JSON.stringify(rects);
    });
})();
