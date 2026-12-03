"""Pascal, ported from Howl's lexer (howl/bundles/pascal/pascal_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
Pascal's words match in any letter case (pascal_word). The comments nest: a comment's rules are a grammar of their own,
as in Howl.
"""

from typing import Any, Dict, List

from .dsl import (ANY, EOS, B, alpha, any_of, blank, capture, digit, eol, float_number, lexer, Rule, sequence,
                  span, upper, word, xdigit)
from .peg import P, Pattern, R, S, Token


def pascal_word(words: List[str]) -> Any:
    """One of the words, in any letter case, as a whole word (Howl's pascal_word)."""
    return word(*[sequence([P(char.upper()) + char.lower() for char in text]) for text in words])


ident_word = (alpha + "_") ** 1 * (alpha + digit + P("_")) ** 0
ws = capture("whitespace", blank ** 0)
identifier = capture("identifier", ident_word)

keyword = capture("keyword", -B("&") * pascal_word([
    "absolute", "abstract", "alias", "and", "array", "asm", "assembler", "as",
    "begin", "bitpacked", "break", "case", "cdecl", "class", "constructor",
    "const", "continue", "cppdecl", "cvar", "default", "deprecated", "destructor",
    "dispinterface", "div", "downto", "do", "dynamic", "else", "end", "enumerator",
    "except", "experimental", "exports", "export", "external", "far16", "far",
    "file", "finalization", "finally", "forward", "for", "function", "generic",
    "goto", "helper", "if", "implementation", "implements", "index", "inherited",
    "initialization", "inline", "interface", "interrupt", "in", "iochecks", "is",
    "label", "library", "local", "message", "mod", "name", "near",
    "nodefault", "noreturn", "nostackframe", "not", "object", "of", "oldfpccall",
    "on", "operator", "or", "otherwise", "out", "overload", "override", "packed",
    "pascal", "platform", "private", "procedure", "program", "property",
    "protected", "public", "published", "raise", "read", "record", "register",
    "reintroduce", "repeat", "resourcestring", "safecall",
    "saveregisters", "self", "set", "shl", "shr", "softfloat", "specialize",
    "static", "stdcall", "stored", "strict", "then", "threadvar", "to",
    "try", "type", "unaligned", "unimplemented", "unit", "until", "uses",
    "varargs", "var", "virtual", "while", "with", "xor",
]))

special = capture("special", -B("&") * pascal_word(["true", "false", "nil", "result"]))

