"""F1 analysis tools and MCP prompts — both delegate to gather_race_data."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from auto_f1.reports.generator import format_report_markdown, gather_race_data
from auto_f1.utils import _json

ANALYSIS_INSTRUCTION = (
    "Provide a comprehensive race analysis in Chinese. Cover:\n"
    "1) Race winner and podium analysis\n"
    "2) Key overtakes and position changes\n"
    "3) Tire strategy effectiveness\n"
    "4) Safety car / flag impact\n"
    "5) Standout performances (driver of the day)\n"
    "6) Championship implications"
)

ENHANCE_INSTRUCTION = "Add detailed analysis, driver insights, and strategic commentary."


def register(mcp: FastMCP) -> None:
    """Register analysis tools and MCP prompts on the given server instance."""

    @mcp.tool()
    async def f1_race_analysis(session_key: int) -> str:
        """Generate a structured analysis prompt from gathered race data.

        Args:
            session_key: OpenF1 session key.
        """
        data = await gather_race_data(session_key)
        return f"Analyze this F1 race data:\n\n{_json(data)}\n\n{ANALYSIS_INSTRUCTION}"

    @mcp.tool()
    async def f1_race_report(session_key: int) -> str:
        """Generate a Markdown race report wrapped for AI enhancement.

        Args:
            session_key: OpenF1 session key.
        """
        data = await gather_race_data(session_key)
        report = format_report_markdown(data)
        return f"Review and enhance this F1 race report:\n\n{report}\n\n{ENHANCE_INSTRUCTION}"

    @mcp.prompt()
    async def race_analysis(session_key: int) -> str:
        """Structured race-analysis prompt preloaded with session data.

        Args:
            session_key: OpenF1 session key.
        """
        data = await gather_race_data(session_key)
        return f"Analyze this F1 race data:\n\n{_json(data)}\n\n{ANALYSIS_INSTRUCTION}"

    @mcp.prompt()
    async def race_report(session_key: int) -> str:
        """Full Markdown race report as a prompt for review/enhancement.

        Args:
            session_key: OpenF1 session key.
        """
        data = await gather_race_data(session_key)
        report = format_report_markdown(data)
        return f"Review and enhance this F1 race report:\n\n{report}\n\n{ENHANCE_INSTRUCTION}"
