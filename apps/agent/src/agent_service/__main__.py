"""Starts the service: `python -m agent_service`.

`python -m agent_service migrate` brings the agent database's schema up to
date and exits. Compose runs it as a one-off before the service starts.

`python -m agent_service handoffs` lists the cases waiting for a person, the
most urgent first, until the Support page exists. It prints IDs, reasons and
priorities only, never a conversation.
"""

import asyncio
import sys

import uvicorn

from agent_core.cases import SupportCases
from agent_core.migrations import migrate
from agent_service.app import create_app
from agent_service.settings import Settings


async def handoffs(database_url: str) -> str:
    """The handed-off cases as a table: priority, reason, complaint flag, time and case ID."""
    rows = ["priority\treason\tcomplaint\thanded_off_at\tcase_id"]
    rows += [
        f"{case.priority}\t{case.reason}\t{'yes' if case.complaint else 'no'}"
        f"\t{case.handed_off_at.isoformat()}\t{case.id}"
        for case in await SupportCases(database_url).handed_off()
    ]
    return "\n".join(rows)


def main() -> None:
    settings = Settings()  # read from the environment
    if sys.argv[1:] == ["migrate"]:
        applied = asyncio.run(migrate(str(settings.database_url)))
        print(f"Applied {len(applied)} migration(s): {', '.join(applied) or 'none'}")
        return
    if sys.argv[1:] == ["handoffs"]:
        print(asyncio.run(handoffs(str(settings.database_url))))
        return
    # All interfaces inside the container; Compose publishes no host port.
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)  # noqa: S104 - in the container only, see above


if __name__ == "__main__":
    main()
