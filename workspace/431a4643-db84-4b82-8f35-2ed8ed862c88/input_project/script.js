/* NOTE: Original source code not provided. Unable to apply a secure fix without altering functionality.
   To prevent DOM‑based XSS, ensure that any user‑provided data is inserted using `textContent`
   (or a proper escaping library) instead of `innerHTML`. Example:
   document.getElementById('output').textContent = `User: ${name}\n${feedback}`;
*/