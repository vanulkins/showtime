"""Read typed declarations from reviewed Objective-C headers using the toolchain's libclang."""

import ctypes as c
import subprocess
from pathlib import Path


class _String(c.Structure):
    _fields_ = [("data", c.c_void_p), ("flags", c.c_uint)]


class _Cursor(c.Structure):
    _fields_ = [("kind", c.c_int), ("xdata", c.c_int), ("data", c.c_void_p * 3)]


class _Location(c.Structure):
    _fields_ = [("data", c.c_void_p * 2), ("offset", c.c_uint)]


class _Type(c.Structure):
    _fields_ = [("kind", c.c_int), ("data", c.c_void_p * 2)]


_PTR = c.c_void_p
_VISITOR = c.CFUNCTYPE(c.c_uint, _Cursor, _Cursor, _PTR)


class Reader:
    def __init__(self, swift):
        path = swift / "lib/libclang.so"
        if not path.is_file():
            raise ValueError(f"Clang indexing needs {path}")
        self.resource = subprocess.check_output(
            [str(swift / "bin/clang"), "-print-resource-dir"], text=True
        ).strip()
        self.lib = c.CDLL(str(path))

        def method(name, result, *args):
            fn = getattr(self.lib, "clang_" + name)
            fn.argtypes = list(args)
            fn.restype = result
            setattr(self, name, fn)

        method("getCString", c.c_char_p, _String)
        method("disposeString", None, _String)
        method("createIndex", _PTR, c.c_int, c.c_int)
        method("disposeIndex", None, _PTR)
        method(
            "parseTranslationUnit",
            _PTR,
            _PTR,
            c.c_char_p,
            c.POINTER(c.c_char_p),
            c.c_int,
            _PTR,
            c.c_uint,
            c.c_uint,
        )
        method("disposeTranslationUnit", None, _PTR)
        method("getTranslationUnitCursor", _Cursor, _PTR)
        method("visitChildren", c.c_uint, _Cursor, _VISITOR, _PTR)
        method("getCursorSpelling", _String, _Cursor)
        method("getCursorLocation", _Location, _Cursor)
        method(
            "getExpansionLocation", None, _Location, c.POINTER(_PTR), _PTR, _PTR, _PTR
        )
        method("getFileName", _String, _PTR)
        method("getCursorResultType", _Type, _Cursor)
        method("getCursorType", _Type, _Cursor)
        method("getTypedefDeclUnderlyingType", _Type, _Cursor)
        method("getEnumConstantDeclValue", c.c_longlong, _Cursor)
        method("getEnumDeclIntegerType", _Type, _Cursor)
        method("Type_getSizeOf",c.c_longlong,_Type)
        method("Type_getAlignOf",c.c_longlong,_Type)
        method("Cursor_getOffsetOfField",c.c_longlong,_Cursor)
        method("Cursor_isBitField",c.c_uint,_Cursor)
        method("Cursor_getObjCPropertyGetterName", _String, _Cursor)
        method("Cursor_getObjCPropertySetterName", _String, _Cursor)
        method("getTypeSpelling", _String, _Type)
        method("Type_getNullability", c.c_int, _Type)
        method("Cursor_getNumArguments", c.c_int, _Cursor)
        method("Cursor_getArgument", _Cursor, _Cursor, c.c_uint)
        method("Cursor_isVariadic", c.c_uint, _Cursor)
        method("Cursor_getObjCPropertyAttributes", c.c_uint, _Cursor, c.c_uint)
        method("getNumDiagnostics", c.c_uint, _PTR)
        method("getDiagnostic", _PTR, _PTR, c.c_uint)
        method("getDiagnosticSeverity", c.c_uint, _PTR)
        method("getDiagnosticSpelling", _String, _PTR)
        method("disposeDiagnostic", None, _PTR)

    def decode(self, token):
        try:
            return (self.getCString(token) or b"").decode("utf-8", "replace")
        finally:
            self.disposeString(token)

    def file(self, cursor):
        handle = _PTR()
        self.getExpansionLocation(
            self.getCursorLocation(cursor), c.byref(handle), None, None, None
        )
        return self.decode(self.getFileName(handle)) if handle.value else None

    def type_name(self, t):
        text = self.decode(self.getTypeSpelling(t))
        if self.Type_getNullability(t) == 1 and "_Nullable" not in text:
            return text + " _Nullable"
        return text

    def scan(self, source, flags, headers):
        """Keep API declarations from the requested headers, excluding system declarations."""
        paths = {str(p.resolve()): p for p in headers}
        accepted = {str(p): p for p in headers}
        accepted.update(paths)
        index = self.createIndex(0, 0)
        if not index:
            raise ValueError("Cannot initialize the Clang source reader")
        tu = None
        records = []
        pending = []
        category = {}
        interface = {}

        def accept(cursor, parent, _):
            if cursor.kind == 40 and parent.kind == 11 and interface:
                interface["current"]["superclass"] = self.decode(
                    self.getCursorSpelling(cursor)
                )
                return 1
            if cursor.kind == 42 and parent.kind == 12:
                category["receiver"] = self.decode(self.getCursorSpelling(cursor))
                return 1
            if cursor.kind not in (2, 5, 6, 7, 8, 11, 12, 13, 14, 16, 17, 20):
                return 1
            where = self.file(cursor)
            if not where:
                return 1
            if where not in accepted:
                if Path(where).name not in names:
                    return 1
                accepted[where] = paths.get(str(Path(where).resolve()))
            if not accepted.get(where):
                return 1
            out = {
                "name": self.decode(self.getCursorSpelling(cursor)),
                "header": str(accepted[where]),
                "kind": cursor.kind,
            }
            if cursor.kind == 8:
                offset=c.c_uint()
                self.getExpansionLocation(self.getCursorLocation(cursor),None,None,None,c.byref(offset))
                out["offset"]=offset.value
            if cursor.kind in (8, 16, 17):
                n = self.Cursor_getNumArguments(cursor)
                if self.Cursor_isVariadic(cursor) or n < 0:
                    return 1
                out["result"] = self.type_name(self.getCursorResultType(cursor))
                out["args"] = [
                    self.type_name(
                        self.getCursorType(self.Cursor_getArgument(cursor, i))
                    )
                    for i in range(n)
                ]
            if cursor.kind == 20:
                out["underlying"] = self.type_name(
                    self.getTypedefDeclUnderlyingType(cursor)
                )
            if cursor.kind in (2,6):
                fieldType=self.getCursorType(cursor)
                out.update(size=self.Type_getSizeOf(fieldType),alignment=self.Type_getAlignOf(fieldType))
                if cursor.kind==6:
                    out.update(type=self.type_name(fieldType),bitOffset=self.Cursor_getOffsetOfField(cursor),bitField=bool(self.Cursor_isBitField(cursor)))
            if cursor.kind == 5:
                out["integer"] = self.type_name(self.getEnumDeclIntegerType(cursor))
            if cursor.kind == 7:
                out["value"] = self.getEnumConstantDeclValue(cursor)
            if cursor.kind == 11:
                interface["current"] = out
            if cursor.kind == 12:
                category.clear()
            if parent.kind == 12:
                out.update(category)
            if cursor.kind in (6, 7, 14, 16, 17):
                out["parent"] = self.decode(self.getCursorSpelling(parent))
            if cursor.kind == 14:
                out["type"] = self.type_name(self.getCursorType(cursor))
                attrs = self.Cursor_getObjCPropertyAttributes(cursor, 0)
                out["readonly"] = bool(attrs & 1)
                out["class"] = bool(attrs & 0x1000)
                out["getter"] = self.decode(
                    self.Cursor_getObjCPropertyGetterName(cursor)
                )
                out["setter"] = self.decode(
                    self.Cursor_getObjCPropertySetterName(cursor)
                )
            records.append(out)
            return 2 if cursor.kind in (2, 5, 11, 12, 13) else 1

        @_VISITOR
        def visitor(cursor, parent, client):
            try:
                return accept(cursor, parent, client)
            except Exception as exc:  # noqa: BLE001 - rethrow after crossing the C callback boundary
                pending.append(exc)
                return 0

        names = {p.name for p in headers}
        try:
            args = [s.encode() for s in flags if s not in ("-shared", "-fPIC")]
            args.append(("-resource-dir=" + self.resource).encode())
            pointers = (c.c_char_p * len(args))(*args)
            # Skip function bodies and retain nullability attributes.
            tu = self.parseTranslationUnit(
                index, str(source).encode(), pointers, len(args), None, 0, 64 | 0x1000
            )
            if not tu:
                raise ValueError("Could not parse Objective-C imports")
            diagnostics = []
            for i in range(self.getNumDiagnostics(tu)):
                d = self.getDiagnostic(tu, i)
                try:
                    if self.getDiagnosticSeverity(d) >= 3:
                        diagnostics.append(self.decode(self.getDiagnosticSpelling(d)))
                finally:
                    self.disposeDiagnostic(d)
            if diagnostics:
                raise ValueError("Clang header import: " + " / ".join(diagnostics[:6]))
            self.visitChildren(self.getTranslationUnitCursor(tu), visitor, None)
            if pending:
                raise pending[0]
            return records
        finally:
            if tu:
                self.disposeTranslationUnit(tu)
            self.disposeIndex(index)
