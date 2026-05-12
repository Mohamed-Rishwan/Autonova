#include <stdio.h>
#include <limits.h>

int add(int a, int b) {
    if (a > 0 && b > INT_MAX - a) {
        return INT_MAX;
    } else if (a < 0 && b < INT_MIN - a) {
        return INT_MIN;
    }
    return a + b;
}

int subtract(int a, int b) {
    if (b > 0 && a < INT_MIN + b) {
        return INT_MIN;
    } else if (b < 0 && a > INT_MAX + b) {
        return INT_MAX;
    }
    return a - b;
}

int multiply(int a, int b) {
    if (a > 0) {
        if (b > INT_MAX / a) {
            return INT_MAX;
        } else if (b < INT_MIN / a) {
            return INT_MIN;
        }
    } else {
        if (b > INT_MAX / a) {
            return INT_MIN;
        } else if (b < INT_MIN / a) {
            return INT_MAX;
        }
    }
    return a * b;
}

double divide(double a, double b) {
    if (b == 0) return 0;
    return a / b;
}