# Reverse Code Demo

Enter any five-digit test code on the first page. A program on your Linux PC receives the request, reverses the digits, opens the same website at `/code`, and fills its text box.

Examples: `12345` → `54321`, `12000` → `00021`, `00123` → `32100`.

`11111` is the only code that enables **Continue**. Every other code still reaches the PC and is reversed, but the page shows **This code is not valid** and keeps Continue disabled. For `11111`, Continue opens [drawnames.com](https://drawnames.com/).

Re-entering a code on the same page is allowed, but that code is not sent to the PC a second time.

## Use your laptop away from home

Follow **[RENDER_SETUP.md](RENDER_SETUP.md)** to host the website on Render and run the receiver on your Linux PC. The laptop uses only a browser. The package includes `render.yaml` for deployment and `configure_pc.py` to connect the PC to the hosted site. The local demo below is an optional first check on one machine.

## Try it on your Linux PC

You need Python 3.10 or newer and a desktop web browser. The local demo and standard PC runner use only Python's standard library; the optional `/verify` automation adds Playwright.

1. Extract `reverse-code-demo.zip`.
2. Open a terminal **inside the extracted `reverse-code-demo` folder**, in your normal Linux desktop session.
3. Run:

   ```bash
   python3 demo.py
   ```

4. The first page opens in your default browser. If it does not, copy the private test link printed in the terminal into your browser.
5. Type any five digits. The fifth digit submits automatically, and within about two seconds a second tab should open at `http://127.0.0.1:8765/code` with the reversed value filled in. Only `11111` enables Continue.

Keep the terminal open. Press **Ctrl+C** to stop the website and runner. The demo creates `.server.json`, `.runner.json`, and a `data` folder beside the source files. Do not publish the settings files; they contain the keys for your installation.

If your desktop does not pick the correct browser, try:

```bash
BROWSER=firefox python3 demo.py
```

Run this from your graphical desktop, not a headless SSH session. The PC must be awake, connected, and signed into its desktop for the visible browser part to work.

## What opens and how the field is filled

The runner opens `/code#value=54321`. The destination page reads the fragment, sets the text field, and removes the fragment from the address bar. It fills the field immediately; it does not simulate physical keyboard presses or submit a form. Reloading the destination clears the filled value; send a new test to repeat it.

The destination is always `/code` on your configured website. Requests cannot choose an executable, shell command, or another destination. The runner only makes outgoing requests; it does not need an inbound port on your PC.

### Optional `/verify` browser automation

The runner can instead use Playwright to fill the verification field on this website's `/verify` page. This mode is locked to the configured website and the `#verify-code` field; it does not accept arbitrary URLs or selectors.

```bash
python3 -m venv .venv-runner
.venv-runner/bin/python -m pip install -r requirements-runner.txt
.venv-runner/bin/python -m playwright install chromium
.venv-runner/bin/python runner.py --automate
```

The automation opens a visible, persistent Chromium profile stored in `.browser-profile/`. Stop any regular runner before starting this mode. Never run more than one receiver for the same queue.

## Put the website on your real domain

`example.com` is a placeholder. Nothing in this download has been deployed there. The working local addresses are `/` and `/code` on `http://127.0.0.1:8765`.

This project needs a Python web service. Static HTML hosting by itself will not run the queue/API. The server can live on a separate machine while `runner.py` runs on your Linux desktop. Persistent disk preserves pending requests across restarts; temporary storage also works for immediate tests, with queue loss on host restarts. For Render, use the dedicated guide above.

1. Copy the project folder to the server. On a fresh copy, generate settings with your actual HTTPS address:

   ```bash
   python3 setup.py --url https://your-domain.com
   ```

   If you already ran the local demo, edit `base_url` in **both** settings files instead. Keep their existing keys. Setup will not overwrite settings automatically. Save the private test link printed by setup; its `#key=...` portion enables sending. Share that link only with people you want to trigger this test on your PC.

2. Install a production WSGI server in a virtual environment and start the website:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   .venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8765 'server:create_app()'
   ```

   Put your HTTPS reverse proxy in front of `127.0.0.1:8765`, preserve the public Host header, and route your domain to this server. Do not use `server.py`'s development server as a public web server. Keep this application's `data` directory on persistent local disk and use one server instance; do not share the SQLite file over a network filesystem. Configure your hosting provider's process manager to keep Gunicorn running.

3. On your Linux PC, keep `runner.py`, `common.py`, and the matching `.runner.json` in one folder. The PC does not need the server's `.server.json`. Run:

   ```bash
   python3 runner.py
   ```

4. Open the private test link for your real domain. Enter a test code. The Linux runner should open `https://your-domain.com/code` and fill the reversed digits.

For a hosted site, `python3 configure_pc.py` can update `.runner.json` and print the correctly encoded entry link. The runner key stays in `.runner.json` and never goes into the page or a shared link. Both server and runner must use the exact public origin, including any nonstandard port.

For automatic startup, add `python3 /absolute/path/to/runner.py` to your desktop's startup applications. Start only one runner for this queue. This is intended to run during your logged-in desktop session.

## Files

| File | Purpose |
| --- | --- |
| `demo.py` | Starts the local site and runner together |
| `setup.py` | Creates separate website and PC keys |
| `server.py` | Serves the two pages and stores pending requests |
| `runner.py` | Reverses the code and opens the browser on Linux |
| `common.py` | Shared configuration and input validation |
| `configure_pc.py` | Connects this Linux PC to a hosted website |
| `requirements-runner.txt` | Optional Playwright dependency for `/verify` automation |
| `render.yaml` | Render Free web-service deployment configuration |
| `requirements.txt` | Dependency for the hosted web server |
| `RENDER_SETUP.md` | Instructions for laptop-to-PC use across the internet |
| `web/index.html`, `web/style.css` | The active entry page and its visual styling |
| `web/index.js` | Code-box input and automatic desktop submission |
| `web/code.html`, `web/code.js` | The result page and result rendering |
| `web/entry.js`, `web/styless.css` | Script and styles for the optional extra page |
| `tests/` | Standard-library integration and hosted-configuration tests |

## Delivery behavior

- Only strings containing exactly five ASCII digits are accepted. Codes are never converted to numbers.
- Pending requests are valid for ten minutes and survive a server restart if the database file is preserved. Render Free's temporary storage can lose the queue on restarts, redeploys, or sleep. Expired requests are removed when the queue is next used.
- A job is leased for sixty seconds and may be claimed at most three times. If the browser cannot open, the next attempt waits for the lease to expire.
- Acknowledged jobs are removed from the queue. An acknowledgement means the browser launch reported success, not that the user saw the page. The entry page reports **Queued**, not a confirmed delivery.
- A transient acknowledgement failure is retried without reopening the tab while the runner stays running. A crash between opening a tab and acknowledging it can cause a duplicate tab after restart. Re-submitting after a completed job also creates a new test.
- This demonstration is for your own made-up codes. It is not an authentication or password-reset system.

## Validation

Run the included tests:

```bash
python3 -m unittest discover -s tests -v
```

All 16 automated tests passed. They cover reversal and zeros, invalid input, key separation, cross-origin submissions, queue persistence, leases, temporary acknowledgement failures, and Render configuration. The Gunicorn production server also passed a local concurrent-submission smoke test. The original one-command demo was checked using a test executable in place of the browser: startup, `12000` → `00021`, settings permissions, and Ctrl+C shutdown passed. The destination script also passed simulated-DOM checks for valid and invalid codes, input events, and removal of the URL fragment. A full browser check was blocked because the build environment had no working Chromium installation and its download was unavailable. The actual desktop launch, page rendering, and live Render deployment still need your local/deployed test.

References used for the implementation:

- [Python browser opening API](https://docs.python.org/3/library/webbrowser.html)
- [URL fragments in JavaScript](https://developer.mozilla.org/en-US/docs/Web/API/Location/hash)
- [Gunicorn deployment](https://flask.palletsprojects.com/en/stable/deploying/gunicorn/)
