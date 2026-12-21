"""Expose a UTF-8 file writer confined to one configured directory."""

import argparse
import os
import stat
from contextlib import ExitStack, suppress
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field


def write_text(root: Path, path: str, content: str) -> str:
    target = Path(path)
    if target.is_absolute() or not target.parts or ".." in target.parts or "\0" in path:
        raise ToolError("Use a relative file path inside the configured directory.")
    if path.rsplit("/", 1)[-1] in {"", "."}:
        raise ToolError("The path must name a file.")

    # Open each directory relative to its parent without following symlinks.
    # Keep the final directory descriptor for all checks and file operations.
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as directories:
        directory = os.open(root, directory_flags)
        directories.callback(os.close, directory)
        for part in target.parts[:-1]:
            directory = os.open(part, directory_flags, dir_fd=directory)
            directories.callback(os.close, directory)

        name = target.name
        try:
            existing = os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and not stat.S_ISREG(existing.st_mode):
            raise ToolError("The destination must be a regular file.")

        # Stage the contents in the same directory and publish the complete file.
        temporary = f".relay-{uuid4().hex}.tmp"
        descriptor = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory
        )
        try:
            with os.fdopen(descriptor, "wb") as output:
                output.write(content.encode("utf-8"))
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        except BaseException:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=directory)
            raise
    return target.as_posix()


def create_server(root: Path) -> MCPServer:
    server = MCPServer("Relay Filesystem")

    @server.tool()
    def write_file(
        path: Annotated[str, Field(min_length=1, description="Relative file path in the output directory")],
        content: Annotated[str, Field(description="Complete UTF-8 text to save")],
    ) -> dict[str, str]:
        """Create or replace a text file in the configured output directory. Parent directories must exist."""
        try:
            return {"path": write_text(root, path, content)}
        except FileNotFoundError as error:
            raise ToolError("The output directory and any parent directories must exist.") from error
        except (OSError, UnicodeError) as error:
            raise ToolError("Could not write to that path inside the output directory.") from error

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Directory allowed for writes.")
    args = parser.parse_args()
    create_server(args.root.absolute()).run(transport="stdio")


if __name__ == "__main__":
    main()
