(() => {
    const body = document.body;
    const backdrop = document.querySelector("[data-drawer-backdrop]");
    const openButtons = Array.from(document.querySelectorAll("[data-open-drawer]"));
    const closeButtons = Array.from(document.querySelectorAll("[data-close-drawer]"));
    if (!body || !backdrop || !openButtons.length) {
        return;
    }

    const openClassByDrawer = {
        sidebar: "is-sidebar-open",
        "right-rail": "is-right-rail-open",
    };

    const closeAll = () => {
        Object.values(openClassByDrawer).forEach((className) => {
            body.classList.remove(className);
        });
        body.classList.remove("drawer-open");
        backdrop.hidden = true;
    };

    const openDrawer = (drawerName) => {
        const className = openClassByDrawer[drawerName];
        if (!className) {
            return;
        }
        Object.values(openClassByDrawer).forEach((name) => {
            body.classList.remove(name);
        });
        body.classList.add(className);
        body.classList.add("drawer-open");
        backdrop.hidden = false;
    };

    openButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const drawerName = button.getAttribute("data-open-drawer");
            if (!drawerName) {
                return;
            }
            openDrawer(drawerName);
        });
    });

    closeButtons.forEach((button) => {
        button.addEventListener("click", () => {
            closeAll();
        });
    });

    backdrop.addEventListener("click", closeAll);

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            closeAll();
        }
    });

    const mobileMedia = window.matchMedia("(max-width: 62rem)");
    const closeOnDesktop = (event) => {
        if (!event.matches) {
            closeAll();
        }
    };

    if (typeof mobileMedia.addEventListener === "function") {
        mobileMedia.addEventListener("change", closeOnDesktop);
    } else if (typeof mobileMedia.addListener === "function") {
        mobileMedia.addListener(closeOnDesktop);
    }
})();

