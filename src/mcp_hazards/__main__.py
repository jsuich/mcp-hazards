"""Entry point: run the mcp-hazards server over stdio."""

from mcp_hazards.server import mcp


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
