"""Restricted language runtime. Receives JSON only after OS resource limits apply."""
import ast
import builtins
import io
import json
import sys
try:
    import resource
except ImportError:
    resource=None

SAFE_METHODS = {"split", "splitlines", "strip", "lstrip", "rstrip", "lower", "upper", "casefold", "append", "extend", "insert", "pop", "remove", "clear", "copy", "sort", "reverse", "count", "index", "join", "startswith", "endswith", "replace", "get", "keys", "values", "items", "setdefault"}
ALLOWED_NODES = (ast.Module, ast.Attribute, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.If, ast.For, ast.While, ast.Break, ast.Continue, ast.Pass, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Call, ast.Name, ast.Load, ast.Store, ast.Constant, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice, ast.IfExp, ast.ListComp, ast.comprehension, ast.keyword, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift, ast.USub, ast.UAdd, ast.Invert, ast.Not, ast.And, ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.GeneratorExp, ast.DictComp, ast.SetComp, ast.JoinedStr, ast.FormattedValue, ast.Yield, ast.YieldFrom)
SAFE_BUILTINS = {name: getattr(builtins, name) for name in ("abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int", "len", "list", "map", "max", "min", "range", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip", "divmod")}

class Rejected(Exception): pass

class BoundedOutput(io.StringIO):
    def write(self,value):
        if self.tell()+len(value)>65536:raise MemoryError("Output limit exceeded")
        return super().write(value)

def validate(tree):
    nodes=list(ast.walk(tree))
    if len(nodes)>12000: raise Rejected("Program too complex")
    user_functions={node.name for node in nodes if isinstance(node,ast.FunctionDef)}
    for node in nodes:
        if not isinstance(node, ALLOWED_NODES): raise Rejected(f"Unsupported syntax: {type(node).__name__}")
        node_name = node.id if isinstance(node, ast.Name) else node.arg if isinstance(node, ast.arg) else None
        if node_name and node_name.startswith("_") and node_name not in {"_", "__name__"}: raise Rejected("Private and dunder names are forbidden")
        if isinstance(node, ast.FunctionDef) and node.name.startswith("_"): raise Rejected("Private function names are forbidden")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr not in SAFE_METHODS): raise Rejected(f"Attribute not allowed: {node.attr}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id not in SAFE_BUILTINS and node.func.id not in {"print", "input"} and node.func.id not in user_functions: raise Rejected(f"Call not allowed: {node.func.id}")
        if isinstance(node, ast.Pow) and isinstance(node, ast.Constant) and isinstance(node.value, int) and node.value>10000: raise Rejected("Exponent too large")

def main():
    try:
        payload=json.loads(sys.stdin.readline())
        tree=ast.parse(payload["source"],mode="exec");validate(tree)
        output=BoundedOutput(); lines=iter(payload["input"].splitlines())
        def safe_input(prompt=""):
            try:return next(lines)
            except StopIteration:raise EOFError("No more test input")
        env=dict(SAFE_BUILTINS);env.update({"__builtins__":{},"__name__":"__main__","print":lambda *a,**k: print(*a,file=output,**k),"input":safe_input})
        exec(compile(tree,"<submission>","exec"),env,env)
        sys.stdout.write(output.getvalue())
        if resource:
            peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            peak_kb=peak//1024 if sys.platform=="darwin" else peak
            sys.stderr.write(f"\n__JUDGE_MEMORY_KB__={peak_kb}\n")
    except SyntaxError as exc:
        sys.stderr.write(f"SyntaxError: {exc.msg} (line {exc.lineno}, column {exc.offset})")
        sys.exit(125)
    except Rejected as exc:
        sys.stderr.write(str(exc));sys.exit(125)
    except MemoryError:
        sys.stderr.write("Memory limit exceeded");sys.exit(124)
    except BaseException as exc:
        sys.stderr.write(f"{type(exc).__name__}: {exc}");sys.exit(1)

if __name__=="__main__":main()
