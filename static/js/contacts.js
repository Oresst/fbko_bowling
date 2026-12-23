document.querySelectorAll('.copy-contact').forEach(button => {
    const label = button.querySelector('span');
    const initial = label.textContent;
    let timer;

    button.hidden = false;
    button.addEventListener('click', async () => {
        clearTimeout(timer);
        try {
            await navigator.clipboard.writeText(button.dataset.copy);
            label.textContent = 'Скопировано';
        } catch {
            const range = document.createRange();
            range.selectNodeContents(button.closest('.contact-card').querySelector('strong'));
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
            label.textContent = 'Скопируйте вручную';
        }
        timer = setTimeout(() => { label.textContent = initial; }, 2500);
    });
});
