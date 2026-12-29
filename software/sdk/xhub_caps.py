"""Explicit USB revision allowlists. Unknown firmware never gets new commands."""
FULL_CAN = ("010f", "0123")
MONITOR = ("010e", "0122") + FULL_CAN
PERIODIC = ("010d", "0120", "0121") + MONITOR
DIAGNOSTICS = ("010c",) + PERIODIC
HIGH_BAUD = ("010b",) + DIAGNOSTICS
RX_STATS = ("010a",) + HIGH_BAUD
QUEUE_STATS = ("0109",) + RX_STATS
CONFIG = ("0107", "0108") + QUEUE_STATS
TYPEC = ("0121", "0122", "0123")


def require_can(revision, extended, remote):
    if (extended or remote) and revision not in FULL_CAN:
        raise ValueError("扩展帧和远程帧发送需要 v1.0.2 或 v1.2.3 及对应系列后续固件")
