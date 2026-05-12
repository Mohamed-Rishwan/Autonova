#include <stdio.h>
#include <string.h>
#include <stdlib.h>

/* Maximum number of users supported */
#define MAX_USERS 2

typedef struct {
    int connection_open;
    char *users[MAX_USERS];
    char *status[MAX_USERS];
} DatabaseManager;

/* Helper to validate DatabaseManager pointer */
static int validate_db(const DatabaseManager *db) {
    if (db == NULL) {
        fprintf(stderr, "Invalid database handle\n");
        return 0;
    }
    return 1;
}

/* Load usernames from environment variables; fall back to defaults if not set */
static char *load_username(const char *env_var, const char *fallback) {
    const char *val = getenv(env_var);
    if (val == NULL) {
        val = fallback;
    }
    /* Duplicate the string so it can be safely freed later if needed */
    char *dup = strdup(val);
    if (dup == NULL) {
        fprintf(stderr, "Memory allocation failed while loading username\n");
        return NULL;
    }
    return dup;
}

DatabaseManager* init_db(void) {
    DatabaseManager* db = malloc(sizeof(DatabaseManager));
    if (!db) {
        fprintf(stderr, "Memory allocation failed\n");
        return NULL;
    }
    db->connection_open = 0;

    /* Load usernames from environment variables instead of hard‑coding */
    db->users[0] = load_username("APP_ADMIN_USER", "admin");
    db->users[1] = load_username("APP_GUEST_USER", "guest");
    if (!db->users[0] || !db->users[1]) {
        /* Clean up partially allocated resources */
        free(db->users[0]);
        free(db->users[1]);
        free(db);
        return NULL;
    }

    db->status[0] = "active";
    db->status[1] = "inactive";
    return db;
}

char* open_connection(DatabaseManager* db) {
    if (!validate_db(db)) {
        return NULL;
    }
    db->connection_open = 1;
    return "Connection Success";
}

char* get_user_status(DatabaseManager* db, const char* username) {
    if (!validate_db(db)) {
        return NULL;
    }
    if (username == NULL) {
        fprintf(stderr, "Error: username argument is NULL\n");
        return NULL;
    }
    if (!db->connection_open) {
        fprintf(stderr, "RuntimeError: Connection not open\n");
        return NULL;
    }
    for (int i = 0; i < MAX_USERS; i++) {
        if (strcmp(db->users[i], username) == 0) {
            return db->status[i];
        }
    }
    /* Generic error without disclosing the supplied username */
    fprintf(stderr, "KeyError: user not found\n");
    return NULL;
}

void deactivate_user(DatabaseManager* db, const char* username) {
    if (!validate_db(db)) {
        return;
    }
    if (username == NULL) {
        fprintf(stderr, "Error: username argument is NULL\n");
        return;
    }
    for (int i = 0; i < MAX_USERS; i++) {
        if (strcmp(db->users[i], username) == 0) {
            db->status[i] = "inactive";
            return;
        }
    }
    /* Generic error without disclosing the supplied username */
    fprintf(stderr, "KeyError: user not found\n");
}

void close_connection(DatabaseManager* db) {
    if (!validate_db(db)) {
        return;
    }
    db->connection_open = 0;
}

/* Helper to clean up allocated resources */
static void free_db(DatabaseManager *db) {
    if (!db) return;
    for (int i = 0; i < MAX_USERS; i++) {
        free(db->users[i]);
    }
    free(db);
}

int main(void) {
    DatabaseManager* db = init_db();
    if (!db) {
        return 1;
    }

    char *msg = open_connection(db);
    if (msg) {
        printf("%s\n", msg);
    } else {
        free_db(db);
        return 1;
    }

    /* This will work */
    const char *status = get_user_status(db, "admin");
    if (status) {
        printf("admin status: %s\n", status);
    }

    /* Deactivate user */
    deactivate_user(db, "admin");
    status = get_user_status(db, "admin");
    if (status) {
        printf("admin status after deactivation: %s\n", status);
    }

    close_connection(db);
    free_db(db);
    return 0;
}