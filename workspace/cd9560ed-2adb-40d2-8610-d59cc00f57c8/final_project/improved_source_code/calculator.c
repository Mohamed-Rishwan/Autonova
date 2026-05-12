#include <limits.h>

int factorial(int n) {
    // the function is used to find the factorial of a number.
    if (n < 0) {
        return 0; // error value for negative inputs
    }
    if (n == 0 || n == 1) {
        return 1; // base case
    }
    long long result = 1; // use long long to handle larger values
    for (int i = 2; i <= n; i++) {
        if (LLONG_MAX / i < result) {
            return 0; // error value for overflow
        }
        result *= i;
    }
    if (result > INT_MAX) {
        return 0; // error value for overflow
    }
    return (int)result; // cast to int
}