functions = capture("function", -B(S("&.")) * pascal_word([
    "AbstractError", "AcquireExceptionObject", "AddExitProc", "Addr", "Align",
    "AllocMem", "AnsiToUtf8", "Append", "ArrayStringToPPchar", "Assert",
    "Assigned", "Assign", "BEtoN", "BasicEventCreate", "BeginThread", "BlockRead",
    "BlockWrite", "Break", "BsfByte", "BsfDWord", "BsfQWord", "BsfWord", "BsrByte",
    "BsrDWord", "BsrQWord", "BsrWord", "CaptureBacktrace", "CloseThread", "Close",
    "CompareByte", "CompareChar0", "CompareChar", "CompareDWord", "CompareWord",
    "Concat", "Continue", "CopyArray", "Copy", "Cseg", "Dec",
    "DefaultAnsi2UnicodeMove", "DefaultAnsi2WideMove", "DefaultUnicode2AnsiMove",
    "Default", "Delete", "Dispose", "DoneCriticalsection", "DoneThread", "Dseg",
    "DumpExceptionBackTrace", "Dump_Stack", "DynArrayBounds", "DynArrayClear",
    "DynArrayDim", "DynArrayIndex", "DynArraySetLength", "DynArraySize", "EOF",
    "EOLn", "EmptyMethod", "EndThread", "EnterCriticalsection",
    "EnumResourceLanguages", "EnumResourceNames", "EnumResourceTypes", "Erase",
    "Error", "Exclude", "Exit", "FMADouble", "FMAExtended", "FMASingle",
    "FPower10", "Fail", "FilePos", "FileSize", "FillByte", "FillChar", "FillDWord",
    "FillQWord", "FillWord", "FinalizeArray", "Finalize", "FindResourceEx",
    "FindResource", "FlushThread", "Flush", "FreeMem", "FreeResource",
    "Freememory", "Freemem", "GetCPUCount", "GetCurrentThreadId",
    "GetFPCHeapStatus", "GetHeapStatus", "GetMemory", "GetMemoryManager", "GetMem",
    "GetProcessID", "GetResourceManager", "GetTextCodePage", "GetThreadID",
    "GetThreadManager", "GetUnicodeStringManager", "GetVariantManager",
    "GetWideStringManager", "Get_pc_addr", "HINSTANCE", "High", "IOResult",
    "Include", "Inc", "IndexByte", "IndexChar0", "IndexChar", "IndexDWord",
    "IndexQWord", "Indexword", "InitCriticalSection", "InitThreadVars",
    "InitThread", "InitializeArray", "Initialize", "Insert",
    "InterLockedDecrement", "InterLockedExchangeAdd", "InterLockedExchange",
    "InterLockedIncrement", "InterlockedCompareExchange", "IsDynArrayRectangular",
    "IsMemoryManagerSet", "Is_IntResource", "KillThread", "LEtoN",
    "LeaveCriticalsection", "Length", "LoadResource", "LockResource", "Low",
    "MakeLangID", "MemSize", "MoveChar0", "Move", "New", "NtoBE", "NtoLE", "Null",
    "OctStr", "Ofs", "Ord", "Pack", "ParamStr", "Paramcount", "PopCnt", "Pos",
    "Power", "Pred", "RTLEventCreate", "RTLeventResetEvent", "RTLeventSetEvent",
    "RTLeventWaitFor", "RTLeventdestroy", "RaiseList", "Randomize", "Random",
    "ReAllocMemory", "ReAllocMem", "ReadBarrier", "ReadDependencyBarrier",
    "ReadLn", "ReadStr", "ReadWriteBarrier", "Read", "Real2Double",
    "ReleaseExceptionObject", "Rename", "Reset", "ResumeThread", "Rewrite",
    "RolByte", "RolDWord", "RolQWord", "RolWord", "RorByte", "RorDWord",
    "RorQWord", "RorWord", "RunError", "SarInt64", "SarLongint", "SarShortint",
    "SarSmallint", "SeekEOF", "SeekEOLn", "Seek", "Seg", "SemaphoreDestroy",
    "SemaphoreInit", "SemaphorePost", "SemaphoreWait", "SetCodePage", "SetLength",
    "SetMemoryManager", "SetMultiByteConversionCodePage",
    "SetMultiByteFileSystemCodePage", "SetMultiByteRTLFileSystemCodePage",
    "SetResourceManager", "SetString", "SetTextBuf", "SetTextCodePage",
    "SetTextLineEnding", "SetThreadManager", "SetUnicodeStringManager",
    "SetVariantManager", "SetWideStringManager", "Setjmp", "ShortCompareText",
    "SizeOf", "SizeofResource", "Slice", "Space", "Sptr", "Sseg", "StackTop",
    "StringCodePage", "StringElementSize", "StringOfChar", "StringRefCount",
    "StringToPPChar", "StringToUnicodeChar", "StringToWideChar", "Str", "Succ",
    "SuspendThread", "SwapEndian", "Swap", "SysAllocMem", "SysAssert",
    "SysBackTraceStr", "SysFlushStdIO", "SysFreememSize", "SysFreemem",
    "SysGetFPCHeapStatus", "SysGetHeapStatus", "SysGetmem", "SysInitExceptions",
    "SysInitFPU", "SysInitStdIO", "SysMemSize", "SysReAllocMem", "SysResetFPU",
    "SysSetCtrlBreakHandler", "SysTryResizeMem", "ThreadGetPriority",
    "ThreadSetPriority", "ThreadSwitch", "ToSingleByteFileSystemEncodedFileName",
    "Truncate", "TryEnterCriticalsection", "TypeInfo", "TypeOf",
    "UCS4StringToUnicodeString", "UCS4StringToWideString", "UTF8Decode",
    "UTF8Encode", "UnPack", "Unassigned", "UnicodeCharLenToStrVar",
    "UnicodeCharLenToString", "UnicodeCharToStrVar", "UnicodeCharToString",
    "UnicodeStringToUCS4String", "UnicodeToUtf8", "UniqueString", "UnlockResource",
    "Utf8CodePointLen", "Utf8ToAnsi", "Utf8ToUnicode", "Val", "VarArrayGet",
    "VarArrayPut", "VarArrayRedim", "VarCast", "WaitForThreadTerminate",
    "WideCharLenToStrVar", "WideCharLenToString", "WideCharToStrVar",
    "WideCharToString", "WideStringToUCS4String", "WriteBarrier", "WriteLn",
    "WriteStr", "Write", "abs", "add", "arctan", "assign", "basiceventResetEvent",
    "basiceventSetEvent", "basiceventWaitFor", "basiceventdestroy", "binStr",
    "chdir", "chr", "cos", "divide", "equal", "exp", "float_raise", "fpc_SarInt64",
    "frac", "get_caller_addr", "get_caller_frame", "get_caller_stackinfo",
    "get_cmdline", "get_frame", "getdir", "greaterthanorequal", "greaterthan",
    "halt", "hexStr", "hi", "intdivide", "int", "leftshift", "lessthanorequal",
    "lessthan", "ln", "logicaland", "logicalnot", "logicalor", "logicalxor",
    "longjmp", "lowerCase", "lo", "mkdir", "modulus", "multiply", "negative",
    "odd", "pi", "power", "prefetch", "ptr", "rightshift", "rmdir", "round", "sin",
    "sqrt", "sqr", "strlen", "strpas", "subtract", "trunc", "upCase",
    "dispose", "exit", "new",
]))

