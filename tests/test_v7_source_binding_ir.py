#!/usr/bin/env python3
"""Focused tests for the bounded v7 IR reader (stdlib only)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ops" / "v7_source_binding_ir.py"
SPEC = importlib.util.spec_from_file_location("v7_source_binding_ir", SCRIPT)
assert SPEC and SPEC.loader
IR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = IR
SPEC.loader.exec_module(IR)

DEMO_ASM = """// Move bytecode v7
module 0x2.demo {
use 0x1::option as 1option;
struct Box<Ty0> has store {
    value: Ty0,
}
native public is_native<Ty0: drop>(Arg0: &Ty0): bool;
public entry run<Ty0: drop>(Arg0: &mut Box<Ty0>, Arg1: u64): u64 {
L2: loc0: u64
B0:
    0: CopyLoc[1](Arg1: u64)
    1: Call 0x2::helper::get<u64>(u64): u64
    2: Call option::some<u64>(u64): Option<u64>
    3: Ret
}
}
"""

HELPER_ASM = """// Move bytecode v7
module 0x2.helper {
public get(Arg0: u64): u64 {
B0:
    0: CopyLoc[0](Arg0: u64)
    1: Ret
}
}
"""


def raw_module(version: int = 7) -> bytes:
    # The disassembler is injected in these unit tests; the header is still
    # checked exactly as it is before the real Sui invocation.
    return IR.MAGIC + bytes([version]) + b"unit-test-module"


class V7IRTests(unittest.TestCase):
    def test_real_grammar_and_call_normalisation(self):
        ir = IR.parse_disassembly(DEMO_ASM)
        self.assertEqual(ir["bytecode_version"], 7)
        self.assertEqual(ir["module"], "demo")
        self.assertEqual(ir["structs"][0]["fields"][0]["name"], "value")
        self.assertTrue(ir["functions"][0]["native"])
        run = ir["functions"][1]
        self.assertEqual(run["visibility"], "public")
        self.assertEqual(run["params"][0]["type"], "&mut Box<Ty0>")
        self.assertEqual(run["calls"][0]["address"], "0x2")
        self.assertEqual(run["calls"][0]["module"], "helper")
        self.assertEqual(run["calls"][1]["module"], "option")
        self.assertEqual(run["instruction_count"], 4)

    def test_constants_and_variant_jump_tables_are_preserved(self):
        text = """// Move bytecode v7
