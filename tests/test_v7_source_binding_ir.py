#!/usr/bin/env python3
"""Focused tests for the bounded v7 IR reader (stdlib only)."""
from __future__ import annotations

import importlib.util
import json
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
            self.assertEqual(proof["cross_module_resolutions"][0]["to"], "helper::get")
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


if __name__ == "__main__":
    unittest.main()
