import fsDefault from "node:fs";
import pathDefault from "node:path";

export const LOG_EVENT_SCHEMA_VERSION = 1;

export function createDiagnostics({
  location = "",
  logPath = "",
  fs = fsDefault,
  path = pathDefault,
  now = () => new Date(),
  bufferLimit = 200,
  writeFile = true,
} = {}) {
  const events = [];
  const push = (level, code, message) => {
    const event = {
      ts: now().toISOString(),
      level,
      code: String(code),
      message: String(message),
      location: String(location || ""),
    };
    events.push(event);
    while (events.length > bufferLimit) events.shift();
    if (writeFile && logPath) {
      try {
        fs.mkdirSync(path.dirname(logPath), { recursive: true, mode: 0o700 });
        fs.appendFileSync(logPath, JSON.stringify(event) + "\n", { encoding: "utf8", mode: 0o600 });
      } catch {
        // Diagnostics must never break the plugin.
      }
    }
    return event;
  };
  return {
    debug: (code, message) => push("debug", code, message),
    info: (code, message) => push("info", code, message),
    warn: (code, message) => push("warn", code, message),
    error: (code, message) => push("error", code, message),
    recent(limit = bufferLimit) {
      const count = Number.isInteger(limit) && limit > 0 ? Math.min(limit, bufferLimit) : bufferLimit;
      return events.slice(-count);
    },
    all() {
      return [...events];
    },
  };
}