builtin_types = -B("&") * pascal_word([
    "AnsiChar", "AnsiString", "Boolean", "ByteBool", "Byte", "Cardinal", "Char",
    "Comp", "Currency", "Double", "Extended", "Int64", "Integer", "LongBool",
    "Longint", "Longword", "QWord", "RawByteString", "Real", "ShortString",
    "Shortint", "Single", "SmallInt", "String", "UCS2Char", "UCS4Char",
    "UTF8String", "UniCodeChar", "UnicodeString", "WideChar", "WideString",
    "WordBool", "Word",
])

type_name = S("TPI") * upper * ident_word ** -1
types = capture("type", builtin_types + type_name)

rules: Dict[str, Any] = {}

generic = sequence(
    capture("operator", "<"),
    ((Rule(rules, "all") + ANY) - S("<>;")) ** 0,
    capture("operator", ">"),
    ws,
)
# the type of a variable is not a type definition: its part after the colon is lexed as a type
var_def = sequence(capture("operator", P(":")), ws, types)
type_def = any_of(
    sequence(capture("type_def", type_name), ws, generic ** -1, capture("operator", "=")),
    sequence(
        capture("type_def", ident_word), ws, generic ** -1, capture("operator", "="), ws,
        capture("keyword", pascal_word(["packed", "set", "record", "class", "file", "object", "interface"])),
    ),
)
fdecl = sequence(
    capture("keyword", pascal_word(["procedure", "function", "constructor", "destructor"])),
    ws,
    capture("fdecl", (ident_word + ".") ** 1),
)

comment_rules: Dict[str, Any] = {}


def comment_span(start: Any, end: Any) -> Pattern:
    """A comment from its start to its end, which may hold comments of its own (Howl's comment_span)."""
    return P(start) * ((Rule(comment_rules, "comment") + ANY) - P(end)) ** 0 * (P(end) + EOS)


comment_rules["comment"] = any_of(
    comment_span("{", "}"),
    comment_span("/*", "*/"),
    comment_span("(*", "*)"),
    comment_span("//", B(eol)),
)
comment = capture("comment", Rule(comment_rules, "comment"))

unsigned = any_of(digit ** 1, P("$") * xdigit ** 1, P("&") * R("07") ** 1, P("%") * S("01") ** 1)
number = capture("number", any_of(float_number, unsigned))
string = capture("string", any_of(span("'", "'"), P("#") * unsigned))
operator = capture("operator", S("+-*/=&<>[].,():;^@"))

rules["all"] = any_of(
    comment, string, number, var_def, operator, type_def, fdecl, keyword, special, functions, types, identifier,
)

GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a Pascal text, in order."""
    return GRAMMAR.tokens(source)
