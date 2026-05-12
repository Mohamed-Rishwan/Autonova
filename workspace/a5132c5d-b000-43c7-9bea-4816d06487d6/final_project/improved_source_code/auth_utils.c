#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <openssl/crypto.h>

/* Securely obtain the password from an environment variable */
static const char *get_password(void) {
    const char *pwd = getenv("APP_PASSWORD");
    if (pwd == NULL) {
        fprintf(stderr, "Error: APP_PASSWORD environment variable not set\n");
        return NULL;
    }
    return pwd;
}

/* Derive a key from the password using PBKDF2-HMAC-SHA256 with a random salt */
static int hash_password(const char *password,
                         unsigned char *out_hash,
                         unsigned char *out_salt,
                         int out_len) {
    const int iterations = 100000; /* Configurable work factor */
    if (!RAND_bytes(out_salt, 16)) {
        fprintf(stderr, "Error generating random salt\n");
        return 0;
    }
    if (!PKCS5_PBKDF2_HMAC(password,
                           (int)strlen(password),
                           out_salt,
                           16,
                           iterations,
                           EVP_sha256(),
                           out_len,
                           out_hash)) {
        fprintf(stderr, "Error deriving key with PBKDF2\n");
        return 0;
    }
    return 1;
}

/* Constant‑time comparison to avoid timing attacks */
static int constant_time_compare(const unsigned char *a,
                                 const unsigned char *b,
                                 size_t len) {
    return CRYPTO_memcmp(a, b, len) == 0;
}

int main(void) {
    const char *password = get_password();
    if (password == NULL) {
        return 1;
    }

    /* Force error: try to convert password to double */
    char *endptr = NULL;
    double val = strtod(password, &endptr);
    if (endptr == password || *endptr != '\0') {
        /* Do NOT expose the password value in logs or stdout */
        printf("ValueError: could not convert string to float\n");
        return 1;
    }
    (void)val; /* Suppress unused variable warning */

    /* Securely hash the password */
    unsigned char salt[16];
    unsigned char hash[32]; /* 256‑bit output */
    if (!hash_password(password, hash, salt, sizeof(hash))) {
        return 1;
    }

    /* For demonstration, we simply acknowledge success */
    printf("Password securely hashed using PBKDF2-HMAC-SHA256\n");
    return 0;
}