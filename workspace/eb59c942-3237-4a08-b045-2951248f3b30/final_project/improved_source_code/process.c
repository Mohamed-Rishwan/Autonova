#include <stdio.h>
#include <string.h>

int main() {
    char input[50];
    printf("Enter a string: ");
    fgets(input, sizeof(input), stdin);
    // Remove the newline character from the input
    input[strcspn(input, "\n")] = 0;
    printf("You entered: %s\n", input);
    return 0;
}