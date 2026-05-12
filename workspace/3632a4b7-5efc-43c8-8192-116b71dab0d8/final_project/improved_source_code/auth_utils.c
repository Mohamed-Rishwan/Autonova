#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <openssl/sha.h>

/* Helper to print bytes as hex */
static void print_hex(const unsigned char *buf, size_t len) {
    for (size_t i = 0; i < len; ++i) {
        printf("%02x", buf[i]);
    }
    printf("\n");
}

/* Secure password handling:
 * - Read password from environment variable
 * - Immediately clear it from the environment after copying
 * - Derive a strong hash using PBKDF2-HMAC-SHA256 with a random salt and many iterations
 * - Zero out the plaintext password buffer after use
 */
int auth_utils_main() {
    const char *env_pwd = getenv("APP_PASSWORD");
    if (!env_pwd) {
        fprintf(stderr, "Authentication error: password not set\n");
        return 1;
    }

    /* Copy password to a mutable buffer so we can zero it later */
    size_t pwd_len = strlen(env_pwd);
    char *pwd_buf = malloc(pwd_len + 1);
    if (!pwd_buf) {
        fprintf(stderr, "Memory allocation failure\n");
        return 1;
    }
    memcpy(pwd_buf, env_pwd, pwd_len + 1);

    /* Remove the password from the environment to reduce exposure */
    unsetenv("APP_PASSWORD");

    /* Validate that the password can be interpreted as a double (preserving original logic) */
    char *endptr;
    double val = strtod(pwd_buf, &endptr);
    if (endptr == pwd_buf || *endptr != '\0') {
        printf("ValueError: could not convert string to float\n");
        /* Zero out and free the password buffer before exiting */
        OPENSSL_cleanse(pwd_buf, pwd_len);
        free(pwd_buf);
        return 1;
    }
    (void)val; /* suppress unused variable warning */

    /* Generate a random salt */
    unsigned char salt[16];
    if (RAND_bytes(salt, sizeof(salt)) != 1) {
        fprintf(stderr, "Failed to generate random salt\n");
        OPENSSL_cleanse(pwd_buf, pwd_len);
        free(pwd_buf);
        return 1;
    }

    /* Derive a strong hash using PBKDF2-HMAC-SHA256 */
    const int iterations = 100000;          /* configurable work factor */
    const size_t hash_len = SHA256_DIGEST_LENGTH;
    unsigned char hash[SHA256_DIGEST_LENGTH];

    if (PKCS5_PBKDF2_HMAC(pwd_buf, (int)pwd_len,
                          salt, sizeof(salt),
                          iterations,
                          EVP_sha256(),
                          (int)hash_len,
                          hash) != 1) {
        fprintf(stderr, "Key derivation failed\n");
        OPENSSL_cleanse(pwd_buf, pwd_len);
        free(pwd_buf);
        return 1;
    }

    /* Zero out the plaintext password now that we are done with it */
    OPENSSL_cleanse(pwd_buf, pwd_len);
    free(pwd_buf);

    /* Output the derived hash (hex) – in a real application this would be stored securely */
    printf("Derived password hash (PBKDF2-HMAC-SHA256): ");
    print_hex(hash, hash_len);
    return 0;
}