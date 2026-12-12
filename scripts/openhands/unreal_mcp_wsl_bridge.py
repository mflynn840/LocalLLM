#!/usr/bin/env python3
"""Forward a Docker-mounted Unix socket to Unreal's loopback-only MCP port."""
from __future__ import annotations

import argparse
import asyncio
import os
import socket
from pathlib import Path


async def _copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while chunk := await reader.read(64 * 1024):
            writer.write(chunk)
            await writer.drain()
    except (ConnectionError, OSError, asyncio.CancelledError):
        pass
    finally:
        try:
            writer.write_eof()
            await writer.drain()
        except (AttributeError, ConnectionError, OSError, RuntimeError):
            pass


async def _serve(socket_path: Path, port: int) -> None:
    socket_path.parent.mkdir(parents=True, exist_ok=True)
    if socket_path.exists():
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.settimeout(0.2)
            probe.connect(str(socket_path))
        except OSError:
            socket_path.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"Another Unreal MCP bridge is already listening at {socket_path}.")
        finally:
            probe.close()

    async def handle(client_reader: asyncio.StreamReader,
                     client_writer: asyncio.StreamWriter) -> None:
        upstream_writer: asyncio.StreamWriter | None = None
        try:
            upstream_reader, upstream_writer = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", port), timeout=5,
            )
            await asyncio.gather(
                _copy(client_reader, upstream_writer),
                _copy(upstream_reader, client_writer),
            )
        except (ConnectionError, OSError, asyncio.TimeoutError):
            # The Editor is allowed to be closed while the profile and bridge stay configured.
            pass
        finally:
            client_writer.close()
            if upstream_writer is not None:
                upstream_writer.close()
            try:
                await client_writer.wait_closed()
                if upstream_writer is not None:
                    await upstream_writer.wait_closed()
            except (ConnectionError, OSError):
                pass

    server = await asyncio.start_unix_server(handle, path=str(socket_path), backlog=64)
    os.chmod(socket_path, 0o660)
    try:
        async with server:
            await server.serve_forever()
    finally:
        socket_path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        asyncio.run(_serve(args.socket, args.port))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
