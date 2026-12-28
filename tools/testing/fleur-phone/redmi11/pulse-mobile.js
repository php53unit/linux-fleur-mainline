(() => {
    const root = document.documentElement;
    const narrow = matchMedia("(max-width: 899px)");
    function route() {
        root.dataset.pulsePane = /^#\/?(room|user|group|space|directory|settings|search)(\/|$|\?)/.test(location.hash)
            ? "room" : "list";
    }
    route();
    addEventListener("hashchange", route);
    // A tap on the current room does not change its URL.
    document.addEventListener("click", event => {
        if (!narrow.matches || event.button !== 0) return;
        const row = event.target.closest(".mx_RoomListItemView");
        if (row && !event.target.closest('[aria-haspopup="menu"], [data-radix-collection-item] [role="menuitem"]')) {
            root.dataset.pulsePane = "room";
        }
    }, true);
    document.addEventListener("keydown", event => {
        if (event.key !== "Escape" || event.defaultPrevented || !narrow.matches) return;
        if (document.querySelector('.mx_Dialog, .mx_ContextualMenu, [role="menu"], .mx_RightPanel')) return;
        if (event.target.closest('input,textarea,[contenteditable=true]')) return;
        root.dataset.pulsePane = "list";
    });
})();
