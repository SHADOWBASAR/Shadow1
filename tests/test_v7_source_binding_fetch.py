#!/usr/bin/env python3
"""Focused tests for bounded Sui GraphQL source fetching."""
from __future__ import annotations

import base64
import copy
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ops" / "v7_source_binding_fetch.py"
SPEC = importlib.util.spec_from_file_location("v7_source_binding_fetch", SCRIPT)
assert SPEC and SPEC.loader
FETCH = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = FETCH
SPEC.loader.exec_module(FETCH)


def module_bytes(version=7):
    return FETCH.MAGIC + bytes([version]) + b"fetch-unit-test"


def connection(names, has_next=False, cursor=None):
    return {
        "nodes": [{"name": name} for name in names],
        "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
    }


def response(raw, *, functions=None, structs=None, version=None, address="0x2",
             name="demo", disassembly="// Move bytecode v7\nmodule 0x2.demo {\n}\n"):
    return {
        "object": {
            "asMovePackage": {
                "address": address,
                "version": 9,
                "digest": "digest-1",
                "modules": {
                    "nodes": [{
                        "name": name,
                        "fileFormatVersion": raw[4] if version is None else version,
                        "bytes": base64.b64encode(raw).decode("ascii"),
                        "disassembly": disassembly,
                        "functions": functions if functions is not None else connection([]),
                        "structs": structs if structs is not None else connection([]),
                    }],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                },
            }
        }
    }


