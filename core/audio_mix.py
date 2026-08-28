"""FFmpeg filter graphs for polished dub + music bed mixes."""

from __future__ import annotations

import config


def _clamp(vol: float, lo: float = 0.0, hi: float = 2.0) -> float:
    return max(lo, min(hi, float(vol)))


def build_dub_mix_filter(
    original_volume: float,
    dub_volume: float,
    *,
    loudnorm: bool | None = None,
    output_label: str = "aout",
) -> str:
    """
    Filter graph: input 0 = bed/original, input 1 = dub TTS → ``[aout]``.

    Applies speech compression, music high-pass, optional sidechain ducking,
  and loudnorm for clearer Vietnamese dialogue over BGM.
    """
    ovol = _clamp(original_volume)
    dvol = _clamp(dub_volume)
    use_ln = loudnorm if loudnorm is not None else bool(config.MIX_LOUDNORM)
    enhance = bool(getattr(config, "MIX_QUALITY_ENHANCE", True))

    hp_bed = max(40, int(getattr(config, "MIX_BED_HIGHPASS_HZ", 90)))
    hp_speech = max(40, int(getattr(config, "MIX_SPEECH_HIGHPASS_HZ", 80)))

    if enhance:
        bed_chain = f"[0:a]highpass=f={hp_bed},volume={ovol}[bedraw]"
        speech_body = (
            f"[1:a]highpass=f={hp_speech},"
            "acompressor=threshold=0.08:ratio=2.8:attack=5:release=90:makeup=2,"
            f"volume={dvol}"
        )
        if bool(getattr(config, "MIX_SIDECHAIN_DUCK", True)):
            # The speech pad feeds both the sidechain key and the mix, so it must
            # be split. Wiring one pad twice makes FFmpeg's output undefined and
            # measured ~5 dB hotter than the correct graph.
            speech_chain = f"{speech_body},asplit=2[speech][speechkey]"
            mix_chain = (
                f"[bedraw][speechkey]sidechaincompress="
                f"threshold=0.025:ratio=6:attack=6:release=280:makeup=1[bedduck];"
                f"[bedduck][speech]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mixed]"
            )
        else:
            speech_chain = f"{speech_body}[speech]"
            mix_chain = (
                f"[bedraw][speech]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mixed]"
            )
        graph = f"{bed_chain};{speech_chain};{mix_chain}"
    else:
        graph = (
            f"[0:a]volume={ovol}[a0];"
            f"[1:a]volume={dvol}[a1];"
            f"[a0][a1]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mixed]"
        )

    if use_ln:
        i_val = float(getattr(config, "MIX_LOUDNORM_I", -16))
        tp_val = float(getattr(config, "MIX_LOUDNORM_TP", -1.5))
        lra_val = float(getattr(config, "MIX_LOUDNORM_LRA", 11))
        graph += (
            f";[mixed]alimiter=limit=0.98:level=false,"
            f"loudnorm=I={i_val}:TP={tp_val}:LRA={lra_val}[{output_label}]"
        )
    else:
        graph += f";[mixed]alimiter=limit=0.98:level=false[{output_label}]"

    return graph


def aac_output_args() -> list[str]:
    """Extra FFmpeg args for high-quality AAC mux."""
    args: list[str] = []
    br = (getattr(config, "OUTPUT_AUDIO_BITRATE", "") or "").strip()
    if br:
        args.extend(["-b:a", br])
    rate = int(getattr(config, "OUTPUT_AUDIO_SAMPLE_RATE", 0) or 0)
    if rate > 0:
        args.extend(["-ar", str(rate)])
    return args
