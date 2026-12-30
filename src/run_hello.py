from __future__ import annotations

import sys
from pathlib import Path

from maa.controller import ReplayController
from maa.library import Library
from maa.resource import Resource
from maa.tasker import Tasker
from maa.toolkit import Toolkit


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECORDING_PATH = PROJECT_ROOT / "tests" / "fixtures" / "recordings" / "hello.jsonl"
RESOURCE_DIR = PROJECT_ROOT / "resource"


def status_label(status: object) -> str:
    """Return a stable human-readable label for MaaFW's Status wrapper."""
    if getattr(status, "succeeded", False):
        return "succeeded"
    if getattr(status, "failed", False):
        return "failed"
    if getattr(status, "running", False):
        return "running"
    if getattr(status, "pending", False):
        return "pending"
    return "invalid"


def main() -> int:
    # Keep all generated logs and MaaFramework options inside this project.
    if not Toolkit.init_option(
        PROJECT_ROOT,
        {
            "logging": True,
            "save_on_error": True,
            "save_draw": True,
            "stdout_level": 4,
        },
    ):
        print("Failed to initialize MaaFramework options.", file=sys.stderr)
        return 1

    print(f"MaaFramework: {Library.version()}")

    resource = Resource()
    controller = ReplayController(RECORDING_PATH)
    tasker = Tasker()

    try:
        resource_job = resource.post_bundle(RESOURCE_DIR)
        resource_job.wait()
        print(
            "Resource load: "
            f"status={status_label(resource_job.status)}, loaded={resource.loaded}, "
            f"nodes={resource.node_list}"
        )
        if not resource_job.succeeded or not resource.loaded:
            return 1

        controller_job = controller.post_connection()
        controller_job.wait()
        print(
            "Controller connection: "
            f"status={status_label(controller_job.status)}, connected={controller.connected}"
        )
        if not controller_job.succeeded or not controller.connected:
            return 1

        bound = tasker.bind(resource, controller)
        print(f"Tasker bind: {bound}, inited={tasker.inited}")
        if not bound or not tasker.inited:
            return 1

        task_job = tasker.post_task("HelloTask")
        task_job.wait()
        task_detail = task_job.get()
        print(
            "Task result: "
            f"status={status_label(task_job.status)}, "
            f"entry={task_detail.entry if task_detail else None}, "
            f"nodes={len(task_detail.nodes) if task_detail else 0}"
        )

        if not task_job.succeeded or task_detail is None:
            return 1

        for node in task_detail.nodes:
            action = node.action.action.name if node.action else None
            print(
                f"  node={node.name!r}, completed={node.completed}, "
                f"action={action}"
            )

        return 0
    finally:
        # Explicit cleanup makes the lifecycle visible and avoids relying on __del__.
        del tasker
        del controller
        del resource


if __name__ == "__main__":
    raise SystemExit(main())
