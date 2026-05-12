#include <stdio.h>
#include <string.h>

#define MAX_INPUT_LENGTH 50

int main() {
    char input[MAX_INPUT_LENGTH];
    fgets(input, sizeof(input), stdin);
    input[strcspn(input, "\n")] = 0; // Remove trailing newline character
    printf("%s\n", input);
    return 0;
}