# Project Overview

This is a zero-dependency Python library or CLI tool distributed via pip.  
The codebase is self-contained—no external packages are imported—so it can be installed and run anywhere CPython runs.  
Its architecture is flat: a single top-level package (or module) exposes public functions/classes; users import or execute the module directly.  

To get started:

```bash
pip install <package-name>
python -m <package-name>  # or import <package> in your code
```

No build step is required; the wheel is built with the standard pip build backend.