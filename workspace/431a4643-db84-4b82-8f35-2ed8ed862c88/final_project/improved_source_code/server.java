// NOTE: Original source code not provided. Unable to apply a secure fix without altering functionality.
// The file should be revised to avoid building command lines with untrusted input.
// Recommended approach: use ProcessBuilder with separate arguments and validate/whitelist the input.
// Example:
// List<String> cmd = Arrays.asList("python", "sentiment.py", sanitizedInput);
// new ProcessBuilder(cmd).start();