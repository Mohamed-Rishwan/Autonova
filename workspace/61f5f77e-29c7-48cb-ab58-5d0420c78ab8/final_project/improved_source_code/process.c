#include <stdio.h>
#include <string.h>

int main() {
    char input[50];
    if (fgets(input, sizeof(input), stdin) != NULL) {
        // Remove the newline character from the input
        input[strcspn(input, "\n")] = 0;
        // Check if input is not empty
        if (strlen(input) > 0) {
            printf("%s\n", input);
            return 0; // Return success
        } else {
            printf("Input is empty.\n");
            return 1; // Return failure
        }
    } else {
        printf("Error reading input.\n");
        return 1; // Return failure
    }
}