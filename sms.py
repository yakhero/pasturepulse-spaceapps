"""SMS advice. The template is chosen by the exact cause that fired, and by where the herd is.

Messages are Roman Urdu, one GSM segment (max 160 characters), with no index names.
Sending is simulated: messages go to an outbox shown on the dashboard.
"""

MAX_LEN = 160
BANNED = ("THI", "VCI", "NDVI")

TEMPLATES = {
    "not_ready_snow": "PasturePulse: {pasture} par abhi barf hai. Yaks abhi oopar na le jayein. Agla update 5 din mein.",
    "not_ready_grass": "PasturePulse: {pasture} se barf hat gayi magar ghaas abhi kam hai. Kuch din intezar karein. Agla update 5 din mein.",
    "ready": "PasturePulse: {pasture} se barf hat gayi, ghaas ug rahi hai. Is hafte yaks oopar le ja sakte hain.",
    "past_peak": "PasturePulse: {pasture} ki ghaas kam hone lagi hai. Doosri charagah ya wapsi ki tayyari karein. Agla update 5 din mein.",
    "forage_red": "PasturePulse: {pasture} mein ghaas maamool se bohat kam hai. Janwar kam rakhein ya doosri charagah istemal karein.",
    "heat_red": "PasturePulse: Agle dino {pasture} par garmi zyada hai. Yaks ko paani aur saya dein, mumkin ho to oonchi charagah le jayein.",
}


def render(key, pasture):
    msg = TEMPLATES[key].format(pasture=pasture)
    if len(msg) > MAX_LEN:
        raise ValueError(f"SMS too long ({len(msg)}): {msg}")
    if any(b in msg.upper() for b in BANNED):
        raise ValueError(f"SMS contains an index name: {msg}")
    return msg


def advise(herd_on, heat_lower, mig_upper, forage_upper, upper_short, lower_short):
    """Return a list of (template_key, pasture_short, rule) to send. Empty list = send nothing.

    herd_on: "lower" or "upper" (the herder tells us this when they JOIN or MOVE).
    """
    out = []
    if herd_on == "lower":
        if heat_lower.level == "RED":
            out.append(("heat_red", lower_short, f"Heat RED on lower pasture: {heat_lower.reason}"))
        if mig_upper.level == "GREEN":
            out.append(("ready", upper_short, f"Migration READY: {mig_upper.reason}"))
        elif mig_upper.level == "AMBER" and mig_upper.cause in ("snow", "grass"):
            out.append((f"not_ready_{mig_upper.cause}", upper_short, f"Migration NOT READY: {mig_upper.reason}"))
    else:  # herd already on the upper pasture
        if mig_upper.level == "RED":
            out.append(("past_peak", upper_short, f"Migration PAST PEAK: {mig_upper.reason}"))
        if forage_upper.level == "RED":
            out.append(("forage_red", upper_short, f"Forage RED: {forage_upper.reason}"))
    # Each message comes only from a signal with real data: NO DATA never produces a message.
    return out
