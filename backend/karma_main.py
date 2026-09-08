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
    )


if __name__ == "__main__":
    main()
