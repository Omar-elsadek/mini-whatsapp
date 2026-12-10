

const longpollTransport = {
  RETRY_MS: 2000,          // wait between attempts after an error
  POLL_TIMEOUT_MS: 15000,  // the server answers within ~5 s; give up after 15 s
  SEND_TIMEOUT_MS: 8000,

  token: null,
  onEnvelope: null,
  onStatus: null,
  status: "offline",
  stopped: true,
  loopRunning: false,
  wakeUp: null,            // ends the retry wait early (network came back)

  connect(token, onEnvelope, onStatus) {
    this.token = token;
    this.onEnvelope = onEnvelope;
    this.onStatus = onStatus;
    this.stopped = false;

    this.handleOnline = () => this.wake();
    this.handleVisible = () => {
      if (document.visibilityState === "visible") this.wake();
    };
    window.addEventListener("online", this.handleOnline);
    document.addEventListener("visibilitychange", this.handleVisible);

    this.pollLoop();
  },

  // Receive loop: poll, hand out envelopes, poll again.
  async pollLoop() {
    if (this.loopRunning) return;
    this.loopRunning = true;

    while (!this.stopped) {
      try {
        const envelopes = await this.request("GET", "/lp/poll", null, this.POLL_TIMEOUT_MS);
        this.setStatus("online");
        if (Array.isArray(envelopes)) {
          for (const envelope of envelopes) this.deliver(envelope);
        }
      } catch (error) {
        if (error.status === 401) {
          this.stopped = true;
          this.setStatus("auth_failed");
          break;
        }
        this.setStatus("offline");
        await this.waitBeforeRetry();
      }
    }
    this.loopRunning = false;
  },

  deliver(envelope) {
    if (!envelope || typeof envelope !== "object") return;
    if (envelope.type === "ping") {          // heartbeat: answer by ourselves
      this.send({ type: "pong" });
      return;
    }
    try {
      this.onEnvelope(envelope);
    } catch (error) {
      console.error("Error while handling an envelope:", error);
    }
  },

  // Send one envelope. app.js re-sends chats that get no "sent" reply,
  // and the server re-delivers chats that get no ack, so a lost POST is safe.
  send(envelope) {
    if (this.stopped || this.status !== "online") return false;
    this.request("POST", "/lp/send", envelope, this.SEND_TIMEOUT_MS).catch((error) => {
      if (error.status === 401) {
        this.stopped = true;
        this.setStatus("auth_failed");
      } else if (!error.status) {
        this.setStatus("offline");           // network problem; the poll loop retries
      }
    });
    return true;
  },

  close() {
    this.stopped = true;
    window.removeEventListener("online", this.handleOnline);
    document.removeEventListener("visibilitychange", this.handleVisible);
    this.wake();
    this.setStatus("offline");
  },

  // ---- internal helpers --------------------------------------------------

  // One HTTP request with a time limit. Throws an Error; .status is set
  // when the server answered with an error code (missing = network problem).
  async request(method, path, body, timeoutMs) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let response;
    try {
      response = await fetch(path + "?token=" + encodeURIComponent(this.token), {
        method: method,
        headers: body ? { "Content-Type": "application/json" } : {},
        body: body ? JSON.stringify(body) : undefined,
        cache: "no-store",
        signal: controller.signal,
      });
    } finally {
      clearTimeout(timer);
    }
    if (!response.ok) {
      const error = new Error(method + " " + path + " failed: HTTP " + response.status);
      error.status = response.status;
      throw error;
    }
    return response.json();
  },

  // Wait RETRY_MS, or less if wake() is called (network back / page shown).
  waitBeforeRetry() {
    return new Promise((resolve) => {
      const timer = setTimeout(done, this.RETRY_MS);
      const self = this;
      function done() {
        clearTimeout(timer);
        if (self.wakeUp === done) self.wakeUp = null;
        resolve();
      }
      this.wakeUp = done;
    });
  },

  wake() {
    if (this.wakeUp) this.wakeUp();
  },

  setStatus(status) {
    if (status === this.status) return;
    this.status = status;
    if (this.onStatus) this.onStatus(status);
  },
};

