"""MCP Server for auto_f1 — F1 data tools for AI agents.

Exposes F1 race data, telemetry, standings, and analysis tools
via the Model Context Protocol.
"""

from __future__ import annotations

import logging
from importlib.metadata import PackageNotFoundError, version

from mcp.server.fastmcp import FastMCP

from auto_f1.tools import (
    analysis_tools,
    fastf1_tools,
    jolpica_tools,
    openf1_tools,
    prompts,
    report_tools,
    resources,
)

logger = logging.getLogger(__name__)


def _package_version() -> str:
    try:
        return version("auto-f1-mcp")
    except PackageNotFoundError:  # running from a source tree with no install
        return "0.0.0+unknown"


mcp = FastMCP(
    "auto_f1",
    instructions="F1 race data, telemetry, standings, and AI analysis",
)

# FastMCP takes no `version` argument, so the low-level server falls back to the
# version of the `mcp` package itself — clients then show serverInfo.version as
# e.g. "1.30.0", which is misleading in bug reports. InitializationOptions are
# built lazily inside run(), so assigning the attribute here is sufficient.
mcp._mcp_server.version = _package_version()

# Register all tool groups
analysis_tools.register(mcp)
jolpica_tools.register(mcp)
openf1_tools.register(mcp)
fastf1_tools.register(mcp)
report_tools.register(mcp)
resources.register(mcp)
prompts.register(mcp)


def main():
    """Run the auto_f1 MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
