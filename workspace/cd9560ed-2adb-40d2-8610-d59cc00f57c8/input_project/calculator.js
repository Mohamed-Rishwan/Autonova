function factorial(n) {
    // the function is used to find the factorial of a number.
    if (typeof n !== 'number') {
        throw new Error('Input must be a number');
    }
    if (n < 0) {
        throw new Error('Input must be a non-negative number');
    }
    if (n % 1 !== 0) {
        throw new Error('Input must be an integer');
    }
    if (n > 170) {
        throw new Error('Input is too large');
    }
    if (n === 0 || n === 1) {
        return 1;
    }
    let result = 1;
    for (let i = 2; i <= n; i++) {
        result *= i;
    }
    return result;
}

module.exports = { factorial };