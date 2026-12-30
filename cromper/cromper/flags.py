import enum
from collections.abc import Iterable
from dataclasses import dataclass

ASMDIFF_FLAG_PREFIX = "-DIFF"


class Language(enum.Enum):
    C = ("C", "c")
    OLD_CXX = ("C++", "c++")
    CXX = ("C++", "cpp")
    PASCAL = ("Pascal", "p")
    ASSEMBLY = ("Assembly", "s")
    OBJECTIVE_C = ("ObjectiveC", "m")

    def __init__(self, display_name: str, file_extension: str):
        self.display_name = display_name
        self.file_extension = file_extension

    def get_file_extension(self) -> str:
        return self.file_extension

    def get_display_name(self) -> str:
        return self.display_name

    def to_json(self) -> dict[str, str]:
        return {
            "id": self.name.lower(),
            "display_name": self.display_name,
            "extension": self.file_extension,
        }


@dataclass(frozen=True)
class Checkbox:
    id: str
    flag: str

    def to_json(self) -> dict[str, str]:
        return {
            "type": "checkbox",
            "id": self.id,
            "flag": self.flag,
        }


@dataclass(frozen=True)
class FlagSet:
    id: str
    flags: list[str]

    def to_json(self) -> dict[str, str | list[str]]:
        return {
            "type": "flagset",
            "id": self.id,
            "flags": self.flags,
        }


@dataclass(frozen=True)
class LanguageFlagSet:
    id: str
    flags: dict[str, Language]

    def to_json(self) -> dict[str, str | list[str]]:
        # Generic flag clients see a regular FlagSet; compiler metadata exposes
        # the mappings separately through Compiler.language.
        return {
            "type": "flagset",
            "id": self.id,
            "flags": list(self.flags.keys()),
        }


@dataclass(frozen=True)
class StringParameterFlag:
    id: str
    flag: str

    def to_json(self) -> dict[str, str]:
        return {
            "type": "parameter",
            "format": "string",
            "id": self.id,
            "flag": self.flag,
        }


@dataclass(frozen=True)
class IntParameterFlag:
    id: str
    flag: str

    def to_json(self) -> dict[str, str]:
        return {
            "type": "parameter",
            "format": "int",
            "id": self.id,
            "flag": self.flag,
        }


@dataclass(frozen=True)
class HexParameterFlag:
    id: str
    flag: str

    def to_json(self) -> dict[str, str]:
        return {
            "type": "parameter",
            "format": "hex",
            "id": self.id,
            "flag": self.flag,
        }


@dataclass(frozen=True)
class IntOrHexParameterFlag:
    id: str
    flag: str

    def to_json(self) -> dict[str, str]:
        return {
            "type": "parameter",
            "format": "int-or-hex",
            "id": self.id,
            "flag": self.flag,
        }


Flags = list[
    Checkbox
    | FlagSet
    | LanguageFlagSet
    | StringParameterFlag
    | IntParameterFlag
    | HexParameterFlag
    | IntOrHexParameterFlag
]


@dataclass(frozen=True)
class FlagClass:
    name: str
    flags: Flags
    parent: "FlagClass | None" = None

    def to_json(self) -> dict[str, object]:
        data: dict[str, object] = {
            "flags": [flag.to_json() for flag in self.flags],
        }
        if self.parent is not None:
            data["parent"] = self.parent.name
        return data


def resolve_flags(flag_class: FlagClass) -> Flags:
    resolved: Flags = []
    seen: set[int] = set()

    while True:
        identity = id(flag_class)
        if identity in seen:
            raise ValueError("Cyclic flag class inheritance")
        seen.add(identity)

        resolved[0:0] = flag_class.flags
        if flag_class.parent is None:
            return resolved
        flag_class = flag_class.parent


COMMON_ARMCC_FLAGS = FlagClass(
    name="armcc",
    flags=[
        FlagSet(
            id="armcc_opt_level",
            flags=["-O0", "-O1", "-O2", "-O3"],
        ),
        FlagSet(
            id="armcc_opt_goal",
            flags=["-Ospace", "-Otime"],
        ),
        LanguageFlagSet(
            id="armcc_language",
            flags={"--c90": Language.C, "--c99": Language.C, "--cpp": Language.CXX},
        ),
        FlagSet(id="armcc_instset", flags=["--arm", "--thumb"]),
        Checkbox(id="armcc_debug", flag="--debug"),
    ],
)

