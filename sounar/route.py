"""Where the sound should go, decided from what is connected right now.

Sounar only takes over when it has something to arrange:

  1. headphones, earbuds, a neckband (any Bluetooth or USB output that isn't one of your
     speakers in setup.toml) win: you put them on to hear them, so they get the sound directly
  2. two or more of your speakers connected: the combined Sounar output
  3. one speaker: that speaker on its own (nothing to arrange, no combined-output delay)
  4. nothing of yours: left to PipeWire (built-in speakers, HDMI ...)

`sounar off` hands routing back to you entirely; `sounar on` returns to these rules. The guard
acts only when the answer changes (a device came or went), so an output you pick by hand stays
picked until the next connect or disconnect."""

PERSONAL_BUSES = ("bluetooth", "usb")


def speaker_nodes(setup) -> set:
    return {o.node for o in setup.outputs if o.node}


def personal(setup, sinks) -> list:
    """Connected outputs that are not speakers: headphones and the like (newest last)."""
    mine = speaker_nodes(setup) | {setup.combine_node}
    return [s for s in sinks if s.bus in PERSONAL_BUSES and s.name not in mine
            and not s.name.startswith("easyeffects")]


def connected_speakers(setup, sinks) -> list:
    present = {s.name for s in sinks}
    return [o.node for o in setup.outputs if o.node in present]


def target(setup, sinks, mode="on"):
    """(node or None, why). None = leave the default output alone."""
    if mode == "off":
        return None, "Sounar is off"
    pers = personal(setup, sinks)
    if pers:
        return pers[-1].name, f"{pers[-1].description or pers[-1].name} is connected"
    spk = connected_speakers(setup, sinks)
    if len(spk) >= 2:
        return setup.combine_node, f"{len(spk)} speakers connected"
    if len(spk) == 1:
        return spk[0], "one speaker connected"
    return None, "no speakers connected"


def engaged(setup, sinks, mode="on") -> bool:
    """Sounar is arranging the speakers (the combined output is where the sound goes)."""
    return target(setup, sinks, mode)[0] == setup.combine_node
