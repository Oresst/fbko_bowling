(() => {
    const notice = document.querySelector('.cookie-notice');
    const marker = 'fbko_notice=' + notice.dataset.version;

    function showIfNeeded() {
        try {
            notice.hidden = document.cookie.split(/;\s*/).includes(marker);
        } catch {
            notice.hidden = false;
        }
    }

    const dismiss = notice.querySelector('button');
    dismiss.hidden = false;
    dismiss.addEventListener('click', () => {
        notice.hidden = true;
        const expires = new Date();
        expires.setUTCFullYear(expires.getUTCFullYear() + 1);
        const secure = location.protocol === 'https:' ? '; Secure' : '';
        try {
            document.cookie = marker + '; Path=/; SameSite=Lax; Expires=' + expires.toUTCString() + secure;
        } catch {
            // Если браузер запретил cookie, закрываем уведомление только на этой странице.
        }
    });

    showIfNeeded();
    window.addEventListener('pageshow', event => {
        if (event.persisted) showIfNeeded();
    });
})();
