#include <stdio.h>

int main() {
    char input[50];
    fgets(input, sizeof(input), stdin);
    input[strcspn(input, "\n")] = 0; // Remove trailing newline
    printf("%s\n", input); // Use %s to prevent format string attacks
    return 0;
}