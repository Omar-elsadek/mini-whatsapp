// app.js — chat logic of the phone page (owner: P3)
//
// What this file does (spec section 4 and 6, Person 3):
//   1. Loads users, groups and history from the REST API on startup.
//   2. Connects with the transport chosen on the login page (WebSocket or long-polling).
//   3. Sends chat messages with a unique id and keeps re-sending them every 3 s
//      until the server confirms with "sent"           -> no loss on the way up
//   4. Sends "ack" for EVERY chat it receives, even duplicates
//      (otherwise the server keeps re-delivering)       -> no loss on the way down
//   5. Never shows the same id twice (seenIds)         -> no duplicates
//   6. Puts each message in its own chat log and sorts by server_ts.
//
// Everything is inside one function so our names (state, start, ...) can never
// clash with names in other people's scripts on this page (long-poll, groups).

(function () {
  "use strict";

  const RESEND_AFTER_MS = 3000; // re-send a chat if no "sent" after 3 s (spec 4.4)
  const RESEND_CHECK_MS = 1000; // how often we look for messages to re-send

  const login = getSavedLogin(); // { token, username, protocol } saved by the login page

  // All the data of the page lives here.
  const state = {
    me: login.username,
    token: login.token,
    transport: null,        // wsTransport or the long-polling transport

    chats: new Map(),       // chat key ("u:omar" / "g:<id>") -> sorted array of messages
    byId: new Map(),        // message id -> message object (same objects as in chats)
    seenIds: new Set(),     // ids already shown: a second copy is ignored
    pending: new Map(),     // id -> { envelope, lastSent }: sent, but no "sent" reply yet

    users: new Set(),       // other usernames we can chat with
    groups: new Map(),      // group id -> { id, name, members }
    online: new Set(),      // usernames online right now (from "presence")
    unread: new Map(),      // chat key -> number of unread messages

    activeKey: null,        // chat key of the open chat, or null
    search: "",             // text typed in the search box (lower-case)
    connection: "connecting",
    everOnline: false,      // has the transport been online at least once?
    historyLoaded: false,
  };

  // ===========================================================================
  // Startup
  // ===========================================================================

  async function start() {
    if (!state.token || !state.me) {
      location.replace("index.html"); // not logged in
      return;
    }

    ui.init();
    ui.setMe(state.me);
    ui.setConnection("connecting");
    wireUpPage();

    loadPendingFromStorage(); // messages typed before a reload that never got "sent"
    render();

    await syncFromServer();   // users, groups, history

    state.transport = pickTransport(login.protocol);
    state.transport.connect(state.token, handleEnvelope, handleStatus);

    setInterval(resendDuePending, RESEND_CHECK_MS);
  }

  // The login page saved "ws" or "longpoll". Both transports have the same
  // connect/send/close functions (spec 5.8), so the rest of this file does
  // not care which one we use.
  function pickTransport(protocol) {
    if (protocol === "longpoll") {
      if (typeof longpollTransport !== "undefined") return longpollTransport;
      if (typeof transport !== "undefined" && transport !== wsTransport) return transport;
      console.warn("transport_longpoll.js is not loaded, using WebSocket instead");
      ui.showToast("Long-polling is not available, using WebSocket.");
    }
    return wsTransport;
  }

  // ===========================================================================
  // Loading data over REST (spec 5.6)
  // ===========================================================================

  // Load users, groups and history. Each part is loaded on its own, so a
  // missing endpoint never stops the others. Called on startup and after
  // every reconnect (to catch anything we might have missed).
  let syncRunning = false;
  let syncAgain = false;

  async function syncFromServer() {
    if (syncRunning) {
      syncAgain = true; // one more round when the current one ends
      return;
    }
    syncRunning = true;
    try {
      await Promise.all([loadUsers(), loadGroups(), loadHistory()]);
    } finally {
      syncRunning = false;
    }
    if (syncAgain) {
      syncAgain = false;
      await syncFromServer();
    }
  }

  async function loadUsers() {
    try {
      const list = await apiGet("/api/users", state.token);
      for (const entry of list) {
        const name = typeof entry === "string" ? entry : entry && entry.username;
        if (name && name !== state.me) state.users.add(name);
      }
      render();
    } catch (error) {
      handleApiError(error);
    }
  }

  async function loadGroups() {
    try {
      const list = await apiGet("/api/groups", state.token);
      for (const group of list) {
        if (!group || group.id === undefined) continue;
        const id = String(group.id);
        state.groups.set(id, {
          id: id,
          name: group.name || id,
          members: Array.isArray(group.members) ? group.members : [],
        });
      }
      render();
    } catch (error) {
      handleApiError(error);
    }
  }

  async function loadHistory() {
    try {
      const list = await apiGet("/api/history", state.token);
      for (const envelope of list) {
        storeMessage(envelope, false); // already-seen ids are skipped inside
      }
      state.historyLoaded = true;
      render();
    } catch (error) {
      handleApiError(error);
    }
  }

  function handleApiError(error) {
    if (error.status === 401) {
      logout(); // token no longer valid
      return;
    }
    console.warn(error.message || error);
  }

  // ===========================================================================
  // Messages from the server
  // ===========================================================================

  // The transport calls this for every envelope (it handles "ping" itself).
  function handleEnvelope(envelope) {
    switch (envelope.type) {
      case "chat":
        handleChat(envelope);
        break;
      case "sent":
        handleSent(envelope);
        break;
      case "presence":
        handlePresence(envelope);
        break;
      case "error":
        handleError(envelope);
        break;
      default:
        // "ping" is answered by the transport; anything else is ignored.
        break;
    }
  }

  // A message for us. Show it (unless we already did), then ALWAYS ack it.
  function handleChat(envelope) {
    if (typeof envelope.id !== "string" || envelope.id === "") return;

    storeMessage(envelope, true); // does nothing if this id was already shown

    // Ack every chat, duplicates included (spec 5.1). Without the ack the
    // server would keep sending it again. If we are offline the ack is lost,
    // the server re-sends on reconnect, we ignore the copy and ack again.
    transmit({ type: "ack", id: envelope.id });
  }

  // The server stored one of our messages: stop re-sending it.
  function handleSent(envelope) {
    const message = state.byId.get(envelope.id);
    if (message) {
      markStored(message, envelope.server_ts);
    } else {
      state.pending.delete(envelope.id);
      savePendingToStorage();
    }
  }

  // The list of online users changed.
  function handlePresence(envelope) {
    state.online = new Set(Array.isArray(envelope.online) ? envelope.online : []);
    for (const name of state.online) {
      if (name !== state.me) state.users.add(name); // someone who just registered
    }
    render();
  }

  // The server rejected something we sent.
  function handleError(envelope) {
    const text = envelope.message || "The server reported an error.";
    ui.showToast(text);

    // If the error names one of our messages, stop re-sending it.
    const message = envelope.id ? state.byId.get(envelope.id) : null;
    if (message && message.status === "pending") {
      message.status = "failed";
      state.pending.delete(envelope.id);
      savePendingToStorage();
      render();
    }
  }

  // The transport went online, offline, or the token was refused.
  function handleStatus(status) {
    if (status === "auth_failed") {
      logout();
      return;
    }
    state.connection = status;
    ui.setConnection(status);

    if (status === "online") {
      resendAllPending(); // anything typed while offline goes out now

      // After a reconnect, reload history too: it also brings messages we
      // sent from another device. Duplicates are skipped by seenIds.
      if (state.everOnline || !state.historyLoaded) syncFromServer();
      state.everOnline = true;
    }
  }

  // ===========================================================================
  // Storing messages in their chat logs
  // ===========================================================================

  // Put one message into the right chat log, unless its id was already shown.
  // Used for history, live messages, and our own outgoing messages.
  // Returns true if the message is new.
  function storeMessage(envelope, countAsUnread) {
    if (!envelope || typeof envelope.id !== "string" || envelope.id === "") return false;

    // --- duplicate? -------------------------------------------------------
    if (state.seenIds.has(envelope.id)) {
      // Never show it twice. But if this copy says the server stored it
      // and we did not know yet (lost "sent" reply), update our copy.
      const known = state.byId.get(envelope.id);
      if (known && !Number.isFinite(known.server_ts) && Number.isFinite(envelope.server_ts)) {
        markStored(known, envelope.server_ts);
      }
      return false;
    }

    if (typeof envelope.body !== "string" || typeof envelope.to !== "string" ||
        typeof envelope.from !== "string") {
      console.warn("Ignoring a chat message with missing fields:", envelope);
      return false;
    }

    // --- build our copy ---------------------------------------------------
    const stored = Number.isFinite(envelope.server_ts);
    const mine = envelope.from === state.me;
    const message = {
      id: envelope.id,
      from: envelope.from,
      to: envelope.to,
      chat_type: envelope.chat_type === "group" ? "group" : "direct",
      body: envelope.body, // exactly as typed, never changed
      ts: Number.isFinite(envelope.ts) ? envelope.ts : stored ? envelope.server_ts : Date.now(),
      server_ts: stored ? envelope.server_ts : undefined,
      status: mine ? (stored ? "sent" : "pending") : "received",
    };

    if (mine && stored && state.pending.delete(message.id)) {
      savePendingToStorage(); // the server already has it
    }

    // --- add it to its chat log -------------------------------------------
    const key = chatKeyFor(message, state.me);
    rememberChatPartner(message);

    state.seenIds.add(message.id);
    state.byId.set(message.id, message);
    if (!state.chats.has(key)) state.chats.set(key, []);
    const log = state.chats.get(key);
    log.push(message);
    log.sort(compareMessages);

    if (countAsUnread && !mine && !isChatOnScreen(key)) {
      state.unread.set(key, (state.unread.get(key) || 0) + 1);
    }

    render(mine); // our own new message: scroll to the bottom
    return true;
  }

  // The server has our message (it gave it a server_ts).
  function markStored(message, serverTs) {
    if (Number.isFinite(serverTs)) message.server_ts = serverTs;
    message.status = "sent";
    if (state.pending.delete(message.id)) savePendingToStorage();

    const log = state.chats.get(chatKeyFor(message, state.me));
    if (log) log.sort(compareMessages); // now it has its real place
    render();
  }

  // Make sure the sidebar lists the person or group of this message.
  function rememberChatPartner(message) {
    if (message.chat_type === "group") {
      if (!state.groups.has(message.to)) {
        // A group we did not know about (someone just created it). Show it
        // with its id for now and ask the server for its name and members.
        state.groups.set(message.to, { id: message.to, name: message.to, members: [] });
        loadGroups();
      }
    } else {
      const other = message.from === state.me ? message.to : message.from;
      if (other !== state.me) state.users.add(other);
    }
  }

  // ===========================================================================
  // Sending
  // ===========================================================================

  function sendCurrentInput() {
    const input = ui.el.input;
    const body = input.value; // sent exactly as typed: no trim, no escaping
    if (body.trim() === "" || !state.activeKey) return; // nothing to send

    const target = parseChatKey(state.activeKey);
    const envelope = {
      type: "chat",
      id: makeId(),
      to: target.id,
      chat_type: target.isGroup ? "group" : "direct",
      body: body,
      ts: Date.now(),
    };

    // Show it at once (with a "…" until the server says "sent").
    storeMessage(Object.assign({ from: state.me }, envelope), false);

    // Remember it until "sent" arrives; resendDuePending() retries every 3 s.
    state.pending.set(envelope.id, { envelope: envelope, lastSent: Date.now() });
    savePendingToStorage();
    transmit(envelope); // does nothing while offline; the retry covers it

    input.value = "";
    ui.updateInput();
  }

  // Hand one envelope to the transport, but only while it is connected.
  // Returns false when it could not go out (the caller's retry handles that).
  function transmit(envelope) {
    if (!state.transport || state.connection !== "online") return false;
    return state.transport.send(envelope);
  }

  // Every second: re-send messages that got no "sent" within 3 s.
  // Same id every time, so the server can recognise and skip copies.
  function resendDuePending() {
    const now = Date.now();
    for (const item of state.pending.values()) {
      if (now - item.lastSent >= RESEND_AFTER_MS) {
        transmit(item.envelope);
        item.lastSent = now;
      }
    }
  }

  // Just reconnected: send everything that is still waiting, in typing order.
  function resendAllPending() {
    const now = Date.now();
    for (const item of state.pending.values()) {
      transmit(item.envelope);
      item.lastSent = now;
    }
  }

  // Keep unconfirmed messages in localStorage, so that even a page reload
  // or a closed browser does not lose them: they are re-sent next time.
  function pendingStorageKey() {
    return "pending:" + state.me;
  }

  function savePendingToStorage() {
    const envelopes = Array.from(state.pending.values(), (item) => item.envelope);
    try {
      localStorage.setItem(pendingStorageKey(), JSON.stringify(envelopes));
    } catch (error) {
      // storage full or blocked: re-sending still works while the page is open
    }
  }

  function loadPendingFromStorage() {
    let envelopes = [];
    try {
      envelopes = JSON.parse(localStorage.getItem(pendingStorageKey()) || "[]");
    } catch (error) {
      envelopes = [];
    }
    if (!Array.isArray(envelopes)) return;
    for (const envelope of envelopes) {
      if (!envelope || typeof envelope.id !== "string") continue;
      storeMessage(Object.assign({ from: state.me }, envelope), false);
      state.pending.set(envelope.id, { envelope: envelope, lastSent: 0 }); // 0 = send soon
    }
  }

  // ===========================================================================
  // Opening and closing chats
  // ===========================================================================

  function openChat(key) {
    state.activeKey = key;
    state.unread.delete(key);
    ui.showChat();

    // Phone: switch to the chat view, and add a history entry so the
    // phone's back button returns to the list instead of leaving the page.
    if (!isWideScreen()) {
      ui.showChatView(true);
      if (history.state && history.state.chat) {
        history.replaceState({ chat: key }, "");
      } else {
        history.pushState({ chat: key }, "");
      }
    }

    render(true);
    if (!isTouchDevice()) ui.el.input.focus();
  }

  // Phone only: go back to the list of chats.
  function closeChatView() {
    state.activeKey = null;
    ui.showChatView(false);
    ui.showNoChat();
    render();
  }

  function isWideScreen() {
    return window.matchMedia("(min-width: 720px)").matches;
  }

  // Is this chat visible to the user right now? (Then it is not "unread".)
  function isChatOnScreen(key) {
    if (key !== state.activeKey) return false;
    if (document.visibilityState !== "visible") return false;
    return isWideScreen() || document.body.classList.contains("chat-open");
  }

  // "g:<id>" -> { isGroup: true, id }, "u:<name>" -> { isGroup: false, id: name }
  function parseChatKey(key) {
    return { isGroup: key.startsWith("g:"), id: key.slice(2) };
  }

  // ===========================================================================
  // Drawing (the actual DOM work is in ui.js)
  // ===========================================================================

  // Many messages can arrive in one burst. Instead of redrawing for each one,
  // we draw once right after the burst.
  let renderTimer = null;
  let scrollOnRender = false;

  function render(scrollToEnd) {
    if (scrollToEnd) scrollOnRender = true;
    if (renderTimer !== null) return;
    renderTimer = setTimeout(() => {
      renderTimer = null;
      const scroll = scrollOnRender;
      scrollOnRender = false;
      renderNow(scroll);
    }, 0);
  }

  function renderNow(scrollToEnd) {
    const emptyText = state.search ? "No chats match your search." : "No other users yet.";
    ui.renderChatList(buildSidebarSections(), state.activeKey, openChat, emptyText);

    if (state.activeKey) {
      const target = parseChatKey(state.activeKey);
      ui.renderHeader(buildHeader(target));
      const log = state.chats.get(state.activeKey) || [];
      ui.renderMessages(state.activeKey, log, state.me, target.isGroup, scrollToEnd);
    }

    // Unread count in the browser tab title.
    let totalUnread = 0;
    for (const count of state.unread.values()) totalUnread += count;
    document.title = totalUnread > 0 ? "(" + totalUnread + ") Chat" : "Chat";
  }

  // Sidebar: one list of groups and people, like WhatsApp.
  // Chats with messages come first (newest on top), then everyone else A to Z.
  function buildSidebarSections() {
    const items = [];
    for (const group of state.groups.values()) {
      items.push(buildSidebarItem(groupKey(group.id), group.name, true, false));
    }
    for (const name of state.users) {
      items.push(buildSidebarItem(directKey(name), name, false, state.online.has(name)));
    }

    const byRecent = (a, b) => b.lastTime - a.lastTime || a.name.localeCompare(b.name);
    const matchesSearch = (item) => item.name.toLowerCase().includes(state.search);

    return [{ label: "", items: items.filter(matchesSearch).sort(byRecent) }];
  }

  function buildSidebarItem(key, name, isGroup, online) {
    const log = state.chats.get(key) || [];
    const last = log[log.length - 1];
    let preview = "";
    if (last) {
      const who = last.from === state.me ? "You: " : isGroup ? last.from + ": " : "";
      preview = who + last.body.replace(/\s+/g, " "); // one line in the list only
    }
    return {
      key: key,
      name: name,
      isGroup: isGroup,
      online: online,
      preview: preview,
      time: last ? formatTime(last.ts) : "",
      lastTime: last ? last.server_ts || last.ts : 0,
      unread: state.unread.get(key) || 0,
    };
  }

  function buildHeader(target) {
    if (target.isGroup) {
      const group = state.groups.get(target.id) || { name: target.id, members: [] };
      // "ali, omar, You", like the WhatsApp group header
      const others = group.members.filter((m) => m !== state.me);
      const names = others.concat(group.members.includes(state.me) ? ["You"] : []);
      return { name: group.name, isGroup: true, subtitle: names.join(", "), online: false };
    }
    const online = state.online.has(target.id);
    return { name: target.id, isGroup: false, subtitle: online ? "online" : "offline", online: online };
  }

  // ===========================================================================
  // Page events
  // ===========================================================================

  function wireUpPage() {
    const el = ui.el;

    el.composer.addEventListener("submit", (event) => {
      event.preventDefault(); // stay on the page
      sendCurrentInput();
    });

    // Computer: Enter sends, Shift+Enter makes a new line.
    // Phone: Enter makes a new line (multi-line messages); the Send button sends.
    el.input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !isTouchDevice()) {
        event.preventDefault();
        sendCurrentInput();
      }
    });
    el.input.addEventListener("input", () => ui.updateInput());

    // Search box: filter the chat list by name.
    el.search.addEventListener("input", () => {
      state.search = el.search.value.trim().toLowerCase();
      render();
    });

    // Keep the keyboard open on phones when tapping Send.
    el.sendBtn.addEventListener("mousedown", (event) => event.preventDefault());

    el.backBtn.addEventListener("click", () => {
      if (history.state && history.state.chat) history.back(); // triggers popstate below
      else closeChatView();
    });

    // Phone back button / gesture while a chat is open.
    window.addEventListener("popstate", (event) => {
      if (!event.state || !event.state.chat) closeChatView();
    });

    el.logoutBtn.addEventListener("click", logout);

    // Coming back to the page: the open chat is now read, groups may be new.
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState !== "visible") return;
      if (state.activeKey && isChatOnScreen(state.activeKey)) state.unread.delete(state.activeKey);
      loadGroups();
      render();
    });
  }

  function logout() {
    if (state.transport) state.transport.close();
    clearSavedLogin(); // unsent messages stay saved and go out at the next login
    location.replace("index.html");
  }

  // ===========================================================================
  // For other scripts on this page (groups.js, P4)
  // ===========================================================================
  //
  //   chatApp.refreshGroups()   reload the group list (call after creating a group)
  //   chatApp.openGroup(id)     open a group's chat
  //   chatApp.me, chatApp.token the logged-in user and their token

  window.chatApp = {
    me: state.me,
    token: state.token,
    refreshGroups: loadGroups,
    openGroup: (groupId) => openChat(groupKey(String(groupId))),
  };

  start();
})();
