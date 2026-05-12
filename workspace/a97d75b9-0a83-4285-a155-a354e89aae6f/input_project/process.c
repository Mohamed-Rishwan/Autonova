#include <stdio.h>
#include <string.h>

#define MAX_INPUT_LENGTH 50

void process_input(char *input) {
    // Check for buffer overflow
    if (strlen(input) > MAX_INPUT_LENGTH) {
        printf("Buffer overflow detected. Input truncated to %d characters.\n", MAX_INPUT_LENGTH);
        input[MAX_INPUT_LENGTH] = '\0';
    }

    // Check for format string vulnerability
    if (strchr(input, '%') != NULL) {
        printf("Format string vulnerability detected. Input will be printed safely.\n");
        printf("%s\n", input); // Added newline character
    } else {
        printf("%s\n", input); // Added newline character
    }
}