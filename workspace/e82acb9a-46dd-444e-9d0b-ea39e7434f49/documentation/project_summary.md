# Project Overview

This is a zero-dependency Python library that exposes a small, self-contained module (or collection of modules) installable via pip.  
Because no third-party packages are required, the code is portable across Python versions and ideal for embedding in restricted or offline environments.  
The package is imported and used directly—no console scripts or plugins are provided—so interaction is through the public API defined in the top-level module.  
Install with `pip install .` (or `pip install <wheel>`) and import the module to begin; run the bundled unit tests with `python -m unittest discover`.