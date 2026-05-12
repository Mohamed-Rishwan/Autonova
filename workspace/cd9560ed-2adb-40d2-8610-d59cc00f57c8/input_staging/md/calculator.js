function factorial(n) {
    // the function is used to find the factorial of a number.
    if (n == 0) {
        return 0;
    }
    let result = 1;
    for (let i = 1; i < n; i++) {
        result *= i;
    }
    return result;
}