"""Register the same Maa custom actions locally and over AgentServer."""

from __future__ import annotations

import json
import traceback

from maa.custom_action import CustomAction

from .cart import scan_cart
from .device import Device, Stopped
from .report import show


class TaobaoAction(CustomAction):
    def run(self, context, argv):
        try:
            if argv.custom_action_name == "OpenReport":
                show()
                return True
            device = Device(context)
            params = json.loads(argv.custom_action_param or "{}") or {}
            if argv.custom_action_name == "TaobaoInit":
                device.navigation()
                print("购物应用底栏已就绪", flush=True)
            elif argv.custom_action_name == "ScanCart":
                scan_cart(device, **params)
            elif argv.custom_action_name == "JoinLuckyBag":
                from .lucky_bag import join_lucky_bag

                join_lucky_bag(device, **params)
            elif argv.custom_action_name in ("CollectCoins", "BrowseForCoins"):
                from .coins import collect_coins

                collect_coins(
                    device, tasks=argv.custom_action_name == "BrowseForCoins", **params
                )
            else:
                raise Stopped("未注册的任务动作")
            return True
        except Stopped as exc:
            print(f"停止执行，{exc}", flush=True)
        except Exception:  # noqa: BLE001 - exceptions must not escape the Maa C callback
            traceback.print_exc()
        return False


def register(target):
    for name in (
        "TaobaoInit",
        "ScanCart",
        "CollectCoins",
        "BrowseForCoins",
        "JoinLuckyBag",
        "OpenReport",
    ):
        if not target.register_custom_action(name, TaobaoAction()):
            raise RuntimeError(f"注册 Maa 动作 {name} 失败")
