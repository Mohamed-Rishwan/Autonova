#include <stdio.h>
#include <stdlib.h>

int main() {
    char input[50];
    double number;

    printf("Enter a number: ");
    scanf("%s", input);

    // Force conversion from string to double
    number = atof(input); // atof converts string to float, but returns 0 if invalid

    // To simulate Python-style error, we check:
    if (number == 0 && input[0] != '0') {
        printf("ValueError: could not convert string to float: '%s'\n", input);
        return 1;
    }

    printf("Number: %f\n", number);
    return 0;
}