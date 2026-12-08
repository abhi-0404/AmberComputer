@echo off
rem Runs Amber Computer as an MCP server over stdio (for MCP clients that launch a command).
rem If the web backend is already running, connect your client to http://localhost:8000/mcp instead.
rem No other output here: stdout is reserved for MCP messages.
cd /d "%~dp0backend"
".venv\Scripts\python.exe" -m app.mcp_server
