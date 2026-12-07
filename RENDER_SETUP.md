# Laptop anywhere → Render website → home Linux PC

The website runs on Render. Your laptop only uses its browser. Your home PC runs `runner.py`, which checks Render for work and opens `/code` in the PC's own browser with the reversed test code filled in. Both devices need internet access; they do not need to be on the same network. No router port forwarding is needed.

## 1. Put the project on GitHub

Extract `reverse-code-demo.zip`. Create a GitHub repository and upload the **contents** of the extracted `reverse-code-demo` folder. `render.yaml`, `server.py`, `common.py`, `requirements.txt`, and the `web` directory should be at the repository root.

Do not upload `.server.json`, `.runner.json`, `data/`, or `.venv/` if you previously ran a local demo. The included `.gitignore` excludes them when you use Git. Render receives its own keys through environment settings.

If those private files were committed previously, remove them from Git tracking without deleting the local copies:

```bash
git rm --cached .server.json .runner.json data/jobs.sqlite3
git rm -r --cached __pycache__ tests/__pycache__
```

Then commit the cleanup. Removing the files does not remove old values from Git history. Rotate `RELAY_SUBMIT_KEY` and `RELAY_RUNNER_KEY` in Render's Environment settings after cleaning up so the exposed values can no longer authorize requests. Never add the replacement values to Git.

## 2. Create the website on Render

