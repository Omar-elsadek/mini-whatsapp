// utils.js — small helpers used by the chat page (owner: P3)
//
// Everything here is a plain function with no state, so it is easy to test
// and explain on its own.

// ---------------------------------------------------------------------------
// Message ids
// ---------------------------------------------------------------------------

// Unique id for every message we send (spec 5.1).
// We do NOT use crypto.randomUUID(): browsers only allow it on HTTPS pages,
// and our server is plain HTTP.
// Example result: "lq3k9x2a-k3j9x2ab"  (time in base 36 + random part)
function makeId() {
  return Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
}

// ---------------------------------------------------------------------------
// Login data saved by the login page (index.html / auth.js, owner P4)
// ---------------------------------------------------------------------------

// Keys used in localStorage. auth.js must save the login with the same keys.
const STORAGE_TOKEN = "token";
const STORAGE_USERNAME = "username";
const STORAGE_PROTOCOL = "protocol"; // "ws" or "longpoll"

function getSavedLogin() {
  return {
    token: localStorage.getItem(STORAGE_TOKEN),
    username: localStorage.getItem(STORAGE_USERNAME),
    protocol: normalizeProtocol(localStorage.getItem(STORAGE_PROTOCOL)),
  };
}

function clearSavedLogin() {
  localStorage.removeItem(STORAGE_TOKEN);
  localStorage.removeItem(STORAGE_USERNAME);
}

// Accept the few spellings the dropdown might use and return "ws" or "longpoll".
function normalizeProtocol(value) {
  const v = (value || "").toLowerCase().replace(/[^a-z]/g, ""); // "long-polling" -> "longpolling"
  if (v === "longpoll" || v === "longpolling" || v === "lp") return "longpoll";
  return "ws";
}

// ---------------------------------------------------------------------------
// REST calls (spec 5.6)
// ---------------------------------------------------------------------------

// GET /api/<something>?token=<token> and return the parsed JSON.
// Throws an Error with .status set when the server answers with an error code.
// Gives up after 8 s so a dead network never blocks the page.
async function apiGet(path, token) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  let response;
  try {
    response = await fetch(path + "?token=" + encodeURIComponent(token), {
      cache: "no-store",
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timer);
  }
  if (!response.ok) {
    const error = new Error("GET " + path + " failed: HTTP " + response.status);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

// ---------------------------------------------------------------------------
// Chat logs
// ---------------------------------------------------------------------------

// Every conversation has its own chat log, found by a key:
//   direct chat with "omar"  -> "u:omar"
//   group chat with id "g7"   -> "g:g7"
// The prefix makes sure a username and a group id can never share a log.
function directKey(username) {
  return "u:" + username;
}

function groupKey(groupId) {
  return "g:" + groupId;
}

// Which chat log does a message belong to, from the point of view of `me`?
//   group message  -> the group's log (never a one-to-one log)
//   direct message -> the log of the other person
function chatKeyFor(message, me) {
  if (message.chat_type === "group") {
    return groupKey(message.to);
  }
  const otherPerson = message.from === me ? message.to : message.from;
  return directKey(otherPerson);
}

// Order of messages inside one chat log (spec: sort by server_ts).
// Messages the server has not stored yet (no server_ts) go last,
// in the order they were typed. The id is a final tie-breaker so the order
// never jumps around between renders.
function compareMessages(a, b) {
  const aStored = Number.isFinite(a.server_ts);
  const bStored = Number.isFinite(b.server_ts);

  if (aStored && bStored && a.server_ts !== b.server_ts) {
    return a.server_ts - b.server_ts;
  }
  if (aStored !== bStored) {
    return aStored ? -1 : 1;
  }
  if ((a.ts || 0) !== (b.ts || 0)) {
    return (a.ts || 0) - (b.ts || 0);
  }
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}

// ---------------------------------------------------------------------------
// Display helpers
// ---------------------------------------------------------------------------

// "14:03" for today, "5 Dec 14:03" for older messages.
function formatTime(ms) {
  if (!Number.isFinite(ms)) return "";
  const date = new Date(ms);
  const time = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const today = new Date();
  if (date.toDateString() === today.toDateString()) return time;
  const day = date.toLocaleDateString([], { day: "numeric", month: "short" });
  return day + " " + time;
}

// Label for the day separator in a chat: "Today", "Yesterday" or "Fri, 5 Dec".
function dayLabel(ms) {
  const date = new Date(ms);
  const today = new Date();
  const yesterday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return "Today";
  if (date.toDateString() === yesterday.toDateString()) return "Yesterday";
  return date.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });
}

// A colour (hue 0–359) that is always the same for the same name, so every
// person keeps their own avatar colour on every phone.
function nameHue(name) {
  let hash = 0;
  for (const ch of String(name)) {
    hash = (hash * 31 + ch.codePointAt(0)) % 360;
  }
  return hash;
}

// True on phones/tablets (finger instead of mouse).
function isTouchDevice() {
  return window.matchMedia("(pointer: coarse)").matches;
}
