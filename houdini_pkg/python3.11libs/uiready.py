# Runs when Houdini's window is ready: lets the Houdini Shots MCP server work in this window.
try:
    from shotkit.bridge import start_in_interface
    start_in_interface()
    print("Houdini Shots: ready")
except Exception as error:
    print(f"Houdini Shots could not start: {error}")
