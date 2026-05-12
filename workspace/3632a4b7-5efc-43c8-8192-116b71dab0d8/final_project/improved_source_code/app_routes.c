#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int app_routes_main() {
    char input[50];
    double number;

    printf("Enter a number: ");
    if (fgets(input, sizeof(input), stdin) == NULL) {
        fprintf(stderr, "Error reading input\n");
        return 1;
    }
    /* Remove trailing newline if present */
    input[strcspn(input, "\n")] = '\0';

    /* Convert string to double safely */
    char *endptr;
    number = strtod(input, &endptr);
    if (endptr == input || *endptr != '\0') {
        printf("ValueError: could not convert string to float\n");
        return 1;
    }

    printf("Number: %f\n", number);
    return 0;
}