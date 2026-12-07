"use strict";
const form = document.querySelector("#code-form");
const boxes = [...document.querySelectorAll("#codeRow .code-box")];
const localResult = document.querySelector("#local-result");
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
boxes.forEach((box, i) => box.addEventListener("input", () => {
  box.value = box.value.replace(/[^0-9]/g, "").slice(0, 1);
  if (box.value && i < boxes.length - 1) boxes[i + 1].focus();
  const value = boxes.map(b => b.value).join("");
  localResult.textContent = value.length === 5
    ? "Five digits ready. Your PC will reverse them."
    : `${value.length} of 5 digits entered.`;
  pending = null;
}));
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!testKey || button.disabled) return;
  const code = boxes.map(box => box.value).join("");
  if (!/^[0-9]{5}$/.test(code)) {
    statusText.textContent = "Enter exactly five digits before sending.";
    statusText.dataset.success = "false";
    return;
  }
  if (!pending) pending = { code, request_id: crypto.randomUUID() };
  button.disabled = true;
  statusText.textContent = "Sending code to your PC…";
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
    statusText.textContent = `Queued ${code}. Your PC should open the reversed result shortly.`;
    statusText.dataset.success = "true";
  } catch (error) {
    statusText.textContent = `${error.message} Try sending again.`;
    statusText.dataset.success = "false";
  } finally {
    button.disabled = false;
  }
});