module 2.switch {
enum RateLimit {
    Variant0,
}
public run(Arg0: u64): u64 {
B0:
    0: VariantSwitch(VariantJumpTableIndex(0))
B1:
    6: Ret
Jump tables:
[0]: variant_switch RateLimit {
    Variant0 => jump 6
}
}
Constants [
    0 => u64: 0
]
}
"""
        ir = IR.parse_disassembly(text)
        self.assertEqual(ir["constants"], [{"index": 0, "type": "u64", "value": "0"}])
        self.assertEqual(ir["functions"][0]["jump_tables"][0]["variants"][0]["jump"], 6)
        self.assertEqual(ir["enums"][0]["name"], "RateLimit")

    def test_build_reader_and_verify_are_hash_bound(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "out"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            (source / "helper.mv").write_bytes(raw_module())
            texts = {"demo.mv": DEMO_ASM, "helper.mv": HELPER_ASM}
            index = IR.build(str(source), str(output),
                             disassembler=lambda path: texts[Path(path).name])
            self.assertEqual(index["status"], "ready")
            self.assertEqual(index["next_decision"], "READ_V7_IR")
            self.assertEqual(index["module_count"], 2)
            self.assertEqual((output / "bytecode_modules" / "demo.mv").read_bytes(), raw_module())
            resolved = IR.resolve(str(output), "demo::run")
            self.assertTrue(resolved["resolved"])
            self.assertEqual(resolved["next_decision"], "DISPATCH_V7_IR_CONSUMER")
            self.assertEqual(resolved["source_binding"], "bytecode_sha256")
            self.assertEqual(len(resolved["blocks"]), 1)
            self.assertEqual(resolved["calls"][0]["module"], "helper")
            proof = IR.verify(str(output))
            self.assertTrue(proof["verified"], proof)
            self.assertTrue(proof["all_declared_functions_resolve"])
            self.assertEqual(proof["cross_module_resolutions"][0]["to"], "0x2::helper::get")
            self.assertEqual(IR.next_decision(str(output))["next_decision"], "READ_V7_IR")

    def test_disassembly_only_is_not_verifier_ready(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv.asm").write_text(DEMO_ASM)
            index = IR.build(str(source), str(root / "out"))
            self.assertEqual(index["status"], "unbound")
            resolved = IR.resolve(str(root / "out"), "demo::run")
            self.assertTrue(resolved["resolved"])
            self.assertEqual(resolved["status"], "unbound")
            self.assertEqual(resolved["next_decision"], "BYTECODE_BINDING_REQUIRED")
            proof = IR.verify(str(root / "out"))
            self.assertFalse(proof["verified"])
            self.assertEqual(proof["status"], "unbound")
            self.assertEqual(proof["next_decision"], "BYTECODE_BINDING_REQUIRED")

    def test_unsupported_bytecode_is_rejected_before_disassembler(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module(6))
            called = []
            with self.assertRaises(IR.BindingError) as caught:
                IR.build(str(source), str(root / "out"),
                         disassembler=lambda path: called.append(path) or DEMO_ASM)
            self.assertEqual(caught.exception.code, "UNSUPPORTED_BYTECODE_VERSION")
            self.assertEqual(called, [])
            self.assertFalse((root / "out" / "ir_index.json").exists())

    def test_malformed_disassembly_fails_closed(self):
        for text, code in (
            (DEMO_ASM.replace("// Move bytecode v7", "// Move bytecode v6", 1),
             "UNSUPPORTED_DISASSEMBLY_VERSION"),
            (DEMO_ASM.rsplit("}", 1)[0], "UNCLOSED_MODULE"),
            (DEMO_ASM.replace("    3: Ret", "    this is not an instruction"),
             "MALFORMED_FUNCTION_BODY"),
            (DEMO_ASM.replace("value: Ty0", "value"), "MALFORMED_FIELD"),
        ):
            with self.subTest(code=code):
                with self.assertRaises(IR.BindingError) as caught:
                    IR.parse_disassembly(text)
                self.assertEqual(caught.exception.code, code)

    def test_unknown_target_and_tampered_artifact_do_not_read_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            IR.build(str(source), str(root / "out"),
                     disassembler=lambda path: DEMO_ASM)
            missing = IR.resolve(str(root / "out"), "demo::does_not_exist")
            self.assertFalse(missing["resolved"])
            self.assertEqual(missing["next_decision"], "REJECT_UNKNOWN_TARGET")
            artifact = root / "out" / "ir" / "demo.json"
            value = json.loads(artifact.read_text())
            value["functions"][1]["name"] = "renamed"
            artifact.write_text(json.dumps(value))
            proof = IR.verify(str(root / "out"))
            self.assertFalse(proof["verified"])
            self.assertTrue(proof["errors"])

    def test_forged_ready_unbound_artifact_cannot_dispatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv.asm").write_text(DEMO_ASM)
            output = root / "out"
            IR.build(str(source), str(output))
            index_path = output / "ir_index.json"
            index = json.loads(index_path.read_text())
            index["status"] = "ready"
            index["next_decision"] = "READ_V7_IR"
            index_path.write_text(json.dumps(index))
            with self.assertRaises(IR.BindingError) as caught:
                IR.resolve(str(output), "demo::run")
            self.assertEqual(caught.exception.code, "ARTIFACT_BYTECODE_UNBOUND")
            proof = IR.verify(str(output))
            self.assertFalse(proof["verified"])
            self.assertEqual(proof["next_decision"], "REJECT_ARTIFACT")
            decision = IR.next_decision(str(output))
            self.assertEqual(decision["status"], "rejected")
            self.assertEqual(decision["next_decision"], "REJECT_ARTIFACT")

    def test_ready_requires_managed_bytecode_and_matching_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            output = root / "out"
            IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            managed = output / "bytecode_modules" / "demo.mv"
            managed.unlink()
            with self.assertRaises(IR.BindingError) as caught:
                IR.resolve(str(output), "demo::run")
            self.assertEqual(caught.exception.code, "ARTIFACT_BYTECODE_INVALID")
            managed.write_bytes(IR.MAGIC + bytes([7]) + b"changed")
            with self.assertRaises(IR.BindingError) as caught:
                IR.resolve(str(output), "demo::run")
            self.assertEqual(caught.exception.code, "ARTIFACT_BYTECODE_HASH_MISMATCH")

    def test_failed_rebuild_invalidates_previous_ready_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "out"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            (source / "demo.mv").write_bytes(raw_module(6))
            with self.assertRaises(IR.BindingError):
                IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            invalidated = json.loads((output / "ir_index.json").read_text())
            self.assertEqual(invalidated["status"], "invalidated")
            self.assertNotEqual(invalidated["next_decision"], "READ_V7_IR")
            decision = IR.next_decision(str(output))
            self.assertEqual(decision["status"], "rejected")
            self.assertEqual(decision["error_code"], "ARTIFACT_STATUS_INVALID")
            self.assertEqual(decision["next_decision"], "REJECT_ARTIFACT")

    def test_subprocess_output_bounds_include_stderr(self):
        for stream, code in (("stdout", "DISASSEMBLY_STDOUT_TOO_LARGE"),
                             ("stderr", "DISASSEMBLY_STDERR_TOO_LARGE")):
            with self.subTest(stream=stream):
                program = "import sys; sys.%s.write('x' * 100000); sys.%s.flush()" % (stream, stream)
                with self.assertRaises(IR.BindingError) as caught:
                    IR._run_bounded_process(
                        [sys.executable, "-c", program], cwd=None, timeout=5,
                        stdout_limit=128, stderr_limit=128,
                    )
                self.assertEqual(caught.exception.code, code)
        returncode, stdout, stderr = IR._run_bounded_process(
            [sys.executable, "-c", "import sys; sys.stdout.write('ok')"],
            cwd=None, timeout=5, stdout_limit=128, stderr_limit=128,
        )
        self.assertEqual((returncode, stdout, stderr), (0, b"ok", b""))

    def test_non_object_old_index_is_replaced_on_rebuild(self):
        for legacy in ([], None, "legacy"):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source = root / "source"
                output = root / "out"
                source.mkdir()
                output.mkdir()
                (source / "demo.mv").write_bytes(raw_module())
                (output / "ir_index.json").write_text(json.dumps(legacy))
                index = IR.build(str(source), str(output),
                                 disassembler=lambda path: DEMO_ASM)
                self.assertEqual(index["status"], "ready")
                self.assertIsInstance(json.loads((output / "ir_index.json").read_text()), dict)
                self.assertTrue(IR.resolve(str(output), "demo::run")["resolved"])

    def test_module_bound_is_enforced(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            (source / "helper.mv").write_bytes(raw_module())
            with self.assertRaises(IR.BindingError) as caught:
                IR.build(str(source), str(root / "out"), max_modules=1,
                         disassembler=lambda path: DEMO_ASM)
            self.assertEqual(caught.exception.code, "MODULE_LIMIT_EXCEEDED")
            self.assertFalse((root / "out" / "ir_index.json").exists())


    # --- address identity is canonicalised, not compared by spelling -------

    def test_address_identity_is_canonicalised(self):
        variants = {
            "0x2": DEMO_ASM,
            "0x02": DEMO_ASM.replace("module 0x2.demo", "module 0x02.demo"),
            "2": DEMO_ASM.replace("module 0x2.demo", "module 2.demo"),
            "0x2A": DEMO_ASM.replace("module 0x2.demo", "module 0x2A.demo"),
        }
        for spelling, text in variants.items():
            with self.subTest(spelling=spelling):
                ir = IR.parse_disassembly(text)
                self.assertRegex(ir["self_address"], r"^0x(?:0|[1-9a-f][0-9a-f]*)$")
        self.assertEqual(IR.parse_disassembly(variants["0x02"])["self_address"], "0x2")
        self.assertEqual(IR.parse_disassembly(variants["0x2A"])["self_address"], "0x2a")
        self.assertEqual(IR.parse_disassembly(variants["0x02"])["module_id"], "0x2::demo")

    def test_resolve_matches_address_identity_not_spelling(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv.asm").write_text(
                DEMO_ASM.replace("module 0x2.demo", "module 0x02A.demo"))
            output = root / "out"
            IR.build(str(source), str(output))
            stored = json.loads((output / "ir" / "demo.json").read_text())
            self.assertEqual(stored["self_address"], "0x2a")
            index = json.loads((output / "ir_index.json").read_text())
            self.assertEqual(index["modules"][0]["self_address"], "0x2a")
            for target in ("0x2a::demo::run", "0x2A::demo::run",
                           "0x02a::demo::run", "2a::demo::run"):
                with self.subTest(target=target):
                    resolved = IR.resolve(str(output), target)
                    self.assertTrue(resolved["resolved"], resolved)
                    self.assertEqual(resolved["self_address"], "0x2a")
            self.assertFalse(IR.resolve(str(output), "0x2::demo::run")["resolved"])
            for bad in ("0xZZ::demo::run", "0X2a::demo::run", ""):
                with self.subTest(bad=bad):
                    with self.assertRaises(IR.BindingError) as caught:
                        IR.resolve(str(output), bad)
                    self.assertEqual(caught.exception.code, "INVALID_TARGET")

    def test_calls_resolve_by_full_identity_and_import_alias(self):
        demo = (
            "// Move bytecode v7\n"
            "module 0x2.demo {\n"
            "use 0x1::option as opt;\n"
            "public run(Arg0: u64): u64 {\n"
            "B0:\n"
            "    0: Call 0x3::helper::get<u64>(u64): u64\n"
            "    1: Call opt::some<u64>(u64): Option<u64>\n"
            "    2: Ret\n"
            "}\n"
            "}\n"
        )
        option = (
            "// Move bytecode v7\n"
            "module 0x1.option {\n"
            "public some(Arg0: u64): Option<u64> {\n"
            "B0:\n"
            "    0: CopyLoc[0](Arg0: u64)\n"
            "    1: Ret\n"
            "}\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv.asm").write_text(demo)
            (source / "helper.mv.asm").write_text(HELPER_ASM)
            (source / "option.mv.asm").write_text(option)
            output = root / "out"
            IR.build(str(source), str(output))
            proof = IR.verify(str(output))
            # The 0x3::helper call must not be credited to the indexed 0x2::helper
            # namesake; the aliased call resolves through the 0x1::option import.
            self.assertEqual(
                proof["cross_module_resolutions"],
                [{"from": "0x2::demo::run", "to": "0x1::option::some"}],
            )

    # --- serialized JSON is bounded before any write or ready state --------

    def test_oversized_json_is_rejected_before_write(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "nested" / "artifact.json"
            original = IR.MAX_JSON_BYTES
            IR.MAX_JSON_BYTES = 16
            try:
                with self.assertRaises(IR.BindingError) as caught:
                    IR._write_json_atomic(target, {"payload": "x" * 64})
                self.assertEqual(caught.exception.code, "IR_JSON_TOO_LARGE")
            finally:
                IR.MAX_JSON_BYTES = original
            self.assertFalse(target.exists())
            self.assertFalse(target.parent.exists())
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_build_publishes_no_ready_index_when_ir_exceeds_json_bound(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "out"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            module_size = (output / "ir" / "demo.json").stat().st_size
            self.assertGreater(module_size, 1500)
            bound = module_size - 1
            self.assertGreater(bound, 1000)  # stays above the invalidated payload
            original = IR.MAX_JSON_BYTES
            IR.MAX_JSON_BYTES = bound
            try:
                with self.assertRaises(IR.BindingError) as caught:
                    IR.build(str(source), str(output),
                             disassembler=lambda path: DEMO_ASM)
                self.assertEqual(caught.exception.code, "IR_JSON_TOO_LARGE")
            finally:
                IR.MAX_JSON_BYTES = original
            state = json.loads((output / "ir_index.json").read_text())
            self.assertNotEqual(state["status"], "ready")
            self.assertEqual(IR.next_decision(str(output))["next_decision"],
                             "REJECT_ARTIFACT")

    # --- full IR content integrity is bound before verify/resolve ----------

    def test_tampered_ir_content_is_rejected_by_content_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "out"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            artifact = output / "ir" / "demo.json"
            value = json.loads(artifact.read_text())
            value["functions"][1]["locals"].append(
                {"slot": 9, "name": "injected", "type": "u64"})
            artifact.write_text(json.dumps(value))
            with self.assertRaises(IR.BindingError) as caught:
                IR.resolve(str(output), "demo::run")
            self.assertEqual(caught.exception.code, "ARTIFACT_CONTENT_HASH_MISMATCH")
            value = json.loads(artifact.read_text())
            value.pop("content_sha256")
            artifact.write_text(json.dumps(value))
            with self.assertRaises(IR.BindingError) as caught:
                IR.resolve(str(output), "demo::run")
            self.assertEqual(caught.exception.code, "ARTIFACT_CONTENT_UNBOUND")
            IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            index_path = output / "ir_index.json"
            index = json.loads(index_path.read_text())
            index["modules"][0]["content_sha256"] = "0" * 64
            index_path.write_text(json.dumps(index))
            with self.assertRaises(IR.BindingError) as caught:
                IR.resolve(str(output), "demo::run")
            self.assertEqual(caught.exception.code, "ARTIFACT_SUMMARY_MISMATCH")

    # --- nested artifacts are structurally validated -----------------------

    def test_nested_ir_and_index_fields_are_structurally_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "out"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            IR.build(str(source), str(output), disassembler=lambda path: DEMO_ASM)
            artifact = output / "ir" / "demo.json"
            pristine = artifact.read_bytes()
            ir_mutations = (
                lambda v: v.update(functions="not-a-list"),
                lambda v: v["functions"][1].update(blocks="not-a-list"),
                lambda v: v["functions"][1]["blocks"][0]["instructions"][0].update(offset="0"),
                lambda v: v["imports"][0].update(address="0x01"),
                lambda v: v["functions"][1]["calls"][0].update(module="bad-name!"),
                lambda v: v.update(source_binding="unbound_mode"),
                lambda v: v.update(self_address="2"),
            )
            for mutation in ir_mutations:
                with self.subTest(mutation=mutation):
                    value = json.loads(pristine)
                    mutation(value)
                    # keep the digest consistent to isolate the structure check
                    value["content_sha256"] = IR._content_sha256(value)
                    artifact.write_text(json.dumps(value))
                    with self.assertRaises(IR.BindingError) as caught:
                        IR.resolve(str(output), "demo::run")
                    self.assertEqual(caught.exception.code, "ARTIFACT_SCHEMA_INVALID")
            artifact.write_bytes(pristine)
            index_path = output / "ir_index.json"
            pristine_index = index_path.read_bytes()
            index_mutations = (
                lambda v: v.update(modules="not-a-list"),
                lambda v: v["modules"][0].update(function_names="demo"),
                lambda v: v["modules"][0].update(self_address="2"),
                lambda v: v.update(bytecode_versions=[]),
                lambda v: v["modules"][0].pop("content_sha256"),
            )
            for mutation in index_mutations:
                with self.subTest(index_mutation=mutation):
                    value = json.loads(pristine_index)
                    mutation(value)
                    index_path.write_text(json.dumps(value))
                    with self.assertRaises(IR.BindingError) as caught:
                        IR.resolve(str(output), "demo::run")
                    self.assertEqual(caught.exception.code, "ARTIFACT_SCHEMA_INVALID")

    # --- private 0700 SHADOW_IPC_ROOT scratch directories -------------------

    def test_private_temp_dir_is_confined_and_private(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "ipc"
            root.mkdir()
            os.environ[IR.SHADOW_IPC_ROOT_ENV] = str(root)
            try:
                path = IR._private_temp_dir("shadow-v7-")
                self.assertTrue(Path(path).is_relative_to(root))
                if os.name == "posix":
                    self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o700)
                shutil.rmtree(path)
                marker = Path(temp) / "not-a-directory"
                marker.write_text("x")
                os.environ[IR.SHADOW_IPC_ROOT_ENV] = str(marker)
                with self.assertRaises(IR.BindingError) as caught:
                    IR._private_temp_dir("shadow-v7-")
                self.assertEqual(caught.exception.code, "IPC_ROOT_UNAVAILABLE")
            finally:
                os.environ.pop(IR.SHADOW_IPC_ROOT_ENV, None)
            path = IR._private_temp_dir("shadow-v7-")
            try:
                self.assertTrue(Path(path).is_dir())
                if os.name == "posix":
                    self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o700)
            finally:
                shutil.rmtree(path)

    # --- out_dir is validated against the allowed root before mutation -----

    def test_out_dir_is_validated_before_any_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            (source / "demo.mv").write_bytes(raw_module())
            with self.assertRaises(IR.BindingError) as caught:
                IR.build(str(source), str(root / "out" / ".." / "escape"))
            self.assertEqual(caught.exception.code, "UNSAFE_OUT_DIR")
            self.assertFalse((root / "escape").exists())
            self.assertFalse((root / "out").exists())
            filesystem_root = os.path.abspath(os.sep) if os.name == "nt" else os.sep
            with self.assertRaises(IR.BindingError) as caught:
                IR.build(str(source), filesystem_root)
            self.assertEqual(caught.exception.code, "UNSAFE_OUT_DIR")
            allowed = root / "allowed"
            allowed.mkdir()
            os.environ[IR.SHADOW_IR_OUT_ROOT_ENV] = str(allowed)
            try:
                outside = root / "outside"
                for call in (lambda: IR.build(str(source), str(outside)),
                             lambda: IR.resolve(str(outside), "demo::run"),
                             lambda: IR.verify(str(outside))):
                    with self.assertRaises(IR.BindingError) as caught:
                        call()
                    self.assertEqual(caught.exception.code, "UNSAFE_OUT_DIR")
                self.assertFalse(outside.exists())
                decision = IR.next_decision(str(outside))
                self.assertEqual(decision["next_decision"], "REJECT_ARTIFACT")
                self.assertEqual(decision["error_code"], "UNSAFE_OUT_DIR")
                index = IR.build(str(source), str(allowed / "out"),
                                 disassembler=lambda path: DEMO_ASM)
                self.assertEqual(index["status"], "ready")
                self.assertTrue(
                    IR.resolve(str(allowed / "out"), "demo::run")["resolved"])
            finally:
                os.environ.pop(IR.SHADOW_IR_OUT_ROOT_ENV, None)

    # --- disassembly, hash, and bytecode bind to the same raw bytes --------

    def test_disassemble_binds_to_the_callers_raw_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fake = root / "fake_sui.py"
            fake.write_text(
                "import hashlib, sys\n"
                "from pathlib import Path\n"
                "payload = Path('module.mv').read_bytes()\n"
                "sys.stdout.write('BOUND:' + hashlib.sha256(payload).hexdigest())\n"
            )
            if os.name == "nt":
                binary = root / "fake_sui.cmd"
                binary.write_text('@"%s" "%s" %%*\n' % (sys.executable, fake))
            else:
                # The same fake tool must be executable on POSIX; a Windows
                # .cmd fixture otherwise fails before the hash assertion.
                binary = root / "fake_sui.sh"
                binary.write_text(
                    '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, fake)
                )
                binary.chmod(0o700)
            authoritative = raw_module()
            decoy = IR.MAGIC + bytes([7]) + b"decoy-module-bytes"
            (root / "decoy.mv").write_bytes(decoy)
            bound = IR.disassemble_mv(str(root / "decoy.mv"), sui_bin=str(binary),
                                      timeout=30, raw=authoritative)
            self.assertEqual(
                bound, "BOUND:" + hashlib.sha256(authoritative).hexdigest())
            unbound = IR.disassemble_mv(str(root / "decoy.mv"), sui_bin=str(binary),
                                        timeout=30)
            self.assertEqual(unbound, "BOUND:" + hashlib.sha256(decoy).hexdigest())
            vanished = IR.disassemble_mv(str(root / "vanished.mv"), sui_bin=str(binary),
                                         timeout=30, raw=authoritative)
            self.assertEqual(
                vanished, "BOUND:" + hashlib.sha256(authoritative).hexdigest())

    def test_build_and_verify_pass_their_single_read_to_the_disassembler(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "out"
            source.mkdir()
            payload = raw_module()
            (source / "demo.mv").write_bytes(payload)
            original = IR.disassemble_mv
            seen = {}

            def spy(mv_path, sui_bin=None, timeout=IR.DEFAULT_TIMEOUT_SECONDS, *, raw=None):
                seen["raw"] = raw
                return DEMO_ASM

            IR.disassemble_mv = spy
            try:
                IR.build(str(source), str(output), sui_bin="unused")
                self.assertEqual(seen["raw"], payload)
                seen.clear()
                proof = IR.verify(str(output), source_dir=str(source),
                                  sui_bin="unused")
                self.assertEqual(seen["raw"], payload)
                self.assertTrue(proof["verified"], proof)
            finally:
                IR.disassemble_mv = original


def test_r3_managed_output_symlink_is_rejected_before_write():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        source = root / "source"
        output = root / "out"
        outside = root / "outside"
        source.mkdir()
        output.mkdir()
        outside.mkdir()
        (source / "demo.mv").write_bytes(raw_module())
        victim = outside / "demo.json"
        victim.write_text("intact", encoding="utf-8")
        try:
            os.symlink(str(outside), str(output / "ir"), target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            raise unittest.SkipTest(f"symlink unavailable: {exc}")
        try:
            IR.build(str(source), str(output), disassembler=lambda _path: DEMO_ASM)
        except IR.BindingError as exc:
            assert exc.code in ("UNSAFE_OUTPUT_SYMLINK", "UNSAFE_OUTPUT_ESCAPE")
        else:
            raise AssertionError("managed output symlink was accepted")
        assert victim.read_text(encoding="utf-8") == "intact"


def test_r3_managed_cleanup_cannot_unlink_outside_root():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        output = root / "out"
        outside = root / "outside"
        output.mkdir()
        outside.mkdir()
        victim = outside / "old.mv"
        victim.write_bytes(b"keep")
        try:
            os.symlink(str(outside), str(output / "bytecode_modules"), target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            raise unittest.SkipTest(f"symlink unavailable: {exc}")
        try:
            IR._remove_stale_managed(output, {"old"}, set())
        except IR.BindingError as exc:
            assert exc.code in ("UNSAFE_OUTPUT_SYMLINK", "UNSAFE_OUTPUT_ESCAPE")
        else:
            raise AssertionError("stale cleanup followed a managed symlink")
        assert victim.read_bytes() == b"keep"


def test_r3_managed_path_rejects_traversal_and_read_symlink():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        output = root / "out"
        output.mkdir()
        for bad in ("../escape", "/absolute/escape"):
            try:
                IR._managed_path(output, bad)
            except IR.BindingError:
                pass
            else:
                raise AssertionError(f"unsafe managed path accepted: {bad}")
        source = root / "source"
        source.mkdir()
        (source / "demo.mv").write_bytes(raw_module())
        IR.build(str(source), str(output), disassembler=lambda _path: DEMO_ASM)
        outside = root / "outside"
        outside.mkdir()
        shutil.copytree(str(output / "ir"), str(outside / "ir"))
        shutil.rmtree(str(output / "ir"))
        try:
            os.symlink(str(outside / "ir"), str(output / "ir"), target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            raise unittest.SkipTest(f"symlink unavailable: {exc}")
        try:
            IR.resolve(str(output), "demo::run")
        except IR.BindingError as exc:
            assert exc.code in ("UNSAFE_OUTPUT_SYMLINK", "UNSAFE_OUTPUT_ESCAPE")
        else:
            raise AssertionError("reader followed a managed symlink")


if __name__ == "__main__":
    unittest.main()
