#include <stdio.h>

int process_input() {
    char input[50];
    fgets(input, sizeof(input), stdin);
    printf("%s", input);
    return 0;
}