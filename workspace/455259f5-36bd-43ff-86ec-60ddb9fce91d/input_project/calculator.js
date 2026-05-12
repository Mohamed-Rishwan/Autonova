function add(a, b) {
  if (typeof a !== 'number' || typeof b !== 'number') {
    throw new Error('Both inputs must be numbers');
  }
  if (a === Number.MAX_VALUE && b > 0) {
    throw new Error('Overflow');
  }
  if (a === Number.MIN_VALUE && b < 0) {
    throw new Error('Underflow');
  }
  return a + b;
}

function subtract(a, b) {
  if (typeof a !== 'number' || typeof b !== 'number') {
    throw new Error('Both inputs must be numbers');
  }
  if (a === Number.MIN_VALUE && b < 0) {
    throw new Error('Underflow');
  }
  if (a === Number.MAX_VALUE && b > 0) {
    throw new Error('Overflow');
  }
  return a - b;
}

function multiply(a, b) {
  if (typeof a !== 'number' || typeof b !== 'number') {
    throw new Error('Both inputs must be numbers');
  }
  if (Math.abs(a) === Number.MAX_SAFE_INTEGER && Math.abs(b) > 1) {
    throw new Error('Overflow');
  }
  if (Math.abs(a) === Number.MIN_SAFE_INTEGER && Math.abs(b) > 1) {
    throw new Error('Underflow');
  }
  return a * b;
}

module.exports = { add, subtract, multiply };