// What the app tells: always in the same place, just above the bar.

import { h, icon, spoken } from "./dom.js";

const NOTICE_MS = 9000;

export const hideNotice = () => document.querySelector(".notice")?.remove();

export function notify(text, { undo, isProblem } = {}) {
  hideNotice();
  const click = () => {
    hideNotice();
    void undo();
  };
  const notice = h(
    isProblem ? "div.notice.wrong" : "div.notice",
    { role: isProblem ? "alert" : "status" },
    h("span", {}, text),
    undo && h("button", { type: "button", click }, "Deshacer"),
    h("button.tool", { type: "button", click: hideNotice }, icon("close"), spoken("Quitar aviso")),
  );
  // Nothing outside an open window can be seen well.
  (document.querySelector("dialog[open]") ?? document.body).append(notice);
  setTimeout(() => notice.remove(), NOTICE_MS);
}