COMMON_CLANG_FLAGS = FlagClass(
    name="clang",
    flags=[
        FlagSet(
            id="clang_opt_level",
            flags=["-O0", "-O1", "-O2", "-O3", "-Ofast", "-Os", "-Oz"],
        ),
        FlagSet(id="clang_debug_level", flags=["-g0", "-g1", "-g2", "-g3"]),
        LanguageFlagSet(
            id="clang_language", flags={"-x c++": Language.CXX, "-x c": Language.C}
        ),
        FlagSet(
            id="clang_language_standard",
            flags=[
                "-std=c++98",
                "-std=c++03",
                "-std=gnu++98",
                "-std=c++0x",
                "-std=c++11",
                "-std=gnu++0x",
                "-std=gnu++11",
                "-std=c++1y",
                "-std=c++14",
                "-std=gnu++1y",
                "-std=gnu++14",
                "-std=c++1z",
                "-std=gnu++1z",
            ],
        ),
        Checkbox(id="clang_no_rtti", flag="-fno-rtti"),
        Checkbox(id="clang_no_exceptions", flag="-fno-exceptions"),
    ],
)

COMMON_SHC_OLD_FLAGS = FlagClass(
    name="shc-old",
    flags=[
        FlagSet(id="shc_opt_level", flags=["-optimize=0", "-optimize=1"]),
        FlagSet(id="shc_opt_type", flags=["-speed", "-size", "-nospeed"]),
        FlagSet(id="shc_pic", flags=["-pic=0", "-pic=1"]),
        FlagSet(
            id="shc_extra",
            flags=["-extra=asm=800", "-extra=asm=1000", "-extra=asm=1800"],
        ),
        Checkbox(id="shc_debug", flag="-debug"),
        Checkbox(id="shc_loop", flag="-loop"),
        Checkbox(id="shc_inline", flag="-inline"),
    ],
)

SHC_FLAGS = FlagClass(
    name="shc",
    flags=[
        FlagSet(id="shc_round", flags=["-round=zero", "-round=nearest"]),
        FlagSet(id="shc_fpu", flags=["-fpu=single", "-fpu=double"]),
        Checkbox(id="shc_aggressive", flag="-aggressive=2"),
    ],
    parent=COMMON_SHC_OLD_FLAGS,
)

SHC_SH2_FLAGS = FlagClass(
    name="shc-sh2",
    flags=[
        FlagSet(
            id="shc_division",
            flags=["-division=cpu", "-division=peripheral", "-division=nomask"],
        ),
        FlagSet(id="shc_macsave", flags=["-macsave=0", "-macsave=1"]),
        Checkbox(id="shc_aggressive", flag="-aggressive=2"),
    ],
    parent=COMMON_SHC_OLD_FLAGS,
)

COMMON_GCC_FLAGS = FlagClass(
    name="gcc",
    flags=[
        FlagSet(id="gcc_opt_level", flags=["-O0", "-O1", "-O2", "-O3"]),
        FlagSet(
            id="gcc_debug_level",
            flags=["-gdwarf-2", "-gdwarf", "-g0", "-g1", "-g2", "-g3"],
        ),
        FlagSet(id="gcc_char_type", flags=["-fsigned-char", "-funsigned-char"]),
        Checkbox("gcc_force_addr", "-fforce-addr"),
    ],
)

COMMON_IDO_FLAGS = FlagClass(
    name="ido",
    flags=[
        FlagSet(id="ido_opt_level", flags=["-O0", "-O1", "-O2", "-O3"]),
        FlagSet(id="ido_debug_level", flags=["-g0", "-g1", "-g2", "-g3"]),
        FlagSet(id="mips_version", flags=["-mips1", "-mips2", "-mips3"]),
        Checkbox("kpic", "-KPIC"),
        Checkbox("pass", "-v"),
    ],
)

COMMON_DIFF_FLAGS = FlagClass(
    name="common",
    flags=[
        FlagSet(
            id="diff_algorithm",
            flags=[
                ASMDIFF_FLAG_PREFIX + "levenshtein",
                ASMDIFF_FLAG_PREFIX + "difflib",
            ],
        ),
        Checkbox(
            "diff_function_symbols", ASMDIFF_FLAG_PREFIX + "diff_function_symbols"
        ),
        IntOrHexParameterFlag("adjust_vma", "--adjust-vma"),
    ],
)

