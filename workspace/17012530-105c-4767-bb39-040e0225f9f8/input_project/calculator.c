#include <limits.h>

int factorial(int n) {
    // the function is used to find the factorial of a number.
    if (n < 0) {
        return 0; // or some other error value
    }
    if (n == 0 || n == 1) {
        return 1;
    }
    long long result = 1; // Use long long to handle larger factorials
    for (int i = 2; i <= n; i++) {
        if (LLONG_MAX / i < result) {
            return 0; // or some other error value for overflow
        }
        result *= i;
    }
    if (result > INT_MAX) {
        return 0; // or some other error value for overflow
    }
    return (int)result; // Cast to int, but be aware of potential overflow
}