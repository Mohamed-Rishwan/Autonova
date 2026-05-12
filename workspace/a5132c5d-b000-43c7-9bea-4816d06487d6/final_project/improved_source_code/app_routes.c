#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

int main() {
    char input[50];
    double number;

    printf("Enter a number: ");
    /* Use fgets to avoid buffer overflow and limit input size */
    if (fgets(input, sizeof(input), stdin) == NULL) {
        fprintf(stderr, "Error reading input\n");
        return 1;
    }

    /* Remove trailing newline, if present */
    size_t len = strlen(input);
    if (len > 0 && input[len - 1] == '\n') {
        input[len - 1] = '\0';
    }

    /* Validate length before conversion */
    if (strlen(input) == 0) {
        fprintf(stderr, "ValueError: empty input\n");
        return 1;
    }

    /* Use strtod for robust conversion and error detection */
    char *endptr = NULL;
    errno = 0;
    number = strtod(input, &endptr);
    if (errno != 0 || endptr == input || *endptr != '\0') {
        printf("ValueError: could not convert string to float: '%s'\n", input);
        return 1;
    }

    printf("Number: %f\n", number);
    return 0;
}