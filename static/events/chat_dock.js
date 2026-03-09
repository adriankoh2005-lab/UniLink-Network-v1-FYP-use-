(() => {
    const dock = document.querySelector("[data-chat-dock]");
    if (!dock) {
        return;
    }

    const friendsUrl = dock.dataset.friendsUrl;
    const threadTemplate = dock.dataset.threadUrlTemplate;
    const sendTemplate = dock.dataset.sendUrlTemplate;
    const editTemplate = dock.dataset.editUrlTemplate;
    const deleteTemplate = dock.dataset.deleteUrlTemplate;
    const launcher = dock.querySelector("[data-chat-launcher]");
    const launcherBadge = dock.querySelector("[data-chat-launcher-badge]");
    const contactsPanel = dock.querySelector("[data-chat-contacts]");
    const contactsList = dock.querySelector("[data-chat-contacts-list]");
    const closeContactsButton = dock.querySelector("[data-chat-close-contacts]");
    const windowsHost = dock.querySelector("[data-chat-windows]");

    const STORAGE_KEY = "campusNexusOpenChatWindows";
    const openWindows = new Map();
    let friends = [];
    const mobileDrawerMedia = window.matchMedia("(max-width: 62rem)");
    const syncChatOpenState = () => {
        document.body.classList.toggle("has-open-chat-windows", openWindows.size > 0);
    };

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

    const parseStored = () => {
        try {
            const raw = localStorage.getItem(STORAGE_KEY);
            if (!raw) {
                return [];
            }
            const data = JSON.parse(raw);
            if (!Array.isArray(data)) {
                return [];
            }
            return data.filter((value) => typeof value === "string" && value.trim());
        } catch (error) {
            return [];
        }
    };

    const persistOpenWindows = () => {
        try {
            localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.from(openWindows.keys())));
        } catch (error) {
            // Ignore storage failures.
        }
    };

    const getCsrfToken = () => {
        const target = document.cookie
            .split(";")
            .map((entry) => entry.trim())
            .find((entry) => entry.startsWith("csrftoken="));
        return target ? decodeURIComponent(target.split("=")[1]) : "";
    };

    const replaceUsername = (template, username) => template.replace("__username__", encodeURIComponent(username));
    const replaceMessageUrl = (template, username, messageId) => (
        template
            .replace("__username__", encodeURIComponent(username))
            .replace("/0/", `/${encodeURIComponent(String(messageId))}/`)
    );

    const escapeHtml = (value) => {
        const div = document.createElement("div");
        div.textContent = value || "";
        return div.innerHTML;
    };

    const fetchJson = async (url, options = {}) => {
        const response = await fetch(url, {
            credentials: "same-origin",
            headers: {
                "X-Requested-With": "XMLHttpRequest",
                ...(options.headers || {}),
            },
            ...options,
        });
        if (!response.ok) {
            throw new Error(`Request failed: ${response.status}`);
        }
        return response.json();
    };

    const toggleContacts = (show) => {
        const shouldShow = typeof show === "boolean" ? show : contactsPanel.hasAttribute("hidden");
        if (shouldShow) {
            contactsPanel.removeAttribute("hidden");
        } else {
            contactsPanel.setAttribute("hidden", "hidden");
        }
    };

    const normalizeUnreadCount = (row) => {
        const parsed = Number.parseInt(row?.unread_count, 10);
        if (Number.isNaN(parsed) || parsed < 0) {
            return 0;
        }
        return parsed;
    };

    const visibleUnreadCount = (row) => (openWindows.has(row.username) ? 0 : normalizeUnreadCount(row));

    const setLauncherState = (visible, unreadTotal) => {
        if (!launcher || !launcherBadge) {
            return;
        }
        if (visible) {
            launcher.removeAttribute("hidden");
            launcher.style.display = "inline-flex";
            launcherBadge.removeAttribute("hidden");
            launcherBadge.style.display = "inline-flex";
            launcherBadge.textContent = String(unreadTotal);
            return;
        }
        launcher.setAttribute("hidden", "hidden");
        launcher.style.display = "none";
        launcherBadge.setAttribute("hidden", "hidden");
        launcherBadge.style.display = "none";
        launcherBadge.textContent = "";
    };

    const renderContacts = () => {
        if (!contactsList || !launcher || !launcherBadge || !contactsPanel) {
            return;
        }

        if (openWindows.size > 0) {
            setLauncherState(false, 0);
            toggleContacts(false);
            return;
        }

        const unreadFriends = friends.filter((row) => visibleUnreadCount(row) > 0);
        const unreadTotal = unreadFriends.reduce((sum, row) => sum + visibleUnreadCount(row), 0);

        if (unreadTotal > 0) {
            setLauncherState(true, unreadTotal);
        } else {
            setLauncherState(false, 0);
            toggleContacts(false);
            contactsList.innerHTML = '<p class="chat-empty">No unread messages.</p>';
            return;
        }

        contactsList.innerHTML = unreadFriends
            .map((row) => {
                const unread = visibleUnreadCount(row);
                return `
                    <button type="button" class="chat-contact" data-chat-open="${escapeHtml(row.username)}">
                        <span class="chat-contact-left">
                            <span class="status-dot ${row.is_online ? "online" : "offline"}"></span>
                            <span>${escapeHtml(row.name || row.username)}</span>
                        </span>
                        <span class="chat-contact-right">
                            ${unread > 0 ? `<span class="chat-unread">${unread}</span>` : ""}
                        </span>
                    </button>
                `;
            })
            .join("");
    };

    const createMessageNode = (username, message) => {
        const wrap = document.createElement("div");
        wrap.className = `chat-bubble ${message.mine ? "mine" : "theirs"}`;
        if (message.is_deleted_for_everyone) {
            wrap.classList.add("is-deleted");
        }
        wrap.dataset.chatMessageId = String(message.id);
        wrap.dataset.chatMessageUser = username;

        const text = document.createElement("p");
        text.textContent = message.body;

        const time = document.createElement("small");
        time.textContent = `${message.created_at}${message.edited_at ? " (edited)" : ""}`;

        wrap.appendChild(text);
        wrap.appendChild(time);

        const actions = document.createElement("div");
        actions.className = "chat-bubble-actions";

        if (message.mine && message.can_edit && !message.is_deleted_for_everyone) {
            const editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.className = "chat-bubble-action";
            editBtn.textContent = "Edit";
            editBtn.setAttribute("data-chat-edit-message", String(message.id));
            editBtn.setAttribute("data-chat-message-user", username);
            actions.appendChild(editBtn);
        }

        if (message.can_delete_me && !message.is_deleted_for_everyone) {
            const deleteMeBtn = document.createElement("button");
            deleteMeBtn.type = "button";
            deleteMeBtn.className = "chat-bubble-action";
            deleteMeBtn.textContent = "Delete for Me";
            deleteMeBtn.setAttribute("data-chat-delete-message", String(message.id));
            deleteMeBtn.setAttribute("data-chat-delete-mode", "me");
            deleteMeBtn.setAttribute("data-chat-message-user", username);
            actions.appendChild(deleteMeBtn);
        }

        if (message.mine && message.can_delete_everyone && !message.is_deleted_for_everyone) {
            const deleteAllBtn = document.createElement("button");
            deleteAllBtn.type = "button";
            deleteAllBtn.className = "chat-bubble-action";
            deleteAllBtn.textContent = "Delete for Everyone";
            deleteAllBtn.setAttribute("data-chat-delete-message", String(message.id));
            deleteAllBtn.setAttribute("data-chat-delete-mode", "everyone");
            deleteAllBtn.setAttribute("data-chat-message-user", username);
            actions.appendChild(deleteAllBtn);
        }

        if (actions.childElementCount > 0) {
            wrap.appendChild(actions);
        }
        return wrap;
    };

    const createWindow = (username) => {
        const frame = document.createElement("article");
        frame.className = "chat-window";
        frame.dataset.chatWindow = username;

        frame.innerHTML = `
            <header class="chat-window-head">
                <button type="button" class="chat-window-user" data-chat-focus="${escapeHtml(username)}">${escapeHtml(username)}</button>
                <div class="chat-window-actions">
                    <button type="button" data-chat-minimize="${escapeHtml(username)}" aria-label="Minimize">_</button>
                    <button type="button" data-chat-close="${escapeHtml(username)}" aria-label="Close">x</button>
                </div>
            </header>
            <div class="chat-window-body" data-chat-body>
                <p class="chat-empty">Loading messages...</p>
            </div>
            <form class="chat-window-form" data-chat-form>
                <textarea rows="2" maxlength="1200" placeholder="Type a message..."></textarea>
                <button type="submit">Send</button>
            </form>
        `;

        windowsHost.appendChild(frame);
        openWindows.set(username, frame);
        persistOpenWindows();
        syncChatOpenState();
        return frame;
    };

    const closeWindow = (username) => {
        const frame = openWindows.get(username);
        if (frame) {
            frame.remove();
        }
        openWindows.delete(username);
        persistOpenWindows();
        syncChatOpenState();
        renderContacts();
        refreshFriends();
    };

    const closeAllWindows = (exceptUsername = "") => {
        Array.from(openWindows.keys()).forEach((username) => {
            if (exceptUsername && username === exceptUsername) {
                return;
            }
            closeWindow(username);
        });
    };

    const setWindowTitle = (username, friend) => {
        const frame = openWindows.get(username);
        if (!frame) {
            return;
        }
        const titleButton = frame.querySelector(".chat-window-user");
        if (!titleButton) {
            return;
        }
        const onlineText = friend && friend.is_online ? " (ONLINE)" : " (OFFLINE)";
        titleButton.textContent = `${friend?.name || username}${onlineText}`;
    };

    const loadThread = async (username, forceScroll = false) => {
        const frame = openWindows.get(username);
        if (!frame) {
            return;
        }

        const body = frame.querySelector("[data-chat-body]");
        if (!body) {
            return;
        }

        const nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 36;
        try {
            const payload = await fetchJson(replaceUsername(threadTemplate, username));
            setWindowTitle(username, payload.friend || null);
            friends = friends.map((row) =>
                row.username === username ? { ...row, unread_count: 0 } : row
            );
            renderContacts();

            if (!payload.messages || !payload.messages.length) {
                body.innerHTML = '<p class="chat-empty">No messages yet.</p>';
                return;
            }

            body.innerHTML = "";
            payload.messages.forEach((message) => {
                body.appendChild(createMessageNode(username, message));
            });

            if (forceScroll || nearBottom) {
                body.scrollTop = body.scrollHeight;
            }
        } catch (error) {
            body.innerHTML = '<p class="chat-empty">Unable to load chat.</p>';
        }
    };

    const sendMessage = async (username, text) => {
        await fetchJson(replaceUsername(sendTemplate, username), {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
            },
            body: JSON.stringify({ body: text }),
        });
    };

    const editMessage = async (username, messageId, text) => {
        await fetchJson(replaceMessageUrl(editTemplate, username, messageId), {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
            },
            body: JSON.stringify({ body: text }),
        });
    };

    const deleteMessage = async (username, messageId, mode) => {
        await fetchJson(replaceMessageUrl(deleteTemplate, username, messageId), {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
            },
            body: JSON.stringify({ mode }),
        });
    };

    const openWindow = async (username) => {
        if (!username) {
            return;
        }

        closeMobileDrawers();
        if (mobileDrawerMedia.matches) {
            closeAllWindows(username);
            document.dispatchEvent(new CustomEvent("uln:close-ai-floating"));
        }

        let frame = openWindows.get(username);
        if (!frame) {
            frame = createWindow(username);
        }
        openWindows.delete(username);
        openWindows.set(username, frame);
        persistOpenWindows();
        frame.classList.remove("is-collapsed");
        renderContacts();

        await loadThread(username, true);
        renderContacts();
    };

    const refreshFriends = async () => {
        try {
            const payload = await fetchJson(friendsUrl);
            friends = Array.isArray(payload.friends)
                ? payload.friends.map((row) => ({
                    ...row,
                    unread_count: normalizeUnreadCount(row),
                }))
                : [];
            renderContacts();
        } catch (error) {
            // Ignore polling failures.
        }
    };

    const refreshWindows = async () => {
        const names = Array.from(openWindows.keys());
        for (const username of names) {
            // eslint-disable-next-line no-await-in-loop
            await loadThread(username, false);
        }
    };

    const bootstrap = () => {
        const stored = parseStored();
        const limitedStored = mobileDrawerMedia.matches ? stored.slice(-1) : stored;
        limitedStored.forEach((username) => {
            createWindow(username);
            loadThread(username, true);
        });
        syncChatOpenState();

        refreshFriends();
        setInterval(() => {
            refreshFriends();
            refreshWindows();
        }, 5000);
    };

    document.addEventListener("click", (event) => {
        const openTrigger = event.target.closest("[data-chat-open]");
        if (openTrigger) {
            const username = openTrigger.getAttribute("data-chat-open");
            if (username) {
                event.preventDefault();
                openWindow(username);
            }
            return;
        }

        const closeTrigger = event.target.closest("[data-chat-close]");
        if (closeTrigger) {
            const username = closeTrigger.getAttribute("data-chat-close");
            if (username) {
                closeWindow(username);
            }
            return;
        }

        const minimizeTrigger = event.target.closest("[data-chat-minimize]");
        if (minimizeTrigger) {
            const username = minimizeTrigger.getAttribute("data-chat-minimize");
            const frame = username ? openWindows.get(username) : null;
            if (frame) {
                frame.classList.toggle("is-collapsed");
            }
            return;
        }

        const editTrigger = event.target.closest("[data-chat-edit-message]");
        if (editTrigger) {
            const messageId = editTrigger.getAttribute("data-chat-edit-message");
            const username = editTrigger.getAttribute("data-chat-message-user");
            const frame = username ? openWindows.get(username) : null;
            if (!messageId || !username || !frame) {
                return;
            }
            const bubble = frame.querySelector(`[data-chat-message-id='${String(messageId)}']`);
            const currentText = bubble ? (bubble.querySelector("p")?.textContent || "").trim() : "";
            const nextText = window.prompt("Edit message", currentText);
            if (nextText === null) {
                return;
            }
            const trimmed = nextText.trim();
            if (!trimmed) {
                return;
            }
            editMessage(username, messageId, trimmed)
                .then(() => loadThread(username, false))
                .then(() => refreshFriends())
                .catch(() => {
                    // Keep silent in UI for now.
                });
            return;
        }

        const deleteTrigger = event.target.closest("[data-chat-delete-message]");
        if (deleteTrigger) {
            const messageId = deleteTrigger.getAttribute("data-chat-delete-message");
            const mode = (deleteTrigger.getAttribute("data-chat-delete-mode") || "me").toLowerCase();
            const username = deleteTrigger.getAttribute("data-chat-message-user");
            if (!messageId || !username) {
                return;
            }
            const confirmText = mode === "everyone"
                ? "Delete this message for everyone?"
                : "Delete this message for you?";
            if (!window.confirm(confirmText)) {
                return;
            }
            deleteMessage(username, messageId, mode)
                .then(() => loadThread(username, false))
                .then(() => refreshFriends())
                .catch(() => {
                    // Keep silent in UI for now.
                });
            return;
        }

        if (
            contactsPanel &&
            !contactsPanel.hasAttribute("hidden") &&
            !event.target.closest("[data-chat-contacts]") &&
            !event.target.closest("[data-chat-launcher]")
        ) {
            toggleContacts(false);
        }
    });

    document.addEventListener("uln:close-friend-chat-windows", () => {
        closeAllWindows();
    });

    const enforceMobileWindowLimit = () => {
        if (!mobileDrawerMedia.matches) {
            return;
        }
        const names = Array.from(openWindows.keys());
        if (names.length <= 1) {
            return;
        }
        names.slice(0, -1).forEach((username) => closeWindow(username));
    };
    if (typeof mobileDrawerMedia.addEventListener === "function") {
        mobileDrawerMedia.addEventListener("change", enforceMobileWindowLimit);
    } else if (typeof mobileDrawerMedia.addListener === "function") {
        mobileDrawerMedia.addListener(enforceMobileWindowLimit);
    }

    if (launcher) {
        launcher.addEventListener("click", () => toggleContacts());
    }

    if (closeContactsButton) {
        closeContactsButton.addEventListener("click", () => toggleContacts(false));
    }

    windowsHost.addEventListener("submit", async (event) => {
        const form = event.target.closest("[data-chat-form]");
        if (!form) {
            return;
        }
        event.preventDefault();

        const frame = form.closest("[data-chat-window]");
        const username = frame ? frame.dataset.chatWindow : "";
        const textArea = form.querySelector("textarea");
        const sendButton = form.querySelector("button[type='submit']");
        const text = (textArea?.value || "").trim();

        if (!username || !text) {
            return;
        }

        if (sendButton) {
            sendButton.disabled = true;
        }
        try {
            await sendMessage(username, text);
            if (textArea) {
                textArea.value = "";
            }
            await loadThread(username, true);
            refreshFriends();
        } catch (error) {
            // Keep silent in UI for now.
        } finally {
            if (sendButton) {
                sendButton.disabled = false;
            }
        }
    });

    bootstrap();
})();
