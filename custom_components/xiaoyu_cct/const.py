"""Settings supported by the C6-R1 Lite."""

DOMAIN = "xiaoyu_cct"
CLUSTER_ID = 0x115FFC02
PATHS = tuple(f"1/{CLUSTER_ID}/{attribute}" for attribute in range(4))
SETTINGS = ("fade_on", "fade_off", "fade_level", "fade_cct")
MAX_MILLISECONDS = 5000
CONF_MATTER_ENTRY = "matter_entry"
CONF_NODE = "node_id"
CONF_FABRIC = "fabric_id"
CONF_SERIAL = "serial"


def valid_duration(value):
    """Validate one on-wire duration in milliseconds."""
    return type(value) is int and 0 <= value <= MAX_MILLISECONDS