COMMON_MIPS_DIFF_FLAGS = FlagClass(
    name="mips",
    flags=[
        FlagSet(
            id="mips_mreg_names",
            flags=[
                "",
                "-Mreg-names=32",
                "-Mreg-names=n32",
                "-Mreg-names=64",
                "-Mreg-names=numeric",
            ],
        ),
        Checkbox("mno_aliases", "-Mno-aliases"),
        Checkbox("no_show_rodata_refs", ASMDIFF_FLAG_PREFIX + "no_show_rodata_refs"),
    ],
    parent=COMMON_DIFF_FLAGS,
)

COMMON_MWCC_FLAGS = FlagClass(
    name="mwcc",
    flags=[
        FlagSet(
            id="mwcc_opt_level",
            flags=[
                "-O0",
                "-O0,p",
                "-O0,s",
                "-O1",
                "-O1,p",
                "-O1,s",
                "-O2",
                "-O2,p",
                "-O2,s",
                "-O3",
                "-O3,p",
                "-O3,s",
                "-O4",
                "-O4,p",
                "-O4,s",
            ],
        ),
        FlagSet(
            id="mwcc_inline_options",
            flags=[
                "-inline on",
                "-inline off",
                "-inline auto",
                "-inline noauto",
                "-inline all",
                "-inline deferred",
                "-inline bottomup",
                "-inline nobottomup",
            ],
        ),
        FlagSet(
            id="mwcc_string_constant_options",
            flags=[
                "-str reuse",
                "-str pool",
                "-str readonly",
                "-str reuse,pool,readonly",
            ],
        ),
        LanguageFlagSet(
            id="mwcc_source_language",
            flags={
                "-lang=c": Language.C,
                "-lang=c++": Language.CXX,
                "-lang=c99": Language.C,
                "-lang=ec++": Language.CXX,
                "-lang=objc": Language.OBJECTIVE_C,
            },
        ),
        FlagSet(id="mwcc_char_signedness", flags=["-char signed", "-char unsigned"]),
        Checkbox(id="mwcc_cpp_exceptions_off", flag="-Cpp_exceptions off"),
        FlagSet(id="mwcc_enum_size", flags=["-enum int", "-enum min"]),
        Checkbox(id="mwcc_rtti_off", flag="-RTTI off"),
        Checkbox(id="mwcc_line_numbers_on", flag="-sym on"),
    ],
)

MWCC_NDS_ARM9_FLAGS = FlagClass(
    name="mwcc-nds-arm9",
    flags=[
        FlagSet(
            id="mwcc_floating_point",
            flags=[
                "-fp soft",
                "-fp vfpv1",
                "-fp vfpv2",
            ],
        ),
        Checkbox(id="mwcc_rostr", flag="-rostr"),
        Checkbox(id="mwcc_enc_sjis", flag="-enc SJIS"),
    ],
    parent=COMMON_MWCC_FLAGS,
)
MWCC_PS2_FLAGS = FlagClass(
    name="mwcc-ps2",
    flags=[
        FlagSet(id="mwcc_floating_point", flags=["-fp off", "-fp single"]),
    ],
    parent=COMMON_MWCC_FLAGS,
)
MWCC_PSP_FLAGS = FlagClass(
    name="mwcc-psp",
    flags=[
        FlagSet(id="mwcc_floating_point", flags=["-fp off", "-fp single"]),
    ],
    parent=COMMON_MWCC_FLAGS,
)
MWCC_WII_GC_FLAGS = FlagClass(
    name="mwcc-wii-gc",
    flags=[
        FlagSet(
            id="mwcc_floating_point",
            flags=[
                "-fp off",
                "-fp soft",
                "-fp hard",
                "-fp fmadd",
                "-fp efpu",
                "-fp dpfp",
            ],
        ),
        Checkbox(id="mwcc_rostr", flag="-rostr"),
        Checkbox(id="mwcc_enc_sjis", flag="-enc SJIS"),
        Checkbox(id="mwcc_fp_contract_on", flag="-fp_contract on"),
        Checkbox(id="mwcc_use_lmw_stmw_on", flag="-use_lmw_stmw on"),
    ],
    parent=COMMON_MWCC_FLAGS,
)
COMMON_GCC_PS1_FLAGS = FlagClass(
    name="gcc-ps1",
    flags=[
        FlagSet(id="psyq_opt_level", flags=["-O0", "-O1", "-O2", "-O3", "-Os"]),
        FlagSet(id="gcc_debug_level", flags=["-g0", "-g1", "-g2", "-g3"]),
        FlagSet(id="gcc_char_type", flags=["-fsigned-char", "-funsigned-char"]),
        FlagSet(id="sdata_limit", flags=["-G0", "-G4", "-G8"]),
        FlagSet(id="endianness", flags=["-mel", "-meb"]),
    ],
)

