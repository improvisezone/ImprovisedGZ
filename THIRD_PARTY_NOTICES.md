# Third-Party Notices

The ModDev platform is an independent community project. It is not affiliated with or endorsed by
Avalanche Studios Group, Systemic Reaction, or the publishers of Generation Zero.

ModDev does **not** bundle game assets or third-party tool binaries in this repository. External tools
are installed separately on the machine and remain under their own licenses. Tool downloads go to
`tools\vendor\` (git-ignored) or are installed via winget.

## Reference tools and prior work

| Project | Author / Source | License | Use |
|---|---|---|---|
| DECA | kk49 et al. — https://github.com/kk49/deca | MIT | Reference implementation and oracle for APEX archives, ADF, RTPC, textures, GLTF export; source consulted for format notes |
| HavokLib | PredatorCZ — https://github.com/PredatorCZ/HavokLib | see upstream | Havok HKX/skeleton research; DECA ships a modified copy |
| ApexLib | PredatorCZ — https://github.com/PredatorCZ/ApexLib | see upstream | Background on APEX/AMF formats |
| Gibbed Just Cause 3 tools | Rick Gibbed — https://github.com/gibbed/Gibbed.JustCause3 | see upstream | Foundational archive/format research referenced by DECA |
| Gibbed JC3 fork | TimothAce Feuillet (tim42) — https://github.com/tim42/gibbed-justcause3-tools-fork | see upstream | ADF research referenced by DECA |
| Kaitai Struct definitions | DECA support directory / Kaitai project — https://kaitai.io | see upstream | `.ksy` specs for `gfx`, `rtpc_v3_flat`, `var_int`, `world_bin` |

## External tools used on this machine (not redistributed)

Exact packages, sources, and installation notes are tracked in `tools/tools.json` and `tools/README.md`.

| Tool | Source | Notes |
|---|---|---|
| Ghidra | NSA / ghidra-sre.org | Apache-2.0 (see upstream) |
| Eclipse Temurin JDK 21 | Eclipse Adoptium | GPLv2 with Classpath Exception |
| ImHex | WerWolv | see upstream license |
| HxD | MHNexus | freeware for personal use; see upstream terms |
| Sysinternals Suite / Process Monitor | Microsoft | Microsoft Sysinternals EULA |
| x64dbg | x64dbg project | GPLv3 |
| Detect It Easy (DIE) | horsicq | see upstream license |
| Kaitai Struct Compiler | Kaitai Project | GPLv3+ (see upstream) |
| RenderDoc | Baldur Karlsson | MIT |
| DirectXTex (Texconv/Texdiag) | Microsoft | MIT |
| JPEXS Free Flash Decompiler (FFDec) | JPEXS | see upstream license |
| vgmstream | vgmstream project | see upstream license |
| Cutter / Rizin | Rizin project | see upstream license |
| Noesis | Rich Whitehouse | see upstream terms |
| Blender | Blender Foundation | GPL |
| ImageMagick | ImageMagick Studio LLC | ImageMagick License |
| GIMP | GIMP Team | GPLv3 |
| Python | Python Software Foundation | PSF License |
| Node.js | OpenJS Foundation | MIT-style |
| 7-Zip | Igor Pavlov | LGPL / BSD-like (see upstream) |
| Cheat Engine | Cheat Engine project | see upstream license |

If a license above is marked "see upstream", verify it before redistributing anything or using a tool
commercially. This file should be updated whenever a tool is added to `tools/tools.json`.
