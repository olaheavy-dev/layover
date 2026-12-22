"""The backend: a FastAPI app built by app.main.create_app."""

import zoneinfo

# Clock rules come from the pinned `tzdata` package on every machine, never from the system's files,
# which differ and can be older. An empty search path makes `zoneinfo` use the package. Done here,
# not with PYTHONTZPATH, so no shell, CI job or image has to set anything; the cache is cleared for
# zones read before this import.
# https://docs.python.org/3/library/zoneinfo.html#data-sources
zoneinfo.reset_tzpath(to=())
zoneinfo.ZoneInfo.clear_cache()
