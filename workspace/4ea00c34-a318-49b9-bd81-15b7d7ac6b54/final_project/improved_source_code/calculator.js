function add(a, b) {
  if (typeof a !== 'number' || typeof b !== 'number') {
    throw new Error('Both inputs must be numbers');
  }
  if (a > 0 && b > Number.MAX_VALUE - a) {
    throw new Error('Overflow');
  }
  if (a < 0 && b < Number.MIN_VALUE - a) {
    throw new Error('Underflow');
  }
  return a + b;
}

function subtract(a, b) {
  if (typeof a !== 'number' || typeof b !== 'number') {
    throw new Error('Both inputs must be numbers');
  }
  if (a > Number.MAX_VALUE + b) {
    throw new Error('Overflow');
  }
  if (a < Number.MIN_VALUE + b) {
    throw new Error('Underflow');
  }
  return a - b;
}

function multiply(a, b) {
  if (typeof a !== 'number' || typeof b !== 'number') {
    throw new Error('Both inputs must be numbers');
  }
  if (Math.abs(a) > Number.MAX_VALUE / Math.abs(b)) {
    throw new Error('Overflow');
  }
  if (Math.abs(a) < Number.MIN_VALUE / Math.abs(b)) {
    throw new Error('Underflow');
  }
  return a * b;
}

module.exports = { add, subtract, multiply };