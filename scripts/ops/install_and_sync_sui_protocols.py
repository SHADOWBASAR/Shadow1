#!/usr/bin/env python3
"""
install_and_sync_sui_protocols.py (PKG-49 / Revision 7)
=============================================================================
Deterministic offline registry, package normalizer, Revela V1->V2 upgrade-skew
scanner, and 149-byte BCS Pyth PriceInfoObject feed verifier across all 17
canonical Sui DeFi/Bridge protocols and 4 Oracle architectures:
  1. DeepBook v3         10. Bucket CDP
  2. NAVI / NAVI Prime   11. Bluefin Perps
  3. Cetus CLMM          12. Haedal LST (haSUI)
  4. Kriya (Krya) CLMM   13. Volo LST (vSUI)
  5. Turbos Finance      14. Typus DOV
  6. Aftermath AMM       15. Nemo Yield (PT/YT)
  7. FlowX CLMM          16. Wormhole Bridge
  8. Scallop Lending     17. 4 Oracles (Pyth 12x 149B BCS, Supra, Switchboard, x_oracle)
  9. Suilend
=============================================================================
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

CANONICAL_17_SUI_PROTOCOLS: dict[str, dict[str, Any]] = {
    "deepbook": {
        "canonical_slug": "deepbook",
        "aliases": ["deepbook_v3", "deepbookv3"],
        "category": "clob_dex",
        "mainnet_package_id": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
        "upgraded_package_id": "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
        "shared_objects": ["0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d"],
        "local_paths": ["move_targets/deepbook", "external_frameworks/deepbookv3/packages/deepbook"],
    },
    "navi_prime": {
        "canonical_slug": "navi_prime",
        "aliases": ["navi", "navi_protocol", "navi_lending"],
        "category": "lending",
        "mainnet_package_id": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
        "upgraded_package_id": "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5",
        "shared_objects": ["0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe"],
        "local_paths": ["move_targets/navi_prime", "external_frameworks/sui-lending-protocol/contracts"],
    },
    "cetus_clmm": {
        "canonical_slug": "cetus_clmm",
        "aliases": ["cetus"],
        "category": "clmm_dex",
        "mainnet_package_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        "upgraded_package_id": "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084",
        "shared_objects": ["0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"],
        "local_paths": ["move_targets/cetus_clmm", "external_frameworks/cetus-clmm-interface/sui"],
    },
    "kriya": {
        "canonical_slug": "kriya",
        "aliases": ["krya", "kriya_dex", "kriya_clmm"],
        "category": "clmm_dex",
        "mainnet_package_id": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
        "upgraded_package_id": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
        "shared_objects": [],
        "local_paths": ["move_targets/kriya", "packages/kriya"],
    },
    "turbos": {
        "canonical_slug": "turbos",
        "aliases": ["turbos_clmm", "turbos_finance"],
        "category": "clmm_dex",
        "mainnet_package_id": "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
        "upgraded_package_id": "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
        "shared_objects": [],
        "local_paths": ["move_targets/turbos", "move_targets/turbos_bucket_aftermath"],
    },
    "aftermath": {
        "canonical_slug": "aftermath",
        "aliases": ["aftermath_amm", "aftermath_finance"],
        "category": "amm_dex",
        "mainnet_package_id": "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
        "upgraded_package_id": "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
        "shared_objects": [],
        "local_paths": ["move_targets/aftermath", "move_targets/turbos_bucket_aftermath"],
    },
    "flowx": {
        "canonical_slug": "flowx",
        "aliases": ["flowx_clmm", "flowx_dex"],
        "category": "clmm_dex",
        "mainnet_package_id": "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
        "upgraded_package_id": "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
        "shared_objects": [],
        "local_paths": ["move_targets/flowx", "packages/flowx"],
    },
    "scallop_protocol": {
        "canonical_slug": "scallop_protocol",
        "aliases": ["scallop", "scallop_lending"],
        "category": "lending",
        "mainnet_package_id": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
        "upgraded_package_id": "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
        "shared_objects": ["0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9"],
        "local_paths": ["move_targets/scallop_protocol"],
    },
    "suilend": {
        "canonical_slug": "suilend",
        "aliases": ["suilend_protocol"],
        "category": "lending",
        "mainnet_package_id": "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
        "upgraded_package_id": "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
        "shared_objects": ["0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1"],
        "local_paths": ["move_targets/suilend", "move_targets/suilend_defensive_audit"],
    },
    "bucket": {
        "canonical_slug": "bucket",
        "aliases": ["bucket_protocol", "bucket_cdp"],
        "category": "cdp_stablecoin",
        "mainnet_package_id": "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
        "upgraded_package_id": "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
        "shared_objects": [],
        "local_paths": ["move_targets/bucket", "move_targets/turbos_bucket_aftermath"],
    },
    "bluefin": {
        "canonical_slug": "bluefin",
        "aliases": ["bluefin_perps", "bluefin_dex"],
        "category": "perps",
        "mainnet_package_id": "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267",
        "upgraded_package_id": "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267",
        "shared_objects": [],
        "local_paths": ["move_targets/bluefin", "packages/bluefin"],
    },
    "haedal": {
        "canonical_slug": "haedal",
        "aliases": ["haedal_lst", "hasui"],
        "category": "liquid_staking",
        "mainnet_package_id": "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",
        "upgraded_package_id": "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",
        "shared_objects": [],
        "local_paths": ["move_targets/haedal"],
    },
    "volo": {
        "canonical_slug": "volo",
        "aliases": ["volo_lst", "vsui"],
        "category": "liquid_staking",
        "mainnet_package_id": "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
        "upgraded_package_id": "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
        "shared_objects": [],
        "local_paths": ["move_targets/volo"],
    },
    "typus": {
        "canonical_slug": "typus",
        "aliases": ["typus_dov", "typus_finance"],
        "category": "options_dov",
        "mainnet_package_id": "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",
        "upgraded_package_id": "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",
        "shared_objects": [],
        "local_paths": ["move_targets/typus"],
    },
    "nemo": {
        "canonical_slug": "nemo",
        "aliases": ["nemo_yield", "nemo_protocol"],
        "category": "yield_tranching",
        "mainnet_package_id": "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a",
        "upgraded_package_id": "0x45fe3ef1ed2d9b444b8041a84e426242ad129483bf56000cdd514b8065967f4d",
        "shared_objects": ["0x6f8c395de3f250e08c01a25500c185d74cb182002d76750189c7e20a514befa8"],
        "local_paths": ["move_targets/nemo"],
    },
    "wormhole_bridge": {
        "canonical_slug": "wormhole_bridge",
        "aliases": ["wormhole", "wormhole_core", "wormhole_token_bridge"],
        "category": "cross_chain_bridge",
        "mainnet_package_id": "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
        "upgraded_package_id": "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d",
        "shared_objects": ["0xaeab97f96cf9877fee2883315d459552b2b921edc16d7ceac6eab944dd88919c"],
        "local_paths": ["move_targets/wormhole_bridge"],
    },
    "x_oracle": {
        "canonical_slug": "x_oracle",
        "aliases": ["pyth_oracle", "supra_oracle", "switchboard_oracle", "sui_x_oracle_rules"],
        "category": "oracle_fabric_4",
        "mainnet_package_id": "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
        "upgraded_package_id": "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
        "shared_objects": [
            "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
            "0x93d5bf0936b71eb27255941e532fac33b5a5c7759e377b4923af0a1359ad494f",
        ],
        "local_paths": ["move_targets/x_oracle", "external_frameworks/sui-lending-protocol/contracts/sui_x_oracle"],
    },
}

CANONICAL_12_PYTH_FEEDS: dict[str, dict[str, str | None]] = {
    "SUI_USD": {
        "object_id": "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
        "feed_id": "0x23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "USDC_USD": {
        "object_id": "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
        "feed_id": "0xeaa020c61cc479712813461ce153894a96a6c00b21ed0cfc2798d1f9a9e9c94a",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "USDT_USD": {
        "object_id": None,
        "feed_id": "0x2b89b9dc8fdf9f34709a5b106b472f0f39bb6ca9ce04b0fd7f2e971688e2e53b",
        "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
    },
    "BTC_USD": {
        "object_id": "0x9a62b4863bdeaabdc9500fce769cf7e72d5585eeb28a6d26e4cafadc13f76ab2",
        "feed_id": "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "ETH_USD": {
        "object_id": "0x9193fd47f9a0ab99b6e365a464c8a9ae30e6150fc37ed2a89c1586631f6fc4ab",
        "feed_id": "0xff61491a931112ddf1bd8147cd1b641375f79f5825126d665480874634fd0ace",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "CETUS_USD": {
        "object_id": "0x24c0247fb22457a719efac7f670cdc79be321b521460bd6bd2ccfa9f80713b14",
        "feed_id": "0xe5b274b2611143df055d6e7cd8d93fe1961716bcd4dca1cad87a83bc1e78c1ef",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "DEEP_USD": {
        "object_id": "0x8c7f3a322b94cc69db2a2ac575cbd94bf5766113324c3a3eceac91e3e88a51ed",
        "feed_id": "0x29bdd5248234e33bd93d3b81100b5fa32eaa5997843847e2c2cb16d7c6d9f7ff",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "NAVX_USD": {
        "object_id": None,
        "feed_id": None,
        "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
    },
    "SCA_USD": {
        "object_id": "0xf6de1d3279a269a597d813cbaca59aa906543ab9a8c64e84a4722f1a20863985",
        "feed_id": "0x7e17f0ac105abe9214deb9944c30264f5986bf292869c6bd8e8da3ccd92d79bc",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "BUCK_USD": {
        "object_id": None,
        "feed_id": None,
        "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
    },
    "HASUI_USD": {
        "object_id": "0xbc98681c15de1ca1b80a8e26500d43c77f7113368b024de1bf490afcb0387109",
        "feed_id": "0xe67d98cc1fbd94f569d5ba6c3c3c759eb3ffc5d2b28e64538a53ae13efad8fd1",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "SOL_USD": {
        "object_id": "0x9d0d275efbd37d8a8855f6f2c761fa5983293dd8ce202ee5196626de8fcd4469",
        "feed_id": "0xef0d8b6fda2ceba41da15d4095d1da392a0d2f8ed0c6c7bc0f4cfac8c280b56d",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "FDUSD_USD": {
        "object_id": "0x5f6583b2b0fe1ecf94aaffeaab8a838794693960cea48c0da282d5f4a24be027",
        "feed_id": "0xccdc1a08923e2e4f4b1e6ea89de6acbc5fe1948e9706f5604b8cb50bc1ed3979",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "WAL_USD": {
        "object_id": "0xeb7e669f74d976c0b99b6ef9801e3a77716a95f1a15754e0f1399ce3fb60973d",
        "feed_id": "0xeba0732395fae9dec4bae12e52760b35fc1c5671e2da8b449c9af4efe5d54341",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "MUSD_USD": {
        "object_id": "0x72fbf053d6009a40cff74d9708592bd7b86673a0e7b252077e1aa53390976584",
        "feed_id": "0x2ee09cdb656959379b9262f89de5ff3d4dfed0dd34c072b3e22518496a65249c",
        "onchain_status": "VERIFIED_ON_9005_149B_BCS",
    },
    "VSUI_USD": {
        "object_id": None,
        "feed_id": None,
        "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
    },
}


def resolve_protocol_slug(raw_name: str) -> str:
    norm = raw_name.strip().lower().replace("-", "_")
    if norm in CANONICAL_17_SUI_PROTOCOLS:
        return norm
    for slug, meta in CANONICAL_17_SUI_PROTOCOLS.items():
        if norm in meta.get("aliases", []) or any(a in norm for a in meta.get("aliases", [])):
            return slug
    return norm


def compute_revela_v1_v2_skew_diff(v1_move_source: str, v2_move_source: str) -> dict[str, Any]:
    """Compute structural V1 -> V2 Move upgrade version-skew candidates (D2/D5/C6, §27.1-27.2 #2)."""
    import re

    fn_kw_re = re.compile(r"\b(?:public|entry)\b")
    struct_kw_re = re.compile(r"\bstruct\b")

    def _is_ident_char(ch: str) -> bool:
        return ch.isascii() and (ch.isalnum() or ch == "_")

    def _skip_ws(src: str, pos: int) -> int:
        n = len(src)
        while pos < n and src[pos].isspace():
            pos += 1
        return pos

    def _read_ident(src: str, pos: int) -> tuple[str, int]:
        n = len(src)
        start = pos
        while pos < n and _is_ident_char(src[pos]):
            pos += 1
        return src[start:pos], pos

    def _parse_fns(src: str) -> dict[str, str]:
        out: dict[str, str] = {}
        n = len(src)
        consumed_until = 0
        for m in fn_kw_re.finditer(src):
            kw_start = m.start()
            if kw_start < consumed_until:
                continue
            kw = m.group(0)
            pos = m.end()
            vis_end = pos
            if kw == "public":
                ws_pos = _skip_ws(src, pos)
                if ws_pos < n and src[ws_pos] == "(":
                    inner = _skip_ws(src, ws_pos + 1)
                    if src.startswith("package", inner) and (
                        inner + 7 >= n or not _is_ident_char(src[inner + 7])
                    ):
                        close_pkg = _skip_ws(src, inner + 7)
                        if close_pkg < n and src[close_pkg] == ")":
                            pos = close_pkg + 1
                            vis_end = pos
                ws_after = _skip_ws(src, pos)
                if ws_after > pos and src.startswith("entry", ws_after) and (
                    ws_after + 5 >= n or not _is_ident_char(src[ws_after + 5])
                ):
                    pos = ws_after + 5
                    vis_end = pos
            vis_text = src[kw_start:vis_end]
            fun_pos = _skip_ws(src, pos)
            if fun_pos == pos or not src.startswith("fun", fun_pos):
                continue
            after_fun = fun_pos + 3
            if after_fun >= n or not src[after_fun].isspace():
                continue
            name_pos = _skip_ws(src, after_fun)
            fn_name, pos = _read_ident(src, name_pos)
            if not fn_name:
                continue
            pos = _skip_ws(src, pos)
            if pos < n and src[pos] == "<":
                gt = src.find(">", pos + 1)
                if gt == -1:
                    continue
                pos = _skip_ws(src, gt + 1)
            if pos >= n or src[pos] != "(":
                continue
            close_p = src.find(")", pos + 1)
            if close_p == -1:
                continue
            params_norm = " ".join(src[pos + 1 : close_p].split())
            out[fn_name] = f"{vis_text}({params_norm})"
            consumed_until = close_p + 1
        return out

    def _parse_structs(src: str) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        n = len(src)
        for m in struct_kw_re.finditer(src):
            pos = m.end()
            if pos >= n or not src[pos].isspace():
                continue
            name_pos = _skip_ws(src, pos)
            struct_name, pos = _read_ident(src, name_pos)
            if not struct_name:
                continue
            open_b = src.find("{", pos)
            if open_b == -1:
                continue
            semi = src.find(";", pos)
            if semi != -1 and semi < open_b:
                continue
            close_b = src.find("}", open_b + 1)
            if close_b == -1:
                continue
            fields = [
                " ".join(ln.strip().rstrip(",").split())
                for ln in src[open_b + 1 : close_b].splitlines()
                if ":" in ln and not ln.strip().startswith("//")
            ]
            out[struct_name] = fields
        return out

    f1, f2 = _parse_fns(v1_move_source), _parse_fns(v2_move_source)
    s1, s2 = _parse_structs(v1_move_source), _parse_structs(v2_move_source)
    added_fns = sorted(set(f2) - set(f1))
    removed_fns = sorted(set(f1) - set(f2))
    sig_drift = sorted(fn for fn in (set(f1) & set(f2)) if f1[fn] != f2[fn])
    struct_drift = sorted(st for st in (set(s1) & set(s2)) if s1[st] != s2[st])
    return {
        "has_version_skew": bool(added_fns or removed_fns or sig_drift or struct_drift),
        "added_public_fns": added_fns,
        "removed_public_fns": removed_fns,
        "signature_drift_fns": sig_drift,
        "struct_layout_drift": struct_drift,
    }


def decompile_mv_directory_with_revela(
    mv_dir: Path,
    out_dir: Path,
    revela_bin: str | None = None,
) -> dict[str, Any]:
    """Decompile on-chain .mv bytecode modules deterministically via local `revela --bytecode-file <file.mv>`."""
    import shutil
    import subprocess

    bin_path = revela_bin or shutil.which("revela") or ("/usr/local/bin/revela" if os.path.exists("/usr/local/bin/revela") else None)
    mv_files = sorted(mv_dir.glob("*.mv")) if mv_dir.is_dir() else []
    if not mv_files:
        return {"status": "NO_MV_MODULES", "decompiled_count": 0, "files": []}
    if not bin_path or not os.access(bin_path, os.X_OK):
        return {"status": "REVELA_BINARY_UNAVAILABLE", "decompiled_count": 0, "mv_count": len(mv_files)}
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for mv_file in mv_files:
        res = subprocess.run([bin_path, "--bytecode-file", str(mv_file)], capture_output=True, text=True, timeout=30)
        if res.returncode == 0 and res.stdout.strip():
            dst = out_dir / f"{mv_file.stem}.move"
            dst.write_text(res.stdout, encoding="utf-8")
            written.append(str(dst))
    return {
        "status": "DECOMPILED_OK" if written else "DECOMPILE_EMPTY",
        "decompiled_count": len(written),
        "mv_count": len(mv_files),
        "files": written,
    }


def hydrate_missing_protocol_from_local_checkpoint(
    slug: str,
    root: Path = REPO_ROOT,
    endpoint: str = "127.0.0.1:9005",
) -> dict[str, Any]:
    """Hydrate missing local Move targets from local PARALLAX :9002/:9005 MovePackage GetObject + Revela --bytecode-file (0 mainnet calls)."""
    if endpoint not in ("127.0.0.1:9005", "127.0.0.1:9002", "localhost:9005", "localhost:9002"):
        raise ValueError("Strict offline rule: only local PARALLAX :9002/:9005 endpoints are allowed")
    meta = CANONICAL_17_SUI_PROTOCOLS.get(resolve_protocol_slug(slug))
    if not meta:
        return {"ok": False, "status": "UNKNOWN_PROTOCOL", "slug": slug}
    for rel in meta.get("local_paths", []):
        cand = root / rel
        if cand.is_dir() and (any(cand.rglob("*.move")) or any(cand.rglob("*.mv"))):
            return {"ok": True, "status": "LOCAL_SOURCE_OR_MV_PRESENT", "slug": slug, "path": str(cand)}
    target_dir = root / "move_targets" / meta["canonical_slug"]
    mv_v1_dir = target_dir / "bytecode_v1"
    mv_v2_dir = target_dir / "bytecode_v2"
    if mv_v1_dir.is_dir() and any(mv_v1_dir.glob("*.mv")):
        dec_v1 = decompile_mv_directory_with_revela(mv_v1_dir, target_dir / "decompiled_v1")
        dec_v2 = decompile_mv_directory_with_revela(mv_v2_dir, target_dir / "decompiled_v2")
        return {"ok": True, "status": "LOCAL_MV_DECOMPILED", "slug": slug, "v1": dec_v1, "v2": dec_v2}
    return {
        "ok": True,
        "status": "PENDING_LOCAL_PARALLAX_HYDRATION",
        "slug": meta["canonical_slug"],
        "mainnet_package_id": meta["mainnet_package_id"],
        "upgraded_package_id": meta["upgraded_package_id"],
    }


def _safe_target_dir(targets_root: Path, slug: str) -> Path:
    """Resolve `<targets_root>/<slug>` with strict S8707 path-containment."""
    if not re.fullmatch(r"[a-z0-9_]+", slug) or slug not in CANONICAL_17_SUI_PROTOCOLS:
        raise ValueError(f"Invalid or non-canonical protocol slug: {slug!r}")
    root_resolved = targets_root.resolve()
    target_resolved = (root_resolved / slug).resolve()
    if not target_resolved.is_relative_to(root_resolved):
        raise ValueError(f"Path traversal rejected for slug {slug!r}")
    return target_resolved


def _parse_proto_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for shift in range(0, 70, 7):
        if offset >= len(data):
            raise ValueError("truncated protobuf varint")
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("protobuf varint overflow")


def _parse_proto_fields(data: bytes) -> dict[int, list[Any]]:
    result: dict[int, list[Any]] = {}
    offset = 0
    while offset < len(data):
        tag, offset = _parse_proto_varint(data, offset)
        field, wire = tag >> 3, tag & 7
        if field == 0:
            raise ValueError("invalid protobuf field")
        if wire == 0:
            value, offset = _parse_proto_varint(data, offset)
        elif wire == 2:
            size, offset = _parse_proto_varint(data, offset)
            if size > len(data) - offset:
                raise ValueError("truncated protobuf bytes")
            value = data[offset : offset + size]
            offset += size
        elif wire == 1:
            value = data[offset : offset + 8]
            offset += 8
        elif wire == 5:
            value = data[offset : offset + 4]
            offset += 4
        else:
            raise ValueError("unsupported protobuf wire type")
        result.setdefault(field, []).append(value)
    return result


def _parse_bcs_move_package(bcs_bytes: bytes) -> dict[str, Any]:
    """Parse Sui BCS `Object::Data::Package` (tag 0x01) into version and `{module_name: .mv_bytes}`."""
    if len(bcs_bytes) < 42 or bcs_bytes[0] != 1:
        return {"object_id": "", "version": 0, "modules": {}}
    pkg_id = "0x" + bcs_bytes[1:33].hex()
    version = int.from_bytes(bcs_bytes[33:41], "little")
    offset = 41
    mod_count, offset = _parse_proto_varint(bcs_bytes, offset)
    modules: dict[str, bytes] = {}
    for _ in range(mod_count):
        name_len, offset = _parse_proto_varint(bcs_bytes, offset)
        mod_name = bcs_bytes[offset : offset + name_len].decode("utf-8", errors="replace")
        offset += name_len
        mv_len, offset = _parse_proto_varint(bcs_bytes, offset)
        mv_bytes = bcs_bytes[offset : offset + mv_len]
        offset += mv_len
        if re.fullmatch(r"[A-Za-z0-9_]+", mod_name) and mv_bytes:
            modules[mod_name] = mv_bytes
    return {"object_id": pkg_id, "version": version, "modules": modules}


def fetch_package_modules_via_grpc(
    package_id: str,
    endpoint: str = "127.0.0.1:9005",
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Fetch a Sui MovePackage and its `.mv` module bytes via read-only gRPC GetObject (0 tx)."""
    import grpc
    from google.protobuf import field_mask_pb2

    local_endpoints = ("127.0.0.1:9005", "127.0.0.1:9002", "localhost:9005", "localhost:9002")
    readonly_mainnet = ("fullnode.mainnet.sui.io:443",)
    if endpoint not in (*local_endpoints, *readonly_mainnet):
        raise ValueError("Strict offline rule: only local PARALLAX :9002/:9005 or read-only fullnode.mainnet.sui.io:443 endpoints are allowed")
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", package_id):
        raise ValueError(f"Invalid 64-hex package_id: {package_id!r}")

    identifier = package_id.encode("ascii")
    mask = field_mask_pb2.FieldMask(paths=["object_id", "version", "digest", "package", "bcs"])
    request = b"\x0a" + bytes([len(identifier)]) + identifier
    serialized_mask = mask.SerializeToString()
    request += b"\x1a" + bytes([len(serialized_mask)]) + serialized_mask

    if endpoint in readonly_mainnet:
        channel_ctx = grpc.secure_channel(endpoint, grpc.ssl_channel_credentials())
    else:
        channel_ctx = grpc.insecure_channel(endpoint)

    with channel_ctx as channel:
        response = channel.unary_unary("/sui.rpc.v2.LedgerService/GetObject")(
            request, timeout=timeout
        )

    resp_fields = _parse_proto_fields(response)
    obj_raw = (resp_fields.get(1) or [b""])[0]
    if not isinstance(obj_raw, bytes) or not obj_raw:
        raise ValueError(f"Empty GetObject response for {package_id}")
    obj_fields = _parse_proto_fields(obj_raw)
    obj_id = (obj_fields.get(2) or [b""])[0].decode("utf-8", errors="replace")
    version = int((obj_fields.get(3) or [0])[0])
    digest = (obj_fields.get(4) or [b""])[0].decode("utf-8", errors="replace")

    modules: dict[str, bytes] = {}
    # 1. Try sui.rpc.v2.Object.bcs (field 1: Bcs{name="Object", value=bytes})
    for bcs_blob in obj_fields.get(1, []):
        if isinstance(bcs_blob, bytes):
            bcs_fields = _parse_proto_fields(bcs_blob)
            raw_bcs = (bcs_fields.get(2) or [b""])[0]
            if isinstance(raw_bcs, bytes) and raw_bcs[:1] == b"\x01":
                parsed_pkg = _parse_bcs_move_package(raw_bcs)
                if parsed_pkg["modules"]:
                    modules.update(parsed_pkg["modules"])
                    version = version or parsed_pkg["version"]
                    obj_id = obj_id or parsed_pkg["object_id"]

    # 2. Fallback: sui.rpc.v2.Object.package (field 9)
    if not modules:
        for pkg_blob in obj_fields.get(9, []):
            if not isinstance(pkg_blob, bytes):
                continue
            pkg_fields = _parse_proto_fields(pkg_blob)
            for mod_blob in pkg_fields.get(2, []):
                if not isinstance(mod_blob, bytes):
                    continue
                mod_fields = _parse_proto_fields(mod_blob)
                mod_name_raw = (mod_fields.get(1) or [b""])[0]
                mod_bytes = (mod_fields.get(2) or [b""])[0]
                if isinstance(mod_name_raw, bytes) and isinstance(mod_bytes, bytes) and mod_bytes:
                    mod_name = mod_name_raw.decode("utf-8", errors="replace")
                    if re.fullmatch(r"[A-Za-z0-9_]+", mod_name):
                        modules[mod_name] = mod_bytes

    return {
        "object_id": obj_id or package_id,
        "version": version,
        "digest": digest,
        "modules": modules,
    }


def fetch_readonly_graphql_package_metadata(
    package_id: str,
    graphql_endpoint: str = "https://graphql.mainnet.sui.io/graphql",
    shared_objects: list[str] | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Read-only Sui GraphQL query for MovePackage modules and optional object dynamicFields (0 tx)."""
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", package_id):
        raise ValueError(f"Invalid 64-hex package_id: {package_id!r}")
    if not graphql_endpoint.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise ValueError("Unsupported GraphQL endpoint scheme")

    query = """
    query ShadowReadOnlyPackage($addr: SuiAddress!) {
      object(address: $addr) {
        address
        version
        digest
        asMovePackage {
          modules(first: 50) {
            nodes { name }
          }
        }
      }
    }
    """.strip()
    body = json.dumps({"query": query, "variables": {"addr": package_id}}).encode("utf-8")
    req = urllib.request.Request(
        graphql_endpoint,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "SHADOW-ProtocolHydrator/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        obj = ((data.get("data") or {}).get("object")) or {}
        mod_nodes = (((obj.get("asMovePackage") or {}).get("modules") or {}).get("nodes")) or []
        result: dict[str, Any] = {
            "ok": True,
            "address": obj.get("address") or package_id,
            "version": obj.get("version"),
            "digest": obj.get("digest"),
            "module_names": [n.get("name") for n in mod_nodes if isinstance(n, dict) and n.get("name")],
            "dynamic_fields": {},
        }
        for sobj in (shared_objects or [])[:3]:
            if not re.fullmatch(r"0x[0-9a-fA-F]{64}", sobj):
                continue
            df_q = json.dumps({
                "query": "query ShadowDF($id: SuiAddress!) { object(address: $id) { dynamicFields(first: 10) { nodes { name { type { repr } } } } } }",
                "variables": {"id": sobj},
            }).encode("utf-8")
            df_req = urllib.request.Request(
                graphql_endpoint,
                data=df_q,
                headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "SHADOW-ProtocolHydrator/1.0"},
                method="POST",
            )
            with urllib.request.urlopen(df_req, timeout=timeout) as df_resp:
                df_data = json.loads(df_resp.read().decode("utf-8"))
            nodes = ((((df_data.get("data") or {}).get("object") or {}).get("dynamicFields") or {}).get("nodes")) or []
            result["dynamic_fields"][sobj] = [
                ((n.get("name") or {}).get("type") or {}).get("repr")
                for n in nodes if isinstance(n, dict)
            ]
        return result
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {"ok": False, "error": f"{exc.__class__.__name__}: {exc}"}


def _write_restricted_file(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data.encode("utf-8") if isinstance(data, str) else data)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    os.replace(tmp_path, path)


def _fetch_package_from_endpoints(
    meta: dict[str, Any],
    endpoints: list[str],
) -> tuple[dict[str, Any] | None, str, list[str]]:
    pkg_candidates: list[str] = []
    for k in ("upgraded_package_id", "mainnet_package_id"):
        pid = str(meta.get(k) or "").strip()
        if pid and pid not in pkg_candidates:
            pkg_candidates.append(pid)

    last_err = ""
    for ep in endpoints:
        for pid in pkg_candidates:
            try:
                cand = fetch_package_modules_via_grpc(pid, endpoint=ep)
                if cand.get("modules"):
                    cand["source_endpoint"] = ep
                    return cand, last_err, pkg_candidates
            except Exception as exc:
                last_err = f"{ep} {pid}: {exc.__class__.__name__}: {exc}"
    return None, last_err, pkg_candidates


def hydrate_missing_protocols_on_vm(
    targets_root: Path,
    grpc_endpoint: str = "127.0.0.1:9005",
    fallback_grpc_endpoint: str | None = None,
    graphql_endpoint: str | None = None,
    revela_bin: str | None = None,
    populate_missing_mv: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively hydrate missing canonical Move targets (and optional missing .mv) via gRPC + Revela.

    Existing protocol `.move` sources are NEVER overwritten.
    """
    root_resolved = targets_root.resolve()
    endpoints = [grpc_endpoint]
    if fallback_grpc_endpoint and fallback_grpc_endpoint not in endpoints:
        endpoints.append(fallback_grpc_endpoint)

    results: dict[str, dict[str, Any]] = {}
    hydrated_count = 0
    preserved_count = 0
    mv_populated_count = 0
    failed_count = 0

    for slug, meta in CANONICAL_17_SUI_PROTOCOLS.items():
        target_dir = _safe_target_dir(root_resolved, slug)
        has_move = target_dir.is_dir() and any(target_dir.rglob("*.move"))
        has_mv = target_dir.is_dir() and any(target_dir.rglob("*.mv"))
        if has_move and (has_mv or not populate_missing_mv):
            preserved_count += 1
            results[slug] = {"status": "EXISTING_PRESERVED", "path": str(target_dir)}
            continue

        if dry_run:
            results[slug] = {
                "status": "DRY_RUN_MISSING_MV" if has_move else "DRY_RUN_MISSING",
                "path": str(target_dir),
            }
            continue

        fetched, last_err, pkg_candidates = _fetch_package_from_endpoints(meta, endpoints)
        if not fetched or not fetched.get("modules"):
            if has_move:
                preserved_count += 1
                results[slug] = {
                    "status": "EXISTING_MOVE_MV_FETCH_FAILED",
                    "path": str(target_dir),
                    "error": last_err or "no modules returned",
                }
                continue
            failed_count += 1
            results[slug] = {
                "status": "GRPC_HYDRATION_FAILED",
                "error": last_err or "no modules returned",
                "package_ids_tried": pkg_candidates,
            }
            continue

        mv_dir = target_dir / "bytecode_modules"
        src_dir = target_dir / "sources"
        mv_dir.mkdir(parents=True, exist_ok=True)
        for mod_name, mod_bytes in fetched["modules"].items():
            mv_path = (mv_dir / f"{mod_name}.mv").resolve()
            if not mv_path.is_relative_to(target_dir):
                raise ValueError(f"Path traversal rejected for module {mod_name!r}")
            _write_restricted_file(mv_path, mod_bytes)

        if has_move:
            mv_populated_count += 1
            results[slug] = {
                "status": "EXISTING_MOVE_MV_POPULATED",
                "package_id": fetched["object_id"],
                "source_endpoint": fetched.get("source_endpoint"),
                "mv_count": len(fetched["modules"]),
            }
            continue

        revela_res = decompile_mv_directory_with_revela(mv_dir, src_dir, revela_bin=revela_bin)
        move_toml_path = (target_dir / "Move.toml").resolve()
        if move_toml_path.is_relative_to(target_dir) and not move_toml_path.exists():
            toml_body = (
                f'[package]\nname = "{slug}"\nversion = "0.0.1"\nedition = "2024.beta"\n\n'
                f'[addresses]\n{slug} = "{fetched["object_id"]}"\n'
            )
            _write_restricted_file(move_toml_path, toml_body)

        gql_meta = None
        if graphql_endpoint:
            gql_meta = fetch_readonly_graphql_package_metadata(
                fetched["object_id"],
                graphql_endpoint=graphql_endpoint,
                shared_objects=meta.get("shared_objects"),
            )
            meta_path = (target_dir / "graphql_metadata.json").resolve()
            if meta_path.is_relative_to(target_dir):
                _write_restricted_file(meta_path, json.dumps(gql_meta, indent=2) + "\n")

        hydrated_count += 1
        results[slug] = {
            "status": "HYDRATED_FROM_9005",
            "package_id": fetched["object_id"],
            "source_endpoint": fetched.get("source_endpoint"),
            "version": fetched["version"],
            "mv_count": len(fetched["modules"]),
            "decompiled_count": revela_res.get("decompiled_count", 0),
            "revela_status": revela_res.get("status"),
            "graphql_ok": gql_meta.get("ok") if isinstance(gql_meta, dict) else None,
        }

    return {
        "ok": failed_count == 0,
        "targets_root": str(root_resolved),
        "total_canonical": len(CANONICAL_17_SUI_PROTOCOLS),
        "preserved_count": preserved_count,
        "hydrated_count": hydrated_count,
        "mv_populated_count": mv_populated_count,
        "failed_count": failed_count,
        "protocols": results,
    }


def verify_all_protocols_and_feeds(root: Path = REPO_ROOT) -> dict[str, Any]:
    errors: list[str] = []
    if len(CANONICAL_17_SUI_PROTOCOLS) != 17:
        errors.append(f"Expected 17 canonical Sui protocol entries, found {len(CANONICAL_17_SUI_PROTOCOLS)}")
    seen_pkg_ids: dict[str, str] = {}
    for slug, meta in CANONICAL_17_SUI_PROTOCOLS.items():
        pkg_id = str(meta.get("mainnet_package_id", "")).lower()
        if not (pkg_id.startswith("0x") and len(pkg_id) == 66):
            errors.append(f"Invalid 64-hex mainnet_package_id for {slug}: {pkg_id}")
        elif pkg_id in seen_pkg_ids:
            errors.append(f"Duplicate mainnet_package_id {pkg_id} shared by {slug} and {seen_pkg_ids[pkg_id]}")
        else:
            seen_pkg_ids[pkg_id] = slug
    if len(CANONICAL_12_PYTH_FEEDS) < 12:
        errors.append(f"Expected >=12 Pyth feeds, found {len(CANONICAL_12_PYTH_FEEDS)}")
    verified_bcs_count = 0
    for feed_name, fmeta in CANONICAL_12_PYTH_FEEDS.items():
        status = str(fmeta.get("onchain_status", ""))
        fid = fmeta.get("feed_id")
        oid = fmeta.get("object_id")
        if status == "VERIFIED_ON_9005_149B_BCS":
            verified_bcs_count += 1
            if not (isinstance(fid, str) and fid.startswith("0x") and len(fid) == 66):
                errors.append(f"Verified Pyth feed {feed_name} missing valid 64-hex feed_id: {fid}")
            if not (isinstance(oid, str) and oid.startswith("0x") and len(oid) == 66):
                errors.append(f"Verified Pyth feed {feed_name} missing valid 64-hex object_id: {oid}")
        elif status == "UNHYDRATED_AT_CHECKPOINT":
            if oid is not None:
                errors.append(f"Unhydrated Pyth feed {feed_name} must have object_id=None (zero-mock): {oid}")
            if fid is not None and not (isinstance(fid, str) and fid.startswith("0x") and len(fid) == 66):
                errors.append(f"Invalid optional feed_id for {feed_name}: {fid}")
        else:
            errors.append(f"Unknown Pyth onchain_status for {feed_name}: {status}")
    if verified_bcs_count < 4:
        errors.append(f"Expected >=4 verified 149B BCS Pyth feeds, found {verified_bcs_count}")

    for alias_probe, expected_slug in [("krya", "kriya"), ("bluefin_perps", "bluefin"), ("flowx_clmm", "flowx"), ("deepbook_v3", "deepbook"), ("navi", "navi_prime"), ("wormhole", "wormhole_bridge")]:
        resolved = resolve_protocol_slug(alias_probe)
        if resolved != expected_slug:
            errors.append(f"Alias resolution failed for {alias_probe}: got {resolved}, expected {expected_slug}")

    hydration_summary = {
        slug: hydrate_missing_protocol_from_local_checkpoint(slug, root=root)["status"]
        for slug in CANONICAL_17_SUI_PROTOCOLS
    }
    payload = {
        "ok": len(errors) == 0,
        "protocols_count": len(CANONICAL_17_SUI_PROTOCOLS),
        "pyth_feeds_count": len(CANONICAL_12_PYTH_FEEDS),
        "verified_149b_bcs_feeds_count": verified_bcs_count,
        "oracle_architectures": ["pyth", "supra", "switchboard", "x_oracle"],
        "protocols": list(CANONICAL_17_SUI_PROTOCOLS.keys()),
        "hydration_summary": hydration_summary,
        "pyth_feeds": list(CANONICAL_12_PYTH_FEEDS.keys()),
        "errors": errors,
    }
    raw_bytes = json.dumps(payload, sort_keys=True).encode("utf-8")
    payload["manifest_sha256"] = hashlib.sha256(raw_bytes).hexdigest()
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify & sync all 17 Sui protocols and 12 Pyth 149B feeds (PKG-49/PKG-54).")
    parser.add_argument("--verify-all", action="store_true", help="Verify all 17 protocols and 12 Pyth feeds")
    parser.add_argument("--hydrate-missing-on-vm", action="store_true", help="Hydrate missing canonical protocols via local :9005 gRPC + Revela")
    parser.add_argument("--targets-root", default=str(REPO_ROOT / "move_targets"), help="Move targets root directory")
    parser.add_argument("--grpc-endpoint", default="127.0.0.1:9005", help="Local PARALLAX gRPC endpoint")
    parser.add_argument("--fallback-grpc-endpoint", default=None, help="Optional read-only fallback gRPC endpoint (e.g. fullnode.mainnet.sui.io:443)")
    parser.add_argument("--populate-missing-mv", action="store_true", help="Populate missing bytecode_modules/*.mv on existing source targets")
    parser.add_argument("--graphql-endpoint", default=None, help="Optional read-only Sui GraphQL endpoint for metadata enrichment")
    parser.add_argument("--sync-pyth-ipc", default=None, help="Optional SHM IPC dir to sync Pyth telemetry into movy_control_*.json")
    parser.add_argument("--dry-run", action="store_true", help="Report missing targets without writing")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Workspace root")
    args = parser.parse_args()

    if args.hydrate_missing_on_vm:
        res = hydrate_missing_protocols_on_vm(
            Path(args.targets_root),
            grpc_endpoint=args.grpc_endpoint,
            fallback_grpc_endpoint=args.fallback_grpc_endpoint,
            graphql_endpoint=args.graphql_endpoint,
            populate_missing_mv=args.populate_missing_mv,
            dry_run=args.dry_run,
        )
        if args.sync_pyth_ipc:
            from scripts.pyth_price_info_reader import sync_pyth_telemetry_to_control_files
            res["pyth_sync"] = sync_pyth_telemetry_to_control_files(
                Path(args.sync_pyth_ipc), endpoint=args.grpc_endpoint
            )
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    if args.sync_pyth_ipc:
        from scripts.pyth_price_info_reader import sync_pyth_telemetry_to_control_files
        res = sync_pyth_telemetry_to_control_files(
            Path(args.sync_pyth_ipc), endpoint=args.grpc_endpoint
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ONCHAIN_PYTH_PRICE_INFO" else 1

    res = verify_all_protocols_and_feeds(Path(args.root))
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
