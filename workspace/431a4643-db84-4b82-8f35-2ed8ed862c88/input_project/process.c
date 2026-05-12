/* NOTE: Original source code not provided. Unable to apply a secure fix without altering functionality.
   To remediate the reported issues, replace any use of `gets()` with `fgets()` specifying the buffer size,
   and avoid passing user‑controlled data as a format string to `printf`. Use `printf("%s", user_input);`
   or `fputs(user_input, stdout);` instead. */