GCC_PS2_FLAGS = FlagClass(
    name="gcc-ps2",
    flags=[
        LanguageFlagSet(
            id="gcc_source_language",
            flags={
                "-x c": Language.C,
                "-x c++": Language.CXX,
            },
        ),
    ],
    parent=COMMON_GCC_FLAGS,
)
COMMON_GCC_SATURN_FLAGS = FlagClass(
    name="gcc-saturn",
    flags=[
        FlagSet(id="gcc_opt_level", flags=["-O0", "-O1", "-O2", "-O3"]),
        FlagSet(id="gcc_cpu", flags=["-m1", "-m2", "-m2e", "-m3", "-m4"]),
    ],
)

GCC_GC_FLAGS = FlagClass(
    name="gcc-gc",
    flags=[
        LanguageFlagSet(
            id="gcc_source_language",
            flags={
                "-x c": Language.C,
                "-x c++": Language.CXX,
            },
        ),
    ],
    parent=COMMON_GCC_FLAGS,
)
COMMON_GHS_FLAGS = FlagClass(
    name="ghs",
    flags=[
        FlagSet(id="ghs_c_dialect", flags=["-c99", "-C99", "-ANSI", "-ansi", "-gcc"]),
        FlagSet(
            id="ghs_opt_level",
            flags=["-Ospeed", "-Osize", "-Ogeneral", "-Odebug", "-Omoredebug"],
        ),
        FlagSet(id="ghs_rtti_mode", flags=["--rtti", "--no_rtti"]),
        FlagSet(id="ghs_exceptions_mode", flags=["--exceptions", "--no_exceptions"]),
        FlagSet(id="ghs_ansi_alias_mode", flags=["-ansi_alias", "-no_ansi_alias"]),
        FlagSet(
            id="ghs_inlining_mode",
            flags=["--max_inlining", "--inlining", "--no_inlining"],
        ),
        LanguageFlagSet(id="ghs_source_language", flags={"--g++": Language.CXX}),
        Checkbox("ghs_enable_noinline", "--enable_noinline"),
        Checkbox("ghs_link_once_templates", "--link_once_templates"),
        Checkbox("ghs_only_explicit_reg_use", "-only_explicit_reg_use"),
    ],
)

COMMON_MSVC_FLAGS = FlagClass(
    name="msvc",
    flags=[
        FlagSet(
            id="msvc_opt_level", flags=["/Od", "/O1", "/O2", "/Os", "/Ot", "/Og", "/Ox"]
        ),
        FlagSet(id="msvc_codegen", flags=["/GB", "/G3", "/G4", "/G5", "/G6"]),
        FlagSet(id="msvc_fp", flags=["/fp:precise", "/fp:strict", "/fp:fast"]),
        FlagSet(id="msvc_rtlib", flags=["/ML", "/MT", "/MD", "/MLd", "/MTd", "/MDd"]),
        FlagSet(id="msvc_inline", flags=["/Ob0", "/Ob1", "/Ob2"]),
        FlagSet(id="msvc_alignment", flags=["/Zp1", "/Zp2", "/Zp4", "/Zp8", "/Zp16"]),
        FlagSet(id="msvc_callconv", flags=["/Gd", "/Gr", "/Gz"]),
        LanguageFlagSet(id="msvc_source_language", flags={"/TP": Language.CXX}),
        Checkbox("msvc_use_rtti", "/GR"),
        Checkbox("msvc_use_ehsc", "/GX"),
        Checkbox("msvc_disable_stack_checking", "/Gs"),
        Checkbox("msvc_disable_buffer_security_checks", "/GS-"),
        Checkbox("msvc_runtime_debug_checks", "/GZ"),
    ],
)

