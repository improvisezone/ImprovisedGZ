# FMOD bank audio export (research note)

- **Date:** 2026-12-19
- **Game build:** 17040772 (Steam)
- **Goal:** turn the FMOD `.bank` files in the game into audio files (WAV) that we can
  listen to in GZ Asset Studio.
- **Tools:** `vgmstream-cli` r2023 (installed via winget `vgmstream.vgmstream`),
  Python 3 (venv `cache/venv-deca`).

## What the files are

- Game files: `sound\fmod_banks\*.fmod_bankc` (38 files, 28 KB to 590 KB).
  DECA types them as `riff`. They are FMOD Studio banks: RIFF `FEV ` header.
- Each of the 38 banks holds exactly one `FSB5` sample bank (FMOD sample bank).
  The `FSB5` chunk starts at some offset inside the bank and runs to the end of
  the file in every bank checked.

## FSB5 chunk size (tested on 3 banks)

At the `FSB5` magic, little-endian header:

| Offset | Field |
|---|---|
| 0x00 | `FSB5` |
| 0x08 | number of samples (streams) |
| 0x0C | sample header size (`shs`) |
| 0x10 | name table size (`nts`) |
| 0x14 | sample data size (`ds`) |

Total FSB5 length = `0x3C + shs + nts + ds`. For `debug`, `dlc02_ui` and
`master` this total ended exactly at end of file (`remain 0`).

## Decode to WAV (tested)

1. Copy bytes from the `FSB5` offset to `offset + total` into `<name>.fsb`.
2. `vgmstream-cli -m <name>.fsb` lists streams: sample rate, channels, codec
   ("Custom Vorbis"), stream count, stream name (for example
   `ui_exp02_mm040_pickup_armor_01`).
3. `vgmstream-cli -o <out>.wav <name>.fsb` decodes one stream;
   `-s N` picks the stream, `-s 1 -S 0` selects all.
   Output names can use wildcards: `?s` = subsong number, `?n` = stream name.

Test result: `dlc02_ui.fmod_bankc` gave a 93,312-byte FSB5 with 3 streams at
48 kHz stereo; stream 1 decoded to a 271,248-byte WAV (1.413 s).

## Limits and next steps

- The RIFF/FEV part before `FSB5` holds event names, parameters, loop and
  volume settings. It is not parsed yet; only the audio streams are decoded.
- Streams are named inside the FSB5 name table, which is enough for a first
  editor view (bank file + stream names + Play/Export WAV).
- Not checked: loop points on music banks, banks with streamed (external) audio,
  encrypted banks (we saw none).
- Editor: added to GZ Asset Studio 0.8.0 (`gz_backends.py`:
  `bank_stream_list`, `decode_bank_stream`; `.fmod_bankc` opens in the sound
  viewer with a sound drop-down). Tested headless on `dlc02_ui` (3 streams,
  0.08 s) and `debug` (32 streams, 0.17 s), decoded stream 2 of each to WAV.

Sources: vgmstream usage docs, python-fsb5 README, fsbext README (FSB5 layout,
Vorbis setup tables, `-s`/`?n` handling in vgmstream-cli).
