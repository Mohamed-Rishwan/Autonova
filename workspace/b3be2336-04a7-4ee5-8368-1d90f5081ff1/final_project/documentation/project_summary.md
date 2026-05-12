PolyglotBench is a zero-dependency, language-agnostic performance-testing harness written in Python.  
It compiles and executes small algorithmic kernels written in C, Java, and JavaScript, measures their runtime, and reports comparative metrics through a lightweight pip-installable CLI.  
The codebase is split into language-specific subdirectories (`c/`, `java/`, `js/`) that expose a uniform interface; the Python driver spawns subprocesses, collects timings, and renders results.  

Install with `pip install .` and run `polyglotbench --help` to list available benchmarks.