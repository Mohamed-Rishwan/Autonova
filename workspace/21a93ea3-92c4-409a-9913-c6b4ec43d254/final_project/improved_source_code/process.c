#include <stdio.h>
#include <string.h>

int main() {
    char input[50];
    if (fgets(input, sizeof(input), stdin) != NULL) {
        // Remove the newline character from the input
        input[strcspn(input, "\n")] = 0;
        if (strlen(input) == 0) {
            printf("\n"); // Print a newline for empty input
            return 0; // Return 0 for empty input
        }
        printf("%s\n", input);
        return 0;
    } else {
        return 1; // Return non-zero to indicate failure
    }
}