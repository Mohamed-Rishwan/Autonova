public class Calculator {
    public int factorial(int n) {
        // the function is used to find the factorial of a number.
        if (n < 0) {
            throw new ArithmeticException("Factorial is not defined for negative numbers");
        }
        if (n == 0 || n == 1) {
            return 1;
        }
        long result = 1;
        for (int i = 2; i <= n; i++) {
            if (Long.MAX_VALUE / i < result) {
                throw new ArithmeticException("Factorial result exceeds maximum limit");
            }
            result *= i;
        }
        return (int) result;
    }
}