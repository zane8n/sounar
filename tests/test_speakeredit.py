from fakes import FakeEffects, bt_names, original_room_system
from sounar import SounarError, core, paths, route, speakeredit
from sounar.pipewire import Sink
from sounar.presets import load_presets
from sounar.speakers import examples, load_setup, save_setup

import pytest


def neck(n=9, desc="Necklace"):
    mac = f"00_00_00_00_00_{n:02d}"
    return Sink(f"bluez_output.{mac}.1", desc, ["FL", "FR"], 50000, "aac", f"bluez_card.{mac}",
                "headset-output", 0, "bluetooth")


@pytest.fixture
def ctx(tmp_home):
    pw = original_room_system()
    s = load_setup(examples()["stereo-box-and-twin-right"])
    s.outputs[0].node, s.outputs[1].node = bt_names(pw)
    save_setup(s, paths.setup_file())
    c = core.Ctx(s, pw, FakeEffects(), load_presets(None), say=lambda *_: None, settle=0)
    core.switch(c, "music-room")
    return c


def test_add_makes_a_device_a_speaker_and_lists_it_in_the_combined_output(ctx):
    ctx.pw.add_sink(neck(7, "Party Box"))
    spk = speakeredit.add(ctx, "party", [12], say=lambda *_: None, restart=False)
    assert spk[0].id == "centre" and spk[0].stereo_box
    assert load_setup(paths.setup_file()).outputs[-1].node == neck(7).name
    conf = (paths.xdg_config_home() / "pipewire/pipewire.conf.d/sounar.conf").read_text()
    assert neck(7).name in conf
    assert route.personal(ctx.setup, ctx.pw.sinks()) == []


def test_add_by_address_and_twin_output(ctx):
    ctx.pw.add_sink(neck(7, "Twin"))
    spk = speakeredit.add(ctx, "00:00:00:00:00:07", [9, 10], say=lambda *_: None, restart=False)
    assert [s.channels for s in spk] == [["FL"], ["FR"]]
    assert [s.id for s in spk] == ["side-left", "front-left-2"]


def test_add_refuses_unknown_or_ambiguous(ctx):
    with pytest.raises(SounarError, match="isn't connected"):
        speakeredit.add(ctx, "nothing", [12], say=lambda *_: None, restart=False)
    ctx.pw.add_sink(neck(7, "Box"))
    ctx.pw.add_sink(neck(8, "Box"))
    with pytest.raises(SounarError, match="several"):
        speakeredit.add(ctx, "box", [12], say=lambda *_: None, restart=False)


def test_remove_turns_a_speaker_into_a_personal_device(ctx):
    node = ctx.setup.outputs[0].node
    speakeredit.remove(ctx, "front-left", say=lambda *_: None, restart=False)
    assert node not in {o.node for o in load_setup(paths.setup_file()).outputs}
    assert [s.name for s in route.personal(ctx.setup, ctx.pw.sinks())] == [node]
    with pytest.raises(SounarError, match="last speaker"):
        speakeredit.remove(ctx, "front-right", say=lambda *_: None, restart=False)


def test_restart_order(ctx):
    speakeredit.restart_audio(ctx, say=lambda *_: None)
    calls = [c[1:] for c in ctx.pw.calls if c[0] == "systemctl"]
    assert calls[0] == ("stop", "sounar-guard.service")
    assert calls[1][0] == "restart" and "pipewire.service" in calls[1]
    assert calls[-1] == ("start", "sounar-guard.service")
