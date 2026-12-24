(() => {
    const skip = document.querySelector('.skip');
    skip.hidden = false;
    skip.addEventListener('click', () => document.getElementById('main').focus());
})();
