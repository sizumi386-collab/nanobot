#!/usr/bin/env python3
"""Altare App Hosting entrypoint for the @IzumiDeepSeek_bot NanoBot.

Runs as the app start command (`python start.py`). Steps:

1. Validate the 3 required env vars (DEEPSEEK_API_KEY, TELEGRAM_BOT_TOKEN,
   TAVILY_API_KEY). No secrets live in this repo; they come from the Altare
   console (Deployments -> Settings -> Environment variables).
2. Render config.json from config.json.template (plain ${VAR} substitution).
3. Seed nanobot cron jobs.json into every location nanobot 0.4.1 may read
   (the shipped file lives at workspace/cron/jobs.json).
4. Import the sticker library (3 public packs) if it is still empty.
5. Enable the Telegram channel plugin (once; marker file).
6. Apply the sticker-receiving patch to nanobot's Telegram runtime
   (idempotent; backs the file up once).
7. Exec `nanobot gateway` in the foreground (Telegram polling, no PORT needed).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
REQUIRED_ENV = ("DEEPSEEK_API_KEY", "TELEGRAM_BOT_TOKEN", "TAVILY_API_KEY")

# --- Sticker-receiving patch (verified against nanobot-ai 0.4.1, tag v0.4.1,
# nanobot/channels/telegram/runtime.py) -------------------------------------
# 1) The main MessageHandler filter (line ~1369) accepts TEXT/PHOTO/VIDEO/
#    VIDEO_NOTE/ANIMATION/VOICE/AUDIO/Document/LOCATION but NOT stickers.
#    Add `| filters.Sticker.ALL` so sticker updates reach _on_message.
FILTER_ANCHOR = "| filters.ANIMATION | filters.VOICE | filters.AUDIO"
FILTER_PATCHED = FILTER_ANCHOR + " | filters.Sticker.ALL"
# 2) _process_message_update builds content_parts from text/caption/location/
#    media. Append a `[sticker emoji=.. set=..]` part so the agent can see
#    and react to the sticker (斗图 relies on this). Matched with a regex
#    because the blank-line layout of runtime.py varies by version.
import re as _re

CONTENT_ANCHOR_RE = _re.compile(
    r"(if message\.caption:\s*\n\s*content_parts\.append\(message\.caption\))"
)
CONTENT_PATCH_BLOCK = """
        if message.sticker:
            _sticker = message.sticker
            _emoji = getattr(_sticker, "emoji", "") or ""
            _set_name = getattr(_sticker, "set_name", "") or ""
            content_parts.append(f"[sticker emoji={_emoji} set={_set_name}]")
