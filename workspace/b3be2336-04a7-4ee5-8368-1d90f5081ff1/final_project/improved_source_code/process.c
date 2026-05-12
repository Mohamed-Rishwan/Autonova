#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#define MAX_INPUT_LENGTH 50

int process_input(char *input) {
    if (input == NULL) {
        fprintf(stderr, "Error: Input is NULL\n");
        return EXIT_FAILURE;
    }
    if (strlen(input) == 0) {
        fprintf(stderr, "Error: Input is empty\n");
        return EXIT_FAILURE;
    }
    printf("You entered: %s\n", input);
    return EXIT_SUCCESS;
}

int main() {
    char input[MAX_INPUT_LENGTH];
    printf("Enter a string: ");
    if (fgets(input, MAX_INPUT_LENGTH, stdin) == NULL) {
        fprintf(stderr, "Error: Failed to read input\n");
        return EXIT_FAILURE;
    }
    input[strcspn(input, "\n")] = 0; // Remove the newline character
    return process_input(input);
}