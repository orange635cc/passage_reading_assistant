import { resultRefFromResponse } from "./result_nav.js";

// One completion path for all tools. Always deliver the full entity, even when
// the target tab is already selected; the workspace owns refresh and rendering.
export async function deliverAgentResult(data, onOpenResult) {
  if (!["success", "degraded"].includes(data.status)) return false;
  const ref = resultRefFromResponse(data.route, data);
  if (!ref || !onOpenResult) return false;
  await onOpenResult(ref, data.result);
  return true;
}

// Mount into a private host so an older request cannot replace a newer tab.
export function latestViewLoader() {
  let revision = 0;
  return {
    cancel() { revision += 1; },
    async load(mount, commit) {
      const token = ++revision;
      const cleanup = await mount();
      if (token !== revision) {
        if (typeof cleanup === "function") cleanup();
        return null;
      }
      commit();
      return cleanup;
    },
  };
}
