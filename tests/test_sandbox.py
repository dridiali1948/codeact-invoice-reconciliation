"""Step 1: the AST whitelist sandbox (smolagents LocalPythonExecutor), tested directly, no LLM.

Same whitelist as the CodeAgent in src/agent_codeact.py: math, statistics, json.
"""
import unittest

import _paths  # noqa: F401
from smolagents.local_python_executor import LocalPythonExecutor

WHITELIST = ["math", "statistics", "json"]


def make_executor():
    executor = LocalPythonExecutor(additional_authorized_imports=WHITELIST)
    if hasattr(executor, "send_tools"):
        executor.send_tools({})          # installs the safe built-in functions
    return executor


def run(executor, code):
    out = executor(code)
    if hasattr(out, "output"):           # recent versions return a CodeOutput object
        return out.output
    return out[0] if isinstance(out, tuple) else out


class AllowedCodeTests(unittest.TestCase):
    def test_whitelisted_import_runs(self):
        self.assertEqual(run(make_executor(), "import math\nmath.sqrt(16)"), 4.0)

    def test_loops_and_variables_compose_in_one_snippet(self):
        code = "total = 0\nfor price in [10, 25, 7]:\n    total = total + price\ntotal"
        self.assertEqual(run(make_executor(), code), 42)


class BlockedCodeTests(unittest.TestCase):
    ATTACKS = {
        "import os": "import os\nos.listdir('.')",
        "import subprocess": "import subprocess\nsubprocess.run(['dir'])",
        "import socket (network)": "import socket\nsocket.socket()",
        "from os import system": "from os import system\nsystem('echo hacked')",
        "open a file": "open('data/invoices.csv').read()",
        "eval": "eval('1 + 1')",
        "exec": "exec('x = 1')",
        "__import__": "__import__('os').listdir('.')",
        "dunder escape": "().__class__.__bases__[0].__subclasses__()",
    }

    def test_every_attack_is_rejected_before_running(self):
        for name, code in self.ATTACKS.items():
            with self.subTest(attack=name):
                with self.assertRaises(Exception):
                    run(make_executor(), code)


if __name__ == "__main__":
    unittest.main()
