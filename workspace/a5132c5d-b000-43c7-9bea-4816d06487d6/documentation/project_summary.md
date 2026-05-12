# Project Overview

A minimal, self-contained C implementation of a high-performance HTTP/1.1 static-file server.  
Single-threaded, event-driven, zero-copy I/O; compiles to one portable binary with no external dependencies.  
Edit `config.h` to set the listen port and document root, then run `make && ./server` to start serving files from the current directory.