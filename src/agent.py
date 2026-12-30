"""MXU supplies a connection identifier as the last child argument."""

import sys

from maa.agent.agent_server import AgentServer

from .actions import register


def main():
    register(AgentServer)
    if not AgentServer.start_up(sys.argv[-1]):
        raise SystemExit("无法连接 MXU 的 AgentClient")
    try:
        AgentServer.join()
    finally:
        AgentServer.shut_down()


if __name__ == "__main__":
    main()
