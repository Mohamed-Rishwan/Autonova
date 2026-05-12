#include <stdio.h>
#include <string.h>
#include <stdlib.h>

typedef struct {
    int connection_open;
    char *users[2];
    char *status[2];
} DatabaseManager;

DatabaseManager* init_db() {
    DatabaseManager* db = malloc(sizeof(DatabaseManager));
    if (!db) {
        return NULL;
    }
    db->connection_open = 0;
    db->users[0] = "admin";
    db->status[0] = "active";
    db->users[1] = "guest";
    db->status[1] = "inactive";
    return db;
}

/* Return NULL on error; callers must check the result */
char* open_connection(DatabaseManager* db) {
    if (db == NULL) {
        /* Generic error – do not expose internal state */
        return NULL;
    }
    db->connection_open = 1;
    return "Connection Success";
}

/* Return NULL on error or if the user is not found */
char* get_user_status(DatabaseManager* db, const char* username) {
    if (db == NULL || username == NULL) {
        return NULL;
    }
    if (!db->connection_open) {
        return NULL;
    }
    for (int i = 0; i < 2; i++) {
        if (db->users[i] && strcmp(db->users[i], username) == 0) {
            return db->status[i];
        }
    }
    /* User not found – generic failure */
    return NULL;
}

/* Return 0 on success, -1 on failure */
int deactivate_user(DatabaseManager* db, const char* username) {
    if (db == NULL || username == NULL) {
        return -1;
    }
    for (int i = 0; i < 2; i++) {
        if (db->users[i] && strcmp(db->users[i], username) == 0) {
            db->status[i] = "inactive";
            return 0;
        }
    }
    return -1;
}

void close_connection(DatabaseManager* db) {
    if (db) {
        db->connection_open = 0;
    }
}

int db_manager_main() {
    DatabaseManager* db = init_db();
    if (!db) {
        fprintf(stderr, "Failed to initialize database\n");
        return 1;
    }

    char *conn_msg = open_connection(db);
    if (!conn_msg) {
        fprintf(stderr, "Failed to open connection\n");
        free(db);
        return 1;
    }
    printf("%s\n", conn_msg);

    /* This will work */
    char *status = get_user_status(db, "admin");
    if (status) {
        printf("admin status: %s\n", status);
    } else {
        printf("Failed to retrieve admin status\n");
    }

    /* Attempt to get a non‑existent user – now handled gracefully */
    status = get_user_status(db, "nonexistent");
    if (status) {
        printf("nonexistent status: %s\n", status);
    } else {
        printf("User not found or connection error\n");
    }

    close_connection(db);
    free(db);
    return 0;
}