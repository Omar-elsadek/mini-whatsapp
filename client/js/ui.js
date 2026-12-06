// ui.js — draws the chat page (owner: P3)
//
// This file only draws. It never talks to the server and never decides
// anything; app.js tells it what to show.
//
// Safety rule (spec 5.1): text from users is ALWAYS put on the page with
// element.textContent, never innerHTML. textContent shows the characters
// exactly as typed, so "<b>", quotes, {}, |, \ and Arabic all appear as-is
// and can never be run as HTML.

const ui = {
  el: {},             // page elements, filled in by init()
  drawnKey: null,     // chat key whose messages are on screen
  drawnIds: new Set(),// ids already drawn in that chat (only new ones animate)

  init() {
    this.el = {
      meLabel: document.getElementById("me-label"),
      search: document.getElementById("chat-search"),
      chatList: document.getElementById("chat-list"),
      chatHeader: document.getElementById("chat-header"),
      chatAvatar: document.getElementById("chat-avatar"),
      chatTitle: document.getElementById("chat-title"),
      chatSubtitle: document.getElementById("chat-subtitle"),
      emptyState: document.getElementById("empty-state"),
      messages: document.getElementById("messages"),
      composer: document.getElementById("composer"),
      input: document.getElementById("message-input"),
      sendBtn: document.getElementById("send-btn"),
      backBtn: document.getElementById("back-btn"),
      logoutBtn: document.getElementById("logout-btn"),
      banner: document.getElementById("conn-banner"),
      bannerText: document.getElementById("conn-text"),
      toast: document.getElementById("toast"),
    };
    this.showNoChat();
  },

  // ---------------------------------------------------------------------------
  // Small building blocks
  // ---------------------------------------------------------------------------

  // Create an element with a class and (optional) text, using textContent.
  make(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  },

  // A small icon (SVG) built with DOM calls. `paths` are SVG path strings.
  // filled = true paints the shapes; otherwise only their outline is drawn.
  icon(paths, filled) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    if (filled) svg.setAttribute("class", "filled");
    for (const d of paths) {
      const path = document.createElementNS(ns, "path");
      path.setAttribute("d", d);
      svg.appendChild(path);
    }
    return svg;
  },

  // Fill an avatar: grey circle with a white person (or two people for a
  // group), plus a green dot when the person is online.
  paintAvatar(avatar, name, isGroup, online) {
    avatar.className = "avatar" + (isGroup ? " group" : "");
    avatar.replaceChildren();
    const person = [
      "M12 12.6a4.3 4.3 0 1 0 0-8.6a4.3 4.3 0 1 0 0 8.6z",
      "M3.5 22c.4-4.6 4-7.4 8.5-7.4s8.1 2.8 8.5 7.4z",
    ];
    const people = [
      "M9 11.6a3.5 3.5 0 1 0 0-7a3.5 3.5 0 1 0 0 7z",
      "M1.8 21c.3-3.9 3.3-6.4 7.2-6.4s6.9 2.5 7.2 6.4z",
      "M16.6 10.8a2.9 2.9 0 1 0 0-5.8a2.9 2.9 0 1 0 0 5.8z",
      "M17.2 21c-.2-2.7-1.3-4.9-3-6.3c.8-.3 1.6-.4 2.4-.4c3.3 0 5.7 2.2 5.9 5.4l.1 1.3z",
    ];
    avatar.appendChild(this.icon(isGroup ? people : person, true));
    if (online) avatar.appendChild(this.make("span", "online-dot"));
  },

  setMe(username) {
    this.el.meLabel.textContent = "Logged in as " + username;
  },

  // ---------------------------------------------------------------------------
  // Left side: list of chats
  // ---------------------------------------------------------------------------
  //
  // sections: [{ label: "Groups", items: [...] }, { label: "People", items: [...] }]
  // item:     { key, name, isGroup, online, preview, time, unread }
  renderChatList(sections, activeKey, onSelect, emptyText) {
    const list = this.el.chatList;
    list.replaceChildren(); // remove the old list

    let total = 0;
    for (const section of sections) {
      if (section.items.length === 0) continue;
      if (section.label) list.appendChild(this.make("div", "section-label", section.label));

      for (const item of section.items) {
        total++;
        const button = this.make("button", "chat-item");
        if (item.key === activeKey) button.classList.add("active");
        if (item.unread > 0) button.classList.add("has-unread");
        button.type = "button";
        button.addEventListener("click", () => onSelect(item.key));

        const avatar = this.make("div");
        this.paintAvatar(avatar, item.name, item.isGroup, item.online);
        button.appendChild(avatar);

        const main = this.make("div", "chat-item-main");
        const top = this.make("div", "chat-item-top");
        top.appendChild(this.make("span", "chat-item-name", item.name));
        if (item.time) top.appendChild(this.make("span", "chat-item-time", item.time));
        main.appendChild(top);

        const bottom = this.make("div", "chat-item-bottom");
        const placeholder = item.isGroup ? "Group" : item.online ? "online" : "";
        bottom.appendChild(this.make("span", "chat-item-preview", item.preview || placeholder));
        if (item.unread > 0) {
          bottom.appendChild(this.make("span", "unread-badge", item.unread > 99 ? "99+" : String(item.unread)));
        }
        main.appendChild(bottom);

        button.appendChild(main);
        list.appendChild(button);
      }
    }

    if (total === 0) {
      list.appendChild(this.make("div", "list-empty", emptyText));
    }
  },

  // ---------------------------------------------------------------------------
  // Right side: header of the open chat
  // ---------------------------------------------------------------------------

  // chat: { name, isGroup, subtitle, online }
  renderHeader(chat) {
    this.paintAvatar(this.el.chatAvatar, chat.name, chat.isGroup, chat.online);
    this.el.chatTitle.textContent = chat.name;
    this.el.chatSubtitle.textContent = chat.subtitle;
    this.el.chatSubtitle.classList.toggle("is-online", Boolean(chat.online));
  },

  // Nothing selected yet (desktop view).
  showNoChat() {
    this.el.chatHeader.hidden = true;
    this.el.messages.hidden = true;
    this.el.composer.hidden = true;
    this.el.emptyState.hidden = false;
    this.drawnKey = null;
  },

  showChat() {
    this.el.chatHeader.hidden = false;
    this.el.messages.hidden = false;
    this.el.composer.hidden = false;
    this.el.emptyState.hidden = true;
  },

  // ---------------------------------------------------------------------------
  // Right side: the messages of the open chat
  // ---------------------------------------------------------------------------
  //
  // messages: already sorted, each { id, from, body, ts, status }
  // status:   "pending" (waiting for the server), "sent", "failed", or "received"
  renderMessages(chatKey, messages, me, isGroup, forceScrollToEnd) {
    const box = this.el.messages;

    // Only jump to the newest message if the user was already at the bottom
    // (or just sent something). Otherwise they are reading older messages.
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 120;

    // Opening another chat: draw without animations.
    const switchedChat = chatKey !== this.drawnKey;
    if (switchedChat) {
      this.drawnKey = chatKey;
      this.drawnIds = new Set();
    }

    box.replaceChildren();
    let lastDay = "";

    messages.forEach((message, i) => {
      const previous = messages[i - 1];
      const next = messages[i + 1];
      const mine = message.from === me;

      // Day separator ("Today", "Yesterday", ...) when the day changes.
      const day = dayLabel(message.ts);
      if (day !== lastDay) {
        const separator = this.make("div", "day-separator");
        separator.appendChild(this.make("span", "", day));
        box.appendChild(separator);
        lastDay = day;
      }

      // Messages in a row from the same person are stacked together:
      // the first one gets the sender's name and the little bubble tail.
      const startsRun = !previous || !this.sameRun(previous, message);
      const endsRun = !next || !this.sameRun(message, next);

      const row = this.make("div", "msg-row" + (mine ? " mine" : ""));
      if (startsRun) row.classList.add("run-start");

      const bubble = this.make("div", "msg");
      if (mine) bubble.classList.add("mine");
      if (startsRun) bubble.classList.add("first");
      if (endsRun) bubble.classList.add("last");
      if (message.status === "failed") bubble.classList.add("failed");

      // Animate only messages that are new on screen.
      if (!switchedChat && !this.drawnIds.has(message.id)) bubble.classList.add("pop");
      this.drawnIds.add(message.id);

      // In a group, show who wrote each run of messages, in their colour.
      if (isGroup && !mine && startsRun) {
        const sender = this.make("div", "msg-sender", message.from);
        sender.style.setProperty("--hue", nameHue(message.from));
        bubble.appendChild(sender);
      }

      const body = this.make("div", "msg-body", message.body); // textContent: shown exactly as typed
      body.dir = "auto"; // Arabic lines go right-to-left by themselves
      bubble.appendChild(body);

      const meta = this.make("span", "msg-meta");
      meta.appendChild(this.make("span", "msg-time", formatTime(message.ts)));
      if (mine) meta.appendChild(this.statusIcon(message.status));
      bubble.appendChild(meta);

      row.appendChild(bubble);
      box.appendChild(row);
    });

    if (switchedChat || forceScrollToEnd || nearBottom) {
      box.scrollTop = box.scrollHeight;
    }
  },

  // Same person, same day, and less than 5 minutes apart?
  sameRun(a, b) {
    return a.from === b.from &&
      dayLabel(a.ts) === dayLabel(b.ts) &&
      Math.abs((b.ts || 0) - (a.ts || 0)) < 5 * 60 * 1000;
  },

  // Small icon after the time of our own messages.
  statusIcon(status) {
    let icon;
    let title;
    if (status === "pending") {
      icon = this.icon(["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18", "M12 7.5V12l3 2"]); // clock
      title = "Sending";
    } else if (status === "failed") {
      icon = this.icon(["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18", "M12 7.5v5.5", "M12 16.5v.5"]); // (!)
      title = "Not delivered";
    } else {
      icon = this.icon(["M4.5 12.5l4.5 4.5L19.5 6.5"]); // check mark
      title = "Sent";
    }
    const wrapper = this.make("span", "msg-status " + status);
    wrapper.title = title;
    wrapper.appendChild(icon);
    return wrapper;
  },

  // ---------------------------------------------------------------------------
  // Phone layout: list view or chat view (the chat slides in from the right)
  // ---------------------------------------------------------------------------

  showChatView(open) {
    document.body.classList.toggle("chat-open", open);
  },

  // ---------------------------------------------------------------------------
  // Connection pill, toast, input
  // ---------------------------------------------------------------------------

  // status: "online", "offline" or "connecting"
  setConnection(status) {
    const banner = this.el.banner;
    document.body.classList.toggle("is-offline", status !== "online");
    if (status === "online") {
      banner.hidden = true;
      return;
    }
    banner.hidden = false;
    banner.classList.toggle("connecting", status === "connecting");
    this.el.bannerText.textContent =
      status === "connecting"
        ? "Connecting…"
        : "Offline · reconnecting. Your messages will send automatically.";
  },

  showToast(text) {
    const toast = this.el.toast;
    toast.textContent = text;
    toast.hidden = false;
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => {
      toast.hidden = true;
    }, 3500);
  },

  // Grow the text box with its content (up to the CSS max-height),
  // and only enable Send when there is something to send.
  updateInput() {
    const input = this.el.input;
    input.style.height = "auto";
    input.style.height = input.scrollHeight + 2 + "px";
    this.el.sendBtn.disabled = input.value.trim() === "";
  },
};
