(() => {
    const card = document.querySelector(".mini-calendar-card");
    if (!card) {
        return;
    }
    const dataEl = document.getElementById("mini-calendar-events-data");

    const now = new Date();
    const parsedYear = Number.parseInt(card.dataset.miniYear || "0", 10);
    const parsedMonth = Number.parseInt(card.dataset.miniMonth || "0", 10);
    const initialYear = parsedYear > 0 ? parsedYear : now.getFullYear();
    const initialMonth = parsedMonth >= 1 && parsedMonth <= 12 ? parsedMonth : now.getMonth() + 1;

    const grid = card.querySelector("[data-mini-calendar-grid]");
    const dayLabel = card.querySelector("[data-mini-day-label]");
    const dayEventsWrap = card.querySelector("[data-mini-day-events]");
    const monthTitle = card.querySelector("[data-mini-month-title]");
    const monthToggleButtons = Array.from(card.querySelectorAll("[data-mini-month-toggle]"));
    const monthPicker = card.querySelector("[data-mini-month-picker]");
    const monthSelect = card.querySelector("[data-mini-month-select]");
    const yearSelect = card.querySelector("[data-mini-year-select]");
    const monthApplyButton = card.querySelector("[data-mini-month-apply]");
    const calendarUrl = card.dataset.miniCalendarUrl || "/calendar/";
    const apiUrl = card.dataset.miniApiUrl || "/calendar/api/mini/";
    if (!grid || !dayLabel || !dayEventsWrap || !monthTitle) {
        return;
    }

    let eventsByDate = {};
    if (dataEl) {
        try {
            eventsByDate = JSON.parse(dataEl.textContent || "{}");
        } catch (error) {
            eventsByDate = {};
        }
    }

    const initialSelectedButton = card.querySelector("[data-mini-day].selected");
    const initialSelectedDay = initialSelectedButton
        ? Number.parseInt(initialSelectedButton.dataset.miniDay || "0", 10)
        : 0;
    const state = {
        year: initialYear,
        month: initialMonth,
        selectedDay: initialSelectedDay || 1,
        monthLabel: monthTitle.textContent.trim(),
    };

    const toIso = (year, month, day) =>
        `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;

    const formatDayLabel = (isoDate) => {
        const [y, m, d] = isoDate.split("-").map((value) => Number.parseInt(value, 10));
        const dt = new Date(y, m - 1, d);
        return `${dt.toLocaleDateString("en-US", { weekday: "long" })}, ${dt.toLocaleDateString("en-US", {
            day: "numeric",
            month: "long",
        })}`;
    };

    const formatMonthLabel = (year, month) =>
        new Date(year, month - 1, 1).toLocaleDateString("en-US", {
            month: "long",
            year: "numeric",
        });

    const ensureYearOptions = (selectedYear) => {
        if (!yearSelect) {
            return;
        }
        const minYear = selectedYear - 5;
        const maxYear = selectedYear + 5;
        yearSelect.innerHTML = "";
        for (let year = minYear; year <= maxYear; year += 1) {
            const option = document.createElement("option");
            option.value = String(year);
            option.textContent = String(year);
            yearSelect.appendChild(option);
        }
        yearSelect.value = String(selectedYear);
    };

    const syncPickerValues = () => {
        if (monthSelect) {
            monthSelect.value = String(state.month);
        }
        if (yearSelect) {
            const hasYear = Array.from(yearSelect.options).some(
                (option) => Number.parseInt(option.value || "0", 10) === state.year
            );
            if (!hasYear) {
                ensureYearOptions(state.year);
            } else {
                yearSelect.value = String(state.year);
            }
        }
    };

    const renderGrid = () => {
        monthTitle.textContent = state.monthLabel || formatMonthLabel(state.year, state.month);
        grid.innerHTML = "";

        const firstDayIndex = new Date(state.year, state.month - 1, 1).getDay();
        const daysInMonth = new Date(state.year, state.month, 0).getDate();
        const totalCells = Math.ceil((firstDayIndex + daysInMonth) / 7) * 7;

        if (state.selectedDay < 1 || state.selectedDay > daysInMonth) {
            state.selectedDay = 1;
        }

        for (let cell = 0; cell < totalCells; cell += 1) {
            if (cell < firstDayIndex || cell >= firstDayIndex + daysInMonth) {
                const muted = document.createElement("span");
                muted.className = "mini-calendar-day muted";
                muted.setAttribute("aria-hidden", "true");
                grid.appendChild(muted);
                continue;
            }

            const dayNumber = cell - firstDayIndex + 1;
            const isoDate = toIso(state.year, state.month, dayNumber);
            const button = document.createElement("button");
            button.type = "button";
            button.className = "mini-calendar-day";
            button.dataset.miniDay = String(dayNumber);
            button.textContent = String(dayNumber);

            if ((eventsByDate[isoDate] || []).length > 0) {
                button.classList.add("has-event");
            }
            if (dayNumber === state.selectedDay) {
                button.classList.add("selected");
            }

            button.addEventListener("click", () => {
                selectDay(dayNumber);
            });
            grid.appendChild(button);
        }
    };

    const renderDetails = (day) => {
        const isoDate = toIso(state.year, state.month, day);
        dayLabel.textContent = formatDayLabel(isoDate);
        dayEventsWrap.innerHTML = "";

        const events = eventsByDate[isoDate] || [];
        if (!events.length) {
            const empty = document.createElement("p");
            empty.className = "helper";
            empty.textContent = "No event.";
            dayEventsWrap.appendChild(empty);
            const openLink = document.createElement("a");
            openLink.className = "mini-calendar-open-link";
            openLink.href = calendarUrl;
            openLink.textContent = "Open Calendar";
            dayEventsWrap.appendChild(openLink);
            return;
        }

        const summary = document.createElement("p");
        summary.className = "mini-calendar-summary";
        summary.textContent = `${events.length} involved event(s)`;
        dayEventsWrap.appendChild(summary);

        const list = document.createElement("ul");
        list.className = "mini-calendar-list";
        events.forEach((eventItem) => {
            const item = document.createElement("li");
            item.textContent = `${eventItem.title} (${eventItem.start_at})`;
            list.appendChild(item);
        });
        dayEventsWrap.appendChild(list);

        const openLink = document.createElement("a");
        openLink.className = "mini-calendar-open-link";
        openLink.href = calendarUrl;
        openLink.textContent = "Open Calendar";
        dayEventsWrap.appendChild(openLink);
    };

    const selectDay = (day) => {
        state.selectedDay = day;
        const dayButtons = Array.from(card.querySelectorAll("[data-mini-day]"));
        dayButtons.forEach((button) => {
            button.classList.toggle("selected", Number.parseInt(button.dataset.miniDay || "0", 10) === day);
        });
        renderDetails(day);
    };

    const setPickerOpen = (open) => {
        if (!monthPicker) {
            return;
        }
        monthPicker.hidden = !open;
        monthToggleButtons.forEach((button) => {
            button.setAttribute("aria-expanded", open ? "true" : "false");
        });
    };

    const loadMonth = async (year, month) => {
        const url = new URL(apiUrl, window.location.origin);
        url.searchParams.set("year", String(year));
        url.searchParams.set("month", String(month));

        const response = await fetch(url.toString(), {
            method: "GET",
            credentials: "same-origin",
            headers: { Accept: "application/json" },
        });
        if (!response.ok) {
            throw new Error(`Mini calendar API failed (${response.status})`);
        }

        const payload = await response.json();
        state.year = Number.parseInt(payload.year, 10) || year;
        state.month = Number.parseInt(payload.month, 10) || month;
        state.monthLabel = payload.month_label || formatMonthLabel(state.year, state.month);
        eventsByDate = payload.events_by_date || {};

        state.selectedDay = Number.parseInt(payload.today_day || "0", 10);
        if (state.selectedDay < 1) {
            state.selectedDay = 1;
        }

        ensureYearOptions(state.year);
        syncPickerValues();
        renderGrid();
        selectDay(state.selectedDay);
    };

    ensureYearOptions(state.year);
    syncPickerValues();

    monthToggleButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const shouldOpen = monthPicker ? monthPicker.hidden : false;
            setPickerOpen(shouldOpen);
            if (!monthPicker || monthPicker.hidden) {
                return;
            }
            if (monthSelect) {
                monthSelect.focus();
            } else if (yearSelect) {
                yearSelect.focus();
            }
        });
    });

    if (monthApplyButton && monthSelect && yearSelect) {
        monthApplyButton.addEventListener("click", async () => {
            const pickedMonth = Number.parseInt(monthSelect.value || "0", 10);
            const pickedYear = Number.parseInt(yearSelect.value || "0", 10);
            if (pickedMonth < 1 || pickedMonth > 12 || pickedYear < 1970 || pickedYear > 2100) {
                return;
            }

            monthApplyButton.disabled = true;
            try {
                await loadMonth(pickedYear, pickedMonth);
                setPickerOpen(false);
            } catch (error) {
                // Keep current month view if the request fails.
            } finally {
                monthApplyButton.disabled = false;
            }
        });
    }

    document.addEventListener("click", (event) => {
        if (!monthPicker || monthPicker.hidden) {
            return;
        }
        if (!card.contains(event.target)) {
            setPickerOpen(false);
        }
    });

    renderGrid();
    if (state.selectedDay > 0) {
        selectDay(state.selectedDay);
    }
})();
