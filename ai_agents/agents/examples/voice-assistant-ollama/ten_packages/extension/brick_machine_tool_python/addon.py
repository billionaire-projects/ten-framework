#
# Brick Machine Control Tool Addon
#

from ten_runtime import Addon, register_addon_as_extension, TenEnv


@register_addon_as_extension("brick_machine_tool_python")
class BrickMachineToolExtensionAddon(Addon):
    def on_create_instance(self, ten_env: TenEnv, name: str, context) -> None:
        from .extension import BrickMachineToolExtension

        ten_env.log_info("BrickMachineToolExtensionAddon on_create_instance")
        ten_env.on_create_instance_done(BrickMachineToolExtension(name), context)
