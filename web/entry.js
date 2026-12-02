"use strict";
const form = document.querySelector("#code-form");
const field = document.querySelector("#code");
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
  statusText.textContent = "Open the private test link printed by demo.py or setup.py to enable sending.";
}
let pending = null;
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = field.value;
  if (!/^[0-9]{5}$/.test(code)) {
    statusText.textContent = "Enter exactly five digits, from 0 to 9.";
    return;
  }
  if (!testKey) return;
  if (!pending || pending.code !== code) pending = { code, request_id: crypto.randomUUID() };
  button.disabled = true;
  statusText.textContent = "Sending your test code…";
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
