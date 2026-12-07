"use strict";
const code = new URLSearchParams(location.hash.slice(1)).get("value");
const field = document.querySelector("#reversed-code");
const statusText = document.querySelector("#status");
if (code !== null && /^[0-9]{5}$/.test(code)) {
  field.value = code;
  field.dispatchEvent(new Event("input", { bubbles: true }));
  field.dispatchEvent(new Event("change", { bubbles: true }));
  statusText.textContent = "Reversed on your PC and filled automatically by the runner.";
  statusText.dataset.success = "true";
  field.focus();
} else if (code !== null) {
  statusText.textContent = "This test code is invalid. Send a new five-digit code from the first page.";
}
// Remove the fragment from the address bar after reading it.
if (location.hash) history.replaceState(null, "", location.pathname);
