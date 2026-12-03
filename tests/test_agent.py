from pathlib import Path
import sys
import tempfile
import unittest

from test_local import snapshot
from watchsnapshot.__main__ import write_snapshot
from watchsnapshot.agent import recent, report

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.server.mcpserver import MCPServer  # require the optional v2 SDK
except ImportError:
    ClientSession = None


class AgentTests(unittest.TestCase):
    def test_reports_partial_coverage_and_deltas_without_warning_text(self):
        data = snapshot()
        self.assertEqual(report(data, 2)["change"]["hrv_ms_average"], -2)
        data["warnings"] = ["fixture sensitive detail"]
        summary = report(data, 2)
        self.assertEqual(summary["selected"]["metrics"]["hrv_ms_average"]["recorded"], 2)
        self.assertIsNone(summary["change"]["hrv_ms_average"])
        self.assertNotIn("fixture sensitive detail", str(summary))

    def test_recent_is_bounded(self):
        self.assertEqual(len(recent(snapshot(), 1)["workouts"]), 1)
        with self.assertRaises(ValueError):
            recent(snapshot(), 21)
        with self.assertRaises(ValueError):
            report(snapshot(), 0)


@unittest.skipUnless(ClientSession, "Optional MCP v2 SDK is not installed")
class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_handshake_listing_and_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            write_snapshot(path, snapshot())
            params = StdioServerParameters(command=sys.executable,
                args=["-m", "watchsnapshot.agent", "--snapshot", str(path)])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertEqual({t.name for t in tools}, {"recent_workouts", "compare_training_periods"})
                    self.assertTrue(all(t.annotations.read_only_hint for t in tools))
                    reply = await session.call_tool("recent_workouts", {"limit": 1})
                    self.assertFalse(reply.is_error)
                    self.assertEqual(len(reply.structured_content["workouts"]), 1)
                    invalid = await session.call_tool("recent_workouts", {"limit": 21})
                    self.assertTrue(invalid.is_error)
