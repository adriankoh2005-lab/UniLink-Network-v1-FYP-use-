(() => {
    window.__aiHelperReady = true;
    const userKey = document.body?.dataset?.aiUserKey || "guest";
    const STORAGE_KEY = `ulnAiHelperStateV1:${userKey}`;
    const MAX_MESSAGES = 40;
    const MAX_OPTIONS = 8;
    const RETENTION_DAYS = 30;
    const RETENTION_MS = RETENTION_DAYS * 24 * 60 * 60 * 1000;
    const cutoffTs = Date.now() - RETENTION_MS;

    const widgets = Array.from(document.querySelectorAll("[data-ai-widget]"));
    const fab = document.querySelector("[data-ai-fab]");
    if (!widgets.length || !fab) {
        return;
    }

    const parseStoredState = () => {
        try {
            const raw = localStorage.getItem(STORAGE_KEY);
            if (!raw) {
                return null;
            }
            const parsed = JSON.parse(raw);
            if (!parsed || typeof parsed !== "object") {
                return null;
            }
            return parsed;
        } catch (error) {
            return null;
        }
    };

    const state = {
        floatingOpen: false,
        floatingCollapsed: false,
        messages: [],
        options: [],
        pending: false,
        ...(parseStoredState() || {}),
    };
    const mobileDrawerMedia = window.matchMedia("(max-width: 62rem)");

    const closeMobileDrawers = () => {
        if (!mobileDrawerMedia.matches) {
            return;
        }
        document.body.classList.remove("is-sidebar-open", "is-right-rail-open", "drawer-open");
        const backdrop = document.querySelector("[data-drawer-backdrop]");
        if (backdrop) {
            backdrop.hidden = true;
        }
    };

    state.messages = Array.isArray(state.messages)
        ? state.messages
            .filter((row) => row && typeof row.text === "string")
            .filter((row) => {
                if (!row.createdAt) return true;
                const ts = Number(row.createdAt);
                return Number.isFinite(ts) && ts >= cutoffTs;
            })
            .slice(-MAX_MESSAGES)
        : [];
    state.options = Array.isArray(state.options) ? state.options : [];

    const widgetRefs = widgets.map((element) => ({
        element,
        mode: element.dataset.aiMode || "page",
        apiUrl: element.dataset.aiApiUrl || "",
        history: element.querySelector("[data-ai-history]"),
        options: element.querySelector("[data-ai-options]"),
        close: element.querySelector("[data-ai-close]"),
        minimize: element.querySelector("[data-ai-minimize]"),
    }));
    const chatWindowsHost = document.querySelector("[data-chat-windows]");
    const floatingWidgetRef = widgetRefs.find((row) => row.mode === "floating");
    if (chatWindowsHost && floatingWidgetRef?.element) {
        // Dock AI window into the same strip as friend chat windows so they align side by side.
        floatingWidgetRef.element.classList.add("ai-fab-panel-docked");
        if (floatingWidgetRef.element.parentElement !== chatWindowsHost) {
            chatWindowsHost.appendChild(floatingWidgetRef.element);
        }
    }

    const apiUrl = widgetRefs.find((row) => row.apiUrl)?.apiUrl || "";

    const persist = () => {
        try {
            localStorage.setItem(
                STORAGE_KEY,
                JSON.stringify({
                    floatingOpen: Boolean(state.floatingOpen),
                    floatingCollapsed: Boolean(state.floatingCollapsed),
                    messages: state.messages.slice(-MAX_MESSAGES),
                    options: state.options,
                })
            );
        } catch (error) {
            // Ignore storage write errors.
        }
    };

    const getCsrfToken = () => {
        const tokenPair = document.cookie
            .split(";")
            .map((entry) => entry.trim())
            .find((entry) => entry.startsWith("csrftoken="));
        return tokenPair ? decodeURIComponent(tokenPair.split("=")[1]) : "";
    };

    const setFloatingOpen = (open) => {
        state.floatingOpen = Boolean(open);
        if (!state.floatingOpen) {
            state.floatingCollapsed = false;
        }
        persist();
        renderAll();
    };

    const setFloatingCollapsed = (collapsed) => {
        state.floatingCollapsed = Boolean(collapsed);
        persist();
        renderAll();
    };

    const addMessage = (role, text) => {
        state.messages.push({
            role: role === "user" ? "user" : "assistant",
            text: String(text || "").trim(),
            createdAt: Date.now(),
        });
        state.messages = state.messages.slice(-MAX_MESSAGES);
        persist();
    };

    const createMessageNode = (message) => {
        const wrap = document.createElement("article");
        wrap.className = `ai-message ${message.role === "user" ? "user" : "assistant"}`;

        const text = document.createElement("p");
        text.textContent = message.text;
        wrap.appendChild(text);
        return wrap;
    };

    const createOptionNode = (option) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "ai-option";
        button.textContent = option.label || "Option";
        if (option.description) {
            button.title = option.description;
        }
        if (option.type === "navigate" && option.url) {
            button.dataset.aiNavigate = option.url;
            return button;
        }
        if (option.type === "intent" && option.intent_id) {
            button.dataset.aiIntent = option.intent_id;
            return button;
        }
        if (option.type === "scenario" && option.scenario_id) {
            button.dataset.aiScenario = option.scenario_id;
            return button;
        }
        if (option.type === "faq" && option.faq_id) {
            button.dataset.aiFaq = option.faq_id;
            return button;
        }
        if (option.type === "menu") {
            button.dataset.aiMenu = "1";
            return button;
        }
        button.disabled = true;
        return button;
    };

    const optionGroupMeta = (option) => {
        const optionType = String(option?.type || "").toLowerCase();
        if (optionType === "scenario") return { order: 1, label: "Choose Section" };
        if (optionType === "faq") return { order: 2, label: "Choose Question" };
        if (optionType === "intent") return { order: 3, label: "Quick Action" };
        if (optionType === "navigate") return { order: 4, label: "Open Page" };
        if (optionType === "menu") return { order: 5, label: "Navigation" };
        return { order: 6, label: "Other" };
    };

    const createOptionGroupLabel = (label) => {
        const tag = document.createElement("p");
        tag.className = "ai-option-group-label";
        tag.textContent = label;
        return tag;
    };

    const renderWidget = (ref) => {
        if (ref.mode === "floating") {
            if (state.floatingOpen) {
                ref.element.removeAttribute("hidden");
            } else {
                ref.element.setAttribute("hidden", "hidden");
            }
            ref.element.classList.toggle("is-collapsed", state.floatingCollapsed);
        }

        if (ref.history) {
            ref.history.innerHTML = "";
            state.messages.forEach((message) => {
                ref.history.appendChild(createMessageNode(message));
            });
            ref.history.scrollTop = ref.history.scrollHeight;
        }

        if (ref.options) {
            ref.options.innerHTML = "";
            if (Array.isArray(state.options)) {
                const prepared = state.options
                    .map((option, index) => ({ option, index, meta: optionGroupMeta(option) }))
                    .sort((a, b) => {
                        if (a.meta.order !== b.meta.order) {
                            return a.meta.order - b.meta.order;
                        }
                        return a.index - b.index;
                    });
                let currentGroup = "";
                prepared.forEach((row) => {
                    if (row.meta.label !== currentGroup) {
                        ref.options.appendChild(createOptionGroupLabel(row.meta.label));
                        currentGroup = row.meta.label;
                    }
                    ref.options.appendChild(createOptionNode(row.option));
                });
            }
            const hasOptions = Boolean(ref.options.querySelector(".ai-option"));
            if (hasOptions) {
                ref.options.removeAttribute("hidden");
            } else {
                ref.options.setAttribute("hidden", "hidden");
            }
        }
    };

    const renderAll = () => {
        widgetRefs.forEach(renderWidget);
        document.body.classList.toggle("has-ai-floating-open", state.floatingOpen);
    };

    const postToAssistant = async (payload) => {
        if (!apiUrl) {
            throw new Error("Missing AI API URL");
        }
        const response = await fetch(apiUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
                "X-Requested-With": "XMLHttpRequest",
            },
            body: JSON.stringify(payload),
        });
        if (!response.ok) {
            throw new Error(`AI request failed: ${response.status}`);
        }
        return response.json();
    };

    const requestAssistant = async ({
        message = "",
        intentId = "",
        scenarioId = "",
        faqId = "",
        userEcho = "",
    } = {}) => {
        const trimmedMessage = String(message || "").trim();
        const trimmedIntent = String(intentId || "").trim();
        const trimmedScenario = String(scenarioId || "").trim();
        const trimmedFaq = String(faqId || "").trim();
        const trimmedUserEcho = String(userEcho || "").trim();
        if (!trimmedMessage && !trimmedIntent && !trimmedScenario && !trimmedFaq) {
            return;
        }

        if (trimmedUserEcho) {
            addMessage("user", trimmedUserEcho);
        } else if (trimmedMessage && trimmedMessage.toLowerCase() !== "i want to type my own question.") {
            addMessage("user", trimmedMessage);
        }

        state.pending = true;
        renderAll();

        try {
            const payload = {
                message: trimmedMessage,
                intent_id: trimmedIntent,
                scenario_id: trimmedScenario,
                faq_id: trimmedFaq,
            };
            const result = await postToAssistant(payload);
            const reply = String(result.reply || "").trim() || "I am ready. Please choose one option.";
            addMessage("assistant", reply);
            state.options = Array.isArray(result.options) ? result.options.slice(0, MAX_OPTIONS) : [];
            persist();
        } catch (error) {
            addMessage("assistant", "I cannot connect right now. Try again in a moment.");
        } finally {
            state.pending = false;
            renderAll();
        }
    };

    const onOptionClick = (event) => {
        const button = event.target.closest(".ai-option");
        if (!button) {
            return;
        }
        const intentId = button.dataset.aiIntent || "";
        const scenarioId = button.dataset.aiScenario || "";
        const faqId = button.dataset.aiFaq || "";
        const navigateTo = button.dataset.aiNavigate || "";
        const showMenu = button.dataset.aiMenu === "1";

        if (navigateTo) {
            window.location.href = navigateTo;
            return;
        }
        if (showMenu) {
            requestAssistant({ intentId: "__menu__", userEcho: button.textContent });
            return;
        }
        if (scenarioId) {
            requestAssistant({ scenarioId, userEcho: button.textContent });
            return;
        }
        if (faqId) {
            requestAssistant({ faqId, userEcho: button.textContent });
            return;
        }
        if (intentId) {
            requestAssistant({ intentId, userEcho: button.textContent });
            return;
        }
    };

    widgetRefs.forEach((ref) => {
        if (ref.options) {
            ref.options.addEventListener("click", onOptionClick);
        }
        if (ref.close) {
            ref.close.addEventListener("click", () => setFloatingOpen(false));
        }
        if (ref.minimize) {
            ref.minimize.addEventListener("click", () => {
                if (!state.floatingOpen) {
                    return;
                }
                setFloatingCollapsed(!state.floatingCollapsed);
            });
        }
    });

    const openFloatingFromTrigger = (trigger) => {
        closeMobileDrawers();
        if (mobileDrawerMedia.matches) {
            document.dispatchEvent(new CustomEvent("uln:close-friend-chat-windows"));
        }
        setFloatingOpen(true);
        setFloatingCollapsed(false);
        const scenario = trigger?.getAttribute("data-ai-scenario-launch");
        if (scenario) {
            requestAssistant({ scenarioId: scenario });
        }
    };

    // Delegated fallback so quick access keeps working even if dynamic elements change.
    document.addEventListener("click", (event) => {
        const trigger = event.target.closest("[data-ai-open-floating], [data-ai-fab]");
        if (!trigger) {
            return;
        }
        if (trigger.matches("[data-ai-fab]")) {
            event.preventDefault();
            if (state.floatingOpen) {
                setFloatingOpen(false);
                return;
            }
            openFloatingFromTrigger(trigger);
            return;
        }
        if (trigger.matches("[data-ai-open-floating]")) {
            event.preventDefault();
            openFloatingFromTrigger(trigger);
        }
    });

    document.addEventListener("uln:close-ai-floating", () => {
        setFloatingOpen(false);
    });

    window.addEventListener("storage", (event) => {
        if (event.key !== STORAGE_KEY || !event.newValue) {
            return;
        }
        try {
            const nextState = JSON.parse(event.newValue);
            state.floatingOpen = Boolean(nextState.floatingOpen);
            state.floatingCollapsed = Boolean(nextState.floatingCollapsed);
            state.messages = Array.isArray(nextState.messages) ? nextState.messages.slice(-MAX_MESSAGES) : [];
            state.options = Array.isArray(nextState.options) ? nextState.options : [];
            renderAll();
        } catch (error) {
            // Ignore malformed storage updates.
        }
    });

    const bootstrap = async () => {
        renderAll();
        if (!state.messages.length) {
            await requestAssistant({ intentId: "__menu__" });
        } else {
            renderAll();
        }
    };

    bootstrap();
})();
