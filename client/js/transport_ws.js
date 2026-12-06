// transport_ws.js — Protocol A (WebSocket) on the phone side (owner: P3)
//
// It has the same three functions as transport_longpoll.js (spec 5.8),
// so app.js can use either one without knowing which protocol is in use:
//
//   wsTransport.connect(token, onEnvelope, onStatus)
//   wsTransport.send(envelope)   -> true if it went out, false if offline
//   wsTransport.close()
//
// What this file takes care of by itself:
//   - one JSON envelope per WebSocket message (JSON.stringify / JSON.parse)
//   - answering the server's "ping" with "pong"
//   - reconnecting every 2 s after a disconnect, and at once when the
//     phone's network comes back (the browser "online" event)
//   - noticing a dead link: the server pings every 3 s, so 10 s without
//     hearing anything means the connection is gone even if the browser
//     has not noticed yet (this happens after airplane mode)
//
// onStatus is called with "online", "offline", or "auth_failed"
// (the server closed with code 4001 = invalid token; retrying will not help).

const wsTransport = {
  RETRY_MS: 2000,          // wait between reconnect attempts (spec 5.8)
  SILENCE_LIMIT_MS: 10000, // no message for this long = dead connection
  WATCHDOG_MS: 1000,       // how often we check for a dead connection

  socket: null,      // the current WebSocket, or null
  token: null,
  onEnvelope: null,  // app.js callback for every envelope except ping
  onStatus: null,    // app.js callback for "online" / "offline" / "auth_failed"
  status: "offline",
  stopped: true,     // true after close() or an invalid token
  lastHeard: 0,      // Date.now() of the last thing received
  retryTimer: null,
  watchdogTimer: null,

  connect(token, onEnvelope, onStatus) {
    this.token = token;
    this.onEnvelope = onEnvelope;
    this.onStatus = onStatus;
    this.stopped = false;

    // Arrow functions keep `this` pointing at wsTransport.
    this.handleOnline = () => this.reconnectIfNotOpen();
    this.handleVisible = () => {
      // Phones pause hidden pages. When ours is shown again, check the link.
      if (document.visibilityState === "visible") {
        this.reconnectIfNotOpen();
        this.checkHealth();
      }
    };
    window.addEventListener("online", this.handleOnline);
    document.addEventListener("visibilitychange", this.handleVisible);

    this.watchdogTimer = setInterval(() => this.checkHealth(), this.WATCHDOG_MS);
    this.open();
  },

  // Open a new WebSocket to the same host that served this page.
  open() {
    if (this.stopped) return;
    clearTimeout(this.retryTimer);
    this.retryTimer = null;

    const scheme = location.protocol === "https:" ? "wss://" : "ws://";
    const url = scheme + location.host + "/ws?token=" + encodeURIComponent(this.token);

    let socket;
    try {
      socket = new WebSocket(url);
    } catch (error) {
      this.scheduleRetry();
      return;
    }
    this.socket = socket;
    this.lastHeard = Date.now(); // the 10 s limit also covers a connect that hangs

    // Every handler first checks that this socket is still the current one.
    // An old socket we gave up on may still fire events later; we ignore them.

    socket.onopen = () => {
      if (socket !== this.socket) return;
      this.lastHeard = Date.now();
      this.setStatus("online");
    };

    socket.onmessage = (event) => {
      if (socket !== this.socket) return;
      this.lastHeard = Date.now();

      let envelope;
      try {
        envelope = JSON.parse(event.data);
      } catch (error) {
        console.warn("Ignoring a WebSocket message that is not JSON:", event.data);
        return;
      }
      if (!envelope || typeof envelope !== "object") return;

      // Heartbeat: answer by ourselves, app.js never sees pings.
      if (envelope.type === "ping") {
        this.send({ type: "pong" });
        return;
      }

      try {
        this.onEnvelope(envelope);
      } catch (error) {
        console.error("Error while handling an envelope:", error);
      }
    };

    socket.onclose = (event) => {
      if (socket !== this.socket) return;
      this.socket = null;

      if (event.code === 4001) {
        // Invalid token (spec 5.2). Stop; app.js sends the user to the login page.
        this.stopped = true;
        this.setStatus("auth_failed");
        return;
      }
      this.setStatus("offline");
      this.scheduleRetry();
    };

    // The browser always fires onclose after onerror, so onclose does the work.
    socket.onerror = () => {};
  },

  // Send one envelope. Returns false when we are not connected; app.js keeps
  // unconfirmed chat messages and sends them again later.
  send(envelope) {
    const socket = this.socket;
    if (!socket || socket.readyState !== WebSocket.OPEN) return false;
    try {
      socket.send(JSON.stringify(envelope));
      return true;
    } catch (error) {
      return false;
    }
  },

  close() {
    this.stopped = true;
    clearTimeout(this.retryTimer);
    clearInterval(this.watchdogTimer);
    this.retryTimer = null;
    this.watchdogTimer = null;
    window.removeEventListener("online", this.handleOnline);
    document.removeEventListener("visibilitychange", this.handleVisible);
    this.dropSocket();
  },

  // ---- internal helpers --------------------------------------------------

  setStatus(status) {
    if (status === this.status) return;
    this.status = status;
    if (this.onStatus) this.onStatus(status);
  },

  scheduleRetry() {
    if (this.stopped || this.retryTimer) return;
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null;
      this.open();
    }, this.RETRY_MS);
  },

  // Forget the current socket right away instead of waiting for the browser.
  // After airplane mode a socket can stay "open" for minutes without working.
  dropSocket() {
    const old = this.socket;
    this.socket = null; // from now on its handlers ignore everything
    if (old) {
      try {
        old.close();
      } catch (error) {
        // already closed, nothing to do
      }
    }
    this.setStatus("offline");
  },

  // Called by the "online" event and when the page becomes visible.
  reconnectIfNotOpen() {
    if (this.stopped) return;
    if (this.socket && this.socket.readyState === WebSocket.OPEN) return;
    this.dropSocket();
    this.open();
  },

  // Called every second: has the server gone quiet for too long?
  checkHealth() {
    if (this.stopped || !this.socket) return;
    if (Date.now() - this.lastHeard > this.SILENCE_LIMIT_MS) {
      console.warn("No message from the server for 10 s, reconnecting");
      this.dropSocket();
      this.scheduleRetry();
    }
  },
};
