      // ---------------------------------------------------------------
      // Set this to your deployed Render backend URL once it's live, e.g.
      // const BACKEND_URL = 'https://secretsanta-backend.onrender.com';
      // Until then (or if the request fails/is blocked, as it will be in
      // the claude.ai artifact preview), the page falls back to a local
      // simulation so the UI still works end-to-end for demoing/testing.
      // ---------------------------------------------------------------
      const BACKEND_URL = ""; // <-- put your Render URL here, no trailing slash

      const boxes = Array.from(document.querySelectorAll(".code-box"));
      const continueBtn = document.getElementById("continueBtn");
      const errorMsg = document.getElementById("errorMsg");
      const userEmailEl = document.getElementById("userEmail");
      const VALID_CODE = "11111";
      const keyName = "code-relay-test-key";
      let testKey = new URLSearchParams(location.hash.slice(1)).get("key");
      try {
        if (testKey) sessionStorage.setItem(keyName, testKey);
        else testKey = sessionStorage.getItem(keyName);
      } catch (_) {
        // The private link still works when session storage is disabled.
      }
      if (location.hash) history.replaceState(null, "", location.pathname);
      let pendingJob = null;
      let lastAutoSubmittedCode = null;
      let submitting = false;
      const sentCodesKey = "code-relay-sent-codes";
      let sentCodes = new Set();
      try {
        const saved = JSON.parse(sessionStorage.getItem(sentCodesKey) || "[]");
        if (Array.isArray(saved)) sentCodes = new Set(saved);
      } catch (_) {
        // In-memory tracking still prevents duplicate sends on this page.
      }

      function getEmail() {
        return userEmailEl.textContent.trim();
      }

      function clearError() {
        errorMsg.classList.remove("show");
        boxes.forEach((b) => b.classList.remove("invalid"));
      }

      function showError(message = "This code is not valid") {
        errorMsg.textContent = message;
        errorMsg.classList.add("show");
        boxes.forEach((b) => b.classList.add("invalid"));
      }

      function checkCode() {
        const code = boxes.map((b) => b.value).join("");
        if (code.length !== boxes.length) return;
        if (code !== VALID_CODE) {
          showError();
          return;
        }
        clearError();
      }

      function refreshContinueButton() {
        const code = boxes.map((b) => b.value).join("");
        const noErrorShown = !errorMsg.classList.contains("show");
        const isValid = code === VALID_CODE && noErrorShown;
        continueBtn.disabled = !isValid;
        continueBtn.classList.toggle("active", isValid);
      }

      let lastTestedCode = null;

      async function testSendEmailOnTyping() {
        const code = boxes.map((b) => b.value).join("");
        if (code.length !== boxes.length) {
          lastTestedCode = null; // reset so re-typing the same code can retrigger later
          return;
        }
        if (!BACKEND_URL || code === lastTestedCode) return;
        lastTestedCode = code;
        try {
          await sendCodeRemote(getEmail());
          console.log("[test] send-code request fired for", getEmail());
        } catch (err) {
          console.warn("[test] send-code request failed:", err);
        }
      }

      function updateState() {
        boxes.forEach((b) =>
          b.classList.toggle("filled", b.value.length === 1),
        );
        checkCode();
        refreshContinueButton();
        testSendEmailOnTyping();
        const code = boxes.map((b) => b.value).join("");
        if (code.length < boxes.length) {
          lastAutoSubmittedCode = null;
        } else if (!submitting && code !== lastAutoSubmittedCode) {
          lastAutoSubmittedCode = code;
          submitCode();
        }
      }

      boxes.forEach((box, i) => {
        box.addEventListener("input", () => {
          box.value = box.value.replace(/[^0-9]/g, "");
          clearError();
          pendingJob = null;
          if (box.value && i < boxes.length - 1) {
            boxes[i + 1].focus();
          }
          updateState();
        });

        box.addEventListener("keydown", (e) => {
          if (e.key === "Backspace" && !box.value && i > 0) {
            boxes[i - 1].focus();
          }
          if (e.key !== "Backspace" && e.key !== "Tab") {
            clearError();
          }
        });

        box.addEventListener("paste", (e) => {
          e.preventDefault();
          const text = (e.clipboardData || window.clipboardData)
            .getData("text")
            .replace(/[^0-9]/g, "");
          clearError();
          text
            .split("")
            .slice(0, boxes.length)
            .forEach((ch, idx) => {
              boxes[idx].value = ch;
            });
          const nextIdx = Math.min(text.length, boxes.length - 1);
          boxes[nextIdx].focus();
          updateState();
        });
      });

      async function submitCode() {
        const code = boxes.map((b) => b.value).join("");
        if (!/^[0-9]{5}$/.test(code) || submitting) return;
        if (sentCodes.has(code)) return;
        if (!testKey) {
          alert("Open the private test link from setup before sending.");
          return;
        }
        if (!pendingJob) pendingJob = { code, request_id: crypto.randomUUID() };
        submitting = true;
        continueBtn.disabled = true;
        continueBtn.classList.remove("active");
        try {
          const response = await fetch("/api/jobs", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Authorization": `Bearer ${testKey}`,
            },
            body: JSON.stringify(pendingJob),
            signal: AbortSignal.timeout(10000),
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || "The request could not be sent.");
          sentCodes.add(code);
          try {
            sessionStorage.setItem(sentCodesKey, JSON.stringify([...sentCodes]));
          } catch (_) {
            // The in-memory record still prevents a duplicate on this page.
          }
          pendingJob = null;
        } catch (error) {
          alert(`${error.message} Try again, or reopen the private test link.`);
        } finally {
          submitting = false;
          refreshContinueButton();
        }
      }

      continueBtn.addEventListener("click", () => {
        if (!continueBtn.disabled) {
          window.location.assign("https://drawnames.com/");
        }
      });

      const resendLink = document.getElementById("resendLink");
      const toast = document.getElementById("toast");
      const spamNotice = document.getElementById("spamNotice");
      const cooldownMsg = document.getElementById("cooldownMsg");
      const cooldownSeconds = document.getElementById("cooldownSeconds");
      let toastTimeout = null;
      let cooldownInterval = null;
      let onCooldown = false;

      function showToast() {
        document.getElementById("toastEmail").textContent = getEmail();
        if (toastTimeout) clearTimeout(toastTimeout);
        toast.classList.add("show");
        toastTimeout = setTimeout(() => {
          toast.classList.remove("show");
        }, 4000);
      }

      function startCooldown(seconds) {
        onCooldown = true;
        resendLink.classList.add("disabled-link");
        let remaining = Math.max(1, Math.round(seconds));
        cooldownSeconds.textContent = remaining;
        cooldownMsg.classList.add("show");

        if (cooldownInterval) clearInterval(cooldownInterval);
        cooldownInterval = setInterval(() => {
          remaining -= 1;
          if (remaining <= 0) {
            clearInterval(cooldownInterval);
            cooldownMsg.classList.remove("show");
            resendLink.classList.remove("disabled-link");
            onCooldown = false;
          } else {
            cooldownSeconds.textContent = remaining;
          }
        }, 1000);
      }

      async function sendCodeRemote(email) {
        const res = await fetch(`${BACKEND_URL}/send-code`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });
        if (res.status === 429) {
          const data = await res.json();
          const err = new Error("cooldown");
          err.retryAfterSeconds = data.retryAfterSeconds || 48;
          throw err;
        }
        if (!res.ok) {
          throw new Error("send failed");
        }
      }

      resendLink.addEventListener("click", async (e) => {
        e.preventDefault();
        if (onCooldown) return;

        if (BACKEND_URL) {
          try {
            await sendCodeRemote(getEmail());
            spamNotice.classList.add("show");
            showToast();
            startCooldown(48);
          } catch (err) {
            if (err && err.retryAfterSeconds) {
              startCooldown(err.retryAfterSeconds);
            } else {
              // Backend unreachable/blocked — fall back to simulated behavior.
              spamNotice.classList.add("show");
              showToast();
              startCooldown(48);
            }
          }
        } else {
          // No backend configured yet: simulate only, no email is actually sent.
          spamNotice.classList.add("show");
          showToast();
          startCooldown(48);
        }
      });

      boxes[0].focus();
