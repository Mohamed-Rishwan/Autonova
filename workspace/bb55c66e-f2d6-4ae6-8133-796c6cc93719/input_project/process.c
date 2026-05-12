#include <stdio.h>
#include <string.h>

void process_input(char *input) {
    if (input == NULL) {
        printf("Error: Input is NULL\n");
        return;
    }

    int length = strlen(input);
    if (length > 50) {
        printf("Error: Input exceeds buffer size\n");
        return;
    }

    for (int i = 0; i < length; i++) {
        if (input[i] == '\0' && i != length - 1) {
            printf("Error: Input contains null byte\n");
            return;
        }

        if (input[i] < 32 || input[i] > 126) {
            printf("Error: Input contains non-text data\n");
            return;
        }
    }

    printf("%s\n", input);
}