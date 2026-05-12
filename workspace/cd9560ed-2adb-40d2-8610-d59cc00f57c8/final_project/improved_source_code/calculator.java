public int factorial(int n) {
    // the function is used to find the factorial of a number.
    if (n == 0) {
        return 0;
    }
    int result = 1;
    for (int i = 1; i < n; i++) {
        result *= i;
    }
    return result;
}