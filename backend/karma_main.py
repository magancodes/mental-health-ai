from __future__ import annotations

import uvicorn

from karma.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "karma.app:app",
        host=settings.karma_host,
        port=settings.karma_port,
        reload=False,
        log_level="info",
        # A turn waits on Azure for 10-20s. At the 5s default the proxy's pooled
        # connection is closed under it between turns and the next request dies
        # as an ECONNRESET before it is ever read.
        timeout_keep_alive=75,
    )


if __name__ == "__main__":
    main()
