"""Report current system memory (and CPU) usage."""
import psutil

from core.bus import bus
from core.tool import tool


@tool(
    name="ram_usage",
    description="Report the computer's current RAM/memory usage and load. Use for "
                "questions about memory, RAM, or how much system resources are in use.",
    parameters={},
    examples=[
        "what's my ram usage",
        "how much memory am I using",
        "check system memory",
    ],
)
def ram_usage() -> str:
    vm = psutil.virtual_memory()
    cpu = psutil.cpu_percent(interval=0.3)
    used = vm.used / (1024 ** 3)
    total = vm.total / (1024 ** 3)
    available = vm.available / (1024 ** 3)

    # Push fresh numbers to the HUD gauges as well.
    bus.publish("telemetry", {
        "ram_percent": round(vm.percent, 1),
        "ram_used_gb": round(used, 2),
        "ram_total_gb": round(total, 2),
        "cpu_percent": round(cpu, 1),
    })

    return (
        f"Memory is at {vm.percent:.0f} percent. "
        f"Using {used:.1f} of {total:.1f} gigabytes, "
        f"with {available:.1f} gigabytes free. "
        f"CPU load is {cpu:.0f} percent."
    )
