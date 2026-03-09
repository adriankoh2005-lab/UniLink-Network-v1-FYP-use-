(() => {
    const root = document.documentElement;
    const toggles = document.querySelectorAll("[data-theme-toggle]");
    if (!toggles.length) {
        return;
    }

    const persistTheme = (theme) => {
        try {
            localStorage.setItem("theme", theme);
        } catch (error) {
            // Ignore storage errors.
        }
        // One-year cookie fallback for persistence across browser restarts.
        document.cookie = `theme=${encodeURIComponent(theme)}; max-age=31536000; path=/; samesite=lax`;
    };

    const currentTheme = () => (root.getAttribute("data-theme") === "dark" ? "dark" : "light");

    const updateLabels = () => {
        const dark = currentTheme() === "dark";
        toggles.forEach((toggle) => {
            const darkLabel = toggle.dataset.labelDark || "Dark Mode: On";
            const lightLabel = toggle.dataset.labelLight || "Dark Mode: Off";
            toggle.textContent = dark ? darkLabel : lightLabel;
            toggle.setAttribute("aria-pressed", dark ? "true" : "false");
        });
    };

    toggles.forEach((toggle) => {
        toggle.addEventListener("click", () => {
            const next = currentTheme() === "dark" ? "light" : "dark";
            root.setAttribute("data-theme", next);
            persistTheme(next);
            updateLabels();
        });
    });

    updateLabels();
})();
