"""
Test compilation functionality in cromper.
"""

import os
import unittest

from cromper import platforms
from cromper.compilers import (
    EGCS1124,
    EGCS1124C,
    GCC281PM,
    IDO53,
    MWCC_247_92,
    PBX_GCC3,
    WATCOM_105_C,
)
from cromper.flags import Language
from cromper.wrappers.compiler_wrapper import (
    CompilationResult,
    CompilerWrapper,
    InvalidOutputFileError,
)
from cromper.wrappers.diff_wrapper import DiffWrapper

from .common import CromperTestCase, compilers, requiresCompiler


def _make_compiler_test(compiler):
    """Create a test method for a specific compiler."""

    def _test_method(self):
        """Test that this specific compiler can compile basic code."""
        if not compilers.is_compiler_available(compiler):
            self.fail(f"Compiler {compiler.id} not available")

        wrapper = self.create_compiler_wrapper()

        compiler_flags = ""
        code = "int func(void) { return 5; }"
        if compiler in (EGCS1124, EGCS1124C):
            compiler_flags = '-O2 -DRESULT="2 + 3"'
            code = "int func(void) { return RESULT; }"
        elif compiler.language == Language.PASCAL:
            code = "function func(): integer; begin func := 5; end;"
        elif compiler.language == Language.ASSEMBLY:
            code = "nada"

        result = wrapper.compile_code(
            compiler=compiler,
            compiler_flags=compiler_flags,
            code=code,
            context="",
            libraries=[],
        )

        self.assertIsValidElfObject(
            result.elf_object,
            f"Compilation with {compiler.id} should produce valid ELF",
        )

    # Set a descriptive name and docstring for the test method
    _test_method.__name__ = (
        f"test_compiler_{compiler.id.replace('-', '_').replace('.', '_')}"
    )
    _test_method.__doc__ = f"Test compilation with {compiler.id}"
    return _test_method


