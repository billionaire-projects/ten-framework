#
# Brick Machine Control Tool Extension
# Simulates hardware control for brick-making machine
#

import json
from typing import Any
from dataclasses import dataclass

from ten_runtime import Cmd
from ten_runtime.async_ten_env import AsyncTenEnv
from ten_ai_base.config import BaseConfig
from ten_ai_base.types import (
    LLMToolMetadata,
    LLMToolMetadataParameter,
    LLMToolResult,
    LLMToolResultLLMResult,
)
from ten_ai_base.llm_tool import AsyncLLMToolBaseExtension


@dataclass
class BrickMachineToolConfig(BaseConfig):
    enabled: bool = True


class BrickMachineToolExtension(AsyncLLMToolBaseExtension):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.ten_env = None
        self.config: BrickMachineToolConfig = None
        # Simulated hardware state
        self.machine_state = {
            "power": "off",
            "production": "stopped",
            "speed": 0,
            "temperature": 20,
        }

    async def on_init(self, ten_env: AsyncTenEnv) -> None:
        ten_env.log_debug("BrickMachineTool on_init")

    async def on_start(self, ten_env: AsyncTenEnv) -> None:
        ten_env.log_debug("BrickMachineTool on_start")
        self.config = await BrickMachineToolConfig.create_async(ten_env=ten_env)
        await super().on_start(ten_env)
        self.ten_env = ten_env

    async def on_stop(self, ten_env: AsyncTenEnv) -> None:
        ten_env.log_debug("BrickMachineTool on_stop")

    async def on_deinit(self, ten_env: AsyncTenEnv) -> None:
        ten_env.log_debug("BrickMachineTool on_deinit")

    async def on_cmd(self, ten_env: AsyncTenEnv, cmd: Cmd) -> None:
        cmd_name = cmd.get_name()
        ten_env.log_debug("on_cmd name {}".format(cmd_name))
        await super().on_cmd(ten_env, cmd)

    def get_tool_metadata(self, ten_env: AsyncTenEnv) -> list[LLMToolMetadata]:
        return [
            LLMToolMetadata(
                name="power_control",
                description="Control power state of the brick machine (turn on/off). Use 'on' to power on or 'off' to power off.",
                parameters=[
                    LLMToolMetadataParameter(
                        name="action",
                        type="string",
                        description="Action to perform: 'on' or 'off'",
                        required=True,
                    ),
                ],
            ),
            LLMToolMetadata(
                name="production_control",
                description="Control production state of the brick machine (start/stop production).",
                parameters=[
                    LLMToolMetadataParameter(
                        name="action",
                        type="string",
                        description="Action to perform: 'start' or 'stop'",
                        required=True,
                    ),
                ],
            ),
            LLMToolMetadata(
                name="set_speed",
                description="Set production speed of the brick machine (0-100%).",
                parameters=[
                    LLMToolMetadataParameter(
                        name="speed",
                        type="number",
                        description="Speed percentage (0-100)",
                        required=True,
                    ),
                ],
            ),
            LLMToolMetadata(
                name="get_status",
                description="Get current status of the brick machine including power, production state, speed, and temperature.",
                parameters=[],
            ),
        ]

    async def run_tool(
        self, ten_env: AsyncTenEnv, name: str, args: dict
    ) -> LLMToolResult | None:
        ten_env.log_info(f"run_tool name: {name}, args: {args}")

        if name == "power_control":
            result = await self._power_control(args)
        elif name == "production_control":
            result = await self._production_control(args)
        elif name == "set_speed":
            result = await self._set_speed(args)
        elif name == "get_status":
            result = await self._get_status(args)
        else:
            result = {"error": "Unknown command"}

        return LLMToolResultLLMResult(
            type="llmresult",
            content=json.dumps(result),
        )

    async def _power_control(self, args: dict) -> Any:
        """Simulate power on/off control"""
        action = args.get("action", "").lower()

        if action == "on":
            self.machine_state["power"] = "on"
            self.ten_env.log_info("🟢 Brick machine POWERED ON")
            return {
                "status": "success",
                "message": "Brick machine powered on",
                "power_state": "on",
            }
        elif action == "off":
            self.machine_state["power"] = "off"
            self.machine_state["production"] = "stopped"
            self.machine_state["speed"] = 0
            self.ten_env.log_info("🔴 Brick machine POWERED OFF")
            return {
                "status": "success",
                "message": "Brick machine powered off",
                "power_state": "off",
            }
        else:
            return {"status": "error", "message": f"Invalid action: {action}"}

    async def _production_control(self, args: dict) -> Any:
        """Simulate production start/stop control"""
        action = args.get("action", "").lower()

        if self.machine_state["power"] != "on":
            return {
                "status": "error",
                "message": "Cannot control production: machine is powered off",
            }

        if action == "start":
            self.machine_state["production"] = "running"
            self.machine_state["speed"] = 50  # Default speed
            self.ten_env.log_info("▶️  Production STARTED")
            return {
                "status": "success",
                "message": "Production started",
                "production_state": "running",
                "speed": 50,
            }
        elif action == "stop":
            self.machine_state["production"] = "stopped"
            self.machine_state["speed"] = 0
            self.ten_env.log_info("⏸️  Production STOPPED")
            return {
                "status": "success",
                "message": "Production stopped",
                "production_state": "stopped",
            }
        else:
            return {"status": "error", "message": f"Invalid action: {action}"}

    async def _set_speed(self, args: dict) -> Any:
        """Simulate speed control"""
        if self.machine_state["power"] != "on":
            return {
                "status": "error",
                "message": "Cannot set speed: machine is powered off",
            }

        if self.machine_state["production"] != "running":
            return {
                "status": "error",
                "message": "Cannot set speed: production is not running",
            }

        speed = int(args.get("speed", 0))
        speed = max(0, min(100, speed))  # Clamp to 0-100

        self.machine_state["speed"] = speed
        self.ten_env.log_info(f"⚡ Speed set to {speed}%")

        return {
            "status": "success",
            "message": f"Speed set to {speed}%",
            "speed": speed,
        }

    async def _get_status(self, args: dict) -> Any:
        """Get current machine status"""
        self.ten_env.log_info(f"📊 Status check: {self.machine_state}")
        return {"status": "success", "machine_state": self.machine_state}
