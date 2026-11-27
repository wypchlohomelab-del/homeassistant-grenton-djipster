from .dimmer import GrentonEntityDimmer


class GrentonEntityLightChannel(GrentonEntityDimmer):
    """Single LED channel in separate-channels mode (0–255 range).

    Functionally identical to GrentonEntityDimmer; exists as a distinct type
    so that LED channel entities can be distinguished from plain dimmers.
    """
