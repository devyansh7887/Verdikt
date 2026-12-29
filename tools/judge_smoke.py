"""Explicit, gated live probe. This is intentionally outside all test targets."""

from app.provider import Runtime, Settings

if __name__ == "__main__":
    settings = Settings.read()
    if settings.blocked():
        raise SystemExit("Probe disabled — " + settings.blocked())
    runtime = Runtime(settings)
    runtime.start()
    if runtime.reason:
        raise SystemExit(runtime.reason)
    print("Probe passed", runtime.eid)