1. Open [Render’s Blueprints page](https://dashboard.render.com/blueprints) and select **New Blueprint Instance**.
2. Connect the GitHub repository, enter a Blueprint Name such as `reverse-code-demo`, and use `main` with Blueprint Path `render.yaml`.
3. Review the proposed service and deploy it. The file requests a **Free web service** with separate generated keys. This download does not create or deploy the service for you.
4. Wait for the service to become live. Copy its actual HTTPS URL, such as `https://your-service.onrender.com`.
5. Open the service's **Environment** settings. You will need the complete values of `RELAY_RUNNER_KEY` and `RELAY_SUBMIT_KEY` in the next step. Keep them private.

The server automatically reads its Render URL. Do not run `demo.py` or `runner.py` on Render; Render runs only the website using the command in `render.yaml`.

For an existing Render service, skip creating a new Blueprint. Open the service's Environment settings, regenerate both keys, save the changes, and deploy the latest `main` commit. Then use the new values when connecting this PC.

If you prefer creating a **Web Service** manually, use these settings:

| Render field | Value |
| --- | --- |
| Runtime | Python |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 'server:create_app()'` |
| Health check path | `/healthz` |
| `RELAY_SUBMIT_KEY` | A unique generated secret, at least 32 characters |
| `RELAY_RUNNER_KEY` | A different generated secret, at least 32 characters |
| `RELAY_DB_PATH` | `/tmp/reverse-code/jobs.sqlite3` |

For manual setup, generate the two secrets on your computer with `python3 -c 'import secrets; print(secrets.token_urlsafe(32)); print(secrets.token_urlsafe(32))'`, then copy them into Render's corresponding Environment settings. Do not add the secrets to your source code.

## 3. Connect your home PC

On the **Linux PC where the second page should open**, open a terminal in the extracted project folder and run:

```bash
python3 configure_pc.py
```

Enter the Render website URL and paste the two keys when prompted. Secret input is hidden; pasted characters will not appear. This updates `.runner.json` on that PC and prints a private entry link for your laptop. The link is correctly encoded even when a Render-generated key contains `+` or `/`.

Then start the runner on the PC:

```bash
python3 runner.py
```

Leave this terminal running. The PC must stay awake, online, and logged into its graphical desktop. To choose Firefox explicitly, use `BROWSER=firefox python3 runner.py`.

To fill the website's `/verify` field with browser automation instead of opening `/code`, install the optional runner dependency and Chromium once:

```bash
python3 -m venv .venv-runner
.venv-runner/bin/python -m pip install -r requirements-runner.txt
.venv-runner/bin/python -m playwright install chromium
```

Then start the automated runner instead of the regular one:

```bash
.venv-runner/bin/python runner.py --automate
```

Automation is restricted to the configured website's `/verify` page and `#verify-code` field. It cannot target arbitrary URLs or third-party domains. Run only one receiver at a time.

The standard runner needs only Python 3.10+; do not install the server's requirements on the PC. The optional Playwright automation uses its isolated `.venv-runner` environment. For desktop startup, add `python3 /absolute/path/to/runner.py` to your startup applications. Run only one runner for this queue.

## 4. Use your laptop from anywhere

1. Open and bookmark the private entry link printed by `configure_pc.py` on your laptop.
2. Enter any five-digit code. The fifth digit submits it automatically.
3. With the service awake and runner active, the PC normally receives it within about two seconds and opens the site's `/code` page with the reversed value filled in. Only `11111` enables Continue, and Continue opens `https://drawnames.com/`.

The laptop does not run a Python script. The browser action happens on whichever computer is running `runner.py`. The destination is filled automatically; it is not automatically submitted.

The plain website URL shows the page but cannot send requests until you open the private entry link. The key is removed from the address bar after loading, so bookmark the full printed link rather than the shortened address. Keep the link private: it authorizes this test action on your PC.

## Render Free behavior

This configuration uses temporary SQLite storage for a lightweight test. Render Free can restart, and queued requests disappear on a service restart, redeploy, or sleep. If a queued code is lost, submit a fresh test after the service is ready. This version is intended for immediate tests with the PC online.

Render currently spins a free web service down after 15 minutes without incoming traffic. Waking it can take about a minute. The runner's normal requests are incoming traffic, so expect it to use running-instance hours while it is active. Render currently shares 750 free instance hours per month across a workspace's free web services. Stop the runner with Ctrl+C when you are finished testing.

If queued requests need to survive restarts, use a paid web-service instance with a persistent disk mounted at `/var/data`, then change `RELAY_DB_PATH` to `/var/data/jobs.sqlite3`. Keep one service instance for this SQLite queue. Adding persistent storage is a separate hosting choice; it is not provisioned by the included free Blueprint.

## Custom domain

Start with the working `onrender.com` address. To use a custom domain later, connect it in Render, set `RELAY_BASE_URL` to that exact HTTPS root address, and save/redeploy. Run `configure_pc.py` again using the custom domain and the same keys, then use the new private entry link on your laptop. Use the same configured origin on both devices.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Entry page says to open a private link | Use the full link from `configure_pc.py`, including `#key=...` |
| Nothing opens on the PC | Keep `runner.py` running in the PC's graphical desktop session |
| Runner reports a key mismatch | Re-run `configure_pc.py` with the exact `RELAY_RUNNER_KEY` from this Render service |
| Website is starting | Let Render finish waking up; the runner retries automatically |
| Request queued but later disappears | A free-service restart/sleep can clear the temporary queue; submit a new test |
| No open ports detected | Use the provided start command, which binds `0.0.0.0:$PORT` |
| Opening on the laptop instead | Stop the runner there and run it only on the target PC |

## Sources and validation

Render details were checked on December 2, 2026 against [Web Services](https://render.com/docs/web-services), [Blueprint configuration](https://render.com/docs/blueprint-spec), [Default environment variables](https://render.com/docs/environment-variables), [Free services](https://render.com/docs/free), and [Persistent disks](https://render.com/docs/disks). The hosted server dependency is pinned to [Gunicorn 27.0.1](https://pypi.org/project/gunicorn/27.0.1/).

All 16 automated tests passed, covering hosted environment configuration, separate keys, encoded entry links, private PC settings, health checks, and the original reversal workflow. Gunicorn 27.0.1 was installed and its production server/factory was checked locally with four concurrent submissions and receivers; all reversed browser destinations and acknowledgements were correct. The Blueprint YAML parsed successfully. Deployment to a live Render account and the physical PC browser are not verified by those tests.

