"""A bounded interpreter for the portable part of exteraGram's send hook.
No Python imports, exec, eval, dynamic dispatch to arbitrary attributes, or I/O.
"""

import ast
import re
from types import SimpleNamespace

from transport import Notice


class Return(Exception):
    pass


def require(ok):
    if not ok:
        raise Notice("Плагин использует неподдерживаемые возможности SDK.")


class Plugin:
    def __init__(self, source, settings=None):
        require(isinstance(source, str) and 0 < len(source) <= 32768)
        try:
            tree = ast.parse(source)
            require(sum(1 for _ in ast.walk(tree)) <= 800)
            self.meta = {}
            self.settings = settings or {}
            self.priority = 0
            self.fields = []
            self.registered = False
            self.methods = {}
            for item in tree.body:
                if isinstance(item, ast.ImportFrom):
                    require(item.module in ("base_plugin", "ui.settings"))
                    require(
                        all(
                            a.name
                            in ("BasePlugin", "HookStrategy", "HookResult", "Input", "Switch")
                            and not a.asname
                            for a in item.names
                        )
                    )
                elif isinstance(item, ast.Assign):
                    name = item.targets[0].id
                    value = ast.literal_eval(item.value)
                    require(isinstance(value, str))
                    self.meta[name.strip("_")] = value[:240]
                elif isinstance(item, ast.ClassDef):
                    require(not self.methods and item.bases[0].id == "BasePlugin")
                    for fn in item.body:
                        require(
                            isinstance(fn, ast.FunctionDef)
                            and fn.name
                            in (
                                "on_plugin_load",
                                "on_plugin_unload",
                                "on_send_message_hook",
                                "create_settings",
                            )
                        )
                        self.methods[fn.name] = fn
                else:
                    require(isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant))
            require(re.fullmatch("[a-zA-Z0-9_-]{1,60}", self.meta["id"]) and self.meta["name"])
            require("on_send_message_hook" in self.methods)
            self.run("on_plugin_load")
            require(self.registered)
            self.fields = self.run("create_settings") or []
            require(isinstance(self.fields, list) and len(self.fields) <= 15)
            for field in self.fields:
                require(isinstance(field, dict) and isinstance(field.get("text"), str))
                require(re.fullmatch("[a-zA-Z0-9_-]{1,60}", field["key"]))
                self.settings.setdefault(field["key"], field.get("default", ""))
            self.transform("Preview", 1)
        except Notice:
            raise
        except Exception:
            raise Notice("Файл не соответствует поддерживаемому формату .plugin.") from None

    def run(self, method, *args):
        if method not in self.methods:
            return
        fn = self.methods[method]
        self.env = dict(zip([x.arg for x in fn.args.args][1:], args, strict=True))
        self.remaining = 800
        try:
            self.block(fn.body)
        except Return as result:
            return result.args[0]
        finally:
            self.env.clear()

    def block(self, statements):
        for node in statements:
            if isinstance(node, ast.Return):
                raise Return(self.expr(node.value) if node.value else None)
            if isinstance(node, ast.If):
                self.block(node.body if self.expr(node.test) else node.orelse)
            elif isinstance(node, ast.Assign):
                target = node.targets[0]
                value = self.expr(node.value)
                if isinstance(target, ast.Name):
                    self.env[target.id] = value
                else:
                    params = self.expr(target.value)
                    require(isinstance(params, SimpleNamespace) and target.attr == "message")
                    require(isinstance(value, str))
                    params.message = value
            elif isinstance(node, ast.Expr):
                self.expr(node.value)
            else:
                require(isinstance(node, ast.Pass))

    def expr(self, node):
        self.remaining -= 1
        require(self.remaining >= 0)
        value = self._expr(node)
        if isinstance(value, str):
            require(len(value) <= 8192)
        return value

    def _expr(self, n):
        if isinstance(n, ast.Constant):
            require(type(n.value) in (str, int, bool, type(None)))
            return n.value
        if isinstance(n, ast.Name):
            return self.env[n.id]
        if isinstance(n, ast.List):
            return [self.expr(e) for e in n.elts]
        if isinstance(n, ast.JoinedStr):
            return "".join(self.expr(e) for e in n.values)
        if isinstance(n, ast.FormattedValue):
            value = self.expr(n.value)
            require(type(value) in (int, str, bool))
            return str(value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not self.expr(n.operand)
        if isinstance(n, ast.BoolOp):
            for e in n.values:
                value = self.expr(e)
                if bool(value) == isinstance(n.op, ast.Or):
                    break
            return value
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            a, b = self.expr(n.left), self.expr(n.comparators[0])
            require(
                type(a) in (int, str, bool, type(None)) and type(b) in (int, str, bool, type(None))
            )
            if isinstance(n.ops[0], ast.Eq):
                return a == b
            if isinstance(n.ops[0], ast.NotEq):
                return a != b
            if isinstance(n.ops[0], ast.In):
                return a in b
            if isinstance(n.ops[0], ast.NotIn):
                return a not in b
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            a, b = self.expr(n.left), self.expr(n.right)
            require(isinstance(a, str) and isinstance(b, str))
            return a + b
        if isinstance(n, ast.Attribute):
            if isinstance(n.value, ast.Name) and n.value.id == "HookStrategy":
                require(n.attr in ("CANCEL", "DEFAULT", "MODIFY", "MODIFY_FINAL"))
                return n.attr
            obj = self.expr(n.value)
            require(isinstance(obj, SimpleNamespace) and n.attr in ("message", "peer"))
            return obj.message if n.attr == "message" else obj.peer
        if isinstance(n, ast.Call):
            args = [self.expr(x) for x in n.args]
            kwargs = {x.arg: self.expr(x.value) for x in n.keywords}
            if isinstance(n.func, ast.Name):
                if n.func.id == "HookResult":
                    return kwargs.get("strategy", args[0] if args else "DEFAULT")
                if n.func.id in ("Input", "Switch"):
                    require(all(type(v) in (str, bool) for v in kwargs.values()))
                    return dict(kwargs, kind=n.func.id)
                if n.func.id == "len" and isinstance(args[0], str):
                    return len(args[0])
            if isinstance(n.func, ast.Attribute):
                name = n.func.attr
                if isinstance(n.func.value, ast.Name) and n.func.value.id == "self":
                    if name == "add_on_send_message_hook":
                        self.registered = True
                        self.priority = int(kwargs.get("priority", args[0] if args else 0))
                        return
                    if name == "get_setting":
                        return self.settings.get(
                            args[0], args[1] if len(args) > 1 else kwargs.get("default")
                        )
                text = self.expr(n.func.value)
                require(isinstance(text, str) and all(isinstance(a, str) for a in args))
                require(
                    name
                    in (
                        "lower",
                        "upper",
                        "strip",
                        "lstrip",
                        "rstrip",
                        "replace",
                        "startswith",
                        "endswith",
                        "capitalize",
                        "removeprefix",
                        "removesuffix",
                        "title",
                    )
                )
                if name == "replace":
                    require(
                        len(args) == 2
                        and len(text) + text.count(args[0]) * (len(args[1]) - len(args[0])) <= 8192
                    )
                return getattr(text, name)(*args)
        require(False)

    def transform(self, message, peer):
        params = SimpleNamespace(message=message, peer=peer)
        strategy = self.run("on_send_message_hook", 0, params)
        if strategy == "CANCEL":
            return None, True
        if strategy in ("MODIFY", "MODIFY_FINAL"):
            return params.message, strategy == "MODIFY_FINAL"
        return message, False


def apply_hooks(plugins, text, peer):
    for plugin in sorted(plugins, key=lambda p: p.priority, reverse=True):
        try:
            text, stop = plugin.transform(text, peer)
        except Exception:
            raise Notice("Сбой плагина «" + plugin.meta["name"] + "». Отправка отменена.") from None
        if text is None:
            raise Notice("Отправку отменил плагин «" + plugin.meta["name"] + "».")
        if stop:
            break
    return text