"""


def log(msg: str) -> None:
    print(f"[start] {msg}", flush=True)


def fail(msg: str) -> "SystemExit":
    print(f"[start] FATAL: {msg}", file=sys.stderr, flush=True)
    return SystemExit(1)


def check_env() -> dict[str, str]:
    missing = [k for k in REQUIRED_ENV if not os.environ.get(k)]
    if missing:
        raise fail(
            "missing required environment variables: " + ", ".join(missing)
            + ". Set them in the Altare console: Deployments -> Settings "
            "-> Environment variables (DEEPSEEK_API_KEY, TELEGRAM_BOT_TOKEN, "
            "TAVILY_API_KEY). Never put them in the repo."
        )
    return {k: os.environ[k] for k in REQUIRED_ENV}


def render_config(env: dict[str, str]) -> Path:
    template = REPO_ROOT / "config.json.template"
    target = REPO_ROOT / "config.json"
    text = template.read_text(encoding="utf-8")
    for key, value in env.items():
        text = text.replace("${" + key + "}", value)
    text = text.replace("${REPO_ROOT}", str(REPO_ROOT))
    if "${" in text:
        raise fail("config.json.template still has unresolved ${...} placeholders")
    target.write_text(text, encoding="utf-8")
    try:
        target.chmod(0o600)
    except OSError:
        pass
    log(f"rendered config.json from template (keys from env, mode 600)")
    return target


def seed_cron_jobs() -> None:
    """Copy workspace/cron/jobs.json to the data-dir locations nanobot may read.

    nanobot 0.4.1 resolves cron storage from the config/data dir, but the
    deployed 0.4.1 bots kept jobs under workspace/cron/. Copy-if-missing
    covers both without wiping jobs the agent adds at runtime.
    """
    src = REPO_ROOT / "workspace" / "cron" / "jobs.json"
    if not src.exists():
        log("WARNING: workspace/cron/jobs.json missing, skipping cron seed")
        return
    for dest in (REPO_ROOT / "cron" / "jobs.json",
                 REPO_ROOT / "data" / "cron" / "jobs.json"):
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        log(f"seeded cron jobs -> {dest.relative_to(REPO_ROOT)}")


def import_stickers_if_empty() -> None:
    lib = REPO_ROOT / "tools" / "stickers.json"
    needs_import = True
    if lib.exists():
        try:
            import json

            data = json.loads(lib.read_text(encoding="utf-8"))
            needs_import = not data.get("stickers")
        except Exception:
            needs_import = True
    if not needs_import:
        log("sticker library already populated, skipping import")
        return
    script = REPO_ROOT / "tools" / "import_stickers.py"
    log("sticker library empty, importing 3 public packs (non-fatal on failure)...")
    try:
        subprocess.run(
            [sys.executable, str(script)],
            cwd=str(REPO_ROOT),
            timeout=180,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001 - import must never block startup
        log(f"WARNING: sticker import failed ({exc}); bot starts without stickers")


def enable_telegram_plugin() -> None:
    marker = REPO_ROOT / ".telegram_plugin_ok"
    if marker.exists():
        return
    log("enabling Telegram channel plugin (once)...")
    try:
        proc = subprocess.run(
            ["nanobot", "plugins", "enable", "telegram"],
            cwd=str(REPO_ROOT),
            timeout=300,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            marker.write_text("ok\n", encoding="utf-8")
            log("Telegram plugin enabled")
        else:
            log(
                "WARNING: `nanobot plugins enable telegram` exited "
                f"{proc.returncode} (continuing; the gateway will report if "
                f"the channel is truly missing): {(proc.stderr or proc.stdout)[-500:]}"
            )
    except Exception as exc:  # noqa: BLE001 - never block startup on this
        log(f"WARNING: could not run telegram plugin enable ({exc}); continuing")


def apply_sticker_patch() -> None:
    """Patch nanobot's installed Telegram runtime.py, idempotently.

    pip reinstalls the package on every deploy, so the patch must be
    re-applied at each start. A backup (runtime.py.bak) is kept once.
    """
    try:
        import nanobot  # noqa: PLC0415 - resolved after pip install
    except ImportError:
        log("WARNING: nanobot package not importable, skipping sticker patch")
        return
    runtime = Path(nanobot.__file__).resolve().parent / "channels" / "telegram" / "runtime.py"
    if not runtime.exists():
        log(f"WARNING: telegram runtime not found at {runtime}, skipping sticker patch")
        return
    text = runtime.read_text(encoding="utf-8")
    already_filter = "filters.Sticker.ALL" in text
    already_content = "[sticker emoji=" in text
    if already_filter and already_content:
        log("sticker patch already applied, skipping")
        return
    backup = runtime.with_suffix(".py.bak")
    if not backup.exists():
        shutil.copyfile(runtime, backup)
        log(f"backed up telegram runtime -> {backup.name}")
    if not already_filter:
        if FILTER_ANCHOR not in text:
            log("WARNING: filter anchor not found in runtime.py, sticker filter NOT patched")
        else:
            text = text.replace(FILTER_ANCHOR, FILTER_PATCHED, 1)
            log("patched MessageHandler filter (+ filters.Sticker.ALL)")
    if not already_content:
        match = CONTENT_ANCHOR_RE.search(text)
        if not match:
            log("WARNING: content anchor not found in runtime.py, sticker part NOT patched")
        else:
            text = text[: match.end()] + CONTENT_PATCH_BLOCK + text[match.end():]
            log("patched _process_message_update (+ [sticker emoji=.. set=..] part)")
    runtime.write_text(text, encoding="utf-8")


def launch_gateway(config_path: Path) -> "SystemExit":
    nanobot_bin = shutil.which("nanobot")
    if nanobot_bin:
        cmd = [nanobot_bin, "gateway", "--config", str(config_path),
               "--workspace", str(REPO_ROOT / "workspace")]
    else:
        cmd = [sys.executable, "-m", "nanobot", "gateway", "--config",
               str(config_path), "--workspace", str(REPO_ROOT / "workspace")]
    log(f"launching gateway: {' '.join(cmd)}")
    os.chdir(str(REPO_ROOT))
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    try:
        os.execvpe(cmd[0], cmd, os.environ)
    except OSError as exc:
        raise fail(f"could not exec nanobot gateway ({exc})")
    raise fail("exec of nanobot gateway failed")  # unreachable


def main() -> "SystemExit":
    os.chdir(str(REPO_ROOT))
    env = check_env()
    config_path = render_config(env)
    (REPO_ROOT / "workspace").mkdir(parents=True, exist_ok=True)
    (REPO_ROOT / "tmp").mkdir(parents=True, exist_ok=True)
    seed_cron_jobs()
    import_stickers_if_empty()
    enable_telegram_plugin()
    apply_sticker_patch()
    time.sleep(0.2)
    return launch_gateway(config_path)


if __name__ == "__main__":
    raise main()
