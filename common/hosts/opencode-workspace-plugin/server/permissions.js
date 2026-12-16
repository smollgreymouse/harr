import { canonicalPath } from "../core/identity.js";
import { evaluateStrictPermission } from "../core/permissions.js";

export async function registerStrictPermissionHook({
  ctx,
  getAllowlist,
  diagnostics,
  canonicalize = canonicalPath,
  enabled = false,
}) {
  if (!enabled) return null;
  if (!ctx?.permission || typeof ctx.permission.hook !== "function") {
    diagnostics?.warn?.("permissions.hook-missing", "ctx.permission.hook is unavailable; strict mode skipped");
    return null;
  }
  try {
    const registration = await ctx.permission.hook("evaluate", (event) => {
      try {
        const decision = evaluateStrictPermission(event, getAllowlist(), { canonicalPath: canonicalize });
        if (decision.effect && decision.effect !== event.effect) {
          event.effect = decision.effect;
          if (decision.message) event.message = decision.message;
          diagnostics?.info?.(
            "permissions.strict-deny",
            `Strict mode denied ${event.action} for ${Array.isArray(event.resources) ? event.resources.join(", ") : "resource"}`,
          );
        }
      } catch (error) {
        diagnostics?.warn?.("permissions.hook-error", `Permission hook failed: ${error?.message || error}`);
      }
    });
    diagnostics?.info?.("permissions.strict-enabled", `Strict Workspace access hook registered for ${ctx.location?.directory || "location"}`);
    return registration || null;
  } catch (error) {
    diagnostics?.warn?.("permissions.hook-error", `Cannot register permission hook: ${error?.message || error}`);
    return null;
  }
}
