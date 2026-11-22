# Round 4 preparation

Student: 26512073

The unchanged official kit is in `course_support/`. `source.json` records its upstream commit and file hashes. Shared course files were not changed. `WEEK12_REQUIREMENTS.md` is a snapshot of the official requirements.

The agent's persona, goal and API model are pending the student's choices in `agent.json`. The starter mini app includes the `show_card` page tool. Trading tools must be forged by the running agent; none were written by hand here.

## Windows commands

From the repository folder, check without joining:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File submissions/26512073/round-4/start_round4.ps1 -Check
```

After completing the choices and setting the API key in your terminal environment, start after the announced opening, November 24 at 19:00 KST:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File submissions/26512073/round-4/start_round4.ps1
```

Add `-Phone` for a separate public mini app tunnel. Keep its access-code link private. The launcher privately prompts for the claim code. Ctrl+C stops the kit and app.

Round 3 keys are not reused. The kit creates new testnet wallets on its first run. Fund only the printed buyer address at the faucet yourself; its CAPTCHA requires a person.

## Dependency attempt

Python 3.14.6 on this PC could not install `coincurve==21.0.0`: its source build failed with `Expected exactly one LICENSE file in cffi distribution, got 0`. The other course dependencies were installed separately. The unchanged kit imports `eth-account` rather than importing `coincurve` directly.

Windows Application Control then blocked the `regex` native DLL. Trying the published `regex==2026.9.29` wheel resolved that import. The next import failed because Windows blocked the `bitarray` DLL, with both 3.12.4 and 3.8.0. Security settings were not changed. **The kit cannot run yet on this environment.** Signing, app execution and market settlement are unverified.

Because `starter` imports these dependencies before creating files, the original starter data (`STARTER_AGENT`, `MESHKIT_EXAMPLE`, and `miniapp.PAGE`) were copied by reading their Python literal values with `ast.literal_eval`. This creates the same starter configuration and page without executing the kit or creating trading tools. Persona, goal and model remain placeholders.

`requirements-lock.txt` records this environment. Install it into a fresh virtual environment with `python -m pip install -r requirements-lock.txt`.

Never commit wallet keys, API keys, `.env`, `.kit/`, or `meshkit.json`. Preserve generated tools and run logs for submission.
