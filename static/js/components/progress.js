import { el } from "../dom.js";
import { fmtSeconds, fmtStatus } from "../fmt.js";

export function progressView(paper, options) {
  const settings = Object.assign({ onRetry: null }, options || {});
  const status = paper.status || "pending";
  const progress = paper.progress || {};
  const total = Number(progress.total_pages || 0);
  const done = Number(progress.page_done || 0);
  const known = total > 0;
  const percent = known ? Math.min(100, Math.round((done / total) * 100)) : 0;

  const fill = el("div", {
    class: "progress-fill" + (known ? "" : " is-indeterminate"),
    style: { width: known ? percent + "%" : "" },
  });
  const meta = el("div", { class: "progress-meta" }, [
    el("span", {
      text: known ? done + " / " + total + " 页" : "页数未知",
    }),
    el("span", {
      text:
        (progress.stage ? fmtStatus(progress.stage) : fmtStatus(status)) +
        (progress.elapsed_ms ? " · " + fmtSeconds(progress.elapsed_ms) : ""),
    }),
  ]);

  const box = el("div", { class: "progress" }, [
    el("div", { class: "progress-track" }, [fill]),
    meta,
  ]);

  if (status === "interrupted") {
    box.appendChild(
      el("div", { class: "row", style: { "margin-top": "6px" } }, [
        el("span", {
          class: "small",
          text: "上次解析被中断，可继续解析。",
        }),
        settings.onRetry
          ? el(
              "button",
              {
                class: "btn btn-sm",
                type: "button",
                text: "重试解析",
                onClick: () => settings.onRetry(paper),
              },
              null
            )
          : null,
      ])
    );
  }

  if (status === "failed" && paper.failure) {
    box.appendChild(
      el("div", {
        class: "small",
        style: { color: "var(--danger)", "margin-top": "4px" },
        text: (paper.failure.code || "E_PARSE_FAILED") + "：" + (paper.failure.message || "解析失败"),
      })
    );
  }

  return box;
}