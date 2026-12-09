"""Connector: Strava's own MCP server (https://mcp.strava.com/mcp), called by the agent. Steps: strava_mcp.md.

The only way Strava allows an AI agent to read Strava data (Strava API Policy, sections 3.5 and 5.3), and it needs a
Strava subscription. Without one, new runs come from another connector (docs/connectors.md).
"""
REQUIRES = 1
LABEL = "Strava MCP"
KIND = "agent"
PROVIDES = {"activities", "gear", "other_sports"}
COST = "a Strava subscription"
OFFICIAL = True
TESTED = "live"
SETUP = """With a Strava subscription: add Strava's MCP server (https://mcp.strava.com/mcp) to your agent and sign in to
Strava when it asks. New runs, their names, Strava's Race / Workout tags and your shoes then come in at every
refresh."""
