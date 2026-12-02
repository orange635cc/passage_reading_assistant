const PREF_KEYS = [
  "pr.currentBatch",
  "pr.view",
  "pr.sort",
  "pr.expanded",
  "pr.lastUploadHint",
];
const PREF_LIMIT = 1024 * 1024;

function safeStorage() {
  try {
    const probe = "__pr_probe__";
    window.localStorage.setItem(probe, "1");
    window.localStorage.removeItem(probe);
    return window.localStorage;
  } catch (error) {
    return null;
  }
}

const storage = safeStorage();

function sizeOf(key) {
  if (!storage) return 0;
  const value = storage.getItem(key);
  return value ? key.length + value.length : 0;
}

function totalSize() {
  return PREF_KEYS.reduce((sum, key) => sum + sizeOf(key), 0);
}

function makeRoom(incomingKey, incomingSize) {
  if (!storage) return;
  let index = 0;
  while (totalSize() + incomingSize > PREF_LIMIT && index < PREF_KEYS.length) {
    const key = PREF_KEYS[index];
    if (key !== incomingKey) {
      storage.removeItem(key);
    }
    index += 1;
  }
}

function encode(value) {
  try {
    return JSON.stringify({ v: value });
  } catch (error) {
    return null;
  }
}

export const pref = {
  get(key, fallback) {
    if (!PREF_KEYS.includes(key) || !storage) return fallback;
    const raw = storage.getItem(key);
    if (!raw) return fallback;
    try {
      const parsed = JSON.parse(raw);
      if (parsed && Object.prototype.hasOwnProperty.call(parsed, "v")) {
        return parsed.v;
      }
      return fallback;
    } catch (error) {
      return fallback;
    }
  },
  set(key, value) {
    if (!PREF_KEYS.includes(key) || !storage) return false;
    const raw = encode(value);
    if (raw === null) return false;
    const size = key.length + raw.length;
    if (size > PREF_LIMIT) return false;
    makeRoom(key, size);
    try {
      storage.setItem(key, raw);
      return true;
    } catch (error) {
      return false;
    }
  },
  remove(key) {
    if (!PREF_KEYS.includes(key) || !storage) return;
    storage.removeItem(key);
  },
};

export function createStore(initial) {
  let state = Object.assign({}, initial);
  const listeners = new Set();
  return {
    getState() {
      return state;
    },
    set(patch) {
      state = Object.assign({}, state, patch);
      listeners.forEach((listener) => {
        try {
          listener(state);
        } catch (error) {
          console.error("store listener failed", error);
        }
      });
      return state;
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export const appState = createStore({
  connected: false,
  health: null,
  view: "overview",
  batchId: null,
  batch: null,
  error: null,
});

export function subscribe(listener) {
  return appState.subscribe(listener);
}

export function setState(patch) {
  return appState.set(patch);
}