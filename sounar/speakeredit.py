"""`sounar speaker add` / `sounar speaker remove`: change which devices are speakers without
running the whole setup again. Anything not listed as a speaker plays on its own (headphones,
a neckband: see sounar.route), so adding is how a new Bluetooth speaker joins Sounar.

The combined output lists its speakers by name, so a change rewrites its PipeWire file and
restarts the audio once (a few seconds of silence; Spotify may need a restart afterwards)."""
import time

from sounar import SounarError, core, paths, route
from sounar.speakers import Output, Speaker, assign_ids, save_setup

GUARD = "sounar-guard.service"
KEEPALIVE = "sounar-keepalive.service"
EE = "app-com.github.wwmm.easyeffects@autostart.service"
STACK = ("pipewire.service", "pipewire-pulse.service", "wireplumber.service")


def find_device(ctx, query):
    """A connected output that isn't a speaker yet, by part of its name, description or address."""
    q = query.lower().replace(":", "_")
    mine = route.speaker_nodes(ctx.setup) | {ctx.setup.combine_node}
    cands = [s for s in ctx.pw.sinks() if s.bus != "virtual" and s.name not in mine
             and not s.name.startswith("easyeffects")]
    hits = [s for s in cands if q in s.name.lower() or q in s.description.lower()]
    if len(hits) != 1:
        names = ", ".join(f'"{s.description}"' for s in cands) or "none connected"
        what = "matches several" if hits else "isn't connected (or is already a speaker)"
        raise SounarError(f"'{query}' {what}; connect it first. Outputs that aren't speakers: {names}")
    return hits[0]


def write_files(setup):
    from sounar import wizard
    d = paths.xdg_config_home()
    if setup.combine_managed:
        f = d / "pipewire/pipewire.conf.d/sounar.conf"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(wizard.combine_conf(setup))
    f = d / "wireplumber/wireplumber.conf.d/sounar-correction.conf"
    corr = wizard.correction_conf(setup)
    if corr:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(corr)
    elif f.exists():
        f.unlink()


def restart_audio(ctx, say=print):
    """Restart PipeWire so the combined output picks up the new list, in the order that doesn't
    stall: the guard stops first, then the stack, then what plays through it, then the guard."""
    pw = ctx.pw
    say("Restarting the audio (a few seconds of silence)…")
    pw.systemctl("stop", GUARD)
    pw.systemctl("restart", *STACK)
    for _ in range(40):
        if ctx.setup.combine_node in {s.name for s in pw.sinks()}:
            break
        if not pw.dry_run:
            time.sleep(0.5)
    pw.systemctl("restart", KEEPALIVE, EE)
    pw.systemctl("start", GUARD)
    core.apply(ctx)
    say("Audio is back. If Spotify stays silent, restart it.")


def add(ctx, query, hours, say=print, restart=True):
    if not hours or len(hours) > 2 or any(not 0 <= h <= 12 for h in hours):
        raise SounarError("give one hour (a stereo box) or two (left jack, right jack), each 0-12")
    dev = find_device(ctx, query)
    if len(hours) == 1:
        spk = [Speaker("", ["FL", "FR"], float(hours[0]))]
    else:
        spk = [Speaker("", ["FL"], float(hours[0])), Speaker("", ["FR"], float(hours[1]))]
    setup = ctx.setup
    setup.outputs.append(Output(dev.name, spk))
    assign_ids(setup.speakers())
    save_setup(setup, paths.setup_file())
    write_files(setup)
    core.log(f"speaker add {dev.name}: " + ", ".join(f"{s.id} at {s.at:g}" for s in spk))
    say(f"{dev.description} is now " + " + ".join(s.name for s in spk)
        + ". Calibrate when the speakers are set up: `sounar calibrate`.")
    if restart:
        restart_audio(ctx, say)
    return spk


def remove(ctx, query, say=print, restart=True):
    setup = ctx.setup
    out = setup.find(query)
    if len(setup.outputs) == 1:
        raise SounarError("that's the last speaker; `sounar uninstall` removes Sounar instead")
    setup.outputs.remove(out)
    save_setup(setup, paths.setup_file())
    write_files(setup)
    core.log(f"speaker remove {out.node} ({out.label})")
    say(f"{out.label} is no longer a speaker: it plays on its own, like headphones.")
    if restart:
        restart_audio(ctx, say)
    return out
