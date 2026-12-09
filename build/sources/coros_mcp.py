"""Connector: the COROS MCP server (https://mcpeu.coros.com/mcp in Europe), called by the agent. Steps: coros_mcp.md.

Free with a COROS watch. The run list (so a COROS athlete needs no Strava), original FIT files, the watch's training
effect, other sports, daily health, and workouts sent to the watch.
"""
REQUIRES = 1
LABEL = "COROS MCP"
KIND = "agent"
PROVIDES = {"activities", "fit_files", "training_effect", "other_sports", "wellness", "workouts_out"}
COST = "free with a COROS watch"
OFFICIAL = True
TESTED = "live"
SETUP = """Add the COROS MCP server to your agent (Europe: https://mcpeu.coros.com/mcp) and sign in with your COROS account.
The Recovery page, the watch's training effect, the original run files and workouts on your watch then work."""
