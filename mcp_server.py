"""Git trail for AI coding assistants, over MCP.

  claude mcp add gittrail -- /path/to/python /path/to/GitTrail/mcp_server.py

It searches the folder it is started in, only reads, and never runs the project's code.
"""
import argparse
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from gittrail.assistant import Assistant
from gittrail.embed import Embedder
from gittrail.source import SourceError

parser = argparse.ArgumentParser(description="Git trail MCP server")
parser.add_argument("--root", default=".", help="project folder to search (default: where it is started)")
parser.add_argument("--fast", action="store_true", help="match on words only, no model download")

server = MCPServer("gittrail", log_level="WARNING", instructions=(
    "Finds the Python code behind a bug without reading whole files. Start with find_code, then read_code on "
    "the likeliest results, and connections to follow a bug to its caller or callee. The right function is in "
    "the first 5 results for about 58% of real issues, so if none fits, search the usual way."))
READS = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True)
assistant: Assistant


def answer(f, *args) -> str:
    try:
        return f(*args)
    except SourceError as e:
        raise ToolError(str(e)) from e


# structured_output=False: otherwise every answer is sent twice, as text and as JSON.
@server.tool(annotations=READS, structured_output=False)
def find_code(issue: str, repo: str = ".", top: int = 8) -> str:
    """Rank the Python functions most likely behind a bug or feature request. Python only.

    issue: what goes wrong, with any error text, or a GitHub/GitLab issue link.
    repo: folder inside the project, or a public GitHub/GitLab repo link.
    """
    return answer(assistant.find, issue, repo, top)


@server.tool(annotations=READS, structured_output=False)
def read_code(name: str, repo: str = ".") -> str:
    """Read one function, or a class without its method bodies. name: `method`, `Class.method` or `path:Class.method`."""
    return answer(assistant.read, name, repo)


@server.tool(annotations=READS, structured_output=False)
def connections(name: str, repo: str = ".") -> str:
    """List what calls a function and what it calls, with locations. name: as in read_code."""
    return answer(assistant.connections, name, repo)


if __name__ == "__main__":
    args = parser.parse_args()
    assistant = Assistant(args.root, None if args.fast else Embedder(Path.home() / ".cache/gittrail/vectors-int8.npz"))
    server.run()