class CompilationTests(CromperTestCase):
    """Test compilation functionality."""

    def test_output_reader_rejects_symlink(self) -> None:
        target = self.test_dir / "outside"
        target.write_text("sentinel")
        output = self.test_dir / "object.o"
        output.symlink_to(target)

        with self.assertRaises(InvalidOutputFileError):
            CompilerWrapper._read_output_file(output)

    def test_output_reader_rejects_fifo_without_blocking(self) -> None:
        output = self.test_dir / "object.o"
        os.mkfifo(output)

        with self.assertRaises(InvalidOutputFileError):
            CompilerWrapper._read_output_file(output)

    @requiresCompiler(GCC281PM)
    def test_gcc281pm_simple_compilation(self) -> None:
        """Test simple compilation with GCC 2.8.1pm."""
        wrapper = self.create_compiler_wrapper()
        result = wrapper.compile_code(
            compiler=GCC281PM,
            compiler_flags="-mips2 -O2",
            code="int add(int a, int b) { return a + b; }",
            context="",
            libraries=[],
        )

        self.assertIsInstance(result, CompilationResult)
        self.assertIsValidElfObject(result.elf_object)

    @requiresCompiler(GCC281PM)
    def test_giant_compilation(self) -> None:
        """Ensure that we can compile a giant file with lots of context."""
        wrapper = self.create_compiler_wrapper()

        # Generate large context
        context = ""
        for i in range(25000):  # Reduced from 25000 for faster testing
            context += "extern int test_symbol_to_be_used_in_a_test;\n"

        result = wrapper.compile_code(
            compiler=GCC281PM,
            compiler_flags="-mips2 -O2",
            code="int add(int a, int b) { return a + b; }",
            context=context,
            libraries=[],
        )

        self.assertIsInstance(result, CompilationResult)
        self.assertIsValidElfObject(result.elf_object)

    @requiresCompiler(IDO53)
    def test_ido_line_endings(self) -> None:
        """Ensure that compilations with \r\n line endings succeed."""
        wrapper = self.create_compiler_wrapper()
        result = wrapper.compile_code(
            compiler=IDO53,
            compiler_flags="-mips2 -O2",
            code="int dog = 5;",
            context="extern char libvar1;\r\nextern char libvar2;\r\n",
            libraries=[],
        )

        self.assertIsValidElfObject(
            result.elf_object, "IDO compilation with \r\n line endings"
        )

    @requiresCompiler(IDO53)
    def test_ido_kpic(self) -> None:
        """Ensure that IDO compilations including -KPIC produce different code."""
        wrapper = self.create_compiler_wrapper()

        result_non_shared = wrapper.compile_code(
            compiler=IDO53,
            compiler_flags="-mips2 -O2",
            code="int dog = 5;",
            context="",
            libraries=[],
        )

        result_kpic = wrapper.compile_code(
            compiler=IDO53,
            compiler_flags="-mips2 -O2 -KPIC",
            code="int dog = 5;",
            context="",
            libraries=[],
        )

        self.assertNotEqual(
            result_non_shared.elf_object,
            result_kpic.elf_object,
            "The compilation result should be different with -KPIC",
        )

    @requiresCompiler(PBX_GCC3)
    def test_pbx_gcc3(self) -> None:
        """Ensure that we can invoke the PowerPC GCC3 cross-compiler."""
        wrapper = self.create_compiler_wrapper()
        result = wrapper.compile_code(
            compiler=PBX_GCC3,
            compiler_flags="-std=c99 -fPIC -O0 -g3",
            code="int func(void) { float f = 5.0; return f; }",  # test if floats are handled correctly
            context="extern char libvar1;\r\nextern char libvar2;\r\n",
            libraries=[],
        )

        self.assertIsValidElfObject(result.elf_object, "PowerPC GCC3 compilation")

    @requiresCompiler(MWCC_247_92)
    def test_mwcc(self) -> None:
        """Ensure that we can invoke mwcc."""
        wrapper = self.create_compiler_wrapper()
        result = wrapper.compile_code(
            compiler=MWCC_247_92,
            compiler_flags="-str reuse -inline on -fp off -O0",
            code="int func(void) { return 5; }",
            context="extern char libvar1;\r\nextern char libvar2;\r\n",
            libraries=[],
        )

        self.assertIsValidElfObject(result.elf_object, "MWCC compilation")

    @requiresCompiler(WATCOM_105_C)
    def test_watcom_cc(self) -> None:
        """Ensure that we can invoke watcom cc."""
        wrapper = self.create_compiler_wrapper()
        result = wrapper.compile_code(
            compiler=WATCOM_105_C,
            compiler_flags="",
            code="int func(void) { return 5; }",
            context="extern char libvar1;\r\nextern char libvar2;\r\n",
            libraries=[],
        )

        self.assertIsValidElfObject(result.elf_object, "Watcom compilation")

    def test_compilation_with_diff(self) -> None:
        """Test compilation combined with diff generation."""
        wrapper = self.create_compiler_wrapper()
        diff_wrapper = DiffWrapper(self.config)

        compiler = GCC281PM
        platform = platforms.N64  # TODO test all available platforms

        code = "int func(void) { return 5; }"
        if compiler.language == Language.PASCAL:
            code = "function func(): integer; begin func := 5; end;"
        elif compiler.language == Language.ASSEMBLY:
            code = "nada"

        result = wrapper.compile_code(
            compiler=compiler,
            compiler_flags="",
            code=code,
            context="",
            libraries=[],
        )

        diff_result = diff_wrapper.diff(
            target_elf=result.elf_object,
            platform=platform,
            diff_label="func",
            compiled_elf=result.elf_object,
            diff_flags=[],
        )

        self.assertIsNotNone(diff_result.result, "Diff result should not be None")
        if diff_result.result:
            self.assertIn("rows", diff_result.result, "Diff result should contain rows")
            self.assertGreater(
                len(diff_result.result["rows"]), 0, "Diff should have rows"
            )


# Dynamically add individual compiler tests to the CompilationTests class
for compiler in compilers.all_compilers():
    compiler_test_method = _make_compiler_test(compiler)
    setattr(CompilationTests, compiler_test_method.__name__, compiler_test_method)


if __name__ == "__main__":
    unittest.main()
