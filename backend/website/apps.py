import os
import sys
import threading

from django.apps import AppConfig

_started = False


class WebsiteConfig(AppConfig):
    name = "website"

    def ready(self):
        from django.conf import settings

        global _started
        serving = "runserver" in sys.argv and ("--noreload" in sys.argv or os.environ.get("RUN_MAIN") == "true")
        if _started or not serving or not settings.SYNC_ENABLED:
            return
        _started = True
        from .services import run_forever

        threading.Thread(target=run_forever, daemon=True, name="website-sync").start()