# icc accepts the MSVC flags in /Qvc6 mode (always on, see icl.cfg) plus its own
COMMON_ICC_FLAGS: FlagClass = FlagClass(
    name="icc",
    flags=[
        FlagSet(id="icc_target_cpu", flags=["/Qxi", "/QxM", "/QxK", "/QxW"]),
        FlagSet(id="icc_dispatch_cpu", flags=["/Qaxi", "/QaxM", "/QaxK", "/QaxW"]),
        FlagSet(id="icc_fp_precision", flags=["/Qpc32", "/Qpc64", "/Qpc80"]),
        FlagSet(id="icc_aliasing", flags=["/Oa", "/Ow"]),
        Checkbox("icc_interprocedural", "/Qip"),
        Checkbox("icc_interprocedural_all", "/Qipo"),
        Checkbox("icc_disable_unroll", "/Qunroll0"),
        Checkbox("icc_fp_precise", "/Qprec"),
        Checkbox("icc_fp_precise_divide", "/Qprec_div"),
        Checkbox("icc_fp_consistency", "/Op"),
        Checkbox("icc_fast_float_to_int", "/Qrcd"),
        Checkbox("icc_long_double", "/Qlong_double"),
        Checkbox("icc_restrict", "/Qrestrict"),
        Checkbox("icc_stack_frame_align", "/Qsfalign"),
        Checkbox("icc_nobss_init", "/Qnobss_init"),
        Checkbox("icc_strip_options", "/Qsox"),
    ],
    parent=COMMON_MSVC_FLAGS,
)

COMMON_WATCOM_FLAGS = FlagClass(
    name="watcom",
    flags=[
        FlagSet(
            id="watcom_codegen",
            flags=[
                "-0",
                "-1",
                "-2",
                "-3r",
                "-3s",
                "-4r",
                "-4s",
                "-5r",
                "-5s",
                "-6r",
                "-6s",
            ],
        ),
        FlagSet(id="watcom_packing", flags=["-zp1", "-zp2", "-zp4", "-zp8"]),
        FlagSet(id="watcom_platform", flags=["-bt=nt", "-bt=dos"]),
        Checkbox("watcom_disable_opt", "-od"),
        Checkbox("watcom_favour_space", "-os"),
        Checkbox("watcom_favour_perf", "-ot"),
        Checkbox("watcom_stack_frames", "-of+"),
        Checkbox("watcom_instr_sched", "-or"),
        Checkbox("watcom_inline_lib", "-oi"),
        Checkbox("watcom_inline_fpu", "-om"),
        Checkbox("watcom_loop_opt", "-ol"),
        Checkbox("watcom_fpu_recip", "-on"),
        Checkbox("watcom_fpu_result", "-op"),
        Checkbox("watcom_nostackchk", "-s"),
        Checkbox("watcom_signedchar", "-j"),
        Checkbox("watcom_fpu", "-fpi87"),
    ],
)

COMMON_MSDOS_DIFF_FLAGS = FlagClass(
    name="msdos",
    flags=[Checkbox("diff_reloc", "--reloc")],
    parent=COMMON_DIFF_FLAGS,
)

COMMON_BORLAND_FLAGS = FlagClass(name="borland", flags=[])


OTHER_FLAGS = FlagClass(name="other", flags=[])
MICROSOFT_C_FLAGS = FlagClass(name="microsoft-c", flags=[])


def _flag_classes_to_json(
    flag_classes: Iterable[FlagClass],
) -> dict[str, dict[str, object]]:
    required_classes: dict[int, FlagClass] = {}
    for initial_class in flag_classes:
        flag_class: FlagClass | None = initial_class
        lineage: set[int] = set()
        while flag_class is not None:
            identity = id(flag_class)
            if identity in lineage:
                raise ValueError("Cyclic flag class inheritance")
            lineage.add(identity)
            required_classes[identity] = flag_class
            flag_class = flag_class.parent

    ordered_classes = sorted(required_classes.values(), key=lambda value: value.name)
    return {flag_class.name: flag_class.to_json() for flag_class in ordered_classes}


def compiler_flag_classes_to_json(
    flag_classes: Iterable[FlagClass],
) -> dict[str, dict[str, object]]:
    return _flag_classes_to_json(flag_classes)


def diff_flag_classes_to_json(
    flag_classes: Iterable[FlagClass],
) -> dict[str, dict[str, object]]:
    return _flag_classes_to_json(flag_classes)
