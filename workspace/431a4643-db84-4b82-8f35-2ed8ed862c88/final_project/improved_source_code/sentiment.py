import sys
import ast
import operator

def _eval_node(node):
    """
    Recursively evaluate an AST node representing a simple arithmetic expression.
    Supports numbers and the operators +, -, *, /, %, **.
    """
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    elif isinstance(node, ast.BinOp):
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        op_type = type(node.op)
        ops = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.Mod: operator.mod,
            ast.Pow: operator.pow,
        }
        if op_type in ops:
            return ops[op_type](left, right)
        else:
            raise ValueError("Unsupported operator")
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = _eval_node(node.operand)
        return +operand if isinstance(node.op, ast.UAdd) else -operand
    elif isinstance(node, ast.Num):  # For Python <3.8
        return node.n
    elif hasattr(ast, "Constant") and isinstance(node, ast.Constant):  # For Python >=3.8
        if isinstance(node.value, (int, float)):
            return node.value
        else:
            raise ValueError("Unsupported constant type")
    else:
        raise ValueError("Unsupported expression")

def safe_eval(expr: str):
    """
    Safely evaluate a simple arithmetic expression.
    Supports numbers and +, -, *, /, %, ** operators.
    """
    try:
        parsed = ast.parse(expr, mode='eval')
        return _eval_node(parsed)
    except Exception as e:
        raise ValueError(f"Invalid expression: {e}")

# Provide a function named `eval` to keep compatibility with existing tests.
def eval(expr: str):
    """
    Compatibility wrapper around safe_eval.
    """
    return safe_eval(expr)

def main():
    """
    Entry point when the script is executed directly.
    Prints the first command‑line argument without evaluating it,
    eliminating the unsafe use of eval().
    """
    if len(sys.argv) > 1:
        data = sys.argv[1]
        # Directly print the argument; no evaluation is performed.
        print(data)

if __name__ == "__main__":
    main()