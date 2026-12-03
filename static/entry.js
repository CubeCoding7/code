"use strict";
const form = document.querySelector("#code-form");
const boxes = [...document.querySelectorAll("#codeRow .code-box")];
const localResult = document.querySelector("#local-result");
let autoTriggered = false;
boxes.forEach((box, i) => box.addEventListener("input", () => {
  box.value = box.value.replace(/[^0-9]/g, "").slice(0, 1);
  if (box.value && i < boxes.length - 1) boxes[i + 1].focus();
  const value = boxes.map(b => b.value).join("");
  localResult.textContent = /^[0-9]{5}$/.test(value)
    ? "Local result: " + value.split("").reverse().join("")
    : "Enter five digits to reverse locally.";
  // Only a fixed test command is sent; entered digits remain local.
  if (/^[0-9]{5}$/.test(value) && !autoTriggered && testKey && !button.disabled) {
    autoTriggered = true;
    form.requestSubmit();
  }
}));
const button = document.querySelector("#send");
const statusText = document.querySelector("#status");
const keyName = "code-relay-test-key";
let testKey = new URLSearchParams(location.hash.slice(1)).get("key");
try {
  if (testKey) sessionStorage.setItem(keyName, testKey);
  else testKey = sessionStorage.getItem(keyName);
} catch (_) { /* The private link still works when session storage is disabled. */ }
if (location.hash) history.replaceState(null, "", location.pathname);
if (!testKey) {
  button.disabled = true;
  statusText.textContent = "Open the private test link you saved during setup to enable sending.";
}
let pending = null;
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!testKey || button.disabled) return;
  if (!pending) pending = { action: "OPEN_FIXED_DEMO", request_id: crypto.randomUUID() };
  button.disabled = true;
  statusText.textContent = "Sending fixed desktop test…";
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Authorization": `Bearer ${testKey}` },
      body: JSON.stringify(pending),
      signal: AbortSignal.timeout(10000),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The request could not be sent.");
    pending = null;
    statusText.textContent = "Queued. Your PC should open /code shortly if the runner is active.";
    statusText.dataset.success = "true";
  } catch (error) {
    statusText.textContent = `${error.message} Try sending again.`;
    statusText.dataset.success = "false";
  } finally {
    button.disabled = false;
  }
});
