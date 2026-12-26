"""Services package for Xhub-tool GUI."""
from gui.services.device_service import (
    CONFIG_REVISIONS,
    DeviceService,
    HIGH_BAUD_REVISIONS,
    HW_PERIODIC_REVISIONS,
    clock,
)

__all__ = [
    "CONFIG_REVISIONS",
    "DeviceService",
    "HIGH_BAUD_REVISIONS",
    "HW_PERIODIC_REVISIONS",
    "clock",
]
