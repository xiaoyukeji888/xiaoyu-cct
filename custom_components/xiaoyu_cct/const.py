"""Settings supported by Xiaoyu Matter controllers."""

from dataclasses import dataclass

DOMAIN = "xiaoyu_cct"
CLUSTER_ID = 0x115FFC02
MAX_MILLISECONDS = 5000
CONF_MATTER_ENTRY = "matter_entry"
CONF_NODE = "node_id"
CONF_FABRIC = "fabric_id"
CONF_SERIAL = "serial"
CONF_CONTROLLER_TYPE = "controller_type"
R1_LITE = "r1_lite"
RP2040_ETH = "rp2040_eth"
RP2040_PRODUCT_NAME = "Xiaoyu RP2040 Matter ETH"
CONTROLLER_MODELS = {R1_LITE: "C6-R1 Lite", RP2040_ETH: "RP2040 Matter ETH"}


@dataclass(frozen=True)
class FadeSetting:
    """One fade setting exposed by a controller."""

    endpoint: int
    attribute: int
    key: str
    per_light: bool = False

    @property
    def path(self) -> str:
        """Return the Matter Server attribute path."""
        return f"{self.endpoint}/{CLUSTER_ID}/{self.attribute}"


CONTROLLER_SETTINGS = {
    R1_LITE: (
        FadeSetting(1, 0, "fade_on"),
        FadeSetting(1, 1, "fade_off"),
        FadeSetting(1, 2, "fade_level"),
        FadeSetting(1, 3, "fade_cct"),
    ),
    RP2040_ETH: tuple(
        FadeSetting(endpoint, attribute, key, per_light=True)
        for endpoint in range(1, 9)
        for attribute, key in ((2, "light_fade_level"), (3, "light_fade_cct"))
    ),
}


def valid_duration(value):
    """Validate one on-wire duration in milliseconds."""
    return type(value) is int and 0 <= value <= MAX_MILLISECONDS