class V7FetchTests(unittest.TestCase):
    def test_fetch_writes_validated_source_and_paginates_members(self):
        raw = module_bytes()
        calls = []

        def fake_post(query, variables):
            calls.append((query, variables))
            if query == FETCH.MODULES_Q:
                return response(
                    raw,
                    functions=connection(["initial"], has_next=True, cursor="cursor-1"),
                )
            self.assertEqual(query, FETCH.FNS_Q)
            self.assertEqual(variables["after"], "cursor-1")
            return {
                "object": {"asMovePackage": {"module": {
                    "functions": connection(["run"]),
                    "structs": connection([]),
                }}}
            }

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "package"
            index = FETCH.fetch_package("0x2", str(output), allowed_root=temp, post_func=fake_post)
            self.assertEqual(index["status"], "fetched")
            self.assertEqual(index["next_decision"], "RUN_V7_IR_BUILD")
            self.assertEqual(index["modules"][0]["functions"], ["initial", "run"])
            self.assertEqual((output / "bytecode_modules" / "demo.mv").read_bytes(), raw)
            self.assertTrue((output / "disassembled" / "demo.mv.asm").exists())
            self.assertTrue((output / "package_index.json").exists())
            self.assertGreaterEqual(len(calls), 2)

    def test_non_v7_is_rejected_without_publishing_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "package"
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package(
                    "0x2", str(output), allowed_root=temp,
                    post_func=lambda query, variables: response(module_bytes(6)),
                )
            self.assertEqual(caught.exception.code, "UNSUPPORTED_BYTECODE_VERSION")
            self.assertFalse((output / "package_index.json").exists())
            self.assertFalse((output / "bytecode_modules").exists())

    def test_invalid_base64_and_module_limit_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bad = response(module_bytes())
            bad["object"]["asMovePackage"]["modules"]["nodes"][0]["bytes"] = "not base64!"
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(root / "bad"), allowed_root=str(root),
                                    post_func=lambda query, variables: bad)
            self.assertEqual(caught.exception.code, "BYTECODE_BASE64_INVALID")

            two = response(module_bytes())
            node = two["object"]["asMovePackage"]["modules"]["nodes"][0]
            second = dict(node)
            second["name"] = "helper"
            two["object"]["asMovePackage"]["modules"]["nodes"].append(second)
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(root / "limited"), max_modules=1, allowed_root=str(root),
                                    post_func=lambda query, variables: two)
            self.assertEqual(caught.exception.code, "MODULE_LIMIT_EXCEEDED")
            self.assertFalse((root / "limited" / "package_index.json").exists())

    def test_package_address_is_semantic_and_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            equivalent = response(module_bytes(), address="0000000000000002")
            index = FETCH.fetch_package(
                "0x0000000000000002", str(root / "ok"), allowed_root=str(root),
                post_func=lambda query, variables: equivalent,
            )
            self.assertEqual(index["address"], "0x2")
            mismatch = response(module_bytes(), address="0x3")
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package(
                    "0x2", str(root / "bad"), allowed_root=str(root),
                    post_func=lambda query, variables: mismatch,
                )
            self.assertEqual(caught.exception.code, "PACKAGE_ADDRESS_MISMATCH")

    def test_duplicate_members_within_and_across_pages_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            within = response(module_bytes(), functions=connection(["run", "run"]))
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(root / "within"), allowed_root=str(root),
                                    post_func=lambda query, variables: within)
            self.assertEqual(caught.exception.code, "DUPLICATE_MEMBER")

            initial = response(
                module_bytes(),
                functions=connection(["run"], has_next=True, cursor="next"),
            )
            def duplicate_page(query, variables):
                if query == FETCH.MODULES_Q:
                    return initial
                return {"object": {"asMovePackage": {"module": {
                    "functions": connection(["run"]), "structs": connection([]),
                }}}}
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(root / "across"), allowed_root=str(root), post_func=duplicate_page)
            self.assertEqual(caught.exception.code, "DUPLICATE_MEMBER")

    def test_refetch_removes_only_managed_stale_sources(self):
        raw = module_bytes()
        first = response(raw)
        helper = copy.deepcopy(first["object"]["asMovePackage"]["modules"]["nodes"][0])
        helper["name"] = "helper"
        first["object"]["asMovePackage"]["modules"]["nodes"].append(helper)
        second = response(raw, name="renamed", disassembly=None)
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "package"
            FETCH.fetch_package("0x2", str(output), allowed_root=temp,
                                post_func=lambda query, variables: first)
            unrelated_mv = output / "bytecode_modules" / "keep.txt"
            unrelated_asm = output / "disassembled" / "keep.txt"
            unrelated_mv.write_text("preserve")
            unrelated_asm.write_text("preserve")
            FETCH.fetch_package("0x2", str(output), allowed_root=temp,
                                post_func=lambda query, variables: second)
            self.assertFalse((output / "bytecode_modules" / "demo.mv").exists())
            self.assertFalse((output / "bytecode_modules" / "helper.mv").exists())
            self.assertFalse((output / "disassembled" / "demo.mv.asm").exists())
            self.assertFalse((output / "disassembled" / "helper.mv.asm").exists())
            self.assertTrue((output / "bytecode_modules" / "renamed.mv").exists())
            self.assertFalse((output / "disassembled" / "renamed.mv.asm").exists())
            self.assertEqual(unrelated_mv.read_text(), "preserve")
            self.assertEqual(unrelated_asm.read_text(), "preserve")

    def test_non_object_old_package_index_is_replaced_on_refetch(self):
        for legacy in ([], None, "legacy"):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / "package"
                output.mkdir()
                (output / "package_index.json").write_text(json.dumps(legacy))
                unmanaged = output / "bytecode_modules" / "keep.txt"
                unmanaged.parent.mkdir()
                unmanaged.write_text("preserve")
                index = FETCH.fetch_package(
                    "0x2", str(output), allowed_root=temp,
                    post_func=lambda query, variables: response(module_bytes()),
                )
                self.assertEqual(index["status"], "fetched")
                self.assertIsInstance(json.loads((output / "package_index.json").read_text()), dict)
                self.assertTrue((output / "bytecode_modules" / "demo.mv").exists())
                self.assertEqual(unmanaged.read_text(), "preserve")

    def test_graphql_calls_use_the_normalized_requested_address(self):
        raw = module_bytes()
        requested = "0x0000000000000000000000000000000000000000000000000000000000000002"
        calls = []

        def fake_post(query, variables):
            calls.append((query, variables))
            if query == FETCH.MODULES_Q:
                return response(
                    raw,
                    functions=connection(["initial"], has_next=True, cursor="cursor-1"),
                )
            self.assertEqual(query, FETCH.FNS_Q)
            return {"object": {"asMovePackage": {"module": {
                "functions": connection(["run"]), "structs": connection([]),
            }}}}

        with tempfile.TemporaryDirectory() as temp:
            index = FETCH.fetch_package(requested, str(Path(temp) / "package"),
                                        allowed_root=temp, post_func=fake_post)
            self.assertEqual(index["address"], "0x2")
            self.assertTrue(any(query == FETCH.MODULES_Q for query, _ in calls))
            self.assertTrue(any(query == FETCH.FNS_Q for query, _ in calls))
            for query, variables in calls:
                self.assertEqual(
                    variables["addr"], "0x2",
                    "every GraphQL call must use the normalized requested address",
                )

    def test_page_fns_normalizes_the_requested_address(self):
        calls = []

        def fake_post(query, variables):
            calls.append(variables)
            return {"object": {"asMovePackage": {"module": {
                "functions": connection(["run"]), "structs": connection([]),
            }}}}

        names = FETCH.page_fns(
            "0X0000000000000000000000000000000000000000000000000000000000000002",
            "demo", "functions", post_func=fake_post,
        )
        self.assertEqual(names, ["run"])
        self.assertEqual(
            calls,
            [{"addr": "0x2", "mod": "demo", "first": 50, "after": None}],
        )

    def test_out_dir_outside_allowed_root_is_rejected_before_writes(self):
        calls = []

        def fake_post(query, variables):
            calls.append((query, variables))
            return response(module_bytes())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "allowed"
            root.mkdir()
            outside = Path(temp) / "forbidden" / "package"
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(outside), allowed_root=str(root),
                                    post_func=fake_post)
            self.assertEqual(caught.exception.code, "OUT_DIR_OUTSIDE_ROOT")
            self.assertEqual(calls, [])
            self.assertFalse(outside.exists())
            self.assertFalse((Path(temp) / "forbidden").exists())

    def test_out_dir_equal_to_root_and_dotdot_escape_are_rejected(self):
        def respond(query, variables):
            return response(module_bytes())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "allowed"
            root.mkdir()
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(root), allowed_root=str(root),
                                    post_func=respond)
            self.assertEqual(caught.exception.code, "OUT_DIR_OUTSIDE_ROOT")
            escape = str(root / ".." / "escaped")
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", escape, allowed_root=str(root),
                                    post_func=respond)
            self.assertEqual(caught.exception.code, "OUT_DIR_OUTSIDE_ROOT")
            self.assertFalse((Path(temp) / "escaped").exists())

    def test_invalid_out_dir_shapes_fail_closed(self):
        def respond(query, variables):
            return response(module_bytes())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "allowed"
            root.mkdir()
            root_file = Path(temp) / "root.txt"
            root_file.write_text("not a directory")
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(root / "pkg"), allowed_root=str(root_file),
                                    post_func=respond)
            self.assertEqual(caught.exception.code, "INVALID_OUT_DIR")

            blocker = root / "blocker"
            blocker.write_text("file, not a directory")
            with self.assertRaises(FETCH.FetchError) as caught:
                FETCH.fetch_package("0x2", str(blocker), allowed_root=str(root),
                                    post_func=respond)
            self.assertEqual(caught.exception.code, "INVALID_OUT_DIR")

            for bad in ("", "   "):
                with self.subTest(outdir=bad):
                    with self.assertRaises(FETCH.FetchError) as caught:
                        FETCH.fetch_package("0x2", bad, allowed_root=str(root),
                                            post_func=respond)
                    self.assertEqual(caught.exception.code, "INVALID_OUT_DIR")

    def test_out_root_env_var_bounds_the_default_root(self):
        def respond(query, variables):
            return response(module_bytes())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "allowed"
            root.mkdir()
            outside = Path(temp) / "forbidden" / "package"
            previous = os.environ.get(FETCH.OUT_ROOT_ENV)
            os.environ[FETCH.OUT_ROOT_ENV] = str(root)
            try:
                with self.assertRaises(FETCH.FetchError) as caught:
                    FETCH.fetch_package("0x2", str(outside), post_func=respond)
                self.assertEqual(caught.exception.code, "OUT_DIR_OUTSIDE_ROOT")
                self.assertFalse(outside.exists())
                index = FETCH.fetch_package("0x2", str(root / "package"),
                                            post_func=respond)
                self.assertEqual(index["status"], "fetched")
            finally:
                if previous is None:
                    os.environ.pop(FETCH.OUT_ROOT_ENV, None)
                else:
                    os.environ[FETCH.OUT_ROOT_ENV] = previous

    def test_explicit_non_v7_metadata_mode_is_not_ir_ready(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "package"
            index = FETCH.fetch_package(
                "0x2", str(output), require_v7=False, allowed_root=temp,
                post_func=lambda query, variables: response(module_bytes(6)),
            )
            self.assertEqual(index["status"], "fetched_unsupported")
            self.assertEqual(index["next_decision"], "REJECT_UNSUPPORTED_BYTECODE")


if __name__ == "__main__":
    unittest.main()
