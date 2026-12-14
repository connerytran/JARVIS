
from _macos import osascript



def set_volume(volume: int) -> dict:
    """Set the system volume on the device.
    Args:
      volume: The volume level to set (0-100)
    """
    try:
        volume = max(0, min(100, int(volume)))  # int() also guarantees only a number reaches the script
        osascript(f"set volume output volume {volume}" + (" without output muted" if volume > 0 else ""))  # unmute too, or "volume to 50" stays silent
        return {"status": "success", "message": f"System volume set to {volume}%."}
    except Exception as e:
        return {"status": "error", "message": f"Failed to set system volume: {e}"}


def increase_volume(increment: int) -> dict:
    """Increase the system volume on the device by a specified increment.
    Args:
      increment: The amount to increase the volume by (0-100)
    """
    try:
        current_volume = int(osascript("output volume of (get volume settings)"))
        new_volume = max(0, min(100, current_volume + int(increment)))
        osascript(f"set volume output volume {new_volume}" + (" without output muted" if new_volume > 0 else ""))
        return {"status": "success", "message": f"System volume increased to {new_volume}%."}
    except Exception as e:
        return {"status": "error", "message": f"Failed to increase system volume: {e}"}


def decrease_volume(decrement: int) -> dict:
    """Decrease the system volume on the device by a specified decrement.
    Args:
      decrement: The amount to decrease the volume by (0-100)
    """
    try:
        current_volume = int(osascript("output volume of (get volume settings)"))
        new_volume = max(0, min(100, current_volume - int(decrement)))
        osascript(f"set volume output volume {new_volume}" + (" without output muted" if new_volume > 0 else ""))
        return {"status": "success", "message": f"System volume decreased to {new_volume}%."}
    except Exception as e:
        return {"status": "error", "message": f"Failed to decrease system volume: {e}"}


def get_volume() -> dict:
    """Get the current system volume on the device."""
    try:
        output = osascript("output volume of (get volume settings)")
        if output == "missing value":  # devices that handle their own volume (some HDMI / USB DACs) don't report one
            return {"status": "error", "message": "The current output device doesn't report a volume."}
        return {"status": "success", "volume": int(output), "message": f"Current system volume is {output}%."}
    except Exception as e:
        return {"status": "error", "message": f"Failed to get system volume: {e}"}



TOOLS = [set_volume, get_volume, increase_volume, decrease_volume]
