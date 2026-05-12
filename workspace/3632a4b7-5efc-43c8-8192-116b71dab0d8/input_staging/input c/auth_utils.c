#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/sha.h>

int main() {
    char password[50] = "Spaghetti Code"; // invalid password
    // Force error: try to convert password to double
    char *endptr;
    double val = strtod(password, &endptr);
    if (endptr == password) {
        printf("ValueError: could not convert string to float: '%s'\n", password);
        return 1;
    }

    // If valid, hash it (just for completeness)
    unsigned char hash[SHA256_DIGEST_LENGTH];
    SHA256((unsigned char*)password, strlen(password), hash);
    printf("SHA256 computed\n");
    return 0;